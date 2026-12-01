# Plan: Leonardo upscaler as a cell model in the level studio

Status: 2026-12-01, built (tests only, no real call yet). Branch `feat/leo-cells` (worktree
`C:\Users\Douglas\Pixel-Realm-leo-cells`), from `feat/level-studio-source`.
Read first: `PROCESS_level_studio.md` and `PLAN_level_studio_flow.md` (this folder), `GRID_PLAN_NOTES.md`.

## Why
- Today each cell of a level is redrawn by gpt-image-2 (Cells tab). The user wants Leonardo's
  **Pro Upscaler Creative** (`aurora-upscaler-creative`) as an alternative cell model: it adds real
  painted detail that the first open-model upscale tests (edge-guided, 2026-11-30) did not.
- Later the same day (2026-12-01), Flux.1-dev + jasperai Upscaler ControlNet was approved by the user on
  single 1408 px test tiles, from both inputs (composed, and Leonardo's whole-level 104 MP upscale).
  Joined tiles are not proven yet: see "Whole-map Flux upscale on the pod".
- Proven 2026-12-01 (pad test): an upscaled neighbour's padding, shrunk back and pasted into the next
  piece's input, comes back from Leonardo with the same shapes and colours; fine detail is redrawn
  (mean difference 16/255 in the overlap). The user judged it good enough to build on. Files:
  `C:\Users\Douglas\Downloads\open_models_test_2026-11-30\upscale\LEO_PAD_TEST\` (inputs, results,
  sheets, the script `leo_padtest.py`).
- So nothing new is invented: the existing cell flow (padding from accepted neighbours, Re-place,
  colour align, padding paste, seam blend, Accept, Build, Add to menu) is used as is. Only the model
  and the sizes sent and returned change.

## Rules that do not change
- **The final level size is set once, at Scale, and nothing after it may change it.** Today: world
  scale (default 82.6) x the level's size on the world map, rounded to whole 150 px game tiles
  (`Studio.scale_plan`). 07/02: 155 x 85 tiles = 23250 x 12750 px. Scale writes the map at that size
  (`scale/background.png`, then `background_snapped.png`); the grid cuts cells from it at fixed map
  positions; Build pastes each accepted cell back at its position (`assemble.assemble_world`, onto a
  copy of the config's `world_map`, so the result is the map's size).
- The number of cells, the model, the factor and the detail level never change the final size.
- No silent resizing to hide a wrong size: a wrong size is an error the user sees.

## The user's controls (Grid tab, `web/studio.html`)
1. **Level size.** Keep the World scale box. Add "Level size W x H tiles" next to it, two-way linked:
   typing a width in tiles sets the world scale (`tiles_w * 150 / world_px_w`) and the height follows
   the level's shape (same rounding as `scale_plan`). Shows tiles and px. Default unchanged (82.6 ->
   07/02 155 x 85). Scale uses whichever was set; `studio.json` already records `map_px`, tiles and
   world scale.
2. **Cell model**: `gpt-image-2` (today) or `Leonardo upscaler`. Chosen **before Lay grid**, because
   the grid depends on the model's size limit. Stored in `grid.json`; Prepare reads it from there.
3. Leonardo only:
   - **Factor** F: Leonardo allows 2, 3, 4, 6, 8. Default: the largest allowed F not above
     map px / composed px (07/02: 23250 / 3648 = 6.37 -> 6), so what Leonardo is sent is about the
     composed picture's own resolution, as in the pad test.
   - **Detail** D: 1 (full), 1/2, 1/3, 1/4. Leonardo returns the cell at D x its map size; the client
     enlarges it plainly to the map size. D < 1 = fewer, bigger cells, softer result (the "4 pieces
     then stretch" option). Default 1.
   - **Creativity**: low / mid / high. Default low (all tests used low).
   - **Padding**: px in the image Leonardo is sent, default 256 (see Sizes).
4. **Cols x Rows**: filled in as today with the fewest cells that fit the chosen model; editable.
   Lay grid refuses a grid that does not fit (as today).
5. Shown under the grid, before anything is spent: final size, cell canvas, size sent, size returned,
   number of calls, estimated cost (calls x the cost Leonardo reports, see below).

## Sizes (the arithmetic every part must agree on)
- Padding P (the overlap: how far each cell's generation region reaches into its neighbours, which
  is where accepted neighbours' paint is pasted in). gpt-image-2: 150 map px, as today. Leonardo:
  set in **px of the image Leonardo is sent**, default 256 (the pad test's pad); map px = P x F x k.
  Grid tab control, set before Lay grid; passed as `overlap_buffer` (already a `write_grid` param,
  written per cell to `plan.csv` as `overlap_buffer_px`).
- Cell canvas C (w, h): largest cell + 2 x (padding in map px + margin 4), each edge rounded **up to
  a multiple of 16 x F x k** for Leonardo (D = 1/k), 16 for gpt-image-2. The rounding that counts is
  the one in `make_grid_plan.build_plan` (`up16`, the canvas Prepare uses); `_cell_canvas` is only
  the estimate for `auto_grid` before the map exists. Both call one shared rounding helper.
- Sent to Leonardo: C / (F x k). Whole numbers, multiples of 16 (Leonardo trims the input height to a
  multiple of 16; seen 2026-12-01).
- Returned by Leonardo: C / k. Must be exactly that.
- Leonardo limit (fits check): returned w x h <= **105,000,000 px**. No edge limit. Refused at Lay
  grid with the size and the cap in the message. gpt-image-2 keeps 3840 / 8,300,000.
- 07/02 (map 23250 x 12750), estimate (`_cell_canvas`) with P 256; the real canvas comes from
  `build_plan` and the tests call the functions:
  | F | D | Grid | Canvas | Sent | Returned |
  |---|---|---|---|---|---|
  | 6 | 1 | 3 x 2 = 6 | 10848 x 9504 | 1808 x 1584 | 10848 x 9504 (103.1 MP) |
  | 3 | 1 | 2 x 2 = 4 | 13200 x 7920 | 4400 x 2640 | 13200 x 7920 (104.5 MP) |
  | 6 | 1/2 | 1 x 2 = 2 | 26496 x 9600 | 2208 x 800 | 13248 x 4800 (63.6 MP) |

## Code changes (paths from the repo root)
1. `tools/painted_map_pipeline/world_levels/studio.py`
   - `fits_model(w, h)` -> `fits_model(w, h, model, detail)`; Leonardo: returned (C / k) w x h <=
     105,000,000. The Leonardo numbers (model name, factors, cap) are constants in `leonardo_api.py`
     beside the request code; studio imports them, no second copy.
   - `_cell_canvas(..., padding, multiple)`; `auto_grid(map_w, map_h, model, factor, detail, padding)`.
     The rounding is one helper shared with `make_grid_plan.build_plan`.
   - `scale_plan(..., width_tiles=None)`: when given, tiles_w is that and the world scale is derived;
     returns the same keys as now plus `cell_model`, and the grid for that model.
   - `scale(...)`: accepts `width_tiles` the same way; writes it into `studio.json` as now.
   - `write_grid(..., model, factor, detail, creativity, padding)`: Leonardo passes
     `overlap_buffer = padding x F x k` and `edge_multiple = 16 x F x k` to `write_plan`; fit check
     per model on the real canvas; writes them into `grid.json` with `send_size` and `return_size`.
   - `prepare()`: drop the gpt-image-2-only refusal; for Leonardo write the generation block:
     ```json
     "generation": {
       "provider": "leonardo", "api_version": "v2", "api_key_env": "LEONARDO_API_KEY",
       "base_url": "https://cloud.leonardo.ai/api/rest/v2",
       "upload_base_url": "https://cloud.leonardo.ai/api/rest/v1",
       "model": "aurora-upscaler-creative",
       "upscale_factor": 6, "detail_divisor": 1, "creativity": "low",
       "renderer": "warp", "single_image": true, "mask_edits": true,
       "poll_timeout_seconds": 1200
     }
     ```
     Canvas, scale, rendering and execution blocks as for gpt-image-2 (same warp renderer: the full
     canvas with the cell, accepted neighbours' padding pasted in, black outside).
   - `set_key()`: add `{"which": "leonardo"}`; reuse `read_clipboard` / `check_key` (`KEYS` gets a
     `leonardo` entry, no prefix); then check it with a free
     `GET https://cloud.leonardo.ai/api/rest/v1/me` (401 = not a key), set `LEONARDO_API_KEY` for the
     server's life, never echo it. The OpenAI branch stays as is.
   - `dispatch_studio`: pass the new body fields (`width_tiles`, `model`, `factor`, `detail`,
     `creativity`, `padding`) to scaleplan / scale / grid / prepare.
1a. `tools/painted_map_pipeline/world_levels/make_grid_plan.py`
   - `build_plan` / `write_plan` take `edge_multiple` (default `EDGE_MULTIPLE`, 16): `up16` rounds to
     it. Nothing else changes; the CLI keeps its gpt-image-2 check.
2. `tools/painted_map_pipeline/leonardo_api.py`
   - New `create_upscale_generation(image_id, width, height, factor, creativity, config) -> id`. The
     body that worked (2026-12-01, five calls):
     ```json
     {"model": "aurora-upscaler-creative", "public": false,
      "parameters": {"width": W, "height": H, "upscale_factor": F, "creativity": "low",
                     "guidances": {"image_reference": [{"image": {"id": "<upload id>", "type": "UPLOADED"}}]}}}
     ```
     W, H = the size sent. No prompt.
   - New `upscale_result_urls(generation)`: the result is in
     `generations_by_pk.generated_images[*].generated_image_variation_generics[*].url`. The plain
     `generated_images[*].url` (what `_extract_image_urls` returns) is the **uploaded input**, not the
     result. Wait with the existing `wait_for_generation`, given an optional `urls=` function
     (default `_extract_image_urls`; the upscaler passes `upscale_result_urls`): one wait loop, not
     a second one.
   - Download with `download_url` (plain urllib gets 403).
   - Record the cost with `_cost_usd(create_response)` in the attempt's `generation_result.json`.
   - Allowed factors 2, 3, 4, 6, 8 (5 was refused).
3. `tools/painted_map_pipeline/image_client.py`, `LeonardoImageClient.generate`
   - When `model == "aurora-upscaler-creative"`: its own branch at the top of `generate`, returning
     before the nano-banana / v1 code (their size and JPEG logic does not apply). Only
     `input_images[0]`, the job's input canvas, is used: a Retry also passes `previous_attempt.png`
     and others, which are not sent. The input image (canvas size C) is resized with
     LANCZOS to C / (F x k), saved as **PNG** (the tests uploaded PNG; do not use the JPEG
     re-encode the nano-banana path uses), uploaded with `upload_init_image`, upscaled, downloaded.
   - The return must be exactly C / k; otherwise raise `ImageClientError` naming both sizes.
     Then, if k > 1, enlarge with LANCZOS to C. The file written is always C.
   - Mask: ignored (the upscaler has none); ingest cuts to the generation mask as it does now.
   - Prompt: not sent. `generation_result.json` records `"prompt_sent": false`.
4. `tools/painted_map_pipeline/world_levels/generation_backend.py`
   - No change. `ImageClientBackend.generate` sets `config["width"], config["height"]` to the job's
     input size (C); the client divides, checks the returned size and always writes C.
5. `tools/painted_map_pipeline/world_levels/review_web.py` / `web/review.html` (Cells tab)
   - Generate and Retry run unchanged. For a Leonardo run, Retry is a new roll: the rejection note is
     still written to `rejection.txt` but not sent; the page says "prompt not used (Leonardo
     upscaler)" next to the prompt box.
   - Show the cost of each attempt when recorded.
6. Build (review page, Build map): after `assemble_world`, check the image is exactly `map_px` from
   the cell folder's `studio.json`; refuse with both sizes if not.
7. Unchanged and reused: ingest (`result_ingest.ingest_result`), Re-place, colour align
   (`colour_align.py`, `edge_colour.py`), padding paste and feather, seam blend (`seam_blend.py`,
   SDXL pass on the pod, optional), Accept, Build map, Add to menu, the warp renderer, `prepare_run`.

## Whole-map Flux upscale on the pod (from the handoff; built 2026-12-01, tests only, no pod run yet)
Source: `Downloads\open_models_test_2026-11-30\FLUX_JASPERAI_HANDOFF\` (README + 4 scripts, another
agent's, reviewed 2026-12-01, notes below). One process, always the same: an input picture is
stretched (Lanczos) to exactly the level's `map_px` (from Scale), then Flux.1-dev + jasperai Upscaler
ControlNet (strength 0.6, no prompt, 28 steps, guidance 3.5, seed 5227) redraws it in 1408 px tiles
overlapping by 256, blended by linear ramps. The input is the only parameter; its size sets the
stretch. Not cells: no grid, no Accept per piece; the result is the whole level map.

**Gate: the seams.** Tiles are drawn independently from noise and cross-faded. The first multi-tile
result (`upscale\TILE_CN_TEST\7_leo104_centre_x6_flux_s0.6.png`, 25 tiles) was not on disk at the
review. Nothing below is built until the user has judged its joins at 100 %. If they show: first a
wider overlap (512; tiles per axis `ceil((size - 1408) / 896) + 1`), then the seam pass
(`seam_blend.py`, SDXL inpaint) along the tile joins instead of cell padding. Neither is picked
before looking.

Flow (Grid tab, a second method beside "Cells"):
1. Cell folder (own folder, e.g. `_flux`), **Scale** and **Snap** as today: Scale fixes `map_px`, Snap
   gives the land's intended shape (`scale/landmass_polygon.json`).
2. **Input image**: the only parameter of the one process. Any picture of the level, picked from a
   list (the composed picture, the Leonardo whole-level upscale once made) or by path. Each entry shows
   its size, the stretch it gives, tiles and time before anything runs (07/02: composed 3648 x 2000,
   x6.37; Leonardo upscale 13824 x 7552, x1.68; 20 x 11 = 220 tiles, ~62 s a tile on an A40: ~3.8 h).
   Default: the composed picture.
   - Settings, under an "Advanced" fold; the defaults are the tested values and are marked "tested",
     anything else "untested": strength 0.6, steps 28, overlap 256 (or 512), seed fixed 5227 (or one
     per tile: seed + tile index).
   - **Leonardo whole-level upscale** (optional, separate from the Flux step): one call that makes one
     more picture to pick as the input image; creativity low (tested). It uses the built client path (`leonardo_api.upscale_image`, exact size check). Input size: the
     smallest allowed factor whose largest 105 MP input is not bigger than the composed; that input is
     the composed shrunk, aspect kept, edges multiples of 16 (07/02: x4, 3456 x 1888 -> 13824 x 7552,
     104.4 MP, $2.79). The aspect change of the shrink (0.4 %) cancels in the stretch to `map_px`.
     Written to `<folder>/flux/input_leonardo.png`.
3. **Pod**: the review page's connection code (`pod_upscale.target_from_line`, `SystemRemote`,
   `_PodSession`), shown on the Grid tab. It needs a pod deployed with public IP + TCP 22 (scp): the
   pod of the 2026-12-01 tests is proxy-only, so the next pod is deployed with them. The handoff's TTY
   base64 copy (`podio.py`) is not used (fine for inputs, tens of minutes for a full-map result). New `flux_upscale.py` shaped like
   `seam_blend.py`: CHECK / SETUP scripts from `setup_pod.sh`, ComfyUI pinned to one commit.
   Hugging Face token: "HF token from clipboard" on the page, sent once through `Remote.run` stdin
   (`bash -s`, no history) into a 600 file, deleted when the download finishes, never in a log or error.
3a. **Test tile** (before any full run): the user clicks a spot on the level picture; the pod runs
   one 1408 tile there, or a 2 x 2 area (one join each way), with the current input and settings,
   about a minute a tile. Shown at 100 % beside the plain stretch. Kept in `flux/tests/` with its
   settings. **Approve** marks those settings approved for this folder.
   - A full run whose settings differ from the last approved test tile asks first, naming the
     differences ("strength 0.7: no approved test tile").
4. **Run**: `tiles_run.py` moved into the repo as `flux_tiles_pod.py` (fixes below), started with
   `nohup` so it survives the page and SSH; the job name is the folder + a hash of input and settings,
   so a resume never reuses pieces of another input. The page polls the log (`TILE i/N`), shows
   tiles done and time left, and can stop the run.
   - **Live preview**: finished tiles (~5 MB each) are copied back during the run and shown stitched
     so far, shrunk, with a 100 % view on click, so a bad run is stopped early.
   - **Run record** `flux/run.json`: input file and its sha256, the Leonardo job id and cost when the
     input is the Leonardo upscale,
     every setting, seconds per tile, GPU (`nvidia-smi -L`), ComfyUI commit, start and end, tiles,
     result size, cut or not. The pod's run log is copied back beside it (`flux/pod_log.txt`). Each
     run adds one line to `PROCESS_level_studio.md`'s Log. Result copied back with scp (longer timeout: a
   full map is hundreds of MB), checked to be exactly `map_px`, else refused with both sizes.
5. **Cut to the shape** (decided by the user 2026-12-01): the result is cut to the shape the map was
   meant to have, the snapped landmass polygon, as the cell flow does: `masks.rasterize_polygon`
   (`map_px`, the polygon) then `land_fit.cut_to_mask` with the run's outside colour (black). The raw
   return is kept beside it (`flux/flux_raw.png`); nothing is resized.
6. **Result**: `<folder>/flux/flux_map.png` (cut, exactly `map_px`), then it is the level's map for
   Build / Add to menu (`assembled_world.png`); Add to menu unchanged.

Fixes when the scripts move into the repo (review 2026-12-01):
- `tiles_run.py`: no timeout on the ComfyUI history wait (a stuck queue waits forever); an error not
  flagged as `status_str == "error"` gives an empty outputs list and an IndexError; returned tile size
  not checked (must be 1408 x 1408); W or H under 1408 is not refused and then fails on a shape
  mismatch; one fixed `_tile_in.png` (two runs clash); resume by name only (stale pieces if the input
  or settings change under the same name); one seed for every tile (watch for a repeated pattern at the
  1152 px stride).
- `setup_pod.sh`: ComfyUI not pinned; no wait until ComfyUI answers; the token file stays in
  `/workspace` (a network volume keeps it after the pod stops).
- `podio.py`: `secret` types the token (base64) into an interactive `ssh -tt` shell: it lands in the
  pod's `~/.bash_history`. Paths unquoted; ssh exit codes ignored; `put` does not compare sizes; `get`
  prints FAIL but exits 0. Not used by the app (scp instead).
- `leonardo_max_upscale.py`: returned size only printed, not enforced; on its 3000 s timeout it fails
  with an IndexError; imports from another worktree. The app's client path replaces it.
- README checked against the files: Leonardo 104.4 MP $2.79 (`LEO_WHOLE_LEVEL_x4_104MP/leo_job.json`),
  98.5 MP $2.54 (`LEO_BIG_CHUNK_map_scale`), 263 MP $6.77 then FAILED (`LEO_WHOLE_LEVEL_x6`): hold.
  13824 x 7552 JPEG and test tiles 1408 x 1408: hold. Tile counts 220 / 60 and RAM ~6 GB: hold by
  arithmetic. Not checkable from the files: ~62 s a tile, times of the Leonardo calls, the user's
  approvals, the Tiled Diffusion stall.

Tests (no pod, no API): tile starts and ramps (flush last tile, overlap wider than 256), output exactly
W x H, refusal under 1408, resume key changes with input or settings, a fake `Remote` run from upload
to size check, the cut leaves black outside the polygon and the land untouched, the token never in
returned text or logs, the Leonardo upscale's input size rule (07/02 -> 3456 x 1888), the input list
(composed, Leonardo upscale when made, a picture by path), a test tile at a clicked spot
crops the right 1408 box of the stretched input, a full run with settings unlike the approved test
tile needs the confirm flag, `flux/run.json` holds every field above.

## Tests (no real API calls)
`Code\sprite_venv\Scripts\python.exe -m pytest tests/painted_map_pipeline/test_studio.py tests/painted_map_pipeline/test_review_web.py`
plus the new ones:
- Grid for Leonardo: `write_grid` on a 23250 x 12750 map at F6 D1, padding 256, gives a real canvas
  (from `build_plan`, not the estimate) whose C / 6 edges are whole multiples of 16 and whose
  overlap is 1536; a grid over 105,000,000 px returned is refused with both numbers; gpt-image-2
  still gives today's grid and canvas.
- Level size: width_tiles 155 gives 155 x 85 on 07/02; world scale 82.6 gives the same.
- Prepare writes the Leonardo generation block above; gpt-image-2 prepare is unchanged.
- Client with a fake `_request_json`: request body as above; the result URL taken from the variation
  generics, not the upload; a wrong returned size raises; D = 1/2 writes C.
- Build refuses an assembled image that is not `map_px`.

## First real run (with the user, paid)
1. 07/02, Grid tab: Leonardo, F 6, D 1, creativity low -> Lay grid -> Prepare. Check the shown sizes
   against the table.
2. Cell 1 at F 6 and again at F 3 (two calls). The user picks the factor.
3. Cell 2 (gets cell 1's padding): its join at 100 % is the real check of the pad test inside the app.

## Docs
`PROCESS_level_studio.md`: Method (the controls, sizes, key button), Known errors (as found), Log.

## Out of this
- Z-Image Tile and SDXL tile (dropped in the pod test). Flux.1 jasperai is in: "Whole-map Flux upscale
  on the pod" above.
- HYPIR (Upscale tab) is not used.

## Log
- 2026-12-01: plan written. Pad test: 2 calls, ~$1, files above.
- 2026-12-01: review. Leonardo cap is 105 MP, no edge limit (was 20 MP / 7584). Padding set in px
  sent (default 256, as the pad test), not the fixed 150 map px (25 px sent at F6). Canvas rounding
  moved to `build_plan`, where the real canvas is made. One wait loop, one copy of the limits.
- 2026-12-01: built. Change from the plan: `mask_edits: true` for Leonardo (no mask sent; off, the warp renderer refuses a cell whose polygon covers over 98% of its canvas; proven by test). Leonardo returns JPEG bytes: the client writes PNG. `prepare()` lost its `model` argument (the cell model comes from `grid.json`).
- 2026-12-01: Flux whole-map handoff reviewed; plan section added, gated on the 25-tile seams (result not on disk yet). Pod as a per-cell model (PLAN_cell_scaling_ui.md part 2) replaced by it.
- 2026-12-01: user: the Flux map is cut to the snapped landmass polygon (the intended shape), as the cells are.
- 2026-12-01: review of the Flux section (the agent that ran the tests): advanced knobs with tested defaults, test-tile button with approve, guard on unapproved settings, live preview, run record + pod log + a Log line per run, new pod needs public IP + TCP 22, Why updated.
- 2026-12-01: Flux whole-map built on the user's go (the seams gate not yet judged: the 25-tile result was
  still not on disk). `flux_tiles_pod.py` (pod), `flux_upscale.py` (sizes, settings, pod scripts, cut),
  `flux_run.py` (connection, token, Leonardo input, tests, approve, run, follow), studio routes
  `/api/studio/flux*`, Grid tab Method select + Flux panel. Changes from the plan:
  - Token: only in the environment of the install script sent on stdin to `bash -s` (no file on the pod
    at all), instead of a 600 file deleted after.
  - ComfyUI pin: `COMFY_COMMIT` empty (the tested commit is not known here); the commit used is recorded
    in each test and run. To pin: the test pod's `git -C /workspace/comfy rev-parse HEAD`.
  - Runs log: one line per full run in `generated/world_levels/flux_runs.md`, not in this repo's
    `PROCESS_level_studio.md` (the app must not edit tracked files).
  - A test tile is that tile of the full run's grid (same pod job folder), so an approved test tile's
    pieces are reused by the full run.
  - Control images cut per tile (`resize(box=...)`), never the whole stretch: within 2/255 of cutting
    a full stretch.
  - Blend: the handoff's `max(wsum, 1e-6)` darkened the outer corners of a test area (weight ~9e-7
    there); now 1e-12. A full run was not affected (weights sum to ~1).
  - One pod connection for the studio and the review page it opens (seam blend, Upscale).
  - The Grid tab remembers its method (`studio_state.json` `method`).
- 2026-12-01: user: one process, so no "route"; the input image is any picture (list or path) and the Leonardo whole-level upscale is a separate optional step that makes one more picture. Built: `flux_run.inputs`, settings.json `input`, creativity moved to the Leonardo step. `test_flux.py` 14 passed.
- 2026-12-01: the Grid tab is now tabs 3 Size and 4 Upscale, and Build moved into the studio: `PLAN_studio_tabs.md`.
