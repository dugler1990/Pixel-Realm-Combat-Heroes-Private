# Plan: enlarge the small map in steps, adding detail at each step (no per-level drawing)

Status: **plan, 2026-11-30, not started.** Your check first. Separate from `PLAN_joint_generation.md`.

## Why
Today (read 2026-11-30): Bitter Floe's map is chunk 07's accepted image (`generated/world_levels/frostreach_frame/
levels/07/accepted/image.png`; its area 1715 x 865 in a 3072 x 2304 canvas, manifest `transform`), stretched by a
plain resize (`bootstrap_from_png.py`, bilinear) ~13x to 22473 x 12258. That only blurs; gpt-image-2 then adds
the detail level by level, and the seams come from that.
Here the detail is added to the whole map at once, in steps, so there is no per-level drawing and no seam.

## How
- Each step: plain 2x enlarge, then the model redraws the whole image lightly, in overlapping pieces blended
  together (Tiled Diffusion "MultiDiffusion"), so pieces agree and no seam forms.
- Steps for Bitter Floe: 2x, 2x, 2x, then ~1.64x to reach 22473 x 12258 exactly.
- Same input, prompt and look at every step; each step only adds the detail the next size needs.

## Tools (same as `PLAN_joint_generation.md`)
- ComfyUI on the pod; Tiled Diffusion add-on, DazzleNodes version, with **FLUX.2 [dev]** (fp8 files, as its
  examples). Its "recommended upscale recipe" workflow `hires-fix-tiled-refine.json` is exactly one such step.
- **FLUX.1 [dev]** with the original add-on only if FLUX.2 does not run or gives noise.
- **Leonardo** upscaler afterwards, as a paid comparison (our existing Leonardo API code). Its docs: max output
  20 MP, so only up to the third step on the test area (4112 x 2328); the last step (25.7 MP) does not fit.

## Test area
Bitter Floe levels 09, 10, 15, 16 (as the other plan): at full size 6731 x 3812 (x 9476-16207, y 3347-7159).
- Start: the same area in chunk 07's image, ~514 x 291 px (exact box from the manifest transform).
- Steps: ~514 -> 1028 -> 2056 -> 4112 -> 6731 px wide. Each padded to a multiple of 16, cut back after.
- Prompt: the run's `style_prompt` (style words only).
- To compare with: the same area of `assembled_world.png` (today's result).

## Runs
| Run | Model | Change per step | Note |
|---|---|---|---|
| U1 | FLUX.2 | 0.18 | docs: fine detail, structure locked |
| U2 | FLUX.2 | 0.3 | docs: more inventive |
| U3 | Leonardo upscaler | its creativity default | steps 1-3 only (20 MP cap) |
Pieces 1024 px, overlap 128 px, same seed. Every step's picture is kept, so you see where detail appears or
shapes drift.

## Steps
1. Cut the start area from chunk 07's image (this PC).
2. Pod (you): 1 x H100 80 GB, >= 128 GB system memory, ~150 GB disk. Connect line + Hugging Face token.
3. Install ComfyUI, the DazzleNodes add-on, FLUX.2 [dev] fp8 (~15-20 min, once).
4. Run U1 and U2, all steps (estimate ~30-45 min each: the small steps are quick, the last one is most of it).
5. Stop the pod.
6. U3 through the Leonardo API (this PC).
7. Look: each run's final picture beside today's map of the same area, borders at 100 %, plus the step-by-step
   pictures. You judge. Pictures and your verdict go in Tried below.

## If it works
Whole Bitter Floe map the same way (last step is most of the time; estimate from step 4). Then its own plan for
the studio.

## New numbers (your ok)
Change per step 0.18 / 0.3 (add-on docs' ranges); pieces 1024 px, overlap 128 px; steps 2x, 2x, 2x, ~1.64x.

## Cost
1 x H100 ~$2.5-3 an hour, ~1.5-2 h (~$4-6). Leonardo: per its token prices, 3 upscales x 2 runs at most.

## Limits
- It only adds detail to what the small map shows; it does not add game structures the map does not have.
- Each step invents a little; shapes can drift over 4 steps. The step pictures show where.

## Tried and dropped
(none yet)
