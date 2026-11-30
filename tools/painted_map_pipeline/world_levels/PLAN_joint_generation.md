# Plan: draw the whole map in one run, so there are no seams

Status: **plan, 2026-11-30, not started.** Your check first.

## The idea
Today each level is drawn on its own, then joined to its neighbours (padding, colour align, blend).
Here the model draws the whole map in one run: it works on all the overlapping pieces together and blends
them at every step, so neighbours always agree and no seam forms.

## Tools (all free, run on the pod)
- **ComfyUI**: runs the model.
- **Tiled Diffusion** add-on (github.com/shiimizu/ComfyUI-TiledDiffusion), mode "MultiDiffusion": the
  draw-all-pieces-together part. Last updated March 2025.
- **FLUX.1 [dev]** (Aug 2024): the model. Its download needs a Hugging Face token whose account has accepted
  its licence (non-commercial).
- ComfyUI's own "tiled" encode and decode nodes, not the add-on's: the add-on's ones have open crash reports
  (#71, #75).

## Test area
Bitter Floe (`generated/world_levels/bitter_floe_7x6`), levels **09, 10, 15, 16**: all accepted, one 2 x 2
block with four inner borders.
- Input: the same area of the source map `levels/Frostreach/bitter_floe_07/background_snapped.png`
  (x 9476-16207, y 3347-7159: 6731 x 3812 px), at game size. No shrinking or enlarging.
- To compare with: the same area of `assembled_world.png` (today's result, 22473 x 12258).
- Prompt: the run's `style_prompt` as it is.

## Steps
1. **Pod** (you): 1 x H100 80 GB, PyTorch image, ~150 GB disk. Paste the Connect line, and your Hugging Face
   token from the clipboard.
2. **Install** (~15 min, once): ComfyUI, the add-on, FLUX.1 [dev]. Install marker as the Blend tab's.
3. **Check the tool works** (~5 min): one run with no overlap between pieces must show seams, and one with
   overlap must not. If it errors on the newest ComfyUI: the ComfyUI release from spring 2025, which the
   add-on was built against.
4. **Test runs** (~5-10 min each, estimate): the test area at three settings of how much the model may change
   the input: 0.4 / 0.55 / 0.7. Pieces 1024 px, overlapping 256 px. Same seed.
5. **Stop the pod.**
6. **Compare** (this PC), each run against today's result on the same area:

   | What | How | Pass |
   |---|---|---|
   | Seams | colour jump across the four old borders, against the jump inside a level | no bigger than inside |
   | Shapes kept | land outline against the source map (the existing IoU check) | at least as good as today |
   | Detail | sharpness inside the land (Laplacian variance, as `GRID_PLAN_NOTES.md`) | close to today |
   | Your eye | side by side, borders at 100 % | yours |

   One sheet side by side. Numbers and pictures go in Tried below.

## If it passes
- Whole Bitter Floe map in one run (~1 h estimate, measured in step 4). Then you look.
- Into the studio: its own plan, written after you have seen the whole map.

## If it fails
- Seams still visible, or shapes lost at every setting: stop, log why here, and keep today's pipeline.

## New numbers (your ok)
Change setting 0.4 / 0.55 / 0.7; pieces 1024 px, overlap 256 px. Test values only.

## Cost
1 x H100 ~$2.5-3 an hour, ~1 h for steps 2-4. No API cost.

## Your calls
- OK this plan and the numbers.
- Start the pod, have the Hugging Face token ready.

## Research behind it (2026-11-30)
- Drawing pieces together and blending at every step is the known way to get no seams (MultiDiffusion, 2023).
- Common upscale tools (Ultimate SD Upscale) and paid upscalers draw pieces one after another and fix seams
  afterwards, the same kind of approach as today's pipeline.
- No paid service does this for a 275 MP map while keeping accepted areas as they are.
- Newer models (FLUX.2, Qwen-Image) only have a small fork of the add-on (DazzleNodes, 5 stars, open noise
  report). Not used here.

## Tried and dropped
(none yet)
