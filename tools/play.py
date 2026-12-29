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
           boss N           fight the first boss for N frames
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

    def advance(self, n):
        while n > 0:
            k = min(n, 600)
            if self.auto:
                k = min(k, self.auto - self.since)
            self.c.advance(k)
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
        return (f"f{self.frame()} x {w(0x8B)} y {w(0x8D)} hp {w(0xD18)} gold {w(0xD16)} "
                f"d10: {self.c.read_memory(0x1F0D10, 24).hex(' ')}")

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
                self.c.call("save_checkpoint", name=w[1] + ".pcec")
                said.append(f"saved {w[1]}")
            elif op == "mem":
                a, n = int(w[1], 16), int(w[2], 16)
                data = b"".join(self.c.read_memory_block(a + i, min(4096, n - i)) for i in range(0, n, 4096))
                said += [f"{a + i:06x} {data[i:i + 32].hex(' ')}" for i in range(0, n, 32)]
            elif op == "st":
                said.append(self.stats())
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
            elif op == "fight":
                said.append(self.fight(w[1], int(w[2])))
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
           "--bram", str(BRAM), "--checkpoint-dir", str(STATES), "--checkpoint-context", context.hexdigest(),
           "--code-capture", str(out / "code.jsonl"), "--capture-profile", "extended",
           "--capture-limit", "262144"]
    if a.load:
        cmd += ["--checkpoint-load", a.load + ".pcec"]
    log = open(out / "host.log", "w")
    host = subprocess.Popen(["nice", "-n", "10", *cmd], stdout=log, stderr=subprocess.PIPE, text=True)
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
