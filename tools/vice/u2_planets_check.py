#!/usr/bin/env python3
"""Ultima 2: the planets from the PC version's files (ultima/disks/pc.py), in the game.

    python -m tools.vice.u2_planets_check

Needs a cart built with the PC's files (`make disks` found them).  U2 from a
copy of the cart (MENU_AUTOKEY), a player made as in u2_powers_check.py, keys
into $38 the same way.  From the command loop, a planet's surface is put in
place the way Enter loads a map: the record's planet ($8E37), map digits
($8E13/$8E14) and the map cache's tag ($6806) set, then $67A1 run (a stub
in the tape buffer, JSR $67A1 / JMP $52C0, the command's end).  Then, by
the game's own Enter (E on the square):

- Pluto (8): the village at (56, 59), Tommersville: MAP 81 at $1000, its talk
  at $9C80; T(ransact) with Margot Tommervik (entry 28, talk $81) prints her
  line;
- Jupiter (4): the dungeon at (14, 40) (map byte $26), MAP 45 with its vault;
- Pluto: the dungeon at (29, 33): MAP 85, no longer the town's map.

A dungeon's command loop is not the poll at $512C that the staging stops at,
so the party leaves Jupiter's by K(limb) on the ladder it entered on (5, 5)
before Pluto is put in place.

The keys of a pass and of Enter go in at the poll ($512C), which reads them
next.

Each map in RAM is compared with the cart's unit (the stand-ins' PC files
through ultima/games/u2/build.py pc_files).  Screenshots in build/u2_planets_*.png.
"""
import sys

from tools.vice import menu_check
from tools.vice.vice_mon import Vice
from tools.vice.u3_drive import wait_stop
from tools.vice.u2_powers_check import POLL, syms
from ultima import paths
from ultima.disks import pc
from ultima.disks.d64 import D64
from ultima.games.u2 import build as u2

LOG = "build/u2_planets_check.log"
STUB = 0x0340                   # JSR $67A1 / JMP $52C0 (the tape buffer)


def main():
    units = pc.load()
    if not units:
        print("no PC files in the stand-ins: `make disks` with Ultima II for the PC, then `make cart`")
        return 1
    a = D64(paths.disk("u2a"))
    side_a = {(1, n): a.file(n)[0][2:] for n, *_x in a.directory()}
    cart = {**side_a, **u2.pc_files(side_a, units)}
    s = syms()
    v = Vice(menu_check.with_autokey(2), update_tcrt=True, log=LOG)

    def take(key, secs=0.8):
        for _ in range(100):
            if not v.mem(0x38, 0x38)[0] & 0x80:
                break
            v.run(0.1)
        v.poke(0x38, bytes([key | 0x80]))
        v.run(secs)

    def surface(planet):
        """The planet's surface as Enter would load it, from the poll."""
        v.cmd(f"break {POLL:04x}", wait=0.2)
        wait_stop(v, 15)
        v.cmd("delete", wait=0.2)
        v.poke(0x8E37, bytes([planet]))
        v.poke(0x8E13, bytes([planet, 0]))
        v.poke(0x6806, b"\xff")
        v.poke(STUB, bytes([0x20, 0xA1, 0x67, 0x4C, 0xC0, 0x52]))
        v.cmd(f"r pc = {STUB:04x}", wait=0.2)
        v.run(4.0)

    def at_poll(key, secs):
        """A key put in at the command loop's poll, which reads it next."""
        v.cmd(f"break {POLL:04x}", wait=0.2)
        wait_stop(v, 15)
        v.cmd("delete", wait=0.2)
        v.poke(0x38, bytes([key | 0x80]))
        v.run(secs)

    def enter(x, y):
        """E on (x, y), after a pass there draws the view ($14: the party's
        square, SUBS $4A2C)."""
        v.poke(0x02, bytes([x, y]))
        at_poll(ord(" "), 1.0)
        print(f"  ({x}, {y}): map byte ${v.mem(0x1000 + 64 * y + x, 0x1000 + 64 * y + x)[0]:02x}, "
              f"the view's $14 ${v.mem(0x14, 0x14)[0]:02x}", flush=True)
        at_poll(ord("E"), 6.0)
        return v.mem(0x8E13, 0x8E14)

    bad = 0
    try:
        v.run_to(0xC093, timeout=90)
        v.delbreaks()
        v.run(10.0)
        text = lambda: " ".join(v.screen()).upper()
        for _ in range(10):
            take(ord("C"), 3.0)
            if "POINTS" in text():
                break
        for ch in "151515151515":
            take(ord(ch), 0.6)
        for ch in "M11":
            take(ord(ch), 1.2)
        for ch in "AVATAR":
            take(ord(ch), 0.4)
        take(0x0D, 1.5)
        made = False
        for _ in range(4):
            v.cmd(f"break {s['u2_blk_write']:04x}", wait=0.2)
            v.poke(0x38, bytes([0x80 | ord("Y")]))
            made = wait_stop(v, 15)
            v.cmd("delete", wait=0.2)
            if made:
                break
        print("the player written:", made, flush=True)
        if not made or not v.run_to(POLL, timeout=90):
            return 1
        v.delbreaks()
        v.run(3.0)
        v.cmd("bank ram", wait=0.2)

        def same(name, at, length):
            """The unit in RAM; a town's people move at once (the turn after
            Enter) and a surface's monsters come and go, so the squares of the
            MON table's entries, then and now, may differ."""
            got, want = v.mem(at, at + length - 1), bytes(cart[(1, name)][:length])
            moved = set()
            if name.startswith("MAP") and name[5] in "0123":
                was, now = bytes(cart[(1, "MON" + name[3:])]), v.mem(0x8F00, 0x8FFF)
                for m in (was, now):
                    moved |= {m[0x20 + i] * 64 + m[i] for i in range(32) if m[0x60 + i]}
            # a dungeon's monsters are the low three bits of their squares
            mask = 0xF8 if name.startswith("MAP") and name[5] in "45" else 0xFF
            diff = [i for i in range(length) if (got[i] ^ want[i]) & mask and i not in moved]
            print(f"  {name} at ${at:04x}: " + ("the cart's" if not diff else
                  f"{len(diff)} bytes differ, e.g. " + ", ".join(f"+${i:03x} {want[i]:02x}->{got[i]:02x}"
                                                              for i in diff[:6])), flush=True)
            return not diff

        # Pluto, Tommersville
        surface(8)
        bad += not same("MAP 80", 0x1000, 4096)
        place = enter(56, 59)
        print(f"Pluto (56, 59), E: map {place[0]}{place[1]}", flush=True)
        bad += place != bytes([8, 1])
        bad += not same("MAP 81", 0x1000, 4096)
        bad += not same("TLK 81", 0x9C80, 256)
        v.shot("build/u2_planets_tommersville.png")
        mon = v.mem(0x8F00, 0x8FFF)
        who = next(i for i in range(32) if mon[0xA0 + i] == 0x81)     # Margot Tommervik
        v.poke(0x02, bytes([mon[who], mon[0x20 + who] + 1]))
        take(ord(" "), 1.0)
        v.brk(0x6914)
        v.poke(0x38, bytes([ord("T") | 0x80]))
        wait_stop(v, 10)
        v.delbreaks()
        v.brk(0x52C0)
        v.poke(0x38, bytes([ord("@") | 0x80]))     # north
        wait_stop(v, 10)
        v.delbreaks()
        said = text()
        print(f"T north to entry {who}: {'MARGOT TOMMERVIK' in said} ({said[-170:].strip()})", flush=True)
        bad += "MARGOT TOMMERVIK" not in said
        v.shot("build/u2_planets_margot.png")
        v.run(1.0)

        # Jupiter's dungeon (from the town: the surface's and the towns'
        # command loop is one, the dungeons' another), and out by its ladder
        surface(4)
        bad += not same("MAP 40", 0x1000, 4096)
        place = enter(14, 40)
        print(f"Jupiter (14, 40), E: map {place[0]}{place[1]}", flush=True)
        bad += place != bytes([4, 5])
        bad += not same("MAP 45", 0x1000, 4096)
        v.shot("build/u2_planets_jupiter_dungeon.png")
        for _ in range(4):                      # Klimb the ladder the party stands on
            take(ord("K"), 6.0)                 # (the dungeon's loop may drop a key)
            out = v.mem(0x8E13, 0x8E14)
            if out[1] == 0:
                break
        print(f"K: map {out[0]}{out[1]}", flush=True)
        bad += out != bytes([4, 0])
        # Pluto's dungeon, last
        surface(8)
        place = enter(29, 33)
        print(f"Pluto (29, 33), E: map {place[0]}{place[1]}", flush=True)
        bad += place != bytes([8, 5])
        bad += not same("MAP 85", 0x1000, 4096)
        v.shot("build/u2_planets_pluto_dungeon.png")

    finally:
        v.quit()
    print("ok" if not bad else f"{bad} bad")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
