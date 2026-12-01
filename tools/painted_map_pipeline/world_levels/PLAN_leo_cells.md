# Plan: Leonardo upscaler as a cell model in the level studio

Status: 2026-12-01, agreed with the user; not built. Branch `feat/leo-cells` (worktree
`C:\Users\Douglas\Pixel-Realm-leo-cells`), from `feat/level-studio-source`.
Read first: `PROCESS_level_studio.md` and `PLAN_level_studio_flow.md` (this folder), `GRID_PLAN_NOTES.md`.

## Why
- Today each cell of a level is redrawn by gpt-image-2 (Cells tab). The user wants Leonardo's
  **Pro Upscaler Creative** (`aurora-upscaler-creative`) as an alternative cell model: it adds real
  painted detail that our open-model upscale tests did not.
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
4. **Cols x Rows**: filled in as today with the fewest cells that fit the chosen model; editable.
   Lay grid refuses a grid that does not fit (as today).
5. Shown under the grid, before anything is spent: final size, cell canvas, size sent, size returned,
   number of calls, estimated cost (calls x the cost Leonardo reports, see below).

## Sizes (the arithmetic every part must agree on)
- Cell canvas C (w, h): as today, `_cell_canvas`: largest cell + 2 x (overlap 150 + margin 4), each
  edge rounded **up to a multiple of 16 x F x k** for Leonardo (D = 1/k), 16 for gpt-image-2.
- Sent to Leonardo: C / (F x k). Whole numbers, multiples of 16 (Leonardo trims the input height to a
  multiple of 16; seen 2026-12-01).
- Returned by Leonardo: C / k. Must be exactly that.
- Leonardo limits (fits check): returned w x h <= 20,000,000 px (documented cap; 19.96 MP worked),
  longest returned edge <= 7584 (largest that has worked: 7584 x 2544, x6). gpt-image-2 keeps
  3840 / 8,300,000 (`MODEL_MAX_EDGE`, `MODEL_MAX_PIXELS`).
- 07/02 (map 23250 x 12750), computed with the rules above:
  | F | D | Grid | Canvas | Sent | Returned |
  |---|---|---|---|---|---|
  | 6 | 1 | 9 x 2 = 18 | 2976 x 6720 | 496 x 1120 | 2976 x 6720 (20.00 MP) |
  | 3 | 1 | 9 x 2 = 18 | 2928 x 6720 | 976 x 2240 | 2928 x 6720 (19.68 MP) |
  | 6 | 1/2 | 5 x 1 = 5 | 4992 x 13248 | 416 x 1104 | 2496 x 6624 |
  F6/D1 is 1,280 px under the cap: use `<=` and keep it, or drop the cap to 19,900,000 and accept 20
  cells; the tests decide by calling the function, not by these numbers.
  The tie rule in `auto_grid` (fuller canvas wins) picks 9 x 2 over 6 x 3 (also 18 cells,
  4224 x 4608). Both fit; leave the rule.

## Code changes (paths from the repo root)
1. `tools/painted_map_pipeline/world_levels/studio.py`
   - `fits_model(w, h)` -> `fits_model(w, h, model)`; Leonardo limits as above, applied to C / k.
   - `_cell_canvas(..., multiple=16)`; `auto_grid(map_w, map_h, model, factor, detail)`.
   - `scale_plan(..., width_tiles=None)`: when given, tiles_w is that and the world scale is derived;
     returns the same keys as now plus `cell_model`, and the grid for that model.
   - `scale(...)`: accepts `width_tiles` the same way; writes it into `studio.json` as now.
   - `write_grid(..., model, factor, detail, creativity)`: fit check per model; writes them into
     `grid.json` with `send_size` and `return_size`.
   - `prepare()`: drop the gpt-image-2-only refusal; for Leonardo write the generation block:
     ```json
     "generation": {
       "provider": "leonardo", "api_version": "v2", "api_key_env": "LEONARDO_API_KEY",
       "base_url": "https://cloud.leonardo.ai/api/rest/v2",
       "upload_base_url": "https://cloud.leonardo.ai/api/rest/v1",
       "model": "aurora-upscaler-creative",
       "upscale_factor": 6, "detail_divisor": 1, "creativity": "low",
       "renderer": "warp", "single_image": true, "mask_edits": false,
       "poll_timeout_seconds": 1200
     }
     ```
     Canvas, scale, rendering and execution blocks as for gpt-image-2 (same warp renderer: the full
     canvas with the cell, accepted neighbours' padding pasted in, black outside).
   - `set_key()`: add `{"which": "leonardo"}`; read the clipboard, check it with a free
     `GET https://cloud.leonardo.ai/api/rest/v1/me` (401 = not a key), set `LEONARDO_API_KEY` for the
     server's life, never echo it. The OpenAI branch stays as is.
   - `dispatch_studio`: pass the new body fields (`width_tiles`, `model`, `factor`, `detail`,
     `creativity`) to scaleplan / scale / grid / prepare.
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
     result. Poll `GET /v1/generations/{id}` every 5 s until a variation URL appears (timeout from
     config).
   - Download with `download_url` (plain urllib gets 403).
   - Record the cost with `_cost_usd(create_response)` in the attempt's `generation_result.json`.
   - Allowed factors 2, 3, 4, 6, 8 (5 was refused).
3. `tools/painted_map_pipeline/image_client.py`, `LeonardoImageClient.generate`
   - When `model == "aurora-upscaler-creative"`: the input image (canvas size C) is resized with
     LANCZOS to C / (F x k), saved as **PNG** (the tests uploaded PNG; do not use the JPEG
     re-encode the nano-banana path uses), uploaded with `upload_init_image`, upscaled, downloaded.
   - The return must be exactly C / k; otherwise raise `ImageClientError` naming both sizes.
     Then, if k > 1, enlarge with LANCZOS to C. The file written is always C.
   - Mask: ignored (the upscaler has none); ingest cuts to the generation mask as it does now.
   - Prompt: not sent. `generation_result.json` records `"prompt_sent": false`.
4. `tools/painted_map_pipeline/world_levels/generation_backend.py`
   - `ImageClientBackend.generate` sets `config["width"], config["height"]` to the job's input size
     (C). Keep; the client divides. Make `size_mismatch` an error for Leonardo runs (today it is only
     recorded).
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

## Tests (no real API calls)
`Code\sprite_venv\Scripts\python.exe -m pytest tests/painted_map_pipeline/test_studio.py tests/painted_map_pipeline/test_review_web.py`
plus the new ones:
- Grid for Leonardo: 07/02's map 23250 x 12750 at F6 D1 gives a canvas whose C / 6 edges are whole
  multiples of 16 and whose returned size fits the limits; gpt-image-2 still gives today's grid.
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
- Open-model upscaling (Flux.1 jasperai, Z-Image Tile, SDXL tile) is a separate pod test, not here.
- HYPIR (Upscale tab) is not used.

## Log
- 2026-12-01: plan written. Pad test: 2 calls, ~$1, files above.
