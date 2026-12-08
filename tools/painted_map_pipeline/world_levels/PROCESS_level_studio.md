# Level studio

Read first: [GRID_PLAN_NOTES.md](GRID_PLAN_NOTES.md) (scale and grid). It covers the single-level flow (prototype map, 110 px tiles, 33x18 at 550 = 5x). The grid only fits each cell into one gpt-image-2 call (~3344x2288, 8.3 MP cap); more detail = bigger tile px + more cells together.
- Scale chain, world -> chunk -> level (measured 2026-11-22): world map `Generated_image the one.png` 1536x1024; world run `frostreach_frame` x5 (`pixels_per_world_pixel`); split `subs/07` x2.5872; so 07/02 (crop 1410x612 chunk px, frame 3648x1584) is 12.94 px per world-map px. Not recorded anywhere: the target game px per world-map px.
- World scale (Scale box, default 82.6 = `WORLD_SCALE`): game px per world-map px, one number for every level. Sunspine's: Sunspine is split level 01 of world-map area 19 (`compositions/frostreach_19_01.txt`; `subs/19` x2.6804), 3648 px wide canvas = 272 world-map px, bootstrapped to 22473 px: 82.6. Map size = level size / chain factor x world scale, rounded to whole 150 px game tiles (bootstrap and the final build both use 150, so nothing is resampled). 07/02: 282x155 world-map px -> 23250x12750, 155x85 game tiles, grid 9x5 (2896x2864). Land on the world map: Sunspine 21,489 px2, 07/02 17,447 px2. Replaced the fixed 33x18 at 681. Wrong first try (2026-11-22): 70, from treating Sunspine and Bitter Floe as whole areas 19 and 07.
- Grid is filled in from that: fewest cells whose cell + overlap (2x(150+4), edges rounded up to 16) fits one model call (3840 a side, 8.3 MP). 07/02: 7x5, 3152x2480; make_grid_plan on a 19800x10800 full-land map gave the same 3152x2480. Lay grid refuses a grid whose real canvas does not fit (no grid.json, so Prepare stays refused).

## Method
- Launch (repo root, PowerShell):
  `Code\sprite_venv\Scripts\python.exe -m tools.painted_map_pipeline.world_levels.studio_page [--port 8766] [--no-browser]`
- `--repo <folder>`: use that folder's `generated/world_levels` and `levels/` (e.g. worktree code on the main folder's data). Nothing to clean up after.
- Opens `http://127.0.0.1:8766/`. Port 8765 is SAM, 8767 is outfits. The top bar links to them; this server does not run them.
- The cell-review command is unchanged:
  `python -m tools.painted_map_pipeline.world_levels.review_page <run_root>`
- One command at a time, shared with the review page on this server. The page and `review_run` still must not be used on the same run at once.
- Names: **chunk** = one of the 25 areas of the world map (`proposed_25_level_areas.csv`, the split in force); **level** = one part of a chunk after Split (becomes a playable level); **cell** = one piece of a level's grid.
- Folders, each tab reads only what the one before wrote:
  - `generated/world_levels/<world>/levels/<chunk>/accepted/image.png`: chunk art (world run, e.g. `frostreach_frame`).
  - `<world>/subs/<chunk>/levels/<level>/`: the split, its own run. `composed/composed.png` = accepted compose.
  - `<world>_<chunk>_<level>/`: cell folder (scale, plan, cells, `assembled_world.png`). Its `studio.json` (`source_run`, `source_level`) points back at the level.
  - `studio_state.json` in `generated/world_levels/`: world, chunk, level, tab; a restart opens there.
- Tabs, in order:
  1. World. World run picker (runs prepared from a world map and its plan). Overlay of the chunks. Pick a chunk on the left. Split (`split_run` on that chunk, then `prepare_run` on the split): needs the chunk's accepted art; refused when already split. Proposer: openai (image model, the proven way) or grid (offline). Writes `<world>/studio_split_config.json` with paths for this machine (runs made on the Linux box name `/home/fresh/...`).
  2. Compose. Lists only the levels of that split. A level without accepted art: Generate level opens the review page on the split. `compose_level` on the accepted art, same pixel size, gpt-image-2, quality low / medium / high. The prompt is ASCII and is what keeps the outline. Player height defaults to 8. Accept copies one attempt to `composed/composed.png`. Model and quality are sent for that call only; `config.json` is not rewritten.
     - Mask and cut, as the level pass: the accepted art's painted area is sent as the edit mask (`api_mask.png`, converted by `OpenAIImageClient._alpha_mask` to `api_mask_alpha.png`, opaque = repaint), and the return (`composed.raw.png`) is cut to it into `composed.png`. Nothing outside the shape survives; IoU then only counts holes at the rim. `raw_iou` = the return before the cut.
     - Shape check after every attempt (and on first view of an older one): footprint IoU of the attempt against the accepted art's painted area, same check and floor as the level pass (`execution.rescale_below_iou`, else 0.9). Writes `footprint_overlay.png` (magenta = should be painted, cyan = should be black) and `check.json` in the attempt folder.
     - Retry (API call), built on the newest attempt: sends input + `previous_attempt.png`, plus with r1 `shape_error.png` and the level pass's r1 note and directive, plus an optional attached image with its note. The reason is written to the old attempt's `rejection.txt`. No feather here: that is padding placement, not compose.
  3. Size. Enabled when the level has an accepted compose. The folder box (default `<world>_<chunk>_<level>`;
     a suffix for another run of the level beside the first, e.g. `_flux`; a typed folder is kept in
     `studio_state.json` `cell` for that level), Scale (world scale or level width in tiles; `bootstrap_level`
     writes `<folder>/scale/`, the `map.tmx` there is the bootstrap shell, not the playable level), Snap
     (the slow step: `background_snapped.png` and the landmass polygon).
  4. Upscale. Needs the folder scaled and snapped. Method first: Cells or Flux; only that method's controls
     show. One method per folder (`PLAN_studio_tabs.md`): `studio.json` `method`, written by the first Lay
     grid (cells) or the first Leonardo upscale / test / run (flux); folders from before are read from what
     they hold (grid.json / run.json = cells, flux/ = flux). The other method is refused naming a free folder
     (`_cells` / `_flux`, then `_2` ...); on a locked folder the Method dropdown offers that folder.
     - Cells: cell model (and Leonardo's factor / detail / creativity / padding), Cols x Rows, Lay grid
       (`plan.csv`, `plan_overlay.png`, canvas), Prepare (`config.json`, `prepare_run`; the cell pass
       prompt is not the style prompt), Open cell review (`/review`: Generate, Re-place, Accept, Next).
     - Flux: see the Flux lines below.
  5. Build. The finished map of the folder, for both methods: what it is made of, a 1/8 preview
     (`assembled_small.png`), Build map (cells only: stitches the accepted cells into `assembled_world.png`,
     refused if not `map_px`; a Flux run leaves its cut map there itself), then Add to menu (folder name,
     card name, slot). Runs in the studio's command slot (header, log, failed banner). The review page's
     own Build box runs the same code.
- `OPENAI_API_KEY` is read from the environment, or set with "key from clipboard" (same check as the entity page, `tools/review_web.py`: `sk-`, no spaces, 20+ chars). The page shows whether it is set, never the value. Set this way it lasts until the server stops.
- `LEONARDO_API_KEY` the same way with "Leonardo key from clipboard": no prefix to check, so it is tried on the free `GET /v1/me` (401 = not a key).
- Top bar (`PLAN_studio_cleanup.md`): the three keys (OpenAI, Leonardo, "HF token from clipboard": hf_..., kept
  in memory only, for the first Flux install on a pod), the pod (Pod: state; the Pod button opens the SSH line
  box: Connect / Disconnect; one connection for Flux and the review page's Upscale and Blend; the review page's
  own forms hide under the studio), the running command, and every long run followed (Flux: tiles, time left).
  Review-page commands show there too (one status for the server, one command at a time).
- Add to menu writes the playable level into the studio's `--repo` folder (the review page alone: the repo of
  its code).
- Cells (Leonardo): settings saved on change in `<folder>/cells_settings.json` and used by Lay grid; "untested"
  names what differs from the pad test (factor 3, detail 1, padding 256, low).
- Leonardo cells (tab 4 Upscale, Cells, review page): Generate / Retry as for gpt-image-2. No prompt is sent; a Retry is a new roll and its reason only goes to `rejection.txt` (the page says so). Only the input canvas is uploaded (PNG, RGB), never `previous_attempt.png`. Result URL = `generated_image_variation_generics[*].url` (the plain `generated_images[*].url` is the upload). Leonardo returns JPEG bytes; the client writes a real PNG. A returned size other than C / k is an error naming both. Cost per attempt (`cost_usd` in `generation_result.json`) shows next to the attempt picker.
- Build map / Add to menu refuse a stitched map that is not `studio.json`'s `map_px`.
- Flux upscale (tab 4 Upscale, Method "Flux upscale (pod, whole map)"; `PLAN_leo_cells.md`). Own folder
  (e.g. `_flux`), Scale + Snap first. One process: the **Input image** is stretched to `map_px`, then
  Flux redraws it. Input image = any picture: picked from the list (composed; the Leonardo upscale once
  made), or "Use this picture" with a full path; each shows its size, stretch, tiles, time. Optional,
  separate: "Make a Leonardo whole-level upscale" (one call, 105 MP; 07/02 x4, 3456 x 1888 ->
  13824 x 7552; creativity low tested), which adds a picture to the list. Advanced: strength 0.6,
  steps 28, overlap 256/512, seed 5227 (or per tile) = tested; others shown as untested.
  - Pod: Connect line of a pod with public IP + TCP 22 (scp). "HF token from clipboard" (hf_..., memory
    only) is needed only for the first install (~36 GB, ComfyUI in /workspace/comfy).
  - Test tile: click a spot, 1 tile or 2 x 2, ~1 min a tile; shown beside the plain stretch; Approve.
    A full run with other settings or another input asks first.
  - Run full map: nohup on the pod; the page follows it (tiles back as they finish, 1/8 preview), Stop,
    Follow (after a server restart). Result checked = `map_px`, cut to `scale/landmass_polygon.json`
    (black outside), copied to `assembled_world.png`. Files in `<folder>/flux/` (`run.json`,
    `pod_log.txt`, tests, preview); one line per run in `generated/world_levels/flux_runs.md`.
  - Tab 5 Build: Add to menu (no Build map: the run left the map).
- While a command runs: its name, a running timer and a bar in the header; the Log shows its output as it prints. A failure: red banner (command and error), full traceback in the Log.
- Tests: `Code\sprite_venv\Scripts\python.exe -m pytest tests/painted_map_pipeline/test_studio.py`
- A real compose is a button press. The tests do not call the API.

## Known errors
- Flux state read while the follower writes run.json: JSONDecodeError (1 in 3 test runs). Fixed: one lock for every record read / write in `flux_run`.
- Flux test area darker at its outer corners: the blend floor 1e-6 was above the corner weight (~9e-7). Fixed (1e-12). Test: `test_flux.py`.
- Leonardo config with `mask_edits: false`: the warp renderer refuses a cell whose polygon covers over 98% of its canvas (PreflightRejected, "covers"). Prepare writes `mask_edits: true` for Leonardo: no mask is sent (the client ignores it), it tells the renderer the outline is the polygon, which holds because the upscaler keeps every pixel in place. Test: `test_a_leonardo_cell_whose_land_fills_its_canvas_is_not_refused`.
- Generate level paints over the black around the level (return 0% black, features re-laid): the split's config has no `generation.mask_edits`, so no mask is sent (`"mask": null` in `jobs/attempt_NNN/generation_result.json`). Splits made before 2026-12-03 lack it: add `"mask_edits": true` under `generation` in the split's `config.json` and `config.resolved.json`. No restart; the next Generate sends it. New splits get it from `splitter._write_child_config`.
- Prompt with a non-ASCII character: the image call rejects it. Retype the prompt in ASCII.
- Compose comes back in 3-4 px blocks (rock, mountains): "pixel-art" in the prompt. 07/01, same layout, high: with it 11%/13% of land neighbours (right/below) within 3 levels, without it 6%/7% (attempts 3 and 5, 2026-12-06); Sunspine 11%/7%. Blocks survive Leonardo x4 and Flux pass 1. Fix: the base prompt layer says hand-painted, no visible pixels; `test_the_compose_layers_never_ask_for_pixels` keeps it out of the layers. Not a stretch: the level pass's 3648x1216 frame sits at y 391 in the 2000 px canvas, unscaled.
- Scale into a folder that is already a generation run (it has accepted levels and no `studio.json`): refused. Pick a new folder name.
- Snap before Scale, grid before Snap, prepare before the grid: each says which step is missing.
- Page and `review_run` on the same prepared run: both write `run.json`. Use one.

## Log
- 2026-11-17: built on `feat/level-studio`, from `feat/level-review-fit`. Compose, scale, snap, grid and prepare are buttons on one server. The review screen is the existing page.
- 2026-11-17: `test_studio.py` 5 passed (fake image, no API call). `test_compose.py` and `test_review_web.py` still pass: 26 together.
- 2026-11-22: tabs chained (`feat/level-studio-source`, plan `PLAN_level_studio_flow.md`): World (chunk, Split), Compose (levels of that split only), Grid (fixed cell folder name), Cells, Build. `test_studio.py` + `test_review_web.py`: 33 passed. The grid-route test once timed out at its 4 s wait in the full run; alone it passed in 2 s.
- 2026-11-22: real data, read-only: worlds `frostreach_agent_04_07`, `frostreach_frame` (Linux paths found here). `frostreach_frame` split chunks 04 (6 levels), 07 (3, level 02 accepted), 19 (3). Grid split of a temp copy of chunk 19: 3 levels, prepared. `bitter_floe_7x6` has no `studio.json`, so it is not shown under 07/02.
- 2026-11-22: compose shape check + r1/r retry. 07/02 attempt 1, scored in memory: IoU 0.757 (FAIL, min 0.9), cut IoU 0.985, missing 45,062 px, spilled 879,469 px: it mostly paints past the shape. `test_compose.py` + `test_studio.py`: 16 passed. Attempt 2 (r1, old prompt): IoU 0.778, r1 alone barely moved it.
- 2026-11-22: compose sends the shape mask and cuts the return to it (it had neither; levels are cut with `generation_mask.png`, and `bitter_floe_7x6` sends the mask with `mask_edits`). Scale note no longer says sand/pyramids. 16 passed.
- 2026-11-22: 07/02 attempts 1-14. Raw IoU 0.68-0.99 after the mask, cut IoU 0.96-0.997. Attempt 11 failed: OpenAI 429 credit_balance_exhausted; its empty folder then blocked Retry ('no attempt to retry from'). Fixed: retry builds on the newest attempt with a composed.png. Retry sends only the newest rejection note, so earlier corrections drop out (whale carcasses came back); fold them into the base prompt.
- 2026-11-22: Prepare's config diffed against bitter_floe_7x6 (the command-line cell run): same renderer (warp), mask_edits, single_image, canvas explicit, scale 1, model, quality, timeout, retry 2. Differed: rescale_below_iou 0.0 (now 0.9, as Bitter Floe; acts only with the warp on) and the style prompt (Bitter Floe's was ice-specific; the page's is the generic default, editable). Warp renderer: every cell is sent at the full canvas size (07/02: 2896x2864), the cell on black, the mask marks it; same size back.
- Known error: review page on the studio all black, no level opened. Cause: the page's startup asks for upscale/status, which review_web answers outside dispatch; the studio did not, 404, startup stopped. Fixed 2026-11-22 (studio _review answers it). Checked with headless Edge: cell 01 shows.
- 2026-12-01: Leonardo upscaler as cell model built (`feat/leo-cells`, plan `PLAN_leo_cells.md`). Grid tab: level width in tiles, cell model, factor, detail, creativity, padding; Leonardo key button. `test_studio.py` + `test_review_web.py`: 60 passed (9 new; no API call: Leonardo faked at upload / `_request_json` / download, one end-to-end through Prepare, job, backend, ingest). Headless Edge on a fake repo: Grid tab restores a laid Leonardo grid and shows canvas 384, sent 48, returned 192 at F4 D1/2. No real call yet.
- 2026-12-01: cell folder editable (was fixed, so a Leonardo grid on 07/02 would overwrite the gpt run's plan.csv / grid.json). `test_studio.py` 23 passed. Headless Edge: page reopens on the typed folder.
- 2026-12-01: Flux whole-map method built (tests only). `test_flux.py` 13 passed (fake pod: test tile, approve, guard, full run, cut, run record). Studio + review + pod + flux: 85 passed. Headless Edge on a fake repo: Flux panel shows plan, test with Approve, running run with Follow. The 25-tile seam result was not on disk: not judged.
- 2026-12-01: Flux input = one input image (list or path), no routes; Leonardo upscale a separate step. `test_flux.py` 14 passed; headless Edge: the list and the Leonardo line show.
- 2026-12-01: tabs 3 Size / 4 Upscale / 5 Build, one method per folder, Build in the studio (`PLAN_studio_tabs.md`). 91 passed (studio, flux, tabs, review, pod). Headless Edge: old step grid -> Size; Flux folder Upscale and Build as planned.
- 2026-12-01: clean-up built (`PLAN_studio_cleanup.md`, items 4-14, one commit each). 102 passed (studio, flux, tabs, review, pod, edge colour); headless Edge: top bar, Flux panel, cells labels, review page forms hidden.
- 2026-12-06: compose prompt in layers (`feat/compose-layers`): base (every level) + ground add-ons (Mountains tested on 07/01 attempt 5; Ice, Desert untested) + the level's own lines, texts in `compose_prompts.json`. The server builds the prompt from the layers sent, so what is shown is what is sent; the choice is kept in `composed/prompt_layers.json`. Levels composed before keep their hand-written prompt ("write it by hand"). `test_studio.py` + `test_studio_tabs.py`: 37 passed, 2 new; the Leonardo-cell test once timed out at its 4 s wait in the full run, alone 2 of 2 passed. Headless Edge (POSTs blocked) on 07/01: boxes, level line and built prompt show, no page errors.
- 2026-12-03: level pass on a split sends the mask (`fix/split-mask`). 07/01 (frame renderer, 4 images, 3648x1216, input 39% black), one call each: attempts 2 and 3 without the mask returned 0% black; attempt 4 on a copy with `mask_edits` returned 93% black outside the shape, 0.3% black inside, mean colour difference to the input inside the shape 37 (46 and 43 without). One sample. 07/02 (2026-11-10) also had no mask; it kept its shape unaided. `frostreach_frame/subs/07` configs edited by hand. `test_splitter.py` + `test_studio.py`: 27 passed.
- 2026-12-06: Cells window, Leonardo: "Whole level, one call (no grid)" (`flux_run.make_whole_level`): the same one call as Flux's Leonardo upscale (`fx.leonardo_input`, 07/01: 3456 x 1888 x4 -> 13824 x 7552), any folder, no method claimed, into `<folder>/leonardo_whole/` (leonardo_whole.png, leonardo.json, overview_10pct.png); refused when already made (paid). The input of the level-upscale pipeline's pass 1. test_flux + test_studio 39 passed.
