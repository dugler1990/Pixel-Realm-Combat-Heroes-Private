# Plan: Grid tab controls for how cells are scaled (calls vs stretch, pod upscaler)

Status: 2026-12-01, draft for the user; not agreed, not built. Branch `feat/leo-cells`.
Builds on `PLAN_leo_cells.md` (built). Read first: that plan, `PROCESS_level_studio.md`.

## Why
- Today the Grid tab has Factor, Detail and Padding as separate boxes and one line of sizes. It does
  not show the choice that matters: **how many generations against how much plain stretch after**.
- Wanted: pick the stretch, see at once what it gives (calls, sizes, overlap); pick the pod upscaler
  (Flux.1-dev + jasperai upscaler, in test) as a third cell model if its test passes.

## 1. Stretch control with a live choices table
- Rename the Leonardo boxes: Factor -> **Leonardo scale (x)**; Detail -> **Stretch after (x)**: 1, 1.5,
  2, 3, 4 (today 1, 2, 3, 4 as 1/k; 1.5 added); Padding -> **Overlap (px sent)**, with its map px and
  game tiles beside it (256 at x6 = 1536 map px = 10.2 tiles of 150 px).
- Sizes with stretch s: canvas C edges rounded up to 16 x F x s (whole for s = 1.5: 24 x F); sent
  C / (F x s); returned C / s (exact, checked as now); enlarged to C. Map overlap = overlap px x F x s.
- Under the boxes, a table, one row per stretch, computed by the server for the current level and
  scale (no call made): calls | stretch after | cell canvas | sent | returned (MP of 105) | overlap.
  Click a row = set the boxes. The row in use is marked. 07/02, x6, overlap 256 (estimates):
  | Stretch | Calls | Canvas | Sent | Returned |
  |---|---|---|---|---|
  | 1 | 6 (3 x 2) | 10848 x 9504 | 1808 x 1584 | 103 MP |
  | 1.5 | 3 (3 x 1) | 12384 x 17424 | 1376 x 1936 | 96 MP |
  | 2 | 2 (1 x 2) | 29568 x 12672 | 2464 x 1056 | 94 MP |
  | 3 | 1 | 32544 x 22176 | 1808 x 1232 | 80 MP |
- Fix the estimate: `_cell_canvas` does not clip the overlap at the map's edge, so 1-cell rows above
  show canvases larger than the map (32544 > 23250). Clip as `build_plan` does, so the table shows
  what Lay grid will make.
- gpt-image-2 gets the same table with its one row (stretch 1) so both models read the same way.

## 2. Pod upscaler as a cell model (only if `TILE_CN_TEST` passes)
- Gate: the user's pass on `Downloads\open_models_test_2026-11-30\PLAN_tile_controlnet_test.md`
  setup 1 (Flux.1-dev + jasperai Flux.1-dev Upscaler ControlNet). No pass: this part is dropped.
- Cell model **Pod upscaler**: same sizes as Leonardo (sent C / (F x s), returned C / s, enlarged to
  C), no 105 MP cap; the scale is any whole factor; edges multiples of 16 (Flux latent).
- Runs on the pod already used by the review page (Upscale box: RunPod SSH line, `_PodSession`,
  `SystemRemote`; seam blend runs there too). New image client provider `pod`: upload the shrunk
  canvas, run the test's ComfyUI workflow with the passing settings (strength, steps, guidance,
  seed from the test), tiled inside the model for big cells, download. Settings saved in `grid.json`
  and the generation block as for Leonardo.
- Needs: the pod up and connected (the page says so before Generate), the Hugging Face token for
  Flux.1-dev (gated).

## 3. Other controls that help
- **Grid preview before Scale**: the composed picture with the proposed cells drawn on it, redrawn as
  the boxes change (client-side, from the table's cols x rows and the map size). Today the grid is
  only seen after Scale + Snap + Lay grid.
- **Folder guard**: Lay grid on a folder whose run has accepted cells asks first, naming the count and
  the model ("frostreach_frame_07_02 has 9 accepted gpt-image-2 cells; overwrite its grid?"). When the
  cell model is not the folder's, the folder box suggests default + `_leo` / `_pod`.
- **Compare**: on the review page, the same map area from another run of the level (e.g. the gpt-image-2
  run beside the Leonardo run) at 100 %, picked from a list of that level's folders.
- **One line of plain words** above the table: "6 Leonardo calls, no stretch, final 23250 x 12750".

## Tests (no API or pod call)
- Table rows for 07/02 match `auto_grid` per stretch; clipped canvases never exceed the map + rounding.
- s = 1.5: canvas multiple of 24 x F; sent whole multiples of 16; returned C / 1.5 exact; file is C.
- Pod client with a fake remote: sent size, workflow settings, returned size checked, file is C.
- Folder guard: Lay grid on a run with accepted cells needs the confirm flag.

## Out of this
- The pod test itself (`TILE_CN_TEST`), Leonardo's first real run (`PLAN_leo_cells.md`).

## Log
- 2026-12-01: draft written after the first look at the Grid tab.
