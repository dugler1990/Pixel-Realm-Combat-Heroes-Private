# Plan: draw the whole map in one denoising run (no seams to repair)

Status: **plan, 2026-11-30, not started.** Your check first. Shares the pod session with `PLAN_open_models.md` step 1.

## Why seams exist today
- Each level is a separate gpt-image-2 call. The next level only sees finished padding pixels and has to guess
  the join. It also moves and redraws them (`PROCESS_world_levels.md` Known errors: model drift).
- Every fix after that point repairs a seam that already exists: offset drag, colour align, seam blend
  (`PLAN_seam_blend.md`).
- An API returns finished images only, so this cannot be fixed there (Leonardo, gpt-image-2).

## The method (MultiDiffusion / tiled diffusion, open model on the pod)
- One latent for the whole map: `background.png` (18150 x 9900, the 5x render), encoded, noised to strength S
  (img2img, as today's soft-upscale input).
- At every denoising step: run the model on every tile (1024 px, overlapping), average the predictions in the
  overlaps (feathered weights), then take one step on the whole latent. Neighbouring tiles agree at every step,
  so no seam is ever formed.
- VAE encode and decode are tiled with overlap (otherwise the decode leaves lines).
- Card memory = one tile batch. Time = tiles x steps.
- Redo one level later: the same run over its area plus a margin, with the surrounding accepted art put back
  into the latent at every step at that step's noise level (RePaint). New art grows into the old art; the
  locked pixels are pasted back exactly at the end.
- Cells stay what you review, accept and run SAM on. They stop being what the model draws.
- The init is the composed map, so the layout is fixed. This avoids MultiDiffusion's usual failure (repeated
  objects in plain text-to-image).

## Work
### 1. Experiment (2 x H100 pod, same session as open models step 1, ~2 h)
- Area: 2 x 2 accepted levels of frostreach_frame_07_02 with their joins, cut from the map at its own scale
  (no shrinking or enlarging).
- Pod script `joint_pod.py <job>`: own venv, install marker, ends JOINT_OK / JOINT_FAILED (as `seam_pod.py`).
  Uses the review page's pod connection (`pod_upscale.Remote`).
- Models: SDXL base (+ Mapcraft SDXL LoRA), FLUX.1 [dev] (+ Mapcraft Flux v2). Both run in diffusers with a
  custom loop. The edit models (Qwen-Image, FLUX.2 references) take more work to tile; only if one of these wins.
- Settings grid (your ok): strength 0.4 / 0.6 / 0.8; tile 1024, overlap 256; with and without ControlNet Tile
  (keeps the shapes); prompt = the level prompt's land description.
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
- MultiDiffusion, tiled diffusion, RePaint: not in any notes (searched the pipeline's `.md` files 2026-11-30).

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
