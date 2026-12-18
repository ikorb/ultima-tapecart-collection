"""The PC version's planet files for Ultima II (ultima/disks/pc.py): found by
content under any name, loose or zipped, with or without the PC's padding, a
TLK file in either case; all of them or none; and the build's stand-ins
checked when loaded.  Runs on the stand-ins `make disks` wrote, so it is
skipped without the PC's files."""
import io
import os
import tempfile
import unittest
import zipfile

from ultima.disks import pc


class TestU2PC(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.units = pc.load()
        if not cls.units:
            raise unittest.SkipTest("no PC files in the stand-ins (`make disks` with Ultima II for the PC)")

    def lay_out(self, where, names, pad=True, lower=False):
        """The units under made-up names, as a PC directory has them."""
        for i, name in enumerate(names):
            data = self.units[name]
            if lower and name.startswith("TLK"):
                data = bytes(b + 0x20 if 0xC1 <= b <= 0xDA else b for b in data)
            if pad:
                data += b"\x1a" + bytes(127)
            with open(os.path.join(where, f"file{i}.bin"), "wb") as fh:
                fh.write(data)

    def test_found_by_content(self):
        for pad in (False, True):
            with self.subTest(pad=pad), tempfile.TemporaryDirectory() as d:
                self.lay_out(d, pc.UNITS, pad=pad, lower=True)
                found = pc.gather([d])
                self.assertEqual(set(found), set(pc.UNITS))
                self.assertEqual({n: f[0] for n, f in found.items()}, self.units)
                self.assertIn("from", pc.report(found)[0])

    def test_in_a_zip(self):
        with tempfile.TemporaryDirectory() as d:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                for name, data in self.units.items():
                    z.writestr(f"ULTIMA2/{name.lower()}", data + bytes(128))
            with open(os.path.join(d, "u2pc.zip"), "wb") as fh:
                fh.write(buf.getvalue())
            self.assertEqual(set(pc.gather([d])), set(pc.UNITS))

    def test_all_or_none(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as out:
            self.lay_out(d, pc.UNITS)
            pc.write(out, pc.gather([d]))
            self.assertEqual(pc.load(out), self.units)
            for f in os.listdir(d):             # the CD's set: four short
                with open(os.path.join(d, f), "rb") as fh:
                    head = fh.read()[:4096]
                if any(head == self.units[n] for n in pc.CD_LACKS):
                    os.remove(os.path.join(d, f))
            found = pc.gather([d])
            self.assertEqual(set(pc.UNITS) - set(found), pc.CD_LACKS)
            self.assertIn("Collection CD", pc.report(found)[0])
            pc.write(out, found)
            self.assertIsNone(pc.load(out))
            self.assertFalse(os.path.exists(os.path.join(out, pc.DIR)))
            self.assertIn("not found", pc.report({})[0])

    def test_a_changed_stand_in_stops_the_build(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as out:
            self.lay_out(d, pc.UNITS)
            pc.write(out, pc.gather([d]))
            p = os.path.join(out, pc.DIR, "MAPG81")
            data = bytearray(open(p, "rb").read())
            data[100] ^= 1
            open(p, "wb").write(bytes(data))
            with self.assertRaises(SystemExit):
                pc.load(out)


if __name__ == "__main__":
    unittest.main()
