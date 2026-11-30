# Plan: draw the whole map in one run, so there are no seams

Status: **plan, 2026-11-30, not started.** Your check first. Review points (pasted 2026-11-30) worked in.

## The idea
Today each level is drawn on its own, then joined to its neighbours (padding, colour align, blend).
Here the model draws the whole map in one run: it works on all the overlapping pieces together and blends
them at every step, so neighbours always agree and no seam forms.
It redraws everything in the area, accepted levels too: a new way to make the map, not a fix for today's map
(run B below tests that other use).

## Tools (all free, run on the pod)
- **ComfyUI**: a free program that runs image models; each step is a box you wire up. Run from a script on
  the pod.
- **Tiled Diffusion** add-on, mode "MultiDiffusion" (draws all pieces together), two versions:
  - with **FLUX.2 [dev]**: the DazzleNodes version (github.com/DazzleNodes/Dazzle-ComfyUI-TiledDiffusion,
    Oct 2026, 5 stars, one maintainer). Not the compressed GGUF files (open noise report #4 is on GGUF).
  - with **FLUX.1 [dev]**: the original (github.com/shiimizu/ComfyUI-TiledDiffusion, Mar 2025). Fallback.
- Both models' downloads need a Hugging Face token whose account has accepted their licences (non-commercial).
- ComfyUI's own "tiled" encode and decode nodes, not the add-on's: the add-on's ones have open crash reports
  (#71, #75).
- Memory: FLUX.2 [dev] (~64 GB) and its text part (~48 GB) do not fit on 80 GB together. ComfyUI frees the text
  part after reading the prompt; if that is not enough, the fp8 files.

## Test area
Bitter Floe (`generated/world_levels/bitter_floe_7x6`), levels **09, 10, 15, 16**: all accepted, one 2 x 2
block with four inner borders. x 9476-16207, y 3347-7159: 6731 x 3812 px, at game size.
- Size: padded to 6736 x 3824 (multiple of 16) and cut back after, so nothing is cropped or shifted silently.
- To compare with: the same area of `assembled_world.png` (today's result, 22473 x 12258).
- Prompt: the run's `style_prompt`. It is style words only (no objects), so no tile is told to draw
  something it does not have. Checked 2026-11-30.

## Runs (FLUX.2)
- **A, new map:** input = the source map's area (`levels/Frostreach/bitter_floe_07/background_snapped.png`).
  How much the model may change it: 0.4 / 0.55 / 0.7. Risk: low keeps the source's softness, high moves and
  invents shapes.
- **B, smooth today's map:** input = today's `assembled_world.png` area, at 0.2 / 0.3. If the seams go and the
  gpt-image-2 look stays, this is the quickest win.
- Pieces 1024 px, overlapping 256 px. Same seed.

## Steps
1. **Pod** (you): 1 x H100 80 GB, **at least 128 GB system memory** (to load the model), PyTorch image,
   ~250 GB disk. Paste the Connect line, and your Hugging Face token from the clipboard.
2. **Install** (~15-20 min, once): ComfyUI, the DazzleNodes add-on, FLUX.2 [dev].
3. **Run** A and B: 5 runs, ~15-25 min each (estimate: 45 pieces a step).
   FLUX.1 (original add-on) only if FLUX.2 does not run or gives noise.
4. **Stop the pod.**
5. **Look**: each result beside today's map of the same area, borders at 100 %. You judge. Pictures and your
   verdict go in Tried below.

## If it passes
- A passes: whole Bitter Floe map in one run (~3-5 h estimate, from step 3's times). Then you look.
- B passes: whole of today's map smoothed the same way.
- Into the studio: its own plan, written after you have seen the whole map.

## If it fails
- Seams still visible, or shapes lost at every setting: stop, log why here, and keep today's pipeline.

## New numbers (your ok)
A: 0.4 / 0.55 / 0.7. B: 0.2 / 0.3. Pieces 1024 px, overlap 256 px. Test values only.

## Cost
1 x H100 ~$2.5-3 an hour, ~2-2.5 h for steps 2-3 (~$6-8). No API cost.

## Your calls
- OK this plan and the numbers.
- Install FLUX.1 on the same pod as well (review's advice: a FLUX.2 failure then costs no second setup, and
  FLUX.1 has a shape-keeping add-on, jasperai Flux.1-dev-Controlnet-Upscaler, that FLUX.2 lacks), or FLUX.2 only
  as now.
- Start the pod, have the Hugging Face token ready.

## Research behind it (2026-11-30)
- Drawing pieces together and blending at every step is the known way to get no seams (MultiDiffusion, 2023).
- Common upscale tools (Ultimate SD Upscale) and paid upscalers draw pieces one after another and fix seams
  afterwards, the same kind of approach as today's pipeline.
- No paid service does this for a 275 MP map while keeping accepted areas as they are.
- FLUX.2 is only supported by the DazzleNodes version (5 stars, one open noise report on GGUF).

## Tried and dropped
(none yet)
