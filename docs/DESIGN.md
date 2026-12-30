# Ys III Ultimate — design & scope

## Decision trail

- Scope session (2026-12-28) concluded a Ys III "Ultimate"
  recomp is feasible, best built on the **PC Engine-CD** version via
  **pcenginerecomp** (MIT; Ys III is its #1 listed tested game).
- Rejected base: `aitorcachero/Ys-III-Recomp` (SNES template, black screen,
  ~94% interpreted, PolyForm NC).
- DECISION (user, 2026-12-28): build our own full port, although the port described
  in the next point exists.
- GATE (2026-12-28), since lifted by the user: `rages4calm/ys3recomp` is still 404, but the
  framework's issues show an advanced, unpublished third-party Ys III port with
  most of the roadmap below (widescreen, HD, smooth motion, quick saves) and a
  planned public player-side setup. Evidence: [STATUS.md](STATUS.md).

## Base = PC Engine CD-ROM² "Ys III"

The PCE-CD version already gives, for free (they are in the player's own disc):
- Red Book **CD music** and **voice acting**.
- The **gentler CD balance**.

## Firm model (hard rule)

- Player supplies their **own** Ys III PCE-CD disc image (US) + PC Engine
  **System Card** (BIOS). We ship **no game data and no BIOS, ever**.
- Cross-version extras come only from the player's **own** ROMs of those
  versions. We distribute none.
- All enhancements are **our own code** layered via pcenginerecomp's
  consumer/adapter interface and its reusable runtime helpers.

## "Best of 3 + widescreen" enhancement roadmap (LATER — not the trial)

Layer incrementally, each optional, in roughly this order:

1. **Save states** — quick save/load (framework hotkeys exist).
2. **Controller options** — remap, deadzones, 2/6-button, multiple profiles.
3. **Subtitles for voiced scenes** — our own overlay for the CD voice acting.
4. **Optional alternate soundtrack** — SNES / Genesis OST, from the player's
   own ROMs only (MSU-style swap; framework CDDA path).
5. **Optional harder-balance mode** — the SNES/PC-88 curve as an *opt-in*, never
   replacing the PCE default (mirrors the Ys I&II "keep the base balance" rule).
6. **Smoother scrolling** — the PCE version's main weakness; framework has
   render-layer / sprite helpers.
7. **Widescreen / ultrawide** — large effort; framework ships widescreen helpers
   but it is per-port work.

**Cross-version artwork: skip** (not worth the effort; keep the PCE look).

## Project standards (Class B: Windows + Steam Deck), checked 2026-12-29

Source: `WSL-DIRECTOR/STANDARDS.md`. Nothing playable exists yet, so nearly all of it is open.

| Essential | State |
|---|---|
| Native program, packed as Quintet Recomp does | open; recompiled code or interpreter only: undecided (STATUS.md) |
| Sane default pad map, remapping, pad database, dead zone | open; framework has input profiles, not tried |
| 1280x800 on the Deck, right aspect, legible text | open; the game's small text needs a look on the Deck |
| Portable, no admin rights | open |
| Save anywhere and state save | framework states work, but only within one build: player states need care |
| **Reduced flashing switch, off by default** | **open; was missing from the roadmap, added here** |
| Suspend / resume (Essential on the Deck) | open |
| **Testing mode with God mode, off by default** | open, design below |
| Documentation statement, licences | done in README and CREDITS |
| "Windows build not run on real Windows hardware" | to be stated with the first release |

Desirable: text and game speed (the game has its own MESSAGE SLOW/FAST), colour-blind modes, turbo.
Settings menu: follow the layout of Quintet's shared menu, but write our own code. Its code is PolyForm
Noncommercial, ours builds on an MIT framework. Since 2026-12-29 what we add is PolyForm
Noncommercial too ([LICENSE](../LICENSE)), so reusing its menu with credit may now be possible: check the terms
first (its CRT filter is GPL-3.0 and stays out).

### Testing mode: God mode (user's rule, 2026-12-29), not built yet

No damage and no death; an instant death puts Adol back. A switch in the options, off by default, usable by
pad; with it off the game is unchanged.
- The framework can write memory between two pictures, for example health from maximum health (`$0D18` from
  `$0D1E`, work memory bank F8, two bytes). That gives a quick first version.
- It is not enough as it stands: its cheats are fixed when the program starts, save states made with them do not load
  without them, and they cannot be combined with code recording. We need our own switch in the menu, and
  states that load whichever way the switch stands.
- To test: a single hit larger than the full health, which could kill before the refill; then stopping the damage
  itself is needed. Also whether this game has instant deaths at all (volcano, falls): not known yet.
- Our own scripted playthrough runs **with** it (user, 2026-12-29: tests should be mechanical, looking at the screen
  for mistakes). Damage, death and "off plays as before" get short checks of their own with it off.
  `tools/play.py` has a testing version (`god 0|1`, on by default); it is not the player's switch.

The ordered steps to 95 % are in [PLAN.md](PLAN.md).

## Framework facts (pcenginerecomp)

- MIT, active, "ready for port development, in active development".
- Workflow: inspect inputs → discover code (static + executed-code capture +
  CD overlay maps) → prepare a native consumer (translated C++20) → build & test
  (replay routes over TCP, compare state/images, checkpoints), feed newly
  discovered code into the next build. Native-only execution stops at uncovered
  code; hybrid execution interprets unseen paths so they can be captured.
- Needs: Python 3.11+, CMake 3.20+, C++20 compiler, Ninja. SDL3 optional
  (desktop), libchdr optional (CHD). Reads ISO, BIN/CUE (incl. WAVE tracks), CHD.
- "card-data builds need no BIOS at run time" — but *producing* such a build and
  running from the player's disc still needs the player's own files.
- Has a **playtest mode** (mark-on-problem, residual-code log) useful for our
  own QA once a build exists.

## Our repo layout (planned)

```
YsIII-Ultimate/
  README.md, CREDITS.md
  docs/        DESIGN.md (this), STATUS.md
  consumer/    our pinned pcenginerecomp consumer + enhancement adapters (later)
  tools/       our build/test scripts (later)
```
The pcenginerecomp checkout itself lives in WSL at `~/ys3/pcenginerecomp`
(cloned, not vendored here). Game data / captures / BIOS never enter this repo.

## Title: "ULTIMATE" ribbon (only if we add one)

The user chose FF1's letters with serifs as the style for the Ultimate titles (2026-12-29, relayed by the FF1
session). Letters: WSL `~/ff1-work/ribbon_letters_ff1.txt`; use this game's own colours and show the user a picture
before publishing. Ys III has no ribbon at present.
