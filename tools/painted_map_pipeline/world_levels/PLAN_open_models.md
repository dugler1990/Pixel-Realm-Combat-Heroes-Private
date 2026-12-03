# Plan: open-source models in place of gpt-image-2 for the level generation

Status: **plan, 2026-11-29, not started.** Follows `PLAN_seam_blend.md` "Next". Revised the same day: no
scaling (cells cut to the model's size), bigger models, a big pod, own-model training as the next step.

## Where gpt-image-2 is called today
- One switch already exists: `image_client.make_image_client(config)` picks a provider by `config["provider"]`
  (`copy`, `manifest`, `leonardo`, `openai`). Every level generation goes through it:
  `generation_backend.ImageClientBackend.generate` -> `client.generate(prompt, images, output, mask)`.
- The OpenAI one is `openai.gpt-image-2.json` (`provider: openai`, `model: gpt-image-2`, quality).
- What it gets (`PROCESS_world_levels.md`): one picture at canvas size (soft upscale of the level + the accepted
  neighbours' padding pasted in), the prompt, a mask only if `mask_edits` is set. Same size back.
- Its size limits drive the split: 3840 px a side, 8.3 MP (`studio.py` `MODEL_MAX_EDGE`, `MODEL_MAX_PIXELS`;
  `make_grid_plan.py` 16 px multiple).
- Guards that refuse any other model: `studio.py` compose ("the compose pass uses gpt-image-2") and grid run
  ("the grid run uses gpt-image-2").

## The size rule
- Open models draw smaller pictures than gpt-image-2. No shrinking or enlarging: the model draws at the game's
  real scale, as today.
- The split step cuts the level so one cell + its padding fits the chosen model. More, smaller cells; same
  detail per pixel.
- So the split's limits become the chosen model's limits (largest side, most pixels, multiple), one entry per
  model. Each model's real limits are measured in step 1, not guessed.

## Models to test (researched 2026-11-29; we are in the EU, no commercial use so far)
Size is not quality: Hunyuan is 80B but works with 13B per step. Artificial Analysis open-weights editing
board (older snapshot, Elo): Hunyuan 3.0 Instruct 1222, HiDream-O1-Image 1191, FLUX.2 [klein] 9B 1165,
Qwen-Image-Edit-2511 1162. Newest board (v2.1, Nov 2026): MiniMax-H3-Image first, then Fibo 2.0 and
Qwen-Image-2.1 close.
| Model | Size | Licence | Card(s) |
|---|---|---|---|
| FLUX.2 [dev] (Black Forest Labs) | 32B, up to 10 references, up to 4 MP | non-commercial, EU fine | 1 x 80 GB |
| HiDream-O1-Image (HiDream) | ~9B; 2nd on the older board, 30 Elo behind Hunyuan | MIT, EU fine | 1 x 80 GB |
| Qwen-Image-2.1 (Alibaba, Sep 2026) | 7B, up to 10 references, 2048 x 2048 | research only (fine: no commercial use) | 1 x 80 GB |
| FireRed-Image-Edit (FireRed team) | its own benchmark puts it above Qwen-Image-Edit-2511 | Apache 2.0 | 1 x 80 GB (to check) |
| SDXL inpainting | ~3B | OpenRAIL++ | already on the pod (seam pass); baseline |
- Ready-made top-down map add-ons (LoRAs), each tied to its own base model (a LoRA does not move to another).
  Searched again 2026-11-29: none for FLUX.2, HiDream, Qwen-Image or Z-Image; the newest is on Anima (May 2026).
  Likely why: community add-ons are trained at home, on bases that fit a home card; FLUX.2 [dev] (32B) does not.
  | Add-on | Base | Out | Where, licence |
  |---|---|---|---|
  | Mapcraft: The Ultimate TTRPG Mapmaker (top-down fantasy battle maps, 1,000 maps) | Anima (v1), FLUX.1 [dev] (v2), SDXL (v1) | Anima v1 2026-05-27; Flux v2 2025 | Civitai 799901 (may need a Civitai key); its own terms |
  | DnD Battlemaps Generator (top-down, hand-drawn look) | SDXL | updated 2025-11 | Civitai 2164519 |
  | Top-Down Map (tileset / top-down maps) | FLUX.1 [dev] | 2024 | Civitai 667193 |
  | sdxl_dnd_battlemap_lora (top-down D&D battle maps) | SDXL | | Hugging Face Fixedbot, Apache 2.0 |
  | Top Down BattleMap Assets (objects for maps, not whole maps) | Anima | 2026-05-20 | Civitai 2636893; not tested |
  Runs added to the test (each also without the add-on, to see what the add-on does):
  - FLUX.1 Fill [dev] (inpainting, takes FLUX.1 add-ons; non-commercial) + Mapcraft Flux v2, + Top-Down Map.
  - SDXL inpainting + Mapcraft SDXL, + DnD Battlemaps Generator, + sdxl_dnd_battlemap_lora.
  - Anima + Mapcraft Anima v1: Anima is a newer, small, anime-leaning base; its licence and whether it takes a
    mask are checked first; dropped if it cannot keep the padding.
- Hosted only (not open, not tested): Scenario's top-down LoRAs (Super Top-Down 2.0, Overworld Maps, RPG
  Environment); Retro Diffusion (384 px max).
- Pod: 2 x H100 80 GB is enough (two models at a time); none needs several cards.
- Not usable in the EU: HunyuanImage 3.0 (excludes EU, UK, South Korea); MiniMax-H3-Image, 33B, top of the
  newest board (excludes US, EU, UK, South Korea, as reported).
- To check when step 1 starts: Fibo 2.0 (Bria, 8B, near the top of the newest board) licence; add it if EU-valid.
- Dropped for these: Qwen-Image-Edit-2511 (Qwen-Image-2.1 and FireRed newer and higher), FLUX.2 [klein] 4B.

## Work
### 1. Experiment (2 x H100 pod, ~2-3 h)
- Cut 3 spots of frostreach_frame_07_02 with padding on 2 sides, to each model's size (same spots for all).
- Pod script `open_gen_pod.py <job>`: model name, picture, mask, prompt, settings JSON -> out.png. Own venv per
  model (`/workspace/open_gen/<model>`), install marker, model downloaded once.
- Mask: new cell = draw, padding = keep, where the model takes one (padding comes back exactly, no drift);
  otherwise padding pasted back as today.
- Prompt: the gpt-image-2 prompt as is for the edit models; a description for SDXL. Same seed per model.
- Compare against gpt-image-2 on the same spots: seam, colour (`colour_reference.score`), shape IoU / offset,
  detail, time and cost per cell. One sheet side by side; your eye decides. Results in Tried below.

### 2. Integrate into the process
- `image_client.PodImageClient` (`provider: pod`, `model`, settings, prompt template): sends picture + mask,
  runs `open_gen_pod.py`, copies the result back at the input's size. One config per model
  (`pod.<model>.json`) beside `openai.gpt-image-2.json`.
- Split step: model limits table (from step 1) in place of the fixed gpt-image-2 numbers; the split for a run
  is made for the chosen model.
- Page: "Model" choice beside Generate (gpt-image-2 stays default until you change it) with that model's
  settings and Defaults. Studio guards changed from "gpt-image-2 only" to "a listed model".
- Pod: the review page's connection (shared with Upscale and Blend, `pod_upscale.Remote`).
- `generation_result.json` records model, settings, pod GPU and time.
- Tests: fake pod, as the Blend tab; then one real cell end to end, compared with the step 1 result.

## Next step (noted, not in this plan): our own model
- Train a LoRA (small add-on to a base model) on your accepted level cells, on the step 1 winner, so it draws in
  this game's style. No open model is trained for top-down game maps (the open game-art add-ons are sprites and
  items). Hours on one H100. Own plan when started.

## Costs (rough)
- 2 x H100 on RunPod roughly $5-6 an hour; step 1 ~2-3 h. Downloads ~7-65 GB per model.
- After that, per cell: seconds to minutes of pod time, no API cost.

## Your calls
- Start the pod (2 x H100 80 GB, PyTorch image, ~300 GB disk) when ready for step 1.

## Tried and dropped
- Retro Diffusion: dropped before trying (your call, 2026-11-29): paid API, 384 px max.
- Shrink to the model's size and enlarge back: dropped before trying (your call): cut smaller cells instead.
