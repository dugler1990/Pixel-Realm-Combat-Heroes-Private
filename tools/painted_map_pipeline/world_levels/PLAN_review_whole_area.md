# Plan: review page: "whole area" toggle (the level inside the picture it was cut from)

Status: 2026-12-04, reworked after the user's look: ticking no longer zooms (the level stays in place, see-through over the map); "Fit whole area" button zooms out. Lines below that say the view zooms out or the level is solid are the first build.
Branch `feat/review-whole-area` (worktree `C:\Users\Douglas\Pixel-Realm-review-whole-area`).
Changed from the plan: the division lines are drawn by the page from the outlines in the level
info (crisp at any zoom), not served as an `area_lines` PNG. Same colours and widths.
Read first: `PROCESS_level_review_page.md`.

## Why
The review page shows a generated level alone on black. Nothing shows it inside the picture it
was cut from, so its shape cannot be compared with the hole it must fill or with its neighbours.
Seen on `frostreach_frame` 07/01 (2026-12-03): the model painted over the empty space around the
level, and the page gave no way to look at the result against area 07.

## What you get
One tick box on the review page, "whole area", in the Result view.
- On: the whole picture the levels were cut from sits behind the generated level, with the
  division lines of every level drawn on it. The generated level is shown cut to its shape, in
  its place. The view zooms out to the whole area.
- Off: the page as it is today.
- Hold O while it is on: the generated level disappears, the raw area shows through. Let go: back.

"The whole picture" is the run's own source map, so the same box works at each step:

| Run | Behind the level |
|---|---|
| A split (e.g. `frostreach_frame/subs/07`) | The area's art (07: `levels/07/accepted/image.png`, 3072x2304), divided into its regions |
| A cell run | The level's map, divided into its cells |
| A world run | The world map, divided into its 25 areas |

## What exists and is reused
- The page is a Leaflet map in canvas pixels; every picture is an image layer with bounds
  (`review.html` `drawLayers`). A layer may be larger than the canvas.
- The source map: `world_map` in the run's `config.resolved.json`.
- Where the level sits in it: `transform` in the level's `manifest.json` (`scale`,
  `scaled_crop_origin`, `canvas_offset`).
- The division: the run's plan, read with `load_level_plan` (each level's `core_polygon`).
- Drawing polygons on a picture: as `package_builder._draw_locator`.
- A drawn, cached overlay served as PNG: as `review_web.original_lines_png`.
- The level's shape in canvas pixels: the job's `canvas/generation_mask.png`.
- Hold O and its button: `showOriginal` in `review.html`.

No new page, no new server, no generation change, no API call.

## Changes

### 1. Server (`review_web.py`)
Three pictures, added to the image kinds the page may ask for:
- `area`: the run's `world_map` file, served as it is.
- `area_lines`: a see-through PNG the size of `world_map`: every level's `core_polygon` outlined
  in white, 2 px; this level's in yellow (255, 225, 0), 4 px; each level's id at its middle.
  Cached per plan file time and level.
- `piece`: the placed image (`result`) with `canvas/generation_mask.png` as its alpha. Cached
  per file time.

One field in the level's info: `area: {x, y, width, height}`, the source map's place in canvas
pixels, or null when the manifest has no `transform` (the box is then disabled).
- `x = canvas_offset.x - scaled_crop_origin.x`, `y` the same; `width, height = world_map size x scale`.
- 07/01, worked out from its manifest: x -1739, y -2708, 7948x5961. Cross-check: Region 1's crop
  starts at (674, 1282) in the area's art, which lands on canvas (5, 609), its `canvas_offset`.

### 2. Page (`review.html`)
- Tick box `whole area` beside "original's lines". Enabled in the Result view when `area` is not null.
- On: layers, bottom to top: `area`, `piece` (in place of `result`), `area_lines`. Fit the view
  to the area's bounds. Off: today's layers, fit to the canvas.
- Hold O while on: `piece` opacity 0. Hold O while off: unchanged.
- Not remembered between visits.

### 3. Docs
`PROCESS_level_review_page.md`: one Method line, one Log line with the checks' numbers.

## Not in this plan
- The studio's Compose tab (only the review page gets the box).
- The step above: the world map behind an area while reviewing one of its levels.
- The Align, Tests, Upscale and Blend views.
- Any measurement or pass / fail of the fit: this is for looking.

## Checks
1. Tests in `tests/painted_map_pipeline/test_review_web.py`, on the existing fake run:
   - `area` in the info equals the numbers worked out from the fixture's manifest.
   - `area_lines` is the size of the source map; opaque on a polygon edge, clear far from any.
   - `piece` alpha equals the mask.
   - The existing tests in `test_review_web.py` and `test_studio.py` still pass (count reported).
2. Real data, no API call: `frostreach_frame/subs/07`, level 01, Result view, box on, headless
   Edge screenshot. Reported with it: the share of the piece's visible pixels that fall inside
   Region 1's yellow outline (expected: all of them, the piece is cut to that shape), and
   whether the outline meets Regions 2 and 3 with no gap, by eye.
3. The user looks at it in the browser.

## Size
Estimate, not measured: about 40 lines in `review_web.py`, 20 in `review.html`, 40 of tests.

## Open
- Result view only. Say if the Align view needs it too.
