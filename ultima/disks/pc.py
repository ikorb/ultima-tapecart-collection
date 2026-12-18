"""Ultima II for the PC: the planets' files the C64's side A lost.

Side A's planet maps are damaged (docs/reversing-notes/u2.md, "The planets'
maps"): eight lose their last 260 bytes to a copy of the 260 before, Pluto's
dungeon is a copy of its town, and the village of Tommersville is not there
at all.  The PC version keeps the same files in the same formats, intact, and
the Ultima II build takes what it needs from them when you have them (Steam's
or GOG's release; the Ultima Collection CD lacks four of them): an optional
input, found by content like the disks.

    found = gather(["disks"])       # {name: (bytes, where)}
    write("build/disks", found)     # build/disks/u2pc/<name>, all or nothing
    load()                          # {name: bytes} for the build, or None

A file is matched by its first 4096 bytes (a map) or 256 (a MON or TLK file):
the PC's files of 4224 and 384 bytes carry 128 bytes of padding.  A TLK file
is matched and stored in the C64's form, upper case: Steam's and GOG's are in
mixed case, the CD's are the C64's byte for byte.  The names here are the
canonical ones; on your disk the files may be named anything.
"""
import glob
import io
import os
import shutil
import zipfile

from ultima import paths
from ultima.pin import Pin

# name: (bytes used, pin, what the build takes it for)
UNITS = {
    "MAPG10": (4096, Pin("#4096:da52204a79329abc"), "Mercury's surface (the PC's revision)"),
    "MAPG15": (4096, Pin("#4096:009e960787da1fd3"), "Mercury's dungeon: its vault"),
    "MAPG32": (4096, Pin("#4096:67783e2a880cea3b"), "Mars' town: its bottom rows"),
    "MAPG41": (4096, Pin("#4096:dd81a5c1b41da45a"), "Jupiter's village: its bottom rows"),
    "MAPG44": (4096, Pin("#4096:fa8c96566ee53f89"), "Jupiter's tower: its vault"),
    "MAPG45": (4096, Pin("#4096:b3d6a89ef216f193"), "Jupiter's dungeon: its vault"),
    "MAPG61": (4096, Pin("#4096:3b58d1e02a973ccf"), "Uranus' village: its bottom rows"),
    "MAPG71": (4096, Pin("#4096:d58a5620b4ebd7a2"), "Neptune's village: its bottom rows"),
    "MAPG80": (4096, Pin("#4096:7b5528561963bfae"), "Pluto's surface, with Tommersville's entrance"),
    "MAPG81": (4096, Pin("#4096:dfd62dccc1093ae5"), "Tommersville"),
    "MAPG82": (4096, Pin("#4096:baa3a1c43c648b58"), "Pluto's town: its bottom rows"),
    "MAPG85": (4096, Pin("#4096:8c5ace36fc278398"), "Pluto's dungeon"),
    "MAPG92": (4096, Pin("#4096:f9d86697ceb3b47e"), "X's town: its name"),
    "MONG81": (256, Pin("#256:4a50375d5b751913"), "Tommersville's people"),
    "TLKG81": (256, Pin("#256:3069d298ff7a1e1d"), "Tommersville's talk"),
}
# the CD keeps one file of each name the PC's two "disks" share, Earth's
CD_LACKS = {"MAPG15", "MAPG32", "MAPG41", "MAPG45"}
LARGEST = 4224
DIR = "u2pc"


def canonical(name, data):
    """The unit as the build takes it: its first bytes, a TLK file in upper case."""
    data = bytes(data[:UNITS[name][0]])
    if name.startswith("TLK"):
        data = bytes(b - 0x20 if 0xE1 <= b <= 0xFA else b for b in data)
    return data


def _candidates(paths_):
    """(label, bytes) of every file small enough to be one, and of the members
    of zips (nested once)."""
    for p in paths_:
        files = sorted(glob.glob(os.path.join(p, "**", "*"), recursive=True)) if os.path.isdir(p) else [p]
        for f in files:
            if not os.path.isfile(f):
                continue
            size = os.path.getsize(f)
            if size <= LARGEST:
                with open(f, "rb") as fh:
                    yield f, fh.read()
            elif f.lower().endswith(".zip"):
                with open(f, "rb") as fh:
                    yield from _zip(f, fh.read(), nested=True)


def _zip(label, blob, nested):
    try:
        z = zipfile.ZipFile(io.BytesIO(blob))
    except zipfile.BadZipFile:
        return
    with z:
        for info in z.infolist():
            if info.is_dir():
                continue
            if info.file_size <= LARGEST:
                yield f"{label}:{info.filename}", z.read(info)
            elif nested and info.filename.lower().endswith(".zip"):
                yield from _zip(f"{label}:{info.filename}", z.read(info), nested=False)


def gather(paths_):
    """{name: (bytes, where)} of every unit found under the given paths."""
    found = {}
    for label, data in _candidates(paths_):
        for name, (n, pin, _why) in UNITS.items():
            if name not in found and len(data) >= n and canonical(name, data) == pin:
                found[name] = (canonical(name, data), label)
    return found


def report(found):
    """Lines for `make disks`: optional, so never a reason to stop."""
    if len(found) == len(UNITS):
        where = sorted({os.path.dirname(w.split(":")[0]) or w for _d, w in found.values()})
        return [f"   the PC version's planet files: from {', '.join(os.path.basename(w) or w for w in where)}"]
    if not found:
        return ["   the PC version's planet files (optional): not found -- the planets' damaged maps "
                "stay as on the C64, without Tommersville and Pluto's dungeon "
                "(Ultima II for the PC, Steam's or GOG's release, repairs them)"]
    missing = sorted(set(UNITS) - set(found))
    line = (f"   the PC version's planet files (optional): {len(missing)} of {len(UNITS)} not found "
            f"({', '.join(missing)}), so none is used")
    if set(missing) <= CD_LACKS:
        line += (" -- the Ultima Collection CD holds only Earth's copy of each name the "
                 "PC's two disks share; Steam's or GOG's release has them")
    return [line]


def write(where, found):
    """where/u2pc/<name> when every unit is found, else no such directory:
    the build takes all of them or none."""
    out = os.path.join(where, DIR)
    if len(found) != len(UNITS):
        if os.path.isdir(out):
            shutil.rmtree(out)
        return
    os.makedirs(out, exist_ok=True)
    for name, (data, _w) in found.items():
        p = os.path.join(out, name)
        if not os.path.exists(p) or open(p, "rb").read() != data:
            with open(p, "wb") as fh:
                fh.write(data)


def load(where=None):
    """{name: bytes} from the stand-ins (paths.STAND_INS/u2pc), or None
    when they are not all there."""
    d = os.path.join(where or paths.STAND_INS, DIR)
    out = {}
    for name, (n, pin, _why) in UNITS.items():
        p = os.path.join(d, name)
        if not os.path.isfile(p):
            return None
        with open(p, "rb") as fh:
            data = fh.read()
        if data != pin:
            raise SystemExit(f"{p} is not the PC's {name}: run `make disks` again")
        out[name] = data
    return out
