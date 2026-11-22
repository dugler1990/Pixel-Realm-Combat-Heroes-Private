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
- One panel per step. Scene and sheet: the picture, the prompt, Redraw (`--force`), or a criticism and an optional image (Redraw with this: `--why`, `--attach`). Cut (once the sheet is done). Stats: Score, or Ask again (`--force`); the table is name, label, reach, size, speed, damage, bulk, copies. Anim: one warrior, idle / move / attack, Redraw or a criticism per clip. "Animate <warrior> (idle, move, attack)" = `anim --name` (that warrior's missing clips, no frames). "Animate every warrior (N missing clips)" = `anim-all`: every cell in the session, missing clips only, then packs frames. Both confirm with the clip count and a cost guess (last clip's `cost_usd` × count); every-warrior warns when stats (naming) has not run. Frames: band (`near` or `center`; sending it stores the band on the session), Pack per warrior. Brawl: copies and seconds, Fight.
- A stale step says "made before its input changed". A button for a session that already has a command is disabled.
- Prompts (scene, sheet): an editable box in the new-session panel (scene, map starts only) and in the scene and sheet panels. Presets menu loads one; "Save as…" names the text; "★ Save as default" makes it the default (new sessions and sessions with no prompt of their own start from it). `built-in` is the code's prompt, never changed. Presets: `generated/entity_pipeline/_prompts/presets.json` (main's folder, gitignored). Draw/Redraw and criticism send the box; the CLI gets `--prompt-file` (`_prompts/pending/<session>_<step>.txt`) and keeps the text on the session (`session.json` `prompts.<step>`), so later redraws and criticisms build on it.
- Remove (✕), one rule everywhere: `cli remove --what cell|clip|frames|start|session` moves it into an `old/<date_time>/` folder; nothing is deleted. cell: the cell and its clips (`cells/old/`); stats, anim-all and frames stop seeing it (`sheet_cells` reads only cells still in `cells/`; layout.json keeps the cut). clip: shows missing (`anim/<name>/old/`). frames: the `Graphics/Monsters/<name>` folder into the session's `old/`; refused for a committed folder. start: `_starts/old/`. session: `generated/entity_pipeline/_old/`. Removing a cell makes stats stale (`cells/` is a stats input).
- Bar under the keys, for the picked session: running = command, warrior i/n, clip i/3, `$` this run (sum of `cost_usd=` in the log), time, progress bar, link to the log. Failed = red, the error lines (plain reading first), exit code; stays until ✕ (kept in localStorage). Done = green, ✕ hides it. A failed session gets a red "failed" chip on the left.
- Progress comes from CLI lines `anim-all: i/n <name>` and `anim: <name> <action> (i/3)`.
- `?session=<name>` in the URL opens that session.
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

## Tried and dropped

- Lanes per kind of step (old plan): one global gen lane blocked other sessions. Per-session locks instead.
- Step status from "file exists": wrong after a redraw. mtime against inputs instead.
- Hash records per output: a stats rename moves files and would orphan the records. mtimes survive it.
- Map upload copied into the session: maps are under `levels/` or a session folder. The page takes a path.
