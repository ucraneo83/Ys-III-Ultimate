#!/usr/bin/env python3
"""First boot of Ys III in the pcenginerecomp headless runner (interpreter + capture).

Usage: boot.py NEW_OUTPUT_DIR [--region usa|japan] [--frames N]
Needs a GRANTED ticket. Everything it writes is private: it holds game pictures and game code.

It resets the console through the System Card, presses RUN a few times and saves a picture every
300 frames. Whether the game really starts must be judged from the pictures.
"""
import argparse
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

HOME = Path.home()
KIT = HOME / "ys3/pcenginerecomp"
DISC = HOME / "ys3/media/Ys III - Wanderers from Ys (USA).chd"
CARD = HOME / "ys3/media/syscard3_us.pce"
RUN = 0x8
BITS = {"I": 1, "II": 2, "SELECT": 4, "RUN": 8, "UP": 16, "RIGHT": 32, "DOWN": 64, "LEFT": 128}
sys.path.insert(0, str(KIT))
from scripts.dev_client import DevClient, write_capture  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--region", choices=("usa", "japan"), default="usa")
    p.add_argument("--frames", type=int, default=6000)
    p.add_argument("--press-every", type=int, default=600)
    p.add_argument("--wall", type=int, default=600)
    p.add_argument("--bram", type=Path, help="save memory to start with (2048 bytes, formatted)")
    p.add_argument("--keys", type=Path, help="button script instead of RUN every N frames: lines "
                   "'<frame> <BUTTON[+BUTTON]> [hold frames, default 6]'")
    p.add_argument("--shot-every", type=int, default=300)
    a = p.parse_args()
    lib = next(iter(sorted((KIT / ".deps/libchdr-build").rglob("libchdr.so*"))), None)
    if lib is None:
        sys.exit("libchdr.so not found: run tools/build.sh first")
    a.out.mkdir(parents=True, mode=0o700)
    cmd = [str(KIT / "build/pce-headless"), "--system-card-reset", "super", str(CARD),
           "20000000000", "100000000000", "hybrid", "--disc", str(DISC), "--libchdr", str(lib),
           "--video-output", "continuous", "--audio-output", "off", "--joypad-region", a.region,
           "--cd-unknown-status", "nec-invalid", "--dev-port", "0", "--dev-start-paused", "on",
           "--wall-seconds", str(a.wall), "--code-capture", str(a.out / "startup.jsonl"),
           "--capture-profile", "extended", "--capture-limit", "262144"]
    if a.bram:
        cmd += ["--bram", str(a.bram), "--bram-out", str(a.out / "save.bram")]
    if a.keys:
        events = []
        for line in a.keys.read_text().split("\n"):
            w = line.split("#")[0].split()
            if w:
                mask = sum(BITS[b] for b in w[1].upper().split("+"))
                events.append((int(w[0]), mask, int(w[2]) if len(w) > 2 else 6))
    else:
        events = [(f, RUN, 6) for f in range(a.press_every, a.frames, a.press_every)]
    changes = {}
    for f, mask, hold in events:   # a press that starts as another ends wins over its release
        changes.setdefault(f + hold, 0)
        changes[f] = mask
    log = open(a.out / "host.log", "w")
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
            sys.exit(f"the runner did not start, see {a.out / 'host.log'}")
        began, done = time.time(), 0
        with DevClient(port[0], timeout=120.0) as c:
            while done < a.frames:
                if done in changes:
                    c.call("set_input", port=0, mask=changes[done]) if changes[done] else c.call("clear_input")
                shot = (done // a.shot_every + 1) * a.shot_every
                stop = min([shot, a.frames] + [f for f in changes if f > done])
                c.advance(stop - done)
                done = stop
                if done == shot:
                    meta, rgb = c.capture("guest")
                    write_capture(a.out / f"f{done:06d}.png", meta, rgb)
            print(f"{done} frames, {done / (time.time() - began):.0f} frames/s", flush=True)
            (a.out / "status.json").write_text(json.dumps(c.call("status"), indent=1))
            try:
                c.call("quit")   # a clean end writes the code capture
            except Exception as e:
                print("quit:", e)
        host.wait(60)
    finally:
        if host.poll() is None:
            host.terminate()
            host.wait(20)
        print("runner exit code", host.returncode, "| output in", a.out)


if __name__ == "__main__":
    main()
