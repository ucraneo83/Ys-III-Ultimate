# Ys III Ultimate - status

**Test devices (user, 2026-12-29, relayed by the U.N. Squadron session):** the user cannot test on
Windows, only on a Steam Deck (or Android, for emulation). The first build for the user is therefore
the Linux / Steam Deck one, which the framework has not proven yet. **Clarified later that day:** a Windows and a Steam Deck release are both needed and equally
important. Say plainly that the Windows build has not been run on Windows by the user.

**Packaging (user's rule, 2026-12-29):** Windows and Steam Deck builds are made and packed the way
Quintet Recomp does it, see `D:\ClaudeCode\WSL-DIRECTOR\BUILDS-WINDOWS-STEAMDECK.md`: `YsIII-Windows.zip`,
`YsIII-SteamDeck.tar.gz`, README and TESTING beside them, glibc check for SteamOS.
Open point: a package with recompiled Ys III code is derived from the game. We ship no game data, so
either the player's own disc is recompiled on their side (the framework's port-kit way) or the package
holds only the interpreter, as Quintet's does. Settle before the first package; the Network Overlord
must be told if recompiled code would ship.

## 2026-12-29, 19:28-20:05: THE RUINS WITH GOD MODE ON (ticket 2026-12-29-175)

Mechanical run, looking at the pictures. God mode of the player script: health filled up every 4 frames; no other change.
- Town, map, jungle, ruins, four outside areas, Small Shield, curtain room scene, volcano, flame arcs, snake boss
  (Stone Idol), back, cooled lava, stairs, Elena, the secret passage.
- **Go on from state `elena2`** (level 9, 100 health, 6,162 gold): through the passage, second boss of the ruins.
- No crash. Texts, menus, scenes and scenery looked right, except for the finding below.
- **Finding 1, missing rock edges (volcano, area BD):** after a long jump from the left ledge with a fast diagonal
  fall, the rounded tops of the rocks are missing along one row and the lava has a square edge; it stays until the
  area is entered again. These edges are sprites. The sprite list in video memory (both copies) lacks 7 or more of them, and
  the pattern numbers reach 299, so the game seems to run out of room for edge patterns. **Probably a flaw of the
  original game, not proven:** to be repeated in another PC Engine emulator. Repeat: state `back4_`, `go LEFT 130; w 8;
  RIGHT 5; RIGHT+I 60; RIGHT 40`. Pictures: `~/ys3/work/faults/gap1` (private).
  **How to check it:** Mesen (`~/emu/Mesen2`) runs PC Engine CD games from a CUE image, but not our states. So: from state
  `back4_` save in the game's own menu, carry the 2 KB of save memory over, load there and jump. Tests saving too. Our
  disc is a CHD, so a CUE copy is needed (`YsI-II-SNES/tools/chd_cd.py cue`, audio tracks silent). Needs a slot; not done yet.
- To compare as well: in dark doorways Adol is covered by a checkered sprite. Looks intended.
- For the player's God mode: the health number in the picture is not redrawn when health is written to memory.

Tools new in `tools/play.py`: `god`, `go`, `wx`, `stairs`, `brawl` (snake boss: about 400 frames), `video`.
Room position = word at `$0080` x 8 + `$008B` (near the end of a room both change at once, so steps count double).

## 2026-12-29, 14:42-15:20: SECOND BOSS BEATEN, back in town (ticket 2026-12-29-154, released)

Played by script in the interpreter, with save states and several tries at the boss; no memory changed, no cheats.
- Long Sword on, miner, two waterfall shafts, lower cave, second boss, Sunset Statue, Chester and the mayor,
  outside the mine, town, scene with Elena and Dogi at the lodge.
- Adol: level 8, 90 of 90 health, 4,113 experience, 2,686 gold, ring energy 164, ring off.
- **Go on from state `lodge3`** (in the lodge, scene over). Next: shops, train to about level 10, the ruins.
- No crash or broken picture in the pictures taken. Sound, motion and an independent emulator: still unchecked.

What was learned (`tools/play.py` has the fight as `boss2`):
- Second boss: close to him he charges about 110 frames, then lightning sweeps left; from far away he throws blades
  without end. Only one strike counts per cycle: `boss2 900 204 124 60 60` (strike at x 204, wait at 124).
  With the Power Ring a strike takes 30 of his 240, without it 15. From 65 health he was beaten with 15 left.
- **Taking a ring off:** SELECT, I, ring row, LEFT past the first ring, I. Off, it gains energy with every kill;
  on, it loses about 1 every 40 frames.
- II talks to people. Stairs down: stand a little left of the top, then DOWN and RIGHT.
- After the statue: jump to the right under the empty perch, that is the way to the next room.
- The scenes with Chester and at the lodge are spoken without text: first candidates for our subtitles.

## 2026-12-29, 11:00: FIRST NATIVE BUILD, same result as the interpreter (ticket 2026-12-29-112, released)

- `tools/native.py`: 74 recordings, 54,504 distinct instructions, compiled in 255 s with two jobs; program 8.7 MB.
- Same button script from power-on, 14,400 frames (about 4 minutes: title, opening film, first town), once native
  and once interpreted, in the same program. Compared every 1,200 frames: work memory, CD memory, all reported
  machine values and the picture. **12 stages, all equal.** Native run: 410,944,994 native instructions, 0 interpreted.
- **Speed without a window and without sound: native 111 frames/s, interpreter 93.** One run each on a shared
  machine, native first, so only a rough figure: native is about a fifth faster, no more. Most of the time
  is spent elsewhere (not measured where).
- What it means for shipping: the interpreter alone already runs above the 60 needed on this machine. An
  interpreter-only package holds no code of the game and looks possible. To be decided after a measurement on the
  Steam Deck with window and sound.
- Not checked: sound, video memory by itself, the mine and the first boss in the native build, any comparison with
  an independent emulator. Equal to the interpreter does not mean equal to the real console.

## 2026-12-29, 03:12-04:11: FIRST BOSS BEATEN (ticket 2026-12-29-045, released)

Played by script in the interpreter, with save states and many reloads; no memory was changed, no cheats.
- Main cave, second visit to the miner, key, the locked top-right room, the boss, his reward: 200
  experience, 200 gold, full health, Long Sword. No crash or broken picture seen in the pictures taken.
- Adol: level 7, 80 health, chain mail, Power Ring, Shield Ring, Long Sword (not yet put on), 1,966 gold.
- **Go on from state `longsword`** (in the boss's room).
- Still open, as before: sound (off), motion, comparison with a reference emulator, native code (0 steps).
- Code recorded: 72 files `~/ys3/work/play/*/code.jsonl` (private), one per run, for the native build.
- **Next: prepare the native build from these recordings and compare it with the interpreter.** New ticket.
- One short WSL stall (WSAETIMEDOUT) at 04:05, reported to the WSL Director.

What was learned (tools/play.py has it built in):
- Way to the top-right room: right ledge, jump into the notch of the rock, one step out, jump up and right.
- Boss: touching him is harmless. Crouch and strike beside him; wait at screen x 206 when he is far.
  With 73 health he lost 60 % of his bar; with 64 plus a Healing Herb (100 gold, RUN uses it) he was beaten.
- Herb shop: the building left of the weapon shop. Roy's mother: the dark house left of the arcade.

## 2026-12-29, 01:24-02:54: playing to the first boss (ticket 2026-12-29-019): NOT reached yet

All in the interpreter; nothing recompiled. `tools/play.py` plays by commands, with save states.
- Works: walking, shop, equipment, world map, stairs, fighting, levels, treasure, the Chester and miner
  scene, healing outside the mine, leaving to town and back.
- Reached once: Power Ring, Roy's Pendant, Storehouse Key (state `key`, only 6 health). The key opens the
  boss's door, top right of the main cave. He could not get back there alive, so the run went back to an
  earlier state to train first. The pendant and key have to be fetched again from there.
- **Go on from state `farmC8`:** level 6, 19 of 70 health, strength 45, defence 50, 2,785 experience (level 7
  at 3,000), 2,734 gold, ring energy 249, on the safe rock. Next: train to level 7 (9 rounds), out to heal,
  chain mail (1,500), then pendant, key, boss. New ticket requested (75 min).
- Lessons: I jumps and talks, II strikes, SELECT is the menu, RUN skips the opening. Damage taken falls
  quickly with each level. Walkers must be let come: stand still and strike. In the fly caves keep running.
- Safe training: bottom left of the main cave, on the rock by the ring room's door. Commands per round:
  `LEFT 70; w 60; RIGHT 40; w 60; x 40; RIGHT 4; fight - 280` = 24 experience in 544 frames, no damage.
- Way up in the main cave: right ledge by a jump from the upper left platform, stairs up, jump left,
  stairs to the middle landing (climb when the walker is at the far end), stairs to the entrance.
- States: `~/ys3/work/play/states` (private; valid only with this very build). Code captures: `play/s*/code.jsonl`.
- Addresses (RAM bank F8): X `$008B`, Y `$008D`, gold `$0D16`, health `$0D18`, level-1 `$0D1B`, strength
  `$0D1C`, defence `$0D1D`, max health `$0D1E`, next level at `$0D20`, ring energy `$0D23`.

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
