# Plan: draw the whole map in one run, so there are no seams

Status: **plan, 2026-11-30, not started.** Your check first.

## The idea
Today each level is drawn on its own, then joined to its neighbours (padding, colour align, blend).
Here the model draws the whole map in one run: it works on all the overlapping pieces together and blends
them at every step, so neighbours always agree and no seam forms.

## Tools (all free, run on the pod)
- **ComfyUI**: a free program that runs image models; each step is a box you wire up. Run from a script on
  the pod.
- **Tiled Diffusion** add-on, mode "MultiDiffusion" (draws all pieces together), two versions:
  - with **FLUX.2 [dev]**: the DazzleNodes version (github.com/DazzleNodes/Dazzle-ComfyUI-TiledDiffusion,
    Oct 2026). Full model, not the compressed GGUF one (open noise report #4 is on GGUF).
  - with **FLUX.1 [dev]**: the original (github.com/shiimizu/ComfyUI-TiledDiffusion, Mar 2025).
- Both models' downloads need a Hugging Face token whose account has accepted their licences (non-commercial).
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
1. **Pod** (you): 1 x H100 80 GB, PyTorch image, ~250 GB disk (both models). Paste the Connect line, and your Hugging Face
   token from the clipboard.
2. **Install FLUX.2 first** (~15 min, once): ComfyUI, the DazzleNodes add-on, FLUX.2 [dev].
3. **Run FLUX.2** on the test area, at three settings of how much the model may change the input
   (0.4 / 0.55 / 0.7). Pieces 1024 px, overlapping 256 px. Same seed. ~5-10 min a run (estimate).
   FLUX.1 (original add-on) only if FLUX.2 does not run or gives noise.
4. **Stop the pod.**
5. **Look**: each result beside today's map of the same area (`assembled_world.png`), borders at 100 %.
   You judge. Pictures and your verdict go in Tried below.

## If it passes
- Whole Bitter Floe map in one run (~1 h estimate, measured in step 4). Then you look.
- Into the studio: its own plan, written after you have seen the whole map.

## If it fails
- Seams still visible, or shapes lost at every setting: stop, log why here, and keep today's pipeline.

## New numbers (your ok)
Change setting 0.4 / 0.55 / 0.7; pieces 1024 px, overlap 256 px. Test values only.

## Cost
1 x H100 ~$2.5-3 an hour, ~1.5-2 h for steps 2-3. No API cost.

## Your calls
- OK this plan and the numbers.
- Start the pod, have the Hugging Face token ready.

## Research behind it (2026-11-30)
- Drawing pieces together and blending at every step is the known way to get no seams (MultiDiffusion, 2023).
- Common upscale tools (Ultimate SD Upscale) and paid upscalers draw pieces one after another and fix seams
  afterwards, the same kind of approach as today's pipeline.
- No paid service does this for a 275 MP map while keeping accepted areas as they are.
- FLUX.2 is only supported by the DazzleNodes version (5 stars, one open noise report on GGUF).

## Tried and dropped
(none yet)
