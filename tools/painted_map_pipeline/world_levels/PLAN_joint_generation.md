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
- Model files: the add-on's own examples use `flux2_dev_fp8mixed.safetensors`, `mistral_3_small_flux2_fp8.safetensors`,
  `flux2-vae.safetensors` (fp8: fits on 80 GB; the full files, ~64 + ~48 GB, do not).
- Start from the add-on's own example workflows (`docs/examples/`), not hand-built ones:
  `hires-fix-tiled-refine.json` (its "recommended upscale recipe") and `flux2-ref-tiled-upscale-pixelspace.json`
  (its "best quality").

## What the model is given (context)
Three ways in, from the add-on's docs (read 2026-11-30):
- **Input picture** (partial change): the map area itself. Holds layout and shapes. The docs' scale:
  ~0.025 polish only; ~0.18 fine detail, structure locked; ~0.28-0.42 more inventive; above ~0.6-0.8 tiles
  forget the structure.
- **Reference picture**: one picture the size of the area. Each piece gets its matching slice of it, so a piece
  of the reference only guides the same piece of the output. Holds the look. Cost ~2x per piece.
- **Prompt**: one prompt for all pieces (no prompt per area in this add-on). The run's `style_prompt`, style
  words only. CFG 4-6 with a reference (docs).
- No shape-keeping add-on (ControlNet) for FLUX.2 in this add-on's docs.

## Test area (same as `PLAN_progressive_upscale.md`, so the two compare like for like)
Latest split 07/02 (`generated/world_levels/frostreach_frame_07_02`), cells **05, 06, 07**: all accepted, side
by side, two borders. x 7595-15655, y 2558-5255: 8060 x 2697 px of the 23250 x 12750 map, at game size.
- Size: padded to 8064 x 2704 (multiple of 16) and cut back after, so nothing is cropped or shifted silently.
- Today's picture of the area: the accepted images of cells 05-07 put together with `assemble.py`
  (07/02 has no `assembled_world.png` yet). Used to compare, and as input / reference in B and C.
- Prompt: 07/02's `style_prompt` without "do not invent or remove structures, igloos, caves or the ship"
  (every piece reads the whole prompt; naming objects invites them). Exactly:
  "Richly detailed top-down / slightly 2.5D painted pixel-art RPG ice ground, finished game-art quality. Cool,
  dark, atmospheric palette as in the image: deep steel blue, slate, cold cyan, pale snow highlights. Sharp snow
  crust, cracked ice, permafrost, weathered rock, frozen sea. Even lighting, no cast shadows, no text or labels."

## Runs (FLUX.2)
| Run | Input picture | Reference picture | Change | Workflow | Question it answers |
|---|---|---|---|---|---|
| **A** | stretched source map area (`frostreach_frame_07_02/scale/background_snapped.png`) | none | 0.18 / 0.3 / 0.42 | hires-fix | can it make the map from the stretched source in one pass |
| **B** | today's picture of the area | none | 0.1 / 0.18 | hires-fix | do today's seams go while its look stays |
| **C** | none (full redraw) | today's picture of the area | 1.0 | ref pixel-space | a seamless redraw that follows today's cells piece by piece |

- Same seed. Pieces 1024 px, overlap 128 px (docs: raise overlap first if seams show): ~27 pieces.
- C: the docs keep reference runs to ~15 pieces; the test area is ~27. Run as is (slower) and note the time.

## Steps
1. **Pod** (you): 1 x H100 80 GB, **at least 128 GB system memory** (to load the model), PyTorch image,
   ~250 GB disk. Paste the Connect line, and your Hugging Face token from the clipboard.
2. **Install** (~15-20 min, once): ComfyUI, the DazzleNodes add-on, FLUX.2 [dev].
3. **Run** A, B, C: 6 runs, ~15-25 min each, C longer (estimate).
   FLUX.1 (original add-on) only if FLUX.2 does not run or gives noise.
4. **Stop the pod.**
5. **Look**: each result beside today's map of the same area, borders at 100 %. You judge. Pictures and your
   verdict go in Tried below.

## If it passes
- A passes: whole 07/02 map in one run (~3-5 h estimate, from step 3's times). Then you look.
- B passes: whole of today's map smoothed the same way.
- Into the studio: its own plan, written after you have seen the whole map.

## If it fails
- Seams still visible, or shapes lost at every setting: stop, log why here, and keep today's pipeline.

## New numbers (your ok)
A: 0.18 / 0.3 / 0.42. B: 0.1 / 0.18. C: 1.0, CFG 5. Pieces 1024 px, overlap 128 px. All from the add-on's
docs' ranges. Test values only.

## Cost
1 x H100 ~$2.5-3 an hour, ~2.5-3 h for steps 2-3 (~$7-9). No API cost.

## Your calls
- OK this plan and the numbers.
- Install FLUX.1 on the same pod as well (a FLUX.2 failure then costs no second setup, and FLUX.1 has a
  shape-keeping add-on, jasperai Flux.1-dev-Controlnet-Upscaler, that FLUX.2 lacks), or FLUX.2 only as now.
- Start the pod, have the Hugging Face token ready.

## Research behind it (2026-11-30)
- Drawing pieces together and blending at every step is the known way to get no seams (MultiDiffusion, 2023).
- Common upscale tools (Ultimate SD Upscale) and paid upscalers draw pieces one after another and fix seams
  afterwards, the same kind of approach as today's pipeline.
- No paid service does this for a 275 MP map while keeping accepted areas as they are.
- FLUX.2 is only supported by the DazzleNodes version (5 stars, one open noise report on GGUF).

## Tried and dropped
(none yet)
