# Plan: enlarge the small map in steps, adding detail at each step (no per-level drawing)

Status: **plan, 2026-11-30, not started.** Your check first. Separate from `PLAN_joint_generation.md`.

## Why
Today (read 2026-11-30, `frostreach_frame_07_02/studio.json`): the latest split starts from sub-section 02 of
chunk 07, its accepted compose `generated/world_levels/frostreach_frame/subs/07/levels/02/composed/composed.png`
(3648 x 2000). Scale stretches it by a plain resize (`bootstrap_from_png.py`, bilinear) 6.37x to 23250 x 12750
(155 x 85 tiles of 150 px). That only blurs; gpt-image-2 then adds the detail cell by cell, and the seams come
from that.
Here the detail is added to the whole picture at once, in steps, so there is no per-cell drawing and no seam.

## How
- Each step: plain enlarge, then the model redraws the whole image lightly, in overlapping pieces blended
  together (Tiled Diffusion "MultiDiffusion"), so pieces agree and no seam forms.
- Steps for 07/02: 2x, 2x, ~1.59x to reach 23250 x 12750 exactly.
- Same prompt at every step; each step only adds the detail the next size needs.

## Tools (same as `PLAN_joint_generation.md`)
- ComfyUI on the pod; Tiled Diffusion add-on, DazzleNodes version, with **FLUX.2 [dev]** (fp8 files, as its
  examples). Its "recommended upscale recipe" workflow `hires-fix-tiled-refine.json` is exactly one such step.
- **FLUX.1 [dev]** with the original add-on only if FLUX.2 does not run or gives noise.
- **Leonardo** upscaler afterwards, as a paid comparison (our existing Leonardo API code). Its docs: max output
  20 MP, so steps 1-2 only on the test area; the last step (21.7 MP) does not fit.

## Test area
07/02 cells **05, 06, 07**: all accepted, side by side, two borders between them. (No 2 x 2 block of accepted
cells exists in 07/02: accepted are 01-07, 10, 11.)
- Full size: x 7595-15655, y 2558-5255 = 8060 x 2697 px of the 23250 x 12750 map.
- Start: the same area of `composed.png`: 1264 x 423 px, x 1192-2456, y 401-824 (stretch 6.373 across,
  6.375 down: 23250 / 3648, 12750 / 2000).
- Steps: 1264 -> 2528 -> 5056 -> 8060 px wide. Each padded to a multiple of 16, cut back after.
- Prompt: 07/02's `style_prompt` without "do not invent or remove structures, igloos, caves or the ship", the
  exact text in `PLAN_joint_generation.md` (same for both plans).
- To compare with: the accepted images of cells 05, 06, 07 (today's result, gpt-image-2).

## Runs
| Run | Model | Change per step | Note |
|---|---|---|---|
| U1 | FLUX.2 | 0.18 | docs: fine detail, structure locked |
| U2 | FLUX.2 | 0.3 | docs: more inventive |
| U3 | Leonardo upscaler | its creativity default | steps 1-2 only (20 MP cap) |
Pieces 1024 px, overlap 128 px, same seed. Every step's picture is kept, so you see where detail appears or
shapes drift.

## Steps
1. Cut the start area from `composed.png` (this PC).
2. Pod (you): 1 x H100 80 GB, >= 128 GB system memory, ~150 GB disk. Connect line + Hugging Face token.
3. Install ComfyUI, the DazzleNodes add-on, FLUX.2 [dev] fp8 (~15-20 min, once).
4. Run U1 and U2, all steps (estimate ~30-45 min each; the last step is most of it).
5. Stop the pod.
6. U3 through the Leonardo API (this PC).
7. Look: each run's final picture beside today's cells 05-07, borders at 100 %, plus the step-by-step
   pictures. You judge. Pictures and your verdict go in Tried below.

## If it works
The whole 07/02 picture the same way (last step is most of the time; estimate from step 4). Then its own plan
for the studio.

## New numbers (your ok)
Change per step 0.18 / 0.3 (add-on docs' ranges); pieces 1024 px, overlap 128 px; steps 2x, 2x, ~1.59x.

## Cost
1 x H100 ~$2.5-3 an hour, ~1.5-2 h (~$4-6). Leonardo: 2 upscales.

## Limits
- It only adds detail to what the small picture shows; it does not add game structures it does not have.
- Each step invents a little; shapes can drift over the steps. The step pictures show where.

## Tried and dropped
(none yet)
