# Entity web page: process

The entity pipeline (`python -m tools.entity_pipeline.cli`) in the browser. Plan: `.cursor/plans/entity_web.plan.md`.

## Method that works

Launch (PowerShell, repo root):
```
Code\sprite_venv\Scripts\python.exe -m tools.entity_pipeline.web
```
Opens http://127.0.0.1:8769/ . `--port N`, `--no-browser`. 8765 SAM, 8766 levels, 8767 outfits, 8768 anim, 8769 entity; all in docs/DEV_SERVERS.md.

- Keys: copy a key, press its "from clipboard" (OpenAI, Leonardo). The page shows set / –, never the value. OpenAI must start with `sk-`. Leonardo is a long token with no spaces and must not start with `sk-`.
- Left: each session, step chips (done / stale / partial / missing / running / skipped), cost `$x` and `+N unknown` when a call has no cost.
- Start images live in `generated/entity_pipeline/_starts/` (main's folder; gitignored; never listed as a session). New session: click a thumbnail, or Choose file (copies any png/jpg from the PC into `_starts/`, a clash gets `_2`). Pick map or sprite sheet. Name fills as `<image>_v<N>` (next free N). Start runs `cli new`: makes the session folder, copies the image in as `start.<ext>`, writes `start: {image, kind}` to session.json, then `scene` (map) or `sheet.png` + `cut` (sprite sheet; scene shows skipped).
- One panel per step. Scene and sheet: the picture, the prompt, Redraw (`--force`), or a criticism and an optional image (Redraw with this: `--why`, `--attach`). Cut (once the sheet is done). Stats: Score, or Ask again (`--force`); the table is name, label, reach, size, speed, damage, bulk, copies. Every row but name and copies is editable; Save = `cli stats-edit --session --name [--label --reach --size --speed --damage --bulk]` (no paid call; the reply's rules: 1-10 whole, size 0.5-2.5, melee/ranged, label 1-60 chars). Editing stats.json makes frames stale: Pack again for a new size. Name is not editable (it is the folder name). Anim: one warrior, idle / move / attack, Redraw or a criticism per clip. "Animate <warrior> (idle, move, attack)" = `anim --name` (that warrior's missing clips, no frames). "Animate every warrior (N missing clips)" = `anim-all`: every cell in the session, missing clips only, then packs frames. Both confirm with the clip count and a cost guess (last clip's `cost_usd` × count); every-warrior warns when stats (naming) has not run. "Redraw all 3 of <warrior>" = `anim --name --force` (no frames); "Redraw every warrior (N clips)" = `anim-all --force` (every clip, then frames; committed-folder guard still applies). Both confirm with 3 × warriors and the cost guess; old clips go to `anim/<name>/old/`. "Batch redraw…" opens a tick list (warrior × idle / move / attack); "Redraw ticked (N clips)" = `anim-all --only <name>:<action>` (repeated): just those clips drawn again, then just those warriors packed; confirms with count and cost guess. A tick on a column header ticks that action for every warrior, on a warrior's name his three clips, on "all" everything; ticks stay after Redraw ticked (Clear empties them). Frames: Pack per warrior. Brawl: copies and seconds, Fight.
- A stale step says "made before its input changed". A button for a session that already has a command is disabled.
- Prompts (scene, sheet): an editable box in the new-session panel (scene, map starts only) and in the scene and sheet panels. Presets menu loads one; "Save as…" names the text; "★ Save as default" makes it the default (new sessions and sessions with no prompt of their own start from it). `built-in` is the code's prompt, never changed. Presets: `generated/entity_pipeline/_prompts/presets.json` (main's folder, gitignored). Draw/Redraw and criticism send the box; the CLI gets `--prompt-file` (`_prompts/pending/<session>_<step>.txt`) and keeps the text on the session (`session.json` `prompts.<step>`), so later redraws and criticisms build on it.
- Remove (✕), one rule everywhere: `cli remove --what cell|clip|frames|start|session` moves it into an `old/<date_time>/` folder; nothing is deleted. cell: the cell and its clips (`cells/old/`); stats, anim-all and frames stop seeing it (`sheet_cells` reads only cells still in `cells/`; layout.json keeps the cut). clip: shows missing (`anim/<name>/old/`). frames: the `Graphics/Monsters/<name>` folder into the session's `old/`; refused for a committed folder. start: `_starts/old/`. session: `generated/entity_pipeline/_old/`. Removing a cell makes stats stale (`cells/` is a stats input).
- Bar under the keys, for the picked session: running = command, warrior i/n, clip i/3, `$` this run (sum of `cost_usd=` in the log), time, progress bar, link to the log. Failed = red, the error lines (plain reading first), exit code; stays until ✕ (kept in localStorage). Done = green, ✕ hides it. A failed session gets a red "failed" chip on the left.
- Progress comes from CLI lines `anim-all: i/n <name>` and `anim: <name> <action> (i/3)`.
- `?session=<name>` in the URL opens that session.
- Size: a packed warrior is `hero × size` px tall, hero = the barb's figure in `Graphics/barb/down_idle/0.png` (56 px; the game draws monsters at their pixel size and the hero at that sprite's height). `size` from Stats; without it, the cell's height over the sheet's median man. The scene is not used for size. `frames` prints `size: 2.00 x hero 56px -> 112px`.
- Cut (`figures.find_figures`), any flat sheet (parchment, black, magenta), one path:
  1. sheet colour per 32 px block (median of sheet-like pixels, smoothed), so a darker parchment corner is not a figure; content = > 28 from it.
  2. under 0.45 of the picture in the sheet colour (sheets 0.63-0.74, a battle scene 0.37) = not a sheet: rembg if installed, else an error asking for a flat redraw.
  3. grid and frame lines out: straight, thin, >= 15 % of the sheet side.
  4. bodies (>= 5 % tall, >= 0.3 % area); wide sparse ornamented rules dropped; caption = small pieces <= 48 px under a body (read when pytesseract is installed, else `warrior_NN`); other pieces join the nearest body within 3 % of the side; pieces on the sheet margin (corner ornaments) and hairline stubs dropped.
  5. a line piece touching one body, not the rim, < 35 % of the side, at least half inside that body's box = his spear, given back.
  6. a body over 1.8x the median width (3+ bodies) is split at its emptiest column (<= 8 % of the fullest).
  7. each sprite keeps only its own figure's pixels (mask grown 2 px), matted against the sheet colour; under 400 opaque px is dropped.
  Flags in layout.json `flags`, shown under the cell as "check: …" and printed by `cut` as `CHECK:`: split from a wider blob, much taller (> 2.2x median), much smaller (< 0.35x).
- Sheet prompt (built-in) asks for one plain flat light background, no texture, grid lines, frames or ground, a gap round every warrior, no text.
- Naming is Stats (Score): one OpenAI call names and scores every warrior and renames cells, clips and `Graphics/Monsters` folders. Run it before Animate: unnamed cells pack as `Graphics/Monsters/<cell name>`.
- The page reads the session folder. It does not write `session.json`. Every button is one CLI command.

Order: scene, sheet, cut, stats, anim, frames, brawl.

Files: `tools/review_web.py`, `tools/entity_pipeline/web.py`, `tools/entity_pipeline/web/index.html`, `tests/test_entity_web.py`.

## Known errors

| Symptom | Cause | Fix |
|---|---|---|
| Brawl log ends with `validation finished but output file not found` | `Code/rts_validation.py` prints that when the window closes cleanly. A known bug, not fixed here | Read the log as it is. The fight still ran |
| `busy: session:<name>` | One command per session | Wait until its log shows an exit code |
| `busy: game` | Only one game window | Wait until that brawl exits |
| Animate every warrior ran for ages, page showed nothing; log at the bottom ended `402 Insufficient tokens`, exit 1 | Leonardo out of credits; page had no status bar, error only in the bottom log | Status bar and failed banner (2026-11-22). CLI adds `Leonardo is out of credits` line. Top up; a rerun skips finished clips |
| `anim-all: nothing paid for. warrior_00…: Graphics/Monsters already has a committed warrior by that name` | Cells not prefixed with the session (hand-made session, no Stats run) would pack over committed game warriors. Happened 2026-11-22: necron_faction overwrote warrior_00..03, restored with `git restore` | Run Stats (Score) to name them, or CLI `--overwrite` (anim-all, frames, all) when the folder really is this warrior |

## Log

- 2026-11-14: Part 1 tests, 47 passed (`tests/test_entity_gates.py`, `tests/test_entity_pipeline.py`; 40 before, plus 7).
- 2026-11-14: Part 2 tests, 61 passed (those two, plus `tests/test_entity_web.py` and `tests/test_outfit_web.py`). No paid call, no game.
- 2026-11-14: Check 3 in this worktree. `robocopy` of `pyramid3` (`/E /DCOPY:T`) and a copy of `pyramid/map.jpg` into `generated/` (gitignored). Port 8768 was already the outfit page, so this page was opened on 8778.
  pyramid3: chips done for scene, sheet, cut, stats, anim, frames; brawl stale. Cost `$10.9196`. Keys showed OpenAI – and Leonardo –.
  warrior_00 idle, move, and attack loaded (1280px, 4s). Idle played and seeked to 2.0s. Twenty frame contact sheets loaded from `Graphics/Monsters/warrior_*`.
  webcheck: copied pyramid3 `scene.png`, `sheet.png`, `session.json`. Pressed Cut: cells `webcheck_warrior_00`..`19`, exit 0. Copied `pyramid3/anim/warrior_00/*.mp4` to `webcheck/anim/webcheck_warrior_00/`. Pressed Pack: `Graphics/Monsters/webcheck_warrior_00/_contact.png`, exit 0. Pressed Cut again: the frames chip and `webcheck_warrior_00` showed stale, "made before its input changed". `old/2026-11-14_224948/cells/webcheck_warrior_00.png` held the first cut.
  Fight was not pressed. No paid call. The copies and `Graphics/Monsters/webcheck_warrior_00` were deleted after.

- 2026-11-22: status bar, failed banner, animate one / every warrior, committed-folder guard (`feat/entity-web-progress`). Tests: `tests/test_entity_web.py tests/test_entity_pipeline.py tests/test_entity_gates.py` 61 passed (6 new). Headless Chrome screenshots: failure banner from a real `anim-all` refused by the guard (port 8779, test session of two necron cells, nothing paid); running bar from a fake driver printing progress lines (port 8780): "warrior 5/16 warrior_04, move clip 2/3, $0.3588 this run". Test session deleted after.

- 2026-11-22: start images (`_starts/`, Choose file, `cli new`, map or sprite sheet, `<image>_v<N>`). Tests: same three files, 66 passed (5 new). Test server 8779 from the worktree: uploaded `mapinterior2.png` through `/api/start`, ran `new --kind sheet` (no paid call): rc 0, `start.png`, `sheet.png`, 1 cell, chips scene skipped / sheet done / cut done; screenshot of the panel. Test data deleted. `mapinterior2.png` copied from `..\Pixel-Realm-entity-web\generated\entity_pipeline\` into main's `_starts/`.

- 2026-11-22: Remove (✕) on cells, clips, frames, start images, sessions. Tests 70 passed (4 new). Screenshot of mapinterior2_v1 on 8779: ✕ under each cell; nothing removed (your session).

- 2026-11-22: editable scene and sheet prompts, presets, default. Tests 73 passed (3 new). Screenshot on 8779 (mapinterior2_v2): box in the new-session panel and under the scene.

- 2026-11-22: size from the hero, one cutter. Six real sheets cut, count against what is drawn: necron 15/15, pyramid 11/11, pyramid2 12/12, pyramid3 20/20, mapinterior2_v1 16/16, mapinterior2_v2 14/14; contact sheets looked at: no grid lines, frames, captions or merged pairs left. Before: necron 16 (a footer rule), pyramid2 13 (an empty shadow), v1 18 (frames, merged). Sizes of mapinterior2_v2 packed before: 255-523 px (4.5-9x the barb); now 28-112 px (size 0.5-2.0 x 56). Tests 73 passed (2 new: hero height, synthetic sheet with darkening parchment, grid lines touching, a caption, a held spear, a two-man clump; 2 dropped: battle scale, band).

- 2026-11-22: Redraw all 3 / Redraw every warrior. Tests 74 passed (1 new). Screenshot on 8779 (mapinterior2_v2): both buttons under the anim row, "Redraw every warrior (24 clips)". Not pressed (paid).

- 2026-11-22: editable stats. Tests 75 passed (1 new). On 8779, a copy of mapinterior2_v2 (`statcheck`): `/api/do stats-edit` shadow_demon size 1.6, label "void thing": stats.json changed, table showed it (screenshot); size 9 refused ("size must be from 0.5 to 2.5"). Copy deleted.

- 2026-11-22: batch redraw (tick list). Tests 76 passed (1 new: only the ticked clips drawn, only their warriors packed, bad picks refused). Screenshot of the open list with 2 ticks, "Redraw ticked (2 clips)", from a copy of the page with the list open served on 8781 (headless Chrome cannot click); stopped after. Not pressed (paid). Row / column / all ticks: same check, spider row ticked shows its row tick on.

## Tried and dropped

- Lanes per kind of step (old plan): one global gen lane blocked other sessions. Per-session locks instead.
- Step status from "file exists": wrong after a redraw. mtime against inputs instead.
- Hash records per output: a stats rename moves files and would orphan the records. mtimes survive it.
- Size from the battle scene (2026-11-14 to 2026-11-22): median fighter height in `scene.png` (band near / center) over the sheet's man. Scene pixels are not game pixels: warriors came out 4.5-9x the barb; a sheet start (no scene) kept the sheet's pixels (beastman_warrior 126 px). Replaced by hero × size.
- Two cutters (parchment components; black-gutter grid) with one global sheet colour: grid lines touching figures merged cells, parchment vignette counted as figure, frames came with the sprite. Replaced by find_figures.
- Map upload copied into the session: maps are under `levels/` or a session folder. The page takes a path.
