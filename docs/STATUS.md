# Ys III Ultimate - status

**Test devices (user, 2026-12-29, relayed by the U.N. Squadron session):** the user cannot test on
Windows, only on a Steam Deck (or Android, for emulation). The first build for the user is therefore
the Linux / Steam Deck one, which the framework has not proven yet; Windows comes after it.

**Packaging (user's rule, 2026-12-29):** Windows and Steam Deck builds are made and packed the way
Quintet Recomp does it, see `D:\ClaudeCode\WSL-DIRECTOR\BUILDS-WINDOWS-STEAMDECK.md`: `YsIII-Windows.zip`,
`YsIII-SteamDeck.tar.gz`, README and TESTING beside them, glibc check for SteamOS.
Open point: a package with recompiled Ys III code is derived from the game. We ship no game data, so
either the player's own disc is recompiled on their side (the framework's port-kit way) or the package
holds only the interpreter, as Quintet's does. Settle before the first package; the Network Overlord
must be told if recompiled code would ship.

## 2026-12-28, 23:50: FIRST BOOT WORKS, up to the first town (ticket 2026-12-28-091, released)

- `tools/build.sh` (1 job, time not measured): framework built, its no-game example passed. The
  framework's own test suite was not run.
- Run 1 (6,000 frames, blank save memory): System Card, copyright, title, then the game's own notice
  "file cabinet has not been formated". So start with a formatted save memory.
- Run 2 (14,400 frames, `--bram ~/ys3/work/formatted.bram --keys tools/keys/newgame.txt`): title,
  Beginning, whole opening film with credits, first town with status bar, dialogue with Dogi and
  the townspeople. 325 disc sectors read, 0 read errors, 0 unknown commands.
- Speed about 58 frames/s without a window, on the busy machine at low priority.
- **All of it ran in the interpreter (native steps 0).** No Ys III code has been recompiled yet.
- Judged from one picture every 480 frames. Not checked: sound (off), motion, comparison with an
  accurate emulator, player control of Adol.
- Captured code (private): `~/ys3/work/boot1` and `boot2`, `startup.jsonl`.
- Next: take control in town, reach the first boss with captures; then `prepare-project` from the
  captures and compare the native build with the interpreter. Each needs a new ticket.

The sections below are older.

## 2026-12-28, later: the user supplied the disc; the trial is queued, still nothing built

- Private copies in WSL `~/ys3/media` (read-only, never in a repo): the PC Engine CD image (US),
  the SNES ROM (US, CRC32 64A91E64) and the Genesis ROM (US, CRC32 EA27976E).
- CD image: copy identical to the original; all 24,728 data sectors decode with no checksum fault;
  the header reads "Wanderers From Ys(Ys3)".
- System Card on this machine: MD5 38179DF8F4AC870017DB21EBCBF53114, believed to be the Japanese
  Super System Card 3.0. The framework's own Ys III results used the US card, so ours may differ.
- US Super System Card 3.0 supplied by the user (CRC32 2B5B75FE), private copy
  `~/ys3/media/syscard3_us.pce`; `tools/boot.py` uses it.
- When GRANTED (the user's order: at once): `tools/build.sh`, then `tools/boot.py OUTDIR`, look at
  the pictures, RELEASE the ticket.
- New HEAVY request (45 min) sent to the WSL Director. The disc lines further down are out of date.
- **DECISION (user, 2026-12-28): "build our own full port"**, knowing of the third-party port below.
  The pause below is lifted. Our base is only the public MIT framework and the user's own files.

## 2026-12-28: PAUSED at the gate. Nothing was built or run.

**Reason:** the author of pcenginerecomp (rages4calm, a third party, not our org) already has an
advanced native Ys III port of the same PC Engine-CD version. The repo `rages4calm/ys3recomp` is
still 404 and no release was found, but the framework's public issues and commits describe the port:

| Evidence (github.com/rages4calm/pcenginerecomp) | What it says |
|---|---|
| #177, #178, #180 (12-02) | "Ys III wants a public, player-side setup": own disc + System Card, no game code shipped; first player-side run done |
| #177, #156, #164 | widescreen, 4x HD frame and art, smooth motion, settings menu |
| #148, #150, #152 | cheats, fast-forward, quick save/load, EXP/gold multipliers |
| #195, #196 (12-02) | ending and staff-roll modules being brought up |
| #197, #203, #207 (12-02 to 12-07) | the owner plays it from an installed "Ys III Companion" and reports faults |

Not known: whether the game has been finished from start to end, when or if it will be published,
its licence, and whether it runs on Linux / Steam Deck. The last Ys III mention found is from 12-07.

The "Ys III remains parked" lines in the framework's docs are older entries, not the current state.

## If the project goes on

- Disc: no Ys III PC Engine-CD image found on D:, G:, the user folder (without AppData), WSL or by
  name in Laniker. RetroArch has Genesis saves "Ys III (USA)", but the ROM was not found either.
- The machine has a file named `syscard3.pce` (Mesen firmware folder); version not checked.
- Tools for the build are installed in WSL. Framework checkout: `~/ys3/pcenginerecomp`, d77a234.
- The framework has no Ys III project, captures or load map in it: a port of our own starts from zero.
- The framework's no-game "native-workflow" example was planned as a toolchain check and NOT run.
  The queue request at the WSL Director was cancelled.
