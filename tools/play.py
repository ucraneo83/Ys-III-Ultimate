#!/usr/bin/env python3
"""Play Ys III by hand from the command line: one paused runner that takes commands (WSL).

  play.py serve SESSION [--load STATE]     start the runner (keep it running in the background)
  play.py do "COMMANDS"                    send commands to it, separated by ';'

Commands:  w N              wait N frames
           BTN[+BTN] N      hold buttons for N frames, then release (I II SELECT RUN UP RIGHT DOWN LEFT)
           BTN*K [G]        press K times, 6 frames each, with G frames between (default 24)
           shot             add a picture to this call's sheet      auto N   picture every N frames (0 = off)
           save NAME        save state NAME                         mem ADDR LEN   show memory (physical, hex)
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
