#!/usr/bin/env python3
"""Native build of Ys III from recorded play, and its check against the interpreter (run in WSL).

  native.py prepare NAME     join all recordings and write the C++ project
  native.py build NAME       compile it (two jobs)
  native.py run NAME native|interp [--frames N] [--every N] [--keys FILE]
                             play the button script from power-on, keep state sums, pictures and speed
  native.py compare NAME     put the two runs side by side; exit code 1 on any difference

Needs a GRANTED ticket (compare does not). Everything goes to ~/ys3/work/native/NAME and is private:
it holds code and pictures of the game. Both runs use the same program: "interp" makes it interpret
every instruction, "native" allows only compiled code and stops at the first instruction that was
never recorded.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

HOME = Path.home()
KIT = HOME / "ys3/pcenginerecomp"
WORK = HOME / "ys3/work"
MEDIA = HOME / "ys3/media"
KEYS = Path(__file__).resolve().parent / "keys/newgame.txt"
BITS = {"I": 1, "II": 2, "SELECT": 4, "RUN": 8, "UP": 16, "RIGHT": 32, "DOWN": 64, "LEFT": 128}
# Fields that say how the work was done, not what the machine did.
HOW = re.compile(r"native|interp|guard|block_steps|block_bytes|dev_port|execution_policy|status\.id$")
sys.path.insert(0, str(KIT))


def kit(*args):
    began = time.time()
    subprocess.run(["nice", "-n", "15", sys.executable, "-m", *map(str, args)], cwd=KIT, check=True)
    print(f"{args[0]} {args[1]}: {time.time() - began:.0f} s", flush=True)


def prepare(d, a):
    d.mkdir(parents=True, mode=0o700)
    # A recording only exists once its run ended cleanly; empty files are runs that were cut off.
    caps = [f for f in sorted(WORK.glob("play/*/code.jsonl")) + sorted(WORK.glob("boot*/startup.jsonl"))
            if f.stat().st_size]
    print(len(caps), "recordings")
    kit("pcerecomp", "compose-history", *caps, "--history-version", "2", "--capacity", "262144",
        "--out", d / "history")
    lib = next(iter(sorted((KIT / ".deps/libchdr-build").glob("libchdr.so*")))).resolve()
    (d / "recipe.toml").write_text(f"""schema = 1
format = "pce-consumer-prepare-1"
name = "ys3-{a.name}"

[module]
kind = "history"
path = "{d}/history/history.json"
history_version = 2
capacity = 262144
partition_layout = "shared"
partition_size = 1024

[boot]
mode = "system-card-reset"
profile = "super"

[bios]
path = "{MEDIA}/syscard3_us.pce"

[disc]
path = "{MEDIA}/Ys III - Wanderers from Ys (USA).chd"

[libchdr]
path = "{lib}"

[bram]
path = "{WORK}/formatted.bram"

[runtime]
tier = "native"
video = "continuous"
audio = "off"
cd_unknown_status = "nec-invalid"
joypad = 2
region = "usa"
multitap = "off"

[limits]
steps = 20000000000
ticks = 100000000000
wall_seconds = 3600
""")
    kit("pcerecomp", "prepare-project", d / "recipe.toml", "--out", d / "project")


def build(d, a):
    kit("pcerecomp.project", "build", d / "project/project.toml", "--build-dir", d / "build",
        "--generator", "Ninja")


def script(path):
    changes = {}
    for line in path.read_text().split("\n"):
        w = line.split("#")[0].split()
        if w:
            f, hold = int(w[0]), int(w[2]) if len(w) > 2 else 6
            changes.setdefault(f + hold, 0)
            changes[f] = sum(BITS[b] for b in w[1].upper().split("+"))
    return changes


def sums(c):
    """Fingerprints of work memory and CD memory (super profile)."""
    out = {}
    for name, start, size in (("wram", 0x1F0000, 0x2000), ("cdram", 0x0D0000, 0x40000)):
        data = b"".join(bytes(c.read_memory_block(start + i, min(65536, size - i)))
                        for i in range(0, size, 65536))
        out[name] = hashlib.sha256(data).hexdigest()
    return out


def run(d, a):
    from pcerecomp import project as P
    from scripts.dev_client import DevClient, write_capture
    checked = P.verify(d / "project/project.toml")
    binary = Path(json.loads((d / "build/build-receipt.json").read_text())["binary"])
    out = d / f"run-{a.mode}"
    out.mkdir(mode=0o700)
    cmd = P.command_for(checked, binary, dev_port=0, start_paused=True, reference_enabled=True)
    changes, ref = script(a.keys), a.mode == "interp"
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
    stages, busy, done, why = [], 0.0, 0, "finished"
    try:
        ready.wait(60)
        if not port:
            sys.exit(f"the program did not start, see {out / 'host.log'}")
        with DevClient(port[0], timeout=120.0) as c:
            try:
                while done < a.frames:
                    if done in changes:
                        c.call("set_input", port=0, mask=changes[done]) if changes[done] else c.call("clear_input")
                    mark = min((done // a.every + 1) * a.every, a.frames)
                    stop = min([mark, done + 600] + [f for f in changes if f > done])
                    began = time.time()
                    c.advance(stop - done, reference=ref)
                    busy += time.time() - began
                    done = stop
                    if done == mark:
                        meta, rgb = c.capture("guest")
                        write_capture(out / f"f{done:06d}.png", meta, rgb)
                        stages.append({"frame": done, "status": c.call("status"), **sums(c),
                                       "picture": hashlib.sha256(bytes(rgb)).hexdigest()})
                c.call("quit")
            except Exception as e:  # native-only stops at code that was never recorded
                why = f"stopped after frame {done}: {type(e).__name__}: {e}"
        host.wait(60)
    finally:
        if host.poll() is None:
            host.terminate()
            host.wait(20)
        (out / "run.json").write_text(json.dumps(
            {"frames": done, "seconds": busy, "end": why, "exit": host.returncode, "stages": stages}))
    print(f"{a.mode}: {why}; {done} frames, {done / max(busy, 0.001):.0f} frames/s, exit {host.returncode}")
    sys.exit(why != "finished")


def flat(v, path=""):
    if isinstance(v, dict):
        for k in v:
            yield from flat(v[k], f"{path}.{k}")
    else:
        yield path, v


def compare(d, a):
    n, i = (json.loads((d / f"run-{m}/run.json").read_text()) for m in ("native", "interp"))
    for name, r in (("native", n), ("interp", i)):
        print(f"{name}: {r['frames']} frames, {r['frames'] / r['seconds']:.0f} frames/s, {r['end']}")
    bad = not n["stages"] or [s["frame"] for s in n["stages"]] != [s["frame"] for s in i["stages"]]
    if bad:
        print("DIFFERENT: the runs do not have the same stages")
    left_out, fields = set(), 0
    for x, y in zip(n["stages"], i["stages"]):
        fx, fy = dict(flat(x)), dict(flat(y))
        for k in sorted(fx.keys() | fy.keys()):
            if fx.get(k) != fy.get(k):
                if HOW.search(k):
                    left_out.add(k)
                else:
                    bad = True
                    print(f"DIFFERENT frame {x['frame']} {k}: native {fx.get(k)} interp {fy.get(k)}")
            else:
                fields += 1
    if n["stages"]:
        last = dict(flat(n["stages"][-1]["status"]))
        print("native run, how the work was done:", {k: v for k, v in last.items() if re.search("native|interp|guard", k)})
    print("differ as expected (how, not what):", sorted(left_out))
    print(f"{min(len(n['stages']), len(i['stages']))} stages, {fields} equal values:", "DIFFERENT" if bad else "SAME")
    sys.exit(bool(bad))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=("prepare", "build", "run", "compare"))
    p.add_argument("name")
    p.add_argument("mode", nargs="?", choices=("native", "interp"))
    p.add_argument("--frames", type=int, default=14400)
    p.add_argument("--every", type=int, default=1200)
    p.add_argument("--keys", type=Path, default=KEYS)
    a = p.parse_args()
    if (a.step == "run") != (a.mode is not None):
        p.error("run needs native or interp, the other steps need neither")
    os.umask(0o077)
    globals()[a.step](WORK / "native" / a.name, a)


if __name__ == "__main__":
    main()
