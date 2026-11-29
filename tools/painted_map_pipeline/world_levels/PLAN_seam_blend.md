# Plan: blend a cell into its padding (colour step + seam pass on a pod)

Status: **steps 1-3 built 2026-11-29** (`edge_colour.py`, `seam_blend.py`, `seam_pod.py`, the review page's
Blend tab); step 4 only within the review page (Blend and Upscale share one pod connection); the real pod run
not done yet. Tested by hand on frostreach_frame_07_02 level 12 the same day.

Changed from the first version of this plan, on reading the code: the review page already has a pod tab
(Upscale, `pod_upscale.py`: paste the Connect line, Connect, install once, send, copy back). The blend is a
tab beside it on the same connection, not a new studio tab; and the colour step belongs to the blend, not to
placement (a Re-place starts again from the generation).

## Problem

A generated cell does not match its padding (the accepted neighbours' strips):
- **Colour:** the centre is darker / greyer than the padding (level 12: padding 25-30 RGB brighter at the seam).
- **Texture:** the padding can be blocky where the centre is fine (level 12's left strip), so a seam shows even
  when colours agree. No colour-only method can hide it.

## What it does

Two steps on the placed picture (generation + real padding pasted):
1. **Colour step** (this PC, ~8 s): the centre takes the padding's colours at the seam; the correction fades
   smoothly inward. Shapes and detail are untouched. Padding untouched.
2. **Seam pass** (pod, ~1 min a cell): Stable Diffusion XL inpainting redraws a band on the centre side of the
   seam at low strength, so texture and colour flow across. Padding restored exactly after.

The result is a new placement of the cell, like a Re-place: kept beside the others, shown, accepted or not.

## Defaults (the winner, your pick 2026-11-29: "L50 + 2x texture prompt", sheet `LIGHT_whole` M)

| Setting | Default | Range on the page |
|---|---|---|
| Colour step: lightness share | 50 % | 0-100 % |
| Colour step: colour share | 100 % | 0-100 % |
| Colour step: cell edges with no padding | free (the whole centre follows) | free / held at the drawn colours |
| Colour step: seam difference smoothed over | 16 px | 4-64 px |
| Seam pass: band | 160 px into the centre, full for the first 80, then fades to 0 | 32-320 px |
| Seam pass: size | 2x (512 px pieces drawn at 1024, step 384) | 1x (1024 pieces, step 640) / 2x / 4x (256, step 192) |
| Seam pass: strength | 0.4 | 0.1-0.8 |
| Seam pass: steps / text strength (guidance) | 30 / 5 | 10-50 / 1-10 |
| Seam pass: prompt | `seamless tileable game floor texture, top-down, uniform, consistent texture and colour, even flat lighting` | text |
| Seam pass: avoid | `seam, border, edge, patch, gradient, vignette, lighting change, shadow, highlight, different texture, blurry` | text |
| Seam pass: colour lock (each piece back to its input's average colour) | off | on / off |
| Seam pass: seed | piece number | number |
| Model | `diffusers/stable-diffusion-xl-1.0-inpainting-0.1`, fp16 | (Flux Fill later, see Next) |

New numbers above are the tested ones; nothing else is added without asking.

## Rules

| Thing | Rule |
|---|---|
| Padding | Never changed: both steps write the centre only; the padding is pasted back from `locked_pixels` at the end |
| Outside the cell | Never changed: the cell's own outline (land in `dense_template.png`), not "any non-black pixel" (fixes the corner glow, below) |
| Input | The attempt's current placed picture (after align / fixes / padding paste) |
| Output | `attempts/attempt_NNN/placement_NNN.png` as any placement; job.json `placement_blend` = all settings + model + pod GPU + time |
| Re-place afterwards | Starts again from the generation (a blend is not stacked on a blend); the blend button runs again on the new one |
| Accepted cell | Blending un-accepts it, asks first (as Re-place does) |

## Work

### 1. Colour step, local: `edge_colour.py` (built)
- From the hand test (`membrane_light.py`): smoothed (padding - drawing) on the padding strip, Laplace solve at
  1/8 size (scipy sparse, factorised), cubic upscale, applied in Lab: lightness x share, a/b x colour share.
- Fix found in the test: the corner glow (near-black pixels just outside the cell were brightened). Use the cell
  outline; clamp the correction where the centre meets the black edge.
- Runs in the Blend tab on what a Re-place with the page's settings and the saved colour fixes gives (not a
  placement option: a Re-place starts again from the generation).
- Tests: padding pixels identical; outside the cell identical; lightness share 0 = lightness unchanged; free vs
  held edges; level 12 reproduces the hand test's `placed_colour_L50.png` within 1 level (after the corner fix:
  outside the corner).

### 2. Seam pass, pod: `seam_pod.py` (runs on the pod), `seam_blend.py` (this side, install script inside) (built)
- Pod side = the hand test `seam_v9.py`, settings from a JSON next to the inputs. Setup: own venv over the
  image's torch (`--system-site-packages`), `pip install diffusers transformers accelerate`, model to
  `/workspace/.cache/huggingface` (public, no token, ~7 GB). Install marker like TRELLIS (`setup.log` SEAM_SETUP_OK)
  so a second run skips it. Ends SEAM_OK / SEAM_FAILED.
- Local side: push picture + padding mask + band weight + settings; run; pull. Uses the review page's pod
  connection (`pod_upscale.Remote`, `target_from_line`), the one the Upscale tab uses.
- Several cells in one go: one pod session, the model loaded once, cells one after another.
- Tests: a fake pod (as `tests/test_outfit_web.py` fakes the driver): settings written, files pushed, placement
  and job.json record written, padding identical, a failed run leaves the attempt as it was.

### 3. Page: a "Blend" tab on the review page (built)
- Beside Upscale. Connect line: the direct one or the proxy one (`<id>@ssh.runpod.io`, asked for the direct
  address); red **stop the pod** line whenever connected and nothing runs.
- The settings table above as a form; Defaults button; settings saved per run (`blend_settings.json`).
- Colour step only (no pod), or Blend (colour step, then the seam pass on the pod); progress in the page's
  cover line. Work files in `attempts/attempt_NNN/blend/` until Use (-> `blend_NNN.png`, job.json
  `placement_blend`) or Discard.
- Before / After (hold B, as Fix a colour), and the colour step alone as a third picture.
- Use it / Discard. Not built: "Blend every cell with padding" in one pod session.

### 4. One pod connection for the whole app (start of the unifying; review page part built)
- Today: the outfit page has its own pod bar and job lanes; `gpu_box/pod.py` does the ssh work; the level studio
  has none. Move `Pod` + `address` + `status` + the pod bar's server routes into one shared module used by both
  pages (`tools/pod_link.py` or similar), so the single app later has one pod bar and one lane per machine.
- Same for keys: the studio's OpenAI key and the outfit page's OpenAI / Leonardo / HF keys go through one
  "from clipboard" module (never shown, never written to disk).
- Starting / stopping a pod from the page needs a RunPod API key (none on this PC today; both pages say "the
  page never starts or stops a pod"). Separate step, **your ok first**: key from the clipboard like the others;
  Start (GPU type, PyTorch devel image, public IP + TCP 22, disk) and Stop buttons through RunPod's API.

### 5. Checks
- Tests above (few, fast). Level 12 end to end on a pod: the page's result against the hand test's `v9_L50.png`
  (same seeds: compared pixel for pixel, expected within a few levels); by eye, you.
- One click-through in a browser on a copy of the run (asks first: a few minutes).

## Costs and times (level 12, A40 46 GB)
- Pod setup + model download ~4 min the first time. Seam pass 2x: 21 pieces, ~1 min. 4x: 55 pieces, ~3 min.
- Memory ~10 GB: fits beside TRELLIS on a 46 GB card.

## Limits
- Detail in the band gets a little softer (measured: fine detail 23 before, 17-18 after). Flux Fill may keep more.
- 4x invents more per piece and drifted bluer (-2.6 blue); 2x did not (+0.5). 4x stays an option, not the default.
- The colour step matches the padding; if the padding itself is off (its own cell drifted), it copies that.
- Edges with no padding yet get no seam pass; when that neighbour is accepted, blend again.

## Next: open-source models for the level generation itself
The main high-definition level generation uses gpt-image-2 (paid, repaints the whole picture, drifts in place
and colour: `PROCESS_world_levels.md`). Test open-source models for it, on as big a pod as needed (A100 / H100
80 GB):
- Stable Diffusion XL inpainting (this plan's model): generate the cell with the padding kept exactly (inpaint
  the centre, padding unmasked), at full strength, tiled at 1024.
- FLUX.1 Fill [dev]: stronger inpainting, keeps more detail; gated on Hugging Face (accept its terms with the
  token's account); its licence is non-commercial for the model, check it fits the game.
- Others to look at, same test: Stable Diffusion 3.5 Large, Qwen-Image-Edit (open image-editing models).
- Test: 3 cells of 07/02 with padding on 2 sides; against the gpt-image-2 attempts: seam, colour drift
  (`colour_reference.score`), offset needed (IoU), detail, time and cost per cell. Your eye decides.
- Its own plan: `PLAN_open_models.md` (written 2026-11-29).

## Tried (2026-11-29, level 12), and what came of it
- OpenCV `seamlessClone`: changed under 1 level; it did not take the padding as its edge. Dropped.
- Colour step with edges held at the drawn colours: 16-20 levels near the seam, ~3 deep inside: too weak. Free
  edges kept. A first version halved the correction (a gap at the seam read as "no padding"): fixed.
- Harmonization models (PCT-Net, Harmonizer, INR-Harmonization): not run. Trained on small pasted objects in
  photos; here the centre is most of the picture, and they change colour only (texture seam stays).
- A second gpt-image generation for colour: not run; notes show it moves and redraws (`PROCESS_world_levels.md`).
- Seam pass with the band over the padding too (64 px each side): seam gone but the padding changed. Centre only.
- Seam pass prompt with terrain words ("snowy frozen tundra, ice ..."): bluer, worst at 4x (-2.6). Dropped; no
  prompt (-1.9 at 4x), colour lock (+0.8), texture prompt kept.
- Lightness share 100 %: the centre too light near the padding (your call). 50 % kept, 75 % close.
