# Plan: open-source models in place of gpt-image-2 for the level generation

Status: **plan, 2026-11-29, not started.** Follows `PLAN_seam_blend.md` "Next".

## Where gpt-image-2 is called today
- One switch already exists: `image_client.make_image_client(config)` picks a provider by `config["provider"]`
  (`copy`, `manifest`, `leonardo`, `openai`). Every level generation goes through it:
  `generation_backend.ImageClientBackend.generate` -> `client.generate(prompt, images, output, mask)`.
- The OpenAI one is `openai.gpt-image-2.json` (`provider: openai`, `model: gpt-image-2`, quality).
- What it gets (`PROCESS_world_levels.md`): one picture at canvas size (soft upscale of the level + the accepted
  neighbours' padding pasted in), the prompt, a mask only if `mask_edits` is set. Same size back.
- Limits it allows: 3840 px a side, 8.3 MP (`studio.py` `MODEL_MAX_EDGE`, `MODEL_MAX_PIXELS`).
- Guards that refuse any other model: `studio.py` compose ("the compose pass uses gpt-image-2") and grid run
  ("the grid run uses gpt-image-2").

So the swap is one new provider (`pod`) plus a model choice on the page. Nothing else in the pipeline changes:
placement, padding offset, colour align, Blend tab all work on whatever image comes back.

## Models to test (researched 2026-11-29)
| Model | Kind | Licence | Size / card | Why |
|---|---|---|---|---|
| SDXL inpainting (`diffusers/stable-diffusion-xl-1.0-inpainting-0.1`) | inpaint, mask | OpenRAIL++ (commercial ok) | ~7 GB, any 24 GB | Already on the pod for the seam pass; baseline |
| FLUX.2 [klein] 4B | generate + edit, up to 4 refs, up to 4 MP | Apache 2.0 | ~13 GB | Small, fast, commercial ok |
| Qwen-Image-Edit-2511 | edit, 1-3 images | Apache 2.0 | 20B, A100/H100 80 GB | Top open editing model on the arenas; commercial ok |
| FLUX.2 [dev] | generate + edit, up to 10 refs, up to 4 MP | weights non-commercial (outputs allowed, check) | 32B, H100 | Likely best quality; licence is your call |
Later only: HunyuanImage 3.0 Instruct (top of one open leaderboard, 80B, several GPUs); FLUX.1 Fill [dev] (older
dedicated inpainting, non-commercial).

## The big difference to handle
- These models draw at most ~4 MP (2048x2048); a canvas is up to 8.3 MP (Bitter Floe 3536x2064 = 7.3 MP).
  Pod side: shrink to the model's size, draw, enlarge back (LANCZOS; HYPIR from the Upscale tab as an option).
- With a mask (new cell = repaint, padding = keep), the padding comes back exactly: no drift, offset 0. gpt-image-2
  drifts (`PROCESS_world_levels.md` Known errors). Edit models without a mask: padding pasted back as today.
- Prompt: the gpt-image-2 prompt is an instruction; edit models (Qwen, FLUX.2) take it as is to start; SDXL needs
  a description ("top-down game map, ..."). One prompt per model in its config.

## Work
### 1. Test by hand first (pod, ~1-2 h, H100 80 GB)
- Pod script `open_gen_pod.py <job>`: model name, picture, mask, prompt, settings JSON -> out.png. Own venv per
  model like the seam pass (`/workspace/open_gen/<model>`), install marker, model downloaded once.
- Input: the exact `api` input + prompt gpt-image-2 got for 3 cells of frostreach_frame_07_02 with padding on
  2 sides (attempts already on disk, so no new API cost).
- Each model, same seed: compare against the gpt-image-2 attempts on seam, colour (`colour_reference.score`),
  shape IoU / offset needed, detail, time and cost per cell. One sheet, side by side. Your eye decides.
- Results and drops go in this doc's Tried section.

### 2. The `pod` provider (after you pick)
- `image_client.PodImageClient` (`provider: pod`, `model`, `steps`, `strength`, `guidance`, `seed`, prompt
  template): sends the picture + mask, runs `open_gen_pod.py`, copies the result back at the input's size.
- Uses the review page's pod connection (the one Upscale and Blend share, `pod_upscale.Remote`).
- One config file per model next to `openai.gpt-image-2.json` (`pod.<model>.json`).
- Fake pod in the tests, as the Blend tab does.

### 3. Page
- "Model" choice beside Generate: gpt-image-2 (default until you change it) or the tested open models; their
  settings shown with a Defaults button. Studio guards changed from "gpt-image-2 only" to "a listed model".
- `generation_result.json` already records the provider and settings; add the pod GPU and time.

### 4. Checks
- Tests with the fake pod; one real cell end to end on a pod, compared with the hand test pixel for pixel.

## Costs (rough)
- H100 80 GB on RunPod roughly $2-3 an hour; test step ~1-2 h. Downloads 7-60 GB per model, first time only.
- Per cell after that: seconds to ~1 min of pod time, no API cost.

## Your calls
- Licence: FLUX.2 [dev] weights are non-commercial; keep it in the test or only Apache / OpenRAIL models?
- Pod: you start an H100 80 GB (or A100 80 GB) when ready for step 1.

## Tried and dropped
- (nothing yet)
