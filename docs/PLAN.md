# Plan to 95 %

Goal (user, 2026-12-29): work on until only a live playthrough is missing. That means: the whole game
played by script, picture, sound and mechanics checked, every Essential of the project standards met,
and the final audit closed. State on 2026-12-29: about 20 %.

| # | Step | Done when | Needs a slot |
|---|---|---|---|
| 1 | First native build from the recordings (`tools/native.py`) | native and interpreter agree from power-on through the first town; speed of both known | **done 2026-12-29**: equal at all 12 stages; 111 against 93 frames/s |
| 2 | Decide how it is shipped: code compiled on the player's side, or interpreter only | decided from the speed of step 1 and a measurement on the Deck; no game code in any package | no |
| 3 | Play on by script to the ending with God mode on, recording code, **looking at pictures, text, menus and scenes for mistakes** | ending and credits reached; every area, menu and scene looked at; route and states written down | yes, many short ones |
| 4 | Picture and sound against an independent emulator, same input | title, opening, each area, each boss and the ending compared; every difference explained or fixed | yes |
| 5 | Mechanics, **with God mode off**: damage, death and game over, experience, rings, items, shops, saving and loading in the game's own menu | each checked in play; a saved game loads after a restart | yes |
| 6 | Early packages for the Steam Deck and Windows | start from an unpacked folder, player's own disc and System Card chosen by the player; glibc check passed | yes |
| 7 | Controls: default pad map, remapping, dead zone, pad database | works with a pad straight away and after remapping | short |
| 8 | Settings menu: our own code, layout as in the other projects | all screens usable by pad at 1280x800, text legible | short |
| 9 | Player save states and suspend / resume | a state made by one release loads in the next one | short |
| 10 | Reduced flashing switch, off by default | flashing measured with it off and on; ordinary play looks normal with it on | yes |
| 10b | Testing mode with God mode, off by default (user, 2026-12-29) | no damage, no death, also from the strongest boss hit; switched by pad in the menu; with it off the run equals one without the feature | yes |
| 11 | README, TESTING, credits, "not run on real Windows hardware" | in both packages | no |
| 12 | Final audit, then fix what it finds | no open Essential | yes |

Order: 1 and 2 first, because they decide what 6 and 9 look like. Step 3 runs whenever a slot is free;
6 to 11 (with 10b) are written between slots. A failed step is reported as failed, not as done.

After that, from the roadmap in [DESIGN.md](DESIGN.md) and not part of the 95 %: subtitles, other
soundtracks, harder mode, smoother scrolling, widescreen.

Known difficulties:
- Save states of the framework load only in the very build that made them. Step 3 therefore stays on the
  present runner until the ending, or keeps button scripts from which a chapter can be replayed.
- Native-only play stops at code never recorded. Players must not meet that: unrecorded code has to fall
  back to the interpreter.
