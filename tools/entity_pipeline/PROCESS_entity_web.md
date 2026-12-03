# Entity web page: process

The entity pipeline (`python -m tools.entity_pipeline.cli`) in the browser. Plan: `.cursor/plans/entity_web.plan.md`.

## Method that works

Launch (PowerShell, repo root):
```
Code\sprite_venv\Scripts\python.exe -m tools.entity_pipeline.web
```
Opens http://127.0.0.1:8769/ . `--port N`, `--no-browser`. 8765 SAM, 8766 levels, 8767 outfits, 8768 anim, 8769 entity; all in docs/DEV_SERVERS.md.

- Keys: copy a key, press its "from clipboard" (OpenAI, Leonardo). The page shows set / –, never the value. OpenAI must start with `sk-`. Leonardo is a long token with no spaces and must not start with `sk-`.
- Left: each session, step chips (done / stale / partial / missing / running), cost `$x` and `+N unknown` when a call has no cost. New session: name, map path (a png/jpg under `levels/` or a session folder), Start. That runs `scene`.
- One panel per step. Scene and sheet: the picture, the prompt, Redraw (`--force`), or a criticism and an optional image (Redraw with this: `--why`, `--attach`). Cut (once the sheet is done). Stats: Score, or Ask again (`--force`); the table is name, label, reach, size, speed, damage, bulk, copies. Anim: one warrior, idle / move / attack, Redraw or a criticism per clip. "Animate <warrior> (idle, move, attack)" = `anim --name` (that warrior's missing clips, no frames). "Animate every warrior (N missing clips)" = `anim-all`: every cell in the session, missing clips only, then packs frames. Both confirm with the clip count and a cost guess (last clip's `cost_usd` × count); every-warrior warns when stats (naming) has not run. Frames: band (`near` or `center`; sending it stores the band on the session), Pack per warrior. Brawl: copies and seconds, Fight.
- A stale step says "made before its input changed". A button for a session that already has a command is disabled.
- Bar under the keys, for the picked session: running = command, warrior i/n, clip i/3, `$` this run (sum of `cost_usd=` in the log), time, progress bar, link to the log. Failed = red, the error lines (plain reading first), exit code; stays until ✕ (kept in localStorage). Done = green, ✕ hides it. A failed session gets a red "failed" chip on the left.
- Progress comes from CLI lines `anim-all: i/n <name>` and `anim: <name> <action> (i/3)`.
- `?session=<name>` in the URL opens that session.
- Naming is Stats (Score): one OpenAI call names and scores every warrior and renames cells, clips and `Graphics/Monsters` folders. Run it before Animate: unnamed cells pack as `Graphics/Monsters/<cell name>`.
- The page reads the session folder. It does not write `session.json`. Every button is one CLI command.

Order: scene, sheet, cut, stats, anim, frames, brawl.

Files: `tools/review_web.py`, `tools/entity_pipeline/web.py`, `tools/entity_pipeline/web/index.html`, `tests/test_entity_web.py`.

## Props mode

Second session mode on the same page (8769). Plan: `~/.cursor/plans/PLAN_props_mode.md`.

### Method

- New session: mode **props**, name, place image path (under `levels/` or `generated/entity_pipeline/`), prop set name. Runs `props-start` → `session.json` with `"mode":"props"`, `source_image`, `prop_set`.
- Chips: start → decorate → sheet → extract → tag. No scene/cut/stats/anim/frames/brawl.
- Decorate: whole-image edit, no mask, config default `tools/painted_map_pipeline/openai.gpt-image-2.json`. `--dry-run` uses copy backend.
- Sheet: magenta object sheet via interiors `kit.draw_sheet_image` / `sheet_prompt_text(..., "place", ...)`.
- Extract: `Graphics/Props/<set>/`. Refuses committed set files unless `--overwrite`.
- Tag: OpenAI (same key as Stats), not `claude -p`. Categories: room list + tree, bush, rock, fence, cart, crate, barrel, sign, tent, well. Mounts: floor, wall.
- Status: sha1 in `decor.json` / `sheet.json` / `extracted.json` (not mtime). Module `props_status.py`.
- CLI subcommands live on `tools.entity_pipeline.cli` only (one Jobs program).

Dry-run smoke:
```
python -m tools.entity_pipeline.cli props-start --session S --image <path> --set NAME --yes
python -m tools.entity_pipeline.cli decorate --session S --dry-run --yes --force
python -m tools.entity_pipeline.cli props-sheet --session S --dry-run --yes --force
python -m tools.entity_pipeline.cli extract --session S --yes --overwrite
```

### Log

- 2026-12-01: Part 0 — edit backend openai.gpt-image-2 whole image; Option A (decorate then sheet); one decor per session; typed set name; categories approved as room + outdoor extras. A/B paid sheet compare deferred (no place image picked yet).
- 2026-12-01: Parts 1–6 in worktree `Pixel-Realm-props-mode` / `feat/props-mode`. Dry-run props_smoke deleted after. `tests/test_props_mode.py` + `test_entity_web.py`: 23 passed.
- 2026-12-02: Easy unify: `image_client.edit_image`, `kit.write_step_meta`, `extract.ask_tags_openai` / `make_ask_tags_openai`. Props decorate/sheet/tag use those; interiors sheet uses `edit_image`; interiors tag still `claude -p`.

### Tried and dropped

- (open) Option B place→sheet only: not chosen yet; A/B paid test still to run with a user-picked place image ($2 cap).
- Wrapping `stats.ask_scores` for prop tags: replaced by `extract.ask_tags_openai` (no entity→stats hack).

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

## Tried and dropped

- Lanes per kind of step (old plan): one global gen lane blocked other sessions. Per-session locks instead.
- Step status from "file exists": wrong after a redraw. mtime against inputs instead.
- Hash records per output: a stats rename moves files and would orphan the records. mtimes survive it.
- Map upload copied into the session: maps are under `levels/` or a session folder. The page takes a path.
