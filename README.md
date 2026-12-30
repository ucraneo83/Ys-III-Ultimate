# Ys III Ultimate (working title)

A native Windows / Steam Deck port of **Ys III: Wanderers from Ys**, built on the
**PC Engine (CD-ROM²) version** as its base. The port is produced by static
recompilation using the community framework
[**pcenginerecomp**](https://github.com/rages4calm/pcenginerecomp) (MIT), which
lists Ys III among its tested games.

## AI disclosure

What this project adds was written with Claude, an AI model from Anthropic, under the maintainer's supervision.

## Status

**Bring-up (since 2026-12-28): played by script into the ruins (three bosses beaten) in the interpreter (2026-12-29); a first native build gives the same result as the interpreter from power-on through the first town; no build to play yet.** See
[docs/STATUS.md](docs/STATUS.md) for the current step and
[docs/DESIGN.md](docs/DESIGN.md) for scope and the enhancement roadmap.

## Firm model — bring your own disc

This project ships **no game data and no BIOS, ever**:

- The **player supplies their own Ys III: Wanderers from Ys PC Engine-CD disc
  image** (US version) and, where required, their own PC Engine **System Card**
  (BIOS) file.
- The port program builds / runs from those player-owned files locally.
- Any cross-version extras (SNES / Genesis soundtrack, etc.) come only from the
  player's **own** copies of those versions. We distribute none of them.

## What is "Ultimate" here

On the PC Engine-CD base, CD-quality music and voice acting and the gentler CD
balance come for free. On top of that we add, incrementally, our own
enhancements (save states, controller options, subtitles for voiced scenes,
optional alternate soundtrack from the player's own ROMs, an optional
harder-balance mode, smoother scrolling, and — later — widescreen). All
enhancements are our own code. See [docs/DESIGN.md](docs/DESIGN.md).

## Documentation statement

All code **that this project adds** was built with Claude, from Anthropic, under
the maintainer's supervision.

This project is built on **pcenginerecomp** (MIT, © 2026 Carl Prewitt Jr. and
PC Engine Recomp contributors); that framework's licence and credits are kept as
they are — see [CREDITS.md](CREDITS.md). We make no claim over the original game
*Ys III: Wanderers from Ys*, its data, or any other version's assets.

## Licence

What this project adds is licensed under PolyForm Noncommercial 1.0.0; see [LICENSE](LICENSE).
Other people's work keeps its own terms.
