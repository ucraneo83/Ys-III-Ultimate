#!/usr/bin/env python3
"""Play Ys III by hand from the command line: one paused runner that takes commands (WSL).

  play.py serve SESSION [--load STATE]     start the runner (keep it running in the background)
  play.py do "COMMANDS"                    send commands to it, separated by ';'

Commands:  w N              wait N frames
           BTN[+BTN] N      hold buttons for N frames, then release (I II SELECT RUN UP RIGHT DOWN LEFT)
           BTN*K [G]        press K times, 6 frames each, with G frames between (default 24)
           shot             add a picture to this call's sheet      auto N   picture every N frames (0 = off)
           save NAME        save state NAME                         mem ADDR LEN   show memory (physical, hex)
           x N              walk to X position N                    st   show position, health, gold
           atk DIR N        walk (DIR, or - to stand) N frames while striking with II (I jumps); stops if health falls
                            to the 'guard' value (guard N, default 6) or the map changes
           fight DIR N      walk DIR (- to stay, HUNT to go after enemies, DIR! to run on) for N frames and strike enemies that come into reach
           boss N           fight the first boss for N frames; boss2 N the second one; brawl N: any boss, with God mode
           go RIGHT|LEFT N  run on, striking and jumping when stuck, until the area changes (LOWRIGHT: strike low)
           wx N             walk to place N in the room; stairs DOWN+RIGHT STEP  look for stairs from here on
           god 0|1          God mode off or on (on at the start): health is filled up every 4 frames
           quit             end the runner cleanly (this writes the code capture)
Each 'do' that takes pictures writes ~/ys3/work/play/last.png. A state loads only into a new 'serve'
made with the same build, disc, card and save memory. Needs a GRANTED ticket; all output is private.
"""
import argparse
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import threading
from pathlib import Path

HOME = Path.home()
KIT = HOME / "ys3/pcenginerecomp"
MEDIA = HOME / "ys3/media"
DISC = MEDIA / "Ys III - Wanderers from Ys (USA).chd"
CARD = MEDIA / "syscard3_us.pce"
BRAM = HOME / "ys3/work/formatted.bram"
BASE = HOME / "ys3/work/play"
STATES = BASE / "states"
SOCK = str(BASE / "sock")
BITS = {"I": 1, "II": 2, "SELECT": 4, "RUN": 8, "UP": 16, "RIGHT": 32, "DOWN": 64, "LEFT": 128}
sys.path.insert(0, str(KIT))


class Game:
    def __init__(self, client, out):
        self.c, self.out, self.auto, self.shots, self.n = client, out, 0, [], 0

    def frame(self):
        return self.c.call("status")["frame"]

    god, saved = True, 0        # testing aid (user's rule, 2026-12-29): no damage; the game itself is not changed

    def heal(self):
        """God mode: fill health up again. A hit larger than all of it still kills, and is reported."""
        data = self.c.read_memory(0x1F0D18, 8)
        hp, full = int.from_bytes(data[:2], "little"), int.from_bytes(data[6:8], "little")
        if 0 < hp < full:
            self.c.write_memory(0x1F0D18, data[6:8], data[:2])
            self.saved += full - hp

    def advance(self, n):
        while n > 0:
            k = min(n, 4 if self.god else 600)
            if self.auto:
                k = min(k, self.auto - self.since)
            self.c.advance(k)
            if self.god:
                self.heal()
            n -= k
            if self.auto:
                self.since += k
                if self.since >= self.auto:
                    self.since = 0
                    self.shot()

    def shot(self):
        from scripts.dev_client import write_capture
        meta, rgb = self.c.capture("guest")
        self.n += 1
        path = self.out / f"s{self.n:05d}.png"
        write_capture(path, meta, rgb)
        self.shots.append((self.frame(), path))

    def hold(self, names, n):
        self.c.call("set_input", port=0, mask=sum(BITS[b] for b in names.split("+")))
        self.advance(n)
        self.c.call("clear_input")

    def word(self, a):
        return int.from_bytes(self.c.read_memory(0x1F0000 + a, 2), "little")

    def stats(self):
        w = self.word
        aid = f"GOD(refilled {self.saved}) " if self.god else ""
        return (f"f{self.frame()} {aid}room x {self.wx()} x {w(0x8B)} y {w(0x8D)} hp {w(0xD18)} gold {w(0xD16)} "
                f"d10: {self.c.read_memory(0x1F0D10, 24).hex(' ')}")

    def wx(self):
        """Adol's place in the room: camera column ($0080, 8 pixels each) and his place on the screen."""
        return self.word(0x80) * 8 + self.word(0x8B)

    def walk(self, want, tries=90):
        """Walk to a place in the room; God mode only (nothing is fought)."""
        last, still = None, 0
        for _ in range(tries):
            d = want - self.wx()
            if abs(d) <= 4:
                break
            still = still + 1 if self.wx() == last else 0
            last = self.wx()
            way = BITS["RIGHT" if d > 0 else "LEFT"]
            if still > 5:          # a slope or a step: jump
                for mask, frames in ((1, 5), (way | 1, 34)):
                    self.c.call("set_input", port=0, mask=mask)
                    self.advance(frames)
                still = 0
            self.c.call("set_input", port=0, mask=way)
            self.advance(max(3, min(40, abs(d) // 2)))
            if abs(d) < 24:
                self.c.call("clear_input")
                self.advance(4)
        self.c.call("clear_input")
        self.advance(6)
        return f"room x {self.wx()}"

    def stairs(self, way, step):
        """Look for stairs (way: DOWN+RIGHT and so on), moving on by `step` pixels after each try."""
        area, home = self.c.read_memory(0x1F0D27, 1), self.wx()
        for k in range(14):
            row = (self.word(0x84), self.word(0x8D))
            self.c.call("set_input", port=0, mask=sum(BITS[b] for b in way.split("+")))
            self.advance(16)
            if self.c.read_memory(0x1F0D27, 1) != area or abs(self.word(0x84) * 8 + self.word(0x8D) - row[0] * 8 - row[1]) > 6:
                at = self.wx()
                self.advance(44)
                self.c.call("clear_input")
                self.advance(70)
                return f"stairs {way} taken near room x {at}, try {k + 1}; {self.stats()}"
            self.c.call("clear_input")
            self.advance(4)
            self.walk(home + step * (k + 1), 12)
        return f"no stairs {way} from {home}; {self.stats()}"

    def sprites(self):
        """Sprites of the last frame: screen x, y, pattern, attributes (palette in the low 4 bits)."""
        state = self.c.read_video_state()
        sat, self.scroll = state["satb"], (state["line_scroll_x"][110], state["line_scroll_y"][110])   # inside the game window
        got = [(sat[i + 1] - 32, sat[i] - 64, sat[i + 2] >> 1, sat[i + 3]) for i in range(0, 256, 4)]
        return [t for t in got if -32 < t[0] < 272 and -32 < t[1] < 170]

    def goto(self, want):
        last, still = None, 0
        for _ in range(120):
            x = self.word(0x8B)
            if abs(x - want) <= 4:      # he stops on every 8th position
                break
            still = still + 1 if x == last else 0
            if still > 8:
                return f"stuck at x {x}"
            last = x
            n = max(1, min(8, abs(x - want) // 2))
            self.c.call("set_input", port=0, mask=BITS["RIGHT" if x < want else "LEFT"])
            self.advance(n)
            if n < 4:      # let him stop, so that he does not run past the mark
                self.c.call("clear_input")
                self.advance(3)
        self.c.call("clear_input")
        self.advance(4)
        for k in range(10):     # last steps one by one: a tap of 4 to 6 frames moves him 8
            x = self.word(0x8B)
            if abs(x - want) < 4:
                break
            self.c.call("set_input", port=0, mask=BITS["RIGHT" if x < want else "LEFT"])
            self.advance(4 + k // 3)
            self.c.call("clear_input")
            self.advance(5)
        return f"x {self.word(0x8B)}"

    guard = 6
    facing = 0
    reach = 36          # distance between sprite corners at which a strike is started

    def threats(self):
        """Adol's place and the enemies as (dx, dy), nearest first. Palettes 13-15: Adol, scenery, frame."""
        got = self.sprites()
        me = [(x, y) for x, y, _, a in got if a & 15 == 13]
        if not me:
            return None, []
        self.facing = BITS["LEFT" if any(a & 0x800 for _, _, _, a in got if a & 15 == 13) else "RIGHT"]
        ax, ay = min(x for x, _ in me), min(y for _, y in me)
        foes = {(x - ax, y - ay) for x, y, p, a in got if a & 15 < 13 and p != 0x89}   # 89: chest
        return (ax, ay), sorted(foes, key=lambda d: abs(d[0]) + abs(d[1]))

    # First boss: his body's sprite patterns, without his shots and the blade above
    BODY = set(range(0x90, 0x9C)) | set(range(0xA0, 0xAA)) | set(range(0xB0, 0xB9)) | set(range(0xC0, 0xC9))

    def bars(self):
        """Adol's health and the length of the boss's yellow bar in the picture (240 = full)."""
        meta, rgb = self.c.capture("guest")
        w = len(rgb) // 3 // 240 if len(rgb) % (240 * 3) == 0 else meta["width"]
        best = 0
        for y in range(184, 194):
            row = rgb[y * w * 3:(y + 1) * w * 3]
            best = max(best, sum(1 for x in range(46, min(w, 290))
                                 if row[x * 3] > 200 and row[x * 3 + 1] > 200 and row[x * 3 + 2] < 90))
        return f"hp {self.word(0xD18)} boss {best}"

    crouch = True
    camp = 0
    dodge = True
    herb = False

    def boss(self, n):
        """Stay close to the first boss and keep striking (touching him does no harm)."""
        first, hp, log, lost, was = self.frame(), self.word(0xD18), [self.stats()], 0, None
        while self.frame() - first < n:
            got = self.sprites()
            me = [x for x, _, _, a in got if a & 15 == 13]
            body = [x for x, y, p, a in got if a & 15 in (0, 9) and p in self.BODY and 72 <= y <= 120]
            if not me or not body:
                self.c.call("clear_input")
                self.advance(4)
                lost += 1
                if lost > 60:
                    log.append("no boss in sight")
                    break
                continue
            lost = 0
            # when he dashes, copies trail behind him: he is the one furthest from where he was
            bx = body[0] if was is None else max(body, key=lambda x: abs(x - was)) if len(body) > 6 else min(body)
            was = bx
            dx = bx - min(me)          # his body is 32 wide, Adol 16, the sword reaches 24 further
            side = BITS["RIGHT" if dx > -8 else "LEFT"]
            ax = min(me)
            # daggers falling from above: step out from under them
            fall = [x - ax for x, y, p, a in got if a & 15 == 0 and p in (0xBF, 0xBD) and 30 <= y <= 112
                    and abs(x - ax) < 16]
            if self.dodge and fall and not -50 <= dx <= 32:
                away = "LEFT" if (sum(fall) >= 0 and ax > 40) or ax > 236 else "RIGHT"
                self.c.call("set_input", port=0, mask=BITS[away])
                self.advance(6)
            elif self.camp and abs(dx) > 70:      # he jumps from side to side: wait where he comes back
                if ax < self.camp - 6 or ax > self.camp + 10:
                    self.c.call("set_input", port=0, mask=BITS["RIGHT" if ax < self.camp else "LEFT"])
                else:
                    self.c.call("set_input", port=0, mask=BITS["DOWN"])
                self.advance(3)
            elif not -50 <= dx <= 32:
                self.c.call("set_input", port=0, mask=side)
                self.advance(3)
            else:
                if self.away(got, side):
                    self.c.call("set_input", port=0, mask=side)
                    self.advance(2)
                low = BITS["DOWN"] if self.crouch else 0     # shots and daggers fly at chest height
                self.c.call("set_input", port=0, mask=low)
                self.advance(1)
                self.c.call("set_input", port=0, mask=low | 2)
                self.advance(4)
                self.c.call("set_input", port=0, mask=low)
                self.advance(5)
            now = self.word(0xD18)
            if now != hp:
                log.append(f"f{self.frame()} hp {hp}>{now} dx {dx}")
                hp = now
            if hp <= 9 and self.herb:           # RUN uses the healing herb
                self.herb = False
                self.c.call("set_input", port=0, mask=BITS["RUN"])
                self.advance(6)
                self.c.call("clear_input")
                self.advance(4)
                log.append(f"f{self.frame()} HERB, bars {self.bars()}")
                hp = self.word(0xD18)
            if hp == 0:
                break
        self.c.call("clear_input")
        return "\n".join([*log[-40:], self.stats()])

    gap = 34            # second boss: distance to keep from the fire
    near2, back2, late2 = 200, 124, 68     # second boss: where to strike, where to wait, when to leave

    def boss2(self, n):
        """Second boss (top right on his perch): strike in jumps while he charges, stand back from the lightning."""
        first, hp, log, charge = self.frame(), self.word(0xD18), [self.stats(), self.bars()], None
        key = lambda *b: self.c.call("set_input", port=0, mask=sum(BITS[k] for k in b))
        while self.frame() - first < n:
            got, t, x = self.sprites(), self.frame(), self.word(0x8B)
            pats = [p for _, _, p, a in got if a & 15 == 0]
            spark = any(p in (0x98, 0x99, 0xA8) for p in pats)
            ball = 0x91 in pats
            fire = min((fx - x - 16 for fx, _, p, a in got if a & 15 == 0 and p in (0xA9, 0xB8, 0xB9, 0xC8)), default=999)
            burn = ball or fire < self.gap
            charge = (charge or t) if spark and 0x91 not in pats else None
            blade = [bx - x - 16 for bx, by, p, a in got if p == 0xCD and by > 80]
            if not ball and self.gap <= fire < 999:      # follow the dying fire, so as to be near when he starts again
                key("RIGHT") if fire > self.gap + 8 else key()
                self.advance(2)
            elif burn or (charge and t - charge > self.late2):
                key("LEFT") if x > self.back2 else key("RIGHT") if not self.facing_right(got) else key()
                self.advance(2)
            elif x < self.near2:         # from far away he throws blades without end: go in, over the blades
                if any(24 < d < 64 for d in blade):
                    key("RIGHT", "I")
                    self.advance(18)
                key("RIGHT")
                self.advance(2)
            else:
                key("I")
                self.advance(14)
                key("I", "UP")
                self.advance(2)
                key("I", "UP", "II")
                self.advance(6)
                key("UP")
                self.advance(8)
                log.append(f"f{self.frame()} strike at x {x}, charge {charge and t - charge}, {self.bars()}")
            now = self.word(0xD18)
            if now != hp:
                log.append(f"f{self.frame()} hp {hp}>{now} x {x} charge {charge and t - charge} burn {burn} blades {blade}")
                hp = now
            if hp == 0 or not any(a & 15 == 1 for _, _, _, a in got):
                log.append("over")
                break
        self.c.call("clear_input")
        return "\n".join([*log[-40:], self.stats(), self.bars()])

    def facing_right(self, got):
        return not any(a & 0x800 for _, _, _, a in got if a & 15 == 13)

    def away(self, got, side):
        """Is Adol looking away from this side?"""
        left = any(a & 0x800 for _, _, _, a in got if a & 15 == 13)
        return left != (side == BITS["LEFT"])

    def fight(self, way, n):
        dash, way = way.endswith("!"), way.rstrip("!")
        hunt = way == "HUNT"
        move = 0 if way == "-" or hunt else sum(BITS[b] for b in way.split("+"))
        start, log = self.stats(), []
        home = self.word(0x8B)
        hp, first = self.word(0xD18), self.frame()
        strikes, before, seen, still, place, tries, waited = 0, [], 0, 0, None, 0, 0
        while self.frame() - first < n:
            me, foes = self.threats()
            t, near = self.frame(), []
            for dx, dy in foes:
                # where it will be when the sword is out, judged from the last look
                old = min(before, key=lambda d: abs(d[0] - dx) + abs(d[1] - dy), default=None)
                vx = (dx - old[0]) / max(1, t - seen) if old and abs(old[0] - dx) < 40 else 0
                if min(abs(dx), abs(dx + 4 * max(-4, min(4, vx)))) <= self.reach and -28 <= dy <= 40:
                    near.append((dx, dy))
            if dash:     # keep running: strike only what is ahead
                near = [d for d in near if d[0] * (1 if move & BITS["RIGHT"] else -1) > 6]
            close = [] if dash else [d for d in foes if self.reach < abs(d[0]) <= 84 and -28 <= d[1] <= 30]
            if not near and close and waited < 70:     # stand and let it come; look towards it
                side = BITS["RIGHT" if close[0][0] > 0 else "LEFT"]
                self.c.call("set_input", port=0, mask=0 if self.facing == side else side)
                self.advance(2)
                waited += 2
                before, seen = foes, t
                continue
            waited = 0 if not close else waited
            before, seen = foes, t
            if near:
                dx, dy = near[0]
                side, away = BITS["RIGHT"], BITS["LEFT"]
                if dx < 0:
                    side, away = away, side
                low = BITS["DOWN"] if dy >= 14 else 0
                if abs(dx) < 14 and low:       # it is under him: step back first
                    self.c.call("set_input", port=0, mask=away)
                    self.advance(10)
                    self.c.call("set_input", port=0, mask=side)
                    self.advance(2)
                elif self.facing != side:
                    self.c.call("set_input", port=0, mask=side)
                    self.advance(2)
                self.c.call("set_input", port=0, mask=low)
                self.advance(1)
                self.c.call("set_input", port=0, mask=low | 2)
                self.advance(3)
                self.c.call("set_input", port=0, mask=low)
                self.advance(6)
                strikes += 1
            else:
                if hunt:      # go to the nearest enemy on about the same height, or pace up and down
                    level = [d for d in foes if -40 <= d[1] <= 56]
                    left = level[0][0] < 0 if level else (self.frame() - first) // 200 % 2
                    move = BITS["LEFT" if left else "RIGHT"]
                if way == "-":     # stay where he started
                    off = self.word(0x8B) - home
                    move = 0 if abs(off) < 6 else BITS["LEFT" if off > 0 else "RIGHT"]
                self.c.call("set_input", port=0, mask=move)
                self.advance(2)
                here = (self.word(0x8B) >> 3, self.c.read_memory(0x1F1056, 1), self.c.read_memory(0x1F08CD, 1))
                still = still + 1 if here == place and not hunt and way != "-" and move & 0xA0 else 0
                place = here
                if still > 60:     # something is in the way: step back, then jump; next time try stairs
                    back = BITS["LEFT"] if move & BITS["RIGHT"] else BITS["RIGHT"]
                    tries += 1
                    plan = [[(back, 6), (1, 5), (move | 1, 50), (move, 20)],      # steep slope
                            [(back, 40), (1, 4), (move | 1, 24), (move, 16)],     # low bridge
                            [(back, 24), (move | BITS["UP"], 46)]][tries % 3]     # stairs
                    for mask, frames in plan:
                        self.c.call("set_input", port=0, mask=mask)
                        self.advance(frames)
                    still = 0
            now = self.word(0xD18)
            if now != hp:
                log.append(f"f{self.frame()} hp {hp}>{now} foes {foes[:3]}")
                hp = now
            if hp <= self.guard:
                log.append("STOP: health low")
                break
        self.c.call("clear_input")
        return "\n".join([start, *log[-12:], f"{strikes} strikes", self.stats()])

    def go(self, way, n):
        """Run on (God mode): strike on the way, jump when stuck, stop when the area changes."""
        low = way.startswith("LOW")            # LOWRIGHT / LOWLEFT: strike crouching
        move = BITS[way.removeprefix("LOW")]
        area, first, still, best, jumps, k = self.c.read_memory(0x1F0D27, 1), self.frame(), 0, None, 0, 0
        while self.frame() - first < n:
            here = self.wx() if move == BITS["RIGHT"] else -self.wx()
            if best is None or here > best + 6:
                if best is not None and here > best + 40:
                    jumps = 0
                still, best = 0, here
            else:
                still += 1
            if still >= 4:
                jumps, still = jumps + 1, 0
                back = BITS["LEFT"] if move == BITS["RIGHT"] else BITS["RIGHT"]
                for mask, frames in ([(1, 5), (move | 1, 34), (move, 8)], [(back, 14), (1, 5), (move | 1, 40), (move, 8)])[jumps % 2]:
                    self.c.call("set_input", port=0, mask=mask)
                    self.advance(frames)
                if jumps > 7:
                    break
            k += 1
            if low and k % 2:
                self.c.call("set_input", port=0, mask=BITS["DOWN"])
                self.advance(1)
                self.c.call("set_input", port=0, mask=BITS["DOWN"] | 2)
                self.advance(4)
            else:
                self.c.call("set_input", port=0, mask=move | 2)
                self.advance(4)
            self.c.call("set_input", port=0, mask=move)
            self.advance(8)
            if self.c.read_memory(0x1F0D27, 1) != area:
                self.c.call("clear_input")
                self.advance(70)
                return f"NEW AREA {self.c.read_memory(0x1F0D27, 1).hex()} after {jumps} jumps; {self.stats()}"
        self.c.call("clear_input")
        return f"{'STUCK' if jumps > 7 else 'ran'}, {jumps} jumps; {self.stats()}"

    def brawl(self, n, near=44):
        """Any boss, God mode: go to his head (the first sprite that is not Adol's) and strike at its height."""
        first, area, kinds = self.frame(), self.c.read_memory(0x1F0D27, 1), {}
        key = lambda *b: self.c.call("set_input", port=0, mask=sum(BITS[k] for k in b))
        bar, log, gone = self.bars(), [self.stats(), self.bars()], 0
        while self.frame() - first < n:
            got = self.sprites()
            me = [(x, y) for x, y, _, a in got if a & 15 == 13]
            foe = [(x, y) for x, y, p, a in got if a & 15 < 13]
            if not me or not foe:
                key()
                self.advance(4)
                gone += 1
                if gone > 90:
                    log.append("nobody left")
                    break
                continue
            gone = 0
            ax, ay = min(x for x, _ in me), min(y for _, y in me)
            dx, dy = foe[0][0] - ax, foe[0][1] - ay
            side = "RIGHT" if dx >= 0 else "LEFT"
            if abs(dx) > near:
                key(side)
                self.advance(4)
                continue
            if self.facing_right(got) != (dx >= 0):
                key(side)
                self.advance(2)
            if dy < -34:
                key("I", side)
                self.advance(12)
                key("I", "UP", "II")
                self.advance(5)
                key("UP")
                self.advance(8)
            else:
                pose = ("UP",) if dy < -12 else ("DOWN",) if dy > 14 else ()
                key(*pose)
                self.advance(1)
                key(*pose, "II")
                self.advance(4)
                key(*pose)
                self.advance(5)
            now = self.bars()
            if now.split()[-1] != bar.split()[-1]:
                log.append(f"f{self.frame()} {now} (dx {dx} dy {dy})")
                bar = now
            if self.c.read_memory(0x1F0D27, 1) != area or now.split()[-1] == "0":
                log.append("over")
                break
        self.c.call("clear_input")
        return "\n".join([*log[-30:], self.stats(), self.bars()])

    def attack(self, way, n):
        move = 0 if way == "-" else sum(BITS[b] for b in way.split("+"))
        while n > 0:
            self.c.call("set_input", port=0, mask=move | 2)
            self.advance(4)
            self.c.call("set_input", port=0, mask=move)
            self.advance(8)
            n -= 12
            if self.word(0xD18) <= self.guard:
                break
        self.c.call("clear_input")

    def run(self, text):
        self.shots, said = [], []
        self.since = 0
        for cmd in filter(None, (x.strip() for x in text.split(";"))):
            w = cmd.split()
            op = w[0]
            if op == "w":
                self.advance(int(w[1]))
            elif op == "shot":
                self.shot()
            elif op == "auto":
                self.auto, self.since = int(w[1]), 0
            elif op == "save":
                name = w[1]
                while (STATES / f"{name}.pcec").exists():     # states are never overwritten
                    name += "_"
                self.c.call("save_checkpoint", name=name + ".pcec")
                said.append(f"saved {name}")
            elif op == "mem":
                a, n = int(w[1], 16), int(w[2], 16)
                data = b"".join(self.c.read_memory_block(a + i, min(4096, n - i)) for i in range(0, n, 4096))
                said += [f"{a + i:06x} {data[i:i + 32].hex(' ')}" for i in range(0, n, 32)]
            elif op == "st":
                said.append(self.stats())
            elif op == "god":         # 1 (default) or 0: checks of damage and death need it off
                self.god = w[1] == "1"
                said.append(f"god mode {'on' if self.god else 'off'}")
            elif op == "camp":        # screen x where to wait for the boss (0 = always follow him)
                self.camp = int(w[1])
            elif op == "ambush":      # stand still until the boss is within N pixels
                for _ in range(400):
                    got = self.sprites()
                    me = [x for x, _, _, a in got if a & 15 == 13]
                    body = [x for x, y, p, a in got if a & 15 in (0, 9) and p in self.BODY and 72 <= y <= 120]
                    if me and body and min(abs(x - min(me)) for x in body) <= int(w[1]):
                        break
                    self.c.advance(3)
                said.append(f"ambush at f{self.frame()} hp {self.word(0xD18)}")
            elif op == "herb":
                self.herb = True
            elif op == "bars":
                said.append("BARS " + self.bars())
            elif op == "dodge":
                self.dodge = w[1] == "1"
            elif op == "stand":
                self.crouch = False
            elif op == "boss":
                said.append(self.boss(int(w[1])))
            elif op == "boss2":       # boss2 N [strike x, waiting x, leave after, gap to the fire]
                if len(w) > 2:
                    self.near2, self.back2, self.late2, self.gap = map(int, w[2:6])
                said.append(self.boss2(int(w[1])))
            elif op == "fight":
                said.append(self.fight(w[1], int(w[2])))
            elif op == "wx":          # wx N: walk to room x N
                said.append(self.walk(int(w[1])))
            elif op == "stairs":      # stairs DOWN+RIGHT -8: try there, then 8 pixels further left each time
                said.append(self.stairs(w[1], int(w[2])))
            elif op == "brawl":       # brawl N: strike at any boss's head
                said.append(self.brawl(int(w[1])))
            elif op == "go":
                said.append(self.go(w[1], int(w[2])))
            elif op == "scr":
                self.sprites()
                said.append(f"scroll {self.scroll}")
            elif op == "spr":
                said.append(" ".join(f"{x},{y}:{p:x}/{a:x}" for x, y, p, a in self.sprites()))
            elif op == "x":
                said.append(self.goto(int(w[1])))
            elif op == "guard":
                self.guard = int(w[1])
            elif op == "atk":
                self.attack(w[1], int(w[2]))
                said.append(self.stats())
            elif op == "video":       # video NAME: tile map, tiles, sprites, scroll and registers as JSON
                state = self.c.read_video_state()
                (self.out / f"{w[1]}.json").write_text(json.dumps({k: v for k, v in state.items() if not k.endswith("_bytes")}))
                said.append(f"video state in {self.out / w[1]}.json")
            elif op == "dump":
                (self.out / w[1]).write_bytes(self.c.read_memory_block(int(w[2], 16), int(w[3], 16)))
                said.append(f"dumped {self.out / w[1]}")
            elif op == "quit":
                (self.out / "status.json").write_text(json.dumps(self.c.call("status"), indent=1))
                self.c.call("quit")
                return "\n".join(said + ["quit"]), True
            elif "*" in op:
                names, k = op.split("*")
                for _ in range(int(k)):
                    self.hold(names, 6)
                    self.advance(int(w[1]) if len(w) > 1 else 24)
            else:
                self.hold(op, int(w[1]))
        said.append(f"frame {self.frame()}")
        if self.shots:
            self.sheet()
            said.append(f"{len(self.shots)} pictures")
        return "\n".join(said), False

    def sheet(self, cols=5):
        from PIL import Image, ImageDraw
        pics = [(f, Image.open(p).convert("RGB")) for f, p in self.shots[-40:]]
        cw, ch = max(i.width for _, i in pics), max(i.height for _, i in pics) + 12
        cols = min(cols, len(pics))
        out = Image.new("RGB", (cw * cols, ch * -(-len(pics) // cols)))
        draw = ImageDraw.Draw(out)
        for k, (f, im) in enumerate(pics):
            x, y = k % cols * cw, k // cols * ch
            out.paste(im, (x, y + 12))
            draw.text((x + 2, y), str(f), fill=(255, 255, 0))
        out.save(BASE / "last.png")


def serve(a):
    from scripts.dev_client import DevClient
    STATES.mkdir(parents=True, exist_ok=True, mode=0o700)
    out = BASE / a.session
    out.mkdir(mode=0o700)
    lib = next(iter(sorted((KIT / ".deps/libchdr-build").rglob("libchdr.so*"))))
    # The context names what a state depends on; the runner checks its own program and files as well.
    context = hashlib.sha256()
    for f in (KIT / "build/pce-headless", CARD, BRAM):
        context.update(hashlib.sha256(f.read_bytes()).digest())
    cmd = [str(KIT / "build/pce-headless"), "--system-card-reset", "super", str(CARD),
           "20000000000", "100000000000", "hybrid", "--disc", str(DISC), "--libchdr", str(lib),
           "--video-output", "continuous", "--audio-output", "off", "--joypad-region", "usa",
           "--cd-unknown-status", "nec-invalid", "--dev-port", "0", "--dev-start-paused", "on",
           "--dev-memory-write", "on", "--bram", str(BRAM), "--checkpoint-dir", str(STATES), "--checkpoint-context", context.hexdigest(),
           "--code-capture", str(out / "code.jsonl"), "--capture-profile", "extended",
           "--capture-limit", "262144"]
    if a.load:
        cmd += ["--checkpoint-load", a.load + ".pcec"]
    log = open(out / "host.log", "w")
    host = subprocess.Popen(["nice", "-n", "15", *cmd], stdout=log, stderr=subprocess.PIPE, text=True)
    port, ready = [], threading.Event()

    def read():
        for line in host.stderr:
            log.write(line)
            log.flush()
            m = re.match(r"PCE_DEV_PORT=(\d+)", line)
            if m:
                port.append(int(m[1]))
                ready.set()
        ready.set()

    threading.Thread(target=read, daemon=True).start()
    try:
        ready.wait(60)
        if not port:
            sys.exit(f"the runner did not start, see {out / 'host.log'}")
        if os.path.exists(SOCK):
            os.unlink(SOCK)
        srv = socket.socket(socket.AF_UNIX)
        srv.bind(SOCK)
        srv.listen(1)
        with DevClient(port[0], timeout=120.0) as c:
            game, end = Game(c, out), False
            c.capture_video_state(True)
            print("ready", flush=True)
            while not end and host.poll() is None:
                srv.settimeout(2)    # the runner drops a client that is silent for 5 seconds
                try:
                    conn, _ = srv.accept()
                except TimeoutError:
                    c.call("ping")
                    continue
                conn.settimeout(None)
                with conn:
                    text = conn.makefile().readline()
                    try:
                        said, end = game.run(text)
                    except Exception as e:  # keep the runner alive after a wrong command
                        c.call("clear_input")
                        said = f"ERROR {type(e).__name__}: {e}"
                    conn.sendall(said.encode())
        host.wait(120)
    finally:
        if host.poll() is None:
            host.terminate()
            host.wait(20)
        if os.path.exists(SOCK):
            os.unlink(SOCK)
        print("runner exit code", host.returncode, "| output in", out)


def do(a):
    s = socket.socket(socket.AF_UNIX)
    s.connect(SOCK)
    s.sendall(a.commands.replace("\n", ";").encode() + b"\n")
    print(s.makefile().read())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(required=True)
    q = sub.add_parser("serve")
    q.add_argument("session")
    q.add_argument("--load")
    q.set_defaults(f=serve)
    q = sub.add_parser("do")
    q.add_argument("commands")
    q.set_defaults(f=do)
    a = p.parse_args()
    a.f(a)
