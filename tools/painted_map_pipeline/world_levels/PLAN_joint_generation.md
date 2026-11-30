# Plan: draw the whole map in one denoising run (no seams to repair)

Status: **plan, 2026-11-30, not started.** Your check first. Shares the pod session with `PLAN_open_models.md` step 1.

## Why seams exist today
- Each level is a separate gpt-image-2 call. The next level only sees finished padding pixels and has to guess
  the join. It also moves and redraws them (`PROCESS_world_levels.md` Known errors: model drift).
- Every fix after that point repairs a seam that already exists: offset drag, colour align, seam blend
  (`PLAN_seam_blend.md`).
- An API returns finished images only, so this cannot be fixed there (Leonardo, gpt-image-2).

## What this task is, in the field's terms
A small painted map made 5x larger with new detail is a **creative upscale**: img2img over the 5x render, done
in tiles that are denoised together. This is the standard way, and both of the following do it:
- **Services** (closed): Magnific, Leonardo Universal / Pro Upscaler, Topaz Generative. Limits: size (Leonardo
  Pro up to ~105 MP is claimed, our map is 180 MP; Topaz ~16-22K a side), no locked areas, little control.
- **Open, standard stack** (what this plan uses, not hand-written): ComfyUI +
  [ComfyUI-TiledDiffusion](https://github.com/shiimizu/ComfyUI-TiledDiffusion) (MultiDiffusion / Mixture of
  Diffusers, tiled VAE, ControlNet, img2img, SDXL / SD3 / FLUX) + ControlNet Tile (xinsir SDXL; FLUX Union/Tile).
  FLUX.2: the [DazzleNodes fork](https://github.com/DazzleNodes/Dazzle-ComfyUI-TiledDiffusion).
  Licence: the tiling code is CC BY-NC-SA (fine while there is no commercial use).

## The method
- Init: `background.png` (18150 x 9900, the 5x render), denoise S (img2img, as today's soft-upscale input).
- At every step, every tile (1024 px, overlapping) is denoised and the overlaps are averaged, so the tiles agree
  and no seam forms. Tiled VAE encode and decode.
- ControlNet Tile on the same picture keeps the shapes (today's offset / IoU problem).
- Run headless: ComfyUI on the pod, the workflow saved as API JSON in the repo, sent by a small client
  (`pod_upscale.Remote`). No custom sampler code.
- Redo one level later: the same workflow over its area plus a margin, inpainting with a mask and the
  surrounding accepted art as the init. Locked pixels are pasted back exactly at the end.
- Cells stay what you review, accept and run SAM on. They stop being what the model draws.
- The init is the composed map, so the layout is fixed. This avoids MultiDiffusion's usual failure (repeated
  objects in plain text-to-image).

## Work
### 1. Experiment (2 x H100 pod, same session as open models step 1, ~2 h)
- Area: 2 x 2 accepted levels of frostreach_frame_07_02 with their joins, cut from the map at its own scale
  (no shrinking or enlarging).
- Pod: ComfyUI + TiledDiffusion + ControlNet Tile installed once (install marker, as `seam_pod.py`). First a
  check that the stack runs: the node's own seam test (overlap 0, denoise 1 shows seams; overlap 256 removes
  them).
- Models: SDXL base (+ Mapcraft SDXL LoRA) with xinsir ControlNet Tile; FLUX.1 [dev] (+ Mapcraft Flux v2) with
  a FLUX Tile ControlNet. FLUX.2 [dev] via the DazzleNodes fork if FLUX.1 is close.
- Service baseline: Leonardo Universal Upscaler on the same area through our existing Leonardo API code
  (creativity 1-10, so it is a fair comparison at the same detail).
- Settings grid (your ok): denoise 0.4 / 0.6 / 0.8; tile 1024, overlap 256; ControlNet Tile on / off;
  prompt = the level prompt's land description.
- Compare against the accepted gpt-image-2 levels on the same area, with existing measures only:

  | Measure | How | Pass |
  |---|---|---|
  | Seam | Lab step across each old cell join, 1 px each side, against the same step inside a cell | join step = in-cell step (none visible) |
  | Shape | footprint IoU against `dense_template.png` | >= the accepted levels' |
  | Colour | `colour_reference.score` against the original | <= the accepted levels' |
  | Detail | Laplacian variance inside the land | close to the accepted levels' |
  | Eye | side by side, joins at 100 % | yours |

- Results go in this file's Tried. Stop pod.
- If no setting passes the seam and the eye: stop, tell you, log why.

### 2. Whole map (only if 1 passes)
- 07/02 whole map, the winner's settings, in one run. Rough time: SDXL ~15-30 min, FLUX.1 ~1-1.5 h on one H100
  (estimate, measured in step 1).
- Then one level redone with locked surroundings (RePaint), to check no seam appears there either.

### 3. Into the studio (own plan once 2 passes)
- Orchestrate: "joint" run mode beside per-level gpt-image-2. Its output is cut to the levels and goes into the
  review page as attempts. Padding, colour align and seam blend are skipped for these.
- Review page: Regenerate on a joint level = the locked-surroundings run.

## New numbers (your ok)
Strength 0.4 / 0.6 / 0.8, tile 1024, overlap 256, VAE tile overlap 64 latent px. Test values, not defaults.

## Costs
2 x H100 ~$5-6 an hour. Step 1 runs inside open models step 1 (+~1-2 h). No API cost after that.

## What differs from what was tried
- Shrink and enlarge again: dropped before. Not done here; drawn at game scale.
- SDXL seam pass (`PLAN_seam_blend.md`): repaints a band after the seam exists, and the band goes softer
  (detail 23 -> 17). Here the seam never forms; nothing is repainted afterwards.
- Per-level open-model bake-off (`PLAN_open_models.md`): same models, one level at a time, so it keeps the
  padding problem. This plan changes the method, not the model.
- MultiDiffusion, tiled diffusion, ControlNet Tile, creative upscalers: not in any notes (searched the pipeline's
  `.md` files 2026-11-30).
- Research 2026-11-30: no hosted service for seamless game-map generation at this size. Closest: creative
  upscalers (size caps above); research only (Wargaming "Smart Brush" chunk blending, arXiv 2503.19793;
  InfiniteDiffusion terrain, arXiv 2512.08309).

## Limits
- Open models draw less well than gpt-image-2 per tile. The bake-off shows how much less; a LoRA trained on
  accepted levels is the fix (open models, Next).
- One prompt for the whole run: different lands (ice / desert) may need a prompt per region (`plan.csv`
  `region`). Only added if step 1 shows the need.

## Your calls
- OK the plan and the settings grid.
- Start the pod (2 x H100, as open models step 1).

## Tried and dropped
(none yet)
