# Plan: studio tabs by method (Size, Upscale, Build) and one method per folder

Status: 2026-12-01, built (tests and headless Edge; not yet used on real data). Branch `feat/leo-cells`
(worktree `C:\Users\Douglas\Pixel-Realm-leo-cells`).
Read first: `PROCESS_level_studio.md`, `PLAN_leo_cells.md` (cells with Leonardo, and the whole-map
Flux method), `PLAN_cell_scaling_ui.md` (draft, items not taken here).

## Why
- The Grid tab now holds Scale, Snap, the method choice and two methods' controls; Flux has no grid.
  The Cells tab means nothing for Flux. Build sends a Flux folder through the cell review page, opened
  with no cells, only to reach Add to menu. One folder can hold a cell grid and a Flux result at once,
  and Build uses whichever wrote `assembled_world.png` last.
- Goal: what both methods share is in one place, each method's controls only show for that method, and
  a folder is one method from start to Build.

## Rules that do not change
- The final size is set at Scale (`studio.json` `map_px`) and nothing after changes it.
- Cells flow (Lay grid, Prepare, review page: Generate / Re-place / Accept / blend) and Flux flow
  (`flux_run.py`) are not changed inside; only where their controls sit and which folder they may use.

## 1. Tabs: 1 World, 2 Compose, 3 Size, 4 Upscale, 5 Build (`web/studio.html`)
- **3 Size** (section id `size`, step `size`): the cell folder box, Scale (world scale / level width in
  tiles, the scale line), Snap. Moved as they are from today's Grid tab.
- **4 Upscale** (section id `upscale`, step `upscale`): the Method dropdown first; only that method's
  panel shows.
  - Cells panel: cell model, Leonardo factor / detail / creativity / padding, the sizes line, cols x
    rows, region, name prefix, Lay grid, the grid overlay, Prepare (style text), and **Open cell review**
    (moved from today's Cells tab, with its note "the page or the console review, not both").
  - Flux panel: as built (input image, Leonardo whole-level upscale, Advanced, Pod, Test tile, Full run).
- **5 Build**: see 2.
- Old step names in `studio_state.json` and in links: `grid` opens Size, `cells` opens Upscale. The
  page maps them on load and saves the new name; the server stores the step as text, unchanged.
- Trail (top links) shows World / Compose / Size / Upscale / Build with the folder name.
- Tabs are enabled as today: Size and Upscale need the level's accepted compose; Upscale also needs the
  folder scaled and snapped (it says which step is missing otherwise).

## 2. Build in the studio, the same for both methods
- Build tab, for the folder in the Size tab:
  - What the map is made of: "Cells: 9 of 31 accepted" or "Flux: run of 2026-12-01, 220 tiles".
  - **Build map** (cells only): stitches the accepted cells into `assembled_world.png` (refused if not
    exactly `map_px`, as now). For Flux the map already exists (`flux/flux_map.png`, copied to
    `assembled_world.png` when the run ended): no button, a line saying so.
  - A small preview of `assembled_world.png` (1/8, written next to it as `assembled_small.png` when
    it is made or copied).
  - Add to menu box: folder name (slug), card name, slot (open slots on the 3 x 4 grid; the current
    slot when the level already has a card), **Add to menu**.
- Server (`studio.py`):
  - `GET /api/studio/menu?name=<folder>&slug=` -> the menu info (open slots, current card, default
    slug and card name) plus `method`, `assembled` (exists, size), `cells` (accepted / total).
  - `POST /api/studio/menu/build {name}` and `POST /api/studio/menu/add {name, slug, card, slot}`.
  - Both run through the studio's command slot (`Studio.start`), so the header shows them like Scale
    or Snap, with the log and the failed banner.
- No second copy of the menu code: `review_web.ReviewPage` keeps `menu_info`; the bodies of
  `assemble_map` and `add_to_menu` are split into synchronous functions (`build_map(root)`,
  `publish_map(root, slug, title, slot)`) that the review page's buttons and the studio's routes both
  call. The review page's own Build box stays and calls the same functions.
- Removed: `open_review` on a folder with no `run.json` (the Flux-only review page) and
  `level_list`'s empty-levels branch; the Build tab's "Open cell review" button.

## 3. One method per folder
- `studio.json` gets `"method": "cells"` or `"flux"`, written by the first action of a method:
  Lay grid (cells); Make Leonardo upscale, Run test, Run full map (flux). Never rewritten after.
- A folder without `method` (made before this change) is read as: `grid.json` or `run.json` -> cells;
  `flux/` with any file -> flux; neither -> not chosen yet. `frostreach_frame_07_02` reads as cells.
- The other method's actions are refused on the server (`write_grid`, `prepare`, the `flux/*` POST
  routes), naming a free folder: "frostreach_frame_07_02 is a Cells folder: use
  frostreach_frame_07_02_flux". The suggestion is the default name + `_cells` / `_flux`, with `_2`,
  `_3` ... if that folder is taken by the other method.
- Upscale tab: when the folder has a method, the Method dropdown shows it and is locked, with the line
  "This folder is a Flux folder". Picking the other method in an unlocked state is free; on a locked
  folder the dropdown offers "Use a new folder for Cells (frostreach_frame_07_02_cells)", which puts that
  name in the folder box (Size tab) and says Scale and Snap are needed there.
- `GET /api/studio/job` returns `method` (stored or read), so the page knows it on load.
- Build reads the folder's method (2).

## Tests (no API, no pod)
`Code\sprite_venv\Scripts\python.exe -m pytest tests/painted_map_pipeline/test_studio.py tests/painted_map_pipeline/test_flux.py tests/painted_map_pipeline/test_review_web.py`
plus:
- A saved step `grid` opens Size and `cells` opens Upscale (page logic: checked in headless Edge; the
  mapping function also has a small test if it moves server-side).
- Method: Lay grid writes `cells`; a Flux test start writes `flux`; the other method is refused with the
  suggested folder; folders made before are read right (grid.json / run.json / flux/); the suggestion
  skips a name taken by the other method.
- Menu routes on a Cells folder (Build map stitches, refused if not `map_px`) and on a Flux folder (no
  Build map, Add to menu uses `flux_map`), with publishing, slots and the existing-card lookup faked;
  the review page's buttons still work (existing `test_review_web.py` tests for Build map and Add to
  menu pass unchanged).
- Headless Edge on a fake repo: the five tabs, Upscale showing only the folder's method, the locked
  dropdown with the new-folder offer, the Build tab for a Cells folder and a Flux folder.

## Docs
`PROCESS_level_studio.md`: the tab list (Method), the folder rule, Build in the studio, a Log line.
`PLAN_leo_cells.md` and `PLAN_cell_scaling_ui.md`: a pointer that tab names and Build moved here.

## Out of this (next, from the same list)
Pod status and Connect in the top bar (one place for the studio and the review page); all keys in the
top bar (OpenAI, Leonardo, Hugging Face); a long Flux run shown in the header on every tab; tested /
untested labels and save-on-change for the cell model's Leonardo settings; one constant for Leonardo's
tested creativity.

## Log
- 2026-12-01: plan written from the chat plan (items 1-3 of the UI review), as agreed.
- 2026-12-01: built. `review_web.ReviewPage.build_map_job` / `menu_add_job` give (label, work); the
  page's buttons and the studio's `/api/studio/menu*` routes both run them. `Studio.folder_method`,
  `suggest_folder`, `check_method`, `claim_method`; Lay grid and Prepare check / claim cells; Flux
  routes check flux, and its Leonardo upscale, test and run claim it (`FluxRuns(claim=...)`).
  `assembled_small.png` written by Build map and by a finished Flux run. Old steps grid / cells map to
  size / upscale on load. Found while testing: `flux_run` read run.json while its follower thread was
  writing it (JSONDecodeError, 1 run in 3 of the whole-flow test); now one lock around every record
  read and write. Tests: `test_studio_tabs.py` 6; studio + flux + tabs + review + pod 91 passed.
  Headless Edge on a fake repo: saved step grid opens Size; Upscale on a Flux folder shows only Flux
  with "This folder is a Flux folder"; Build shows the Flux run and the menu box.
  Not changed, seen: Add to menu writes the playable level into the repo the studio's code runs from
  (`review_web.REPO`), not the `--repo` folder; run from the worktree, that is the worktree.
