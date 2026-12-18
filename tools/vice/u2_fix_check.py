#!/usr/bin/env python3
"""Ultima 2: the person next to the party (u2fix.s and the entry-0 patches), in the game.

    python -m tools.vice.u2_fix_check [--ntsc]

U2 from a copy of the cart (MENU_AUTOKEY), a player made as in
u2_powers_check.py, keys into $38 the same way.  In ULTIMA's command loop:

- the edge: on the surface, the party put at X = 63 and a monster (entry 1
  of the MON table) at X = 0 on the same row; A(ttack) east (;) must find
  it ($6FB7, not $7172's miss);
- entry 0: the party put on the nearest village, town or castle of the
  surface map ($1000-$1FFF) and E(nter); in the town, the party put north
  of entry 0, T(ransact) south (/) must find it ($8230, not $81F5).

- the text window's split (sp_text): 20 stores each to $D018, $D011 and $D021 from
  it, every one between line $D6's last character fetch and line $D7's
  first, by the monitor's LIN and CYC after the store (VICE's timing, not a
  real VIC's);

the two commands again with the original's bytes put back in RAM, which
must miss ($7172, $81F5).  Then, a map put in place as Enter loads one
($67A1 from a stub, as in u2_planets_check.py), keys at the poll ($512C):

- a pirate (an entry of tile $48 on water east of the party) stepped on and
  B(oarded): the party on a frigate, the entry gone, and after sailing on
  and six passes no frigate drawn on the map;
- a dungeon entered without a torch: $14-$16 are the map's squares (here,
  ahead, behind); DNGNDRAW's far-monster patch in RAM ($9BAB, CPX #$02;
  what it draws is tested in py65); K out;
- Pirates Harbour (MAP 41), the party on a rocket with tri-lithium, L: at
  $7B26 (the save done, space next) the saved position is the town's
  square on the surface ($8E24/$8E25, put in place as Enter would) and no
  rocket parked.  Seen by breakpoints: the idle passes scroll the
text off.  Screenshots in
build/u2_fix_*.png.
"""
import re
import sys

from tools.vice import menu_check
from tools.vice.vice_mon import Vice
from tools.vice.u3_drive import wait_stop
from tools.vice.u2_powers_check import POLL, syms

LOG = "build/u2_fix_check.log"
STUB = 0x0340                   # JSR $67A1 / JMP $52C0, in the tape buffer
# where a store may have finished, as (line, first cycle, last cycle): after
# line $D6's last character fetch (cycle 54) and before line $D7's first
# (15), which the badline's DMA would hold the CPU through (from cycle 12)
SPLIT_OK = ((0xD6, 57, 64), (0xD7, 0, 12))
PLACES = (0x14, 0x18, 0x20)     # a village, a town, a castle ($7608: tile / 2 - 5)
# the disk's bytes where the cart's differ: $69C9's CLC / LDA $02, the
# search's BNE and the four callers' CPX #$00 (build.py PATCHES, FIX_HOOKS)
ORIGINAL = {0x69C9: bytes.fromhex("18 a5 02"), 0x69EE: bytes.fromhex("d0"),
            0x6FB1: b"\x00", 0x7823: b"\x00", 0x7E54: b"\x00", 0x81F2: b"\x00"}


def main():
    s = syms()
    image = menu_check.with_autokey(2)          # the list's place 2: U2
    ntsc = "--ntsc" in sys.argv
    v = Vice(image, update_tcrt=True, log=LOG, extra=["-ntsc"] if ntsc else None)

    def take(key, secs=0.8):
        for _ in range(100):
            if not v.mem(0x38, 0x38)[0] & 0x80:
                break
            v.run(0.1)
        v.poke(0x38, bytes([key | 0x80]))
        v.run(secs)

    def aim(command, direction, stops, then=None):
        """A command, its direction given at the direction prompt ($6914,
        which gives up after a second and a half: in warp, at once), then
        where it stopped of stops (None if nowhere).  then() runs at the
        prompt, the emulation stopped."""
        for _ in range(3):
            v.brk(0x6914)
            v.poke(0x38, bytes([command | 0x80]))
            hit = wait_stop(v, 10)
            v.delbreaks()
            if hit:
                break
        else:
            return None
        if then:
            then()
        for at in stops:
            v.brk(at)
        v.poke(0x38, bytes([direction | 0x80]))
        hit = wait_stop(v, 10)
        pc = v.pc() if hit else None
        v.delbreaks()
        v.run(1.0)
        return pc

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
        hook, loop = v.mem(0x69C9, 0x69CB), v.mem(0x69ED, 0x69EF)
        print(f"$69C9: {hook.hex(' ')} (JMP fx_near ${s['fx_near']:04x}), $69ED: {loop.hex(' ')}",
              flush=True)
        bad += hook != bytes([0x4C, s["fx_near"] & 0xFF, s["fx_near"] >> 8])
        bad += loop != bytes.fromhex("ca 10 e9")
        fixes = {at: v.mem(at, at + len(was) - 1) for at, was in ORIGINAL.items()}

        # the split: where sp_text's stores finish
        print(f"{'NTSC' if ntsc else 'PAL'}: $02A6 = {v.mem(0x2A6, 0x2A6).hex()}", flush=True)
        for reg in (0xD018, 0xD011, 0xD021):
            v.cmd(f"watch store {reg:04x}", wait=0.2)
            got = []
            for _ in range(60):
                if len(got) == 20 or not wait_stop(v, 10):
                    break
                out = v.cmd("r", wait=0.2)
                m = re.search(r"^\.;([0-9a-f]{4}) .*?\s(\d{3})\s+(\d{3})\s+\d+\s*$", out, re.M | re.I)
                if m and s["sp_text"] <= int(m.group(1), 16) < s["sp_text"] + 0x60:
                    got.append((int(m.group(2)), int(m.group(3))))
            v.cmd("delete", wait=0.2)
            ok = [g for g in got if any(g[0] == ln and a <= g[1] <= b for ln, a, b in SPLIT_OK)]
            print(f"the split: ${reg:04x} stored at (line, cycle) {sorted(set(got))}, "
                  f"{len(ok)} of {len(got)} in time", flush=True)
            bad += len(got) < 20 or len(ok) != len(got)

        def original(put):
            """The original's bytes back in RAM, or the cart's."""
            for at, was in ORIGINAL.items():
                v.poke(at, was if put else fixes[at])

        # the edge: a monster across it
        y = v.mem(0x03, 0x03)[0]
        v.poke(0x02, bytes([63]))
        take(ord(" "), 1.0)

        def monster():
            v.poke(0x8F01, b"\x00")
            v.poke(0x8F21, bytes([y]))
            v.poke(0x8F41, b"\x50")
            v.poke(0x8F61, b"\x30")
        for fixed in (True, False):
            original(not fixed)
            pc = aim(ord("A"), ord(";"), (0x6FB7, 0x7172), monster)
            v.shot(f"build/u2_fix_edge{'' if fixed else '_original'}.png")
            print(f"the edge{'' if fixed else ', the original'}: A east from (63, {y}) to "
                  f"(0, {y}): stopped at {pc and f'${pc:04x}'}", flush=True)
            bad += pc != (0x6FB7 if fixed else 0x7172)
            v.poke(0x8F61, b"\x00")             # the monster gone again
            v.run(2.0)
        original(False)

        # entry 0: the nearest place on the map
        x, y = v.mem(0x02, 0x03)
        world = v.mem(0x1000, 0x1FFF)
        places = [(abs(i % 64 - x) + abs(i // 64 - y), i % 64, i // 64)
                  for i, b in enumerate(world) if b in PLACES]
        if not places:
            print("no village, town or castle on this map", flush=True)
            return 1
        _d, px, py = min(places)
        v.poke(0x02, bytes([px, py]))
        take(ord(" "), 1.0)
        take(ord("E"), 6.0)
        place = v.mem(0x8E13, 0x8E14)
        e0 = v.mem(0x8F00, 0x8F00)[0], v.mem(0x8F20, 0x8F20)[0], v.mem(0x8F60, 0x8F60)[0]
        print(f"entered ({px}, {py}): map {place[0]}{place[1]}, entry 0 at ({e0[0]}, {e0[1]}) "
              f"tile ${e0[2]:02x}", flush=True)
        if not place[1] or not e0[2] or not e0[1]:
            print("not in a town with an entry 0", flush=True)
            return 1
        v.poke(0x02, bytes([e0[0], e0[1] - 1]))
        take(ord(" "), 1.0)
        for fixed in (True, False):
            original(not fixed)
            pc = aim(ord("T"), ord("/"), (0x8230, 0x81F5))
            v.shot(f"build/u2_fix_entry0{'' if fixed else '_original'}.png")
            print(f"entry 0{'' if fixed else ', the original'}: T south: stopped at "
                  f"{pc and f'${pc:04x}'}", flush=True)
            bad += pc != (0x8230 if fixed else 0x81F5)
        original(False)
        era = place[0]

        def at_poll(key, secs):
            """A key put in at the command loop's poll, which reads it next."""
            v.cmd(f"break {POLL:04x}", wait=0.2)
            wait_stop(v, 15)
            v.cmd("delete", wait=0.2)
            v.poke(0x38, bytes([key | 0x80]))
            v.run(secs)

        def stage(planet, era, place):
            """A map put in place as Enter loads one ($67A1, from a stub)."""
            v.cmd(f"break {POLL:04x}", wait=0.2)
            wait_stop(v, 15)
            v.cmd("delete", wait=0.2)
            v.poke(0x8E37, bytes([planet]))
            v.poke(0x8E13, bytes([era, place]))
            v.poke(0x6806, b"\xff")
            v.poke(STUB, bytes([0x20, 0xA1, 0x67, 0x4C, 0xC0, 0x52]))
            v.cmd(f"r pc = {STUB:04x}", wait=0.2)
            v.run(4.0)

        def m(a):
            return v.mem(a, a)[0]

        # a pirate boarded: its entry gone, no frigate drawn again
        stage(0, era, 0)
        world = v.mem(0x1000, 0x1FFF)
        land = next(i for i in range(64 * 5, 64 * 59) if world[i] == 0x08 and world[i + 1] == 0x00
                    and 5 < i % 64 < 56 and world[i + 2] == 0x00 and world[i + 3] == 0x00)
        lx, ly = land % 64, land // 64
        mon = v.mem(0x8F00, 0x8FFF)
        slot = next(i for i in range(31, 0, -1) if not mon[0x60 + i])
        v.poke(0x02, bytes([lx, ly]))
        for at, val in ((0x8F00, lx + 1), (0x8F20, ly), (0x8F40, 0xA0), (0x8F60, 0x48), (0x8F80, 0)):
            v.poke(at + slot, bytes([val]))
        v.poke(0x1000 + 64 * ly + lx + 1, b"\x48")
        v.poke(0x8EAC, b"\x01")
        at_poll(ord(" "), 1.0)
        at_poll(0x3B, 1.5)                      # ; east, onto the pirate
        at_poll(ord("B"), 1.5)
        mon = v.mem(0x8F00, 0x8FFF)             # (a turn has passed: its slot may hold a new monster)
        gone = not [i for i in range(32) if mon[0x60 + i] == 0x48 and (mon[i], mon[0x20 + i]) == (lx + 1, ly)]
        for key in (0x3B, 0x3B):                # sail on
            at_poll(key, 1.0)
        for _ in range(6):
            at_poll(ord(" "), 1.0)
        ships = [(i % 64, i // 64) for i, b in enumerate(v.mem(0x1000, 0x1FFF)) if b == 0x48]
        print(f"a pirate boarded at ({lx + 1}, {ly}): transport ${m(0x13):02x}, its entry gone: {gone}; "
              f"frigates drawn after sailing on: {ships}", flush=True)
        bad += m(0x13) != 0x24 or not gone or bool(ships)

        # a dungeon in the dark: the squares around the party from the map
        x, y = v.mem(0x02, 0x03)
        world = v.mem(0x1000, 0x1FFF)
        _d, dx_, dy_ = min((abs(i % 64 - x) + abs(i // 64 - y), i % 64, i // 64)
                           for i, b in enumerate(world) if 0x24 <= b <= 0x27)
        v.poke(0x13, b"\x78")                   # on foot again
        v.poke(0x02, bytes([dx_, dy_]))
        v.poke(0x27, b"\x00")
        v.poke(0x8E1B, b"\x99\x99")
        at_poll(ord(" "), 1.0)
        at_poll(ord("E"), 6.0)

        def around():
            lvl, (px, py) = m(0x25), v.mem(0x02, 0x03)
            fx, fy = [d - 256 if d > 127 else d for d in v.mem(0x04, 0x05)]
            sq = lambda X, Y: m(0x1000 + lvl * 256 + (Y & 15) * 16 + (X & 15))
            return (px, py, fx, fy, sq), (sq(px, py), sq(px + fx, py + fy), sq(px - fx, py - fy))
        (px, py, fx, fy, sq), want = around()
        got = tuple(v.mem(0x14, 0x16))
        print(f"in the dark, map {m(0x8E13)}{m(0x8E14)} level {m(0x25)} at ({px}, {py}): $14-$16 "
              f"{bytes(got).hex(' ')}, the map {bytes(want).hex(' ')}", flush=True)
        bad += got != want
        # the far monsters: DNGNDRAW's loop looks at distance 1 only (what
        # it draws is tested in py65: the dungeon's own monsters move every
        # turn, so a monster stays two squares away for no picture)
        patch = v.mem(0x9BAB, 0x9BAC)
        v.poke(0x27, bytes([150]))
        at_poll(ord(" "), 1.5)
        v.shot("build/u2_fix_dungeon.png")
        print(f"DNGNDRAW $9BAB in RAM: {patch.hex(' ')} (CPX #$02)", flush=True)
        bad += patch != bytes.fromhex("e0 02")
        for _ in range(4):                      # K on the ladder the party came down
            v.poke(0x02, bytes([5, 5]))         # (the dungeon's loop may drop a key)
            take(ord("K"), 6.0)
            if m(0x8E14) == 0:
                break
        print(f"K: map {m(0x8E13)}{m(0x8E14)}", flush=True)
        bad += m(0x8E14) != 0

        # a launch from a town: saved on the town's square, no rocket parked
        stage(0, 4, 1)                          # Pirates Harbour, 2112
        v.poke(0x8E24, bytes([44, 14]))         # its square on the surface
        v.poke(0x02, bytes([30, 30]))
        v.poke(0x13, b"\x28")                   # on a rocket
        v.poke(0x8EAF, b"\x10")                 # tri-lithium
        v.cmd(f"break {POLL:04x}", wait=0.2)
        wait_stop(v, 15)
        v.cmd("delete", wait=0.2)
        v.cmd("break 7b26", wait=0.2)
        v.poke(0x38, bytes([ord("L") | 0x80]))
        hit = wait_stop(v, 20)
        v.cmd("delete", wait=0.2)
        saved = (tuple(v.mem(0x02, 0x03)), tuple(v.mem(0x8E24, 0x8E25)), m(0x8E33), m(0x8E14))
        print(f"launched in Pirates Harbour at (30, 30): saved at $8E24/$8E25 {saved[1]}, party "
              f"{saved[0]}, rocket parked {saved[2]}, map {m(0x8E13)}{saved[3]} (stopped: {hit})", flush=True)
        bad += not hit or saved != ((44, 14), (44, 14), 0, 0)
    finally:
        v.quit()
    print("ok" if not bad else f"{bad} bad")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
