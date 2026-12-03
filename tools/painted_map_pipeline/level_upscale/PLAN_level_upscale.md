# Plan: the 07/02 level process as one runbook in the repo, then Sunspine with it

Status: 2026-12-03, rewritten after 3 reviews (2 Sonnet, 1 Opus). Part A built (see RUNBOOK.md log); Part B waits on
the user (placeholder and Open below). Branch `feat/level-upscale`
(worktree `C:\Users\Douglas\Pixel-Realm-level-upscale`).
Goal: any level -> playable full-size level by following one runbook, no agent. Same method as 07/02 (level 15),
same settings. Nothing new is tuned.

## >>> PLACEHOLDER (user): Sunspine's original picture <<<
The picture Sunspine was split into the 7x6 grid from (as 07/02's was
`generated\world_levels\frostreach_frame\subs\07\levels\02\composed\composed.png`, 3648 x 2000).
Not on this PC: `frostreach_frame\subs\19\levels\01\` has only `source\world_crop.png` (1361 x 757) and
`generation_input.png`, nothing generated. Probably on the Linux machine. Path: ______________________

## The method (as run on 07/02)
1. **Original**: the level's starting picture (the one split into the grid).
2. **Leonardo**: x4 of the whole picture, one call, output <= 105 MP (07/02: shrunk to 3456 x 1888 -> 13824 x 7552).
3. **Pass 1** (`tiles_run.py`, pod): Leonardo result stretched (Lanczos) to map size; Flux.1-dev redraws it in
   1408 px tiles (overlap 256) from noise, held by the jasperai Upscaler ControlNet at **0.6**, empty prompt,
   28 steps, guidance 3.5, seed 5227; tiles blended with linear ramps.
4. **Find objects** (pod): Qwen2.5-VL-7B, per land tile: yes/no per object type, then boxes.
5. **Regenerate the objects** (pod): per refine tile around the finds, img2img **0.7** of the pass-1 tile + jasperai
   **0.5** on that tile + prompt from Qwen's yes/no checklist.
6. **User confirms** on the review page (`C:\Users\Douglas\sam3local-review-page`): remove wrong finds, draw
   missing ones, Export main.
7. **Paste**: each approved outline, edge blurred 12 px, from its regenerated tile into pass 1. Everything else is
   pass 1 pixel for pixel.
8. **Publish** as a playable level, player spawn added.

## What is already done (scripts, deterministic, used on 07/02)
- Steps 2-7 each have a script: `leonardo_max_upscale.py`, `tiles_run.py`, `step1_detect_pod.py`, `step2_plan.py`,
  `step3_prompts_pod.py`, `step4_refine_pod.py`, `step1b_review_finds.py`, `step2b_from_review.py`,
  `step5_composite.py`; pod setup `setup_usdu.sh`, `dl_flux1.sh`, `vlm_setup.sh`; transfers `podio.py`, `pod.py`.
  Settings in `object_refine\config.py`. Steps documented in `PROCESS_object_refine.md`.

## What is not done (why this plan)
- All of it is in `Downloads\open_models_test_2026-11-30\`, not in git.
- Fixed to 07/02: source path and Leonardo size in `leonardo_max_upscale.py:6-13`; map size, objects, checklist,
  "A frozen land" / "a snowy plain" in `config.py`; ice labels written into `step1_detect_pod.py:74-81` and
  `step2_plan.py:63,68` (a desert label crashes them).
- `config.py:4` says `DETECT_SCALE = 1`; 07/02 actually ran detection on a half-size JPEG (q90).
- Pass 1 ran on one GPU (3.7 h, all 220 tiles). Land skip (`keep.json`) never ran on a pod.
- Second ComfyUI (GPU 1, port 8189) has no start line in the setup scripts.
- `vlm_setup.sh` logs to `/workspace/polish/`, which does not exist on a fresh pod.
- Hand-done: half-size detection JPEG, uploads/downloads, publish call, player spawn in `map.tmx`.

## Part A: consolidate (this PC, no pod)
A1. **Copy** into `tools/painted_map_pipeline/level_upscale/`: the scripts above, `land_tiles.py`, the pod setup
    scripts (without the USDU / Distributed add-ons), `pod.py` (with `podio.py` merged in). Notes become `NOTES.md`.
A2. **One settings file per level** `levels/<slug>.json`: original picture, map size, landmass polygon, object types
    with gate questions, checklist questions + phrases, prompt head / land phrase / fallback, player spawn, publish
    target. Process settings stay in `config.py` with the 07/02 values; `DETECT_SCALE = 2`.
    `07_02.json` written from what was run (with `keep_0702.json`).
A3. **Code changes** (no new numbers):
    1. Object labels, gate, checklist and prompt words read from the level file (step 1, step 2, `build_prompt`).
    2. Leonardo input size computed from the picture: largest size with x4 output <= 105 MP (07/02 gives 3456 x 1888).
    3. `tiles_run.py` on 2 GPUs: `part i n`, port, input file name and output prefix per part; `blend` mode that
       refuses if a piece is missing. Setup starts ComfyUI on both GPUs (8188, 8189).
    4. Detection JPEG (half size, q90) made on the pod.
    5. `vlm_setup.sh` creates its log folder; Python package versions and model revisions pinned.
    6. `publish.py <level.json> <map.png>`: the level web app's `_publish_playable` from `main`, then the player
       spawn into `map.tmx`, checked on land.
A4. **Check on 07/02** (this PC, no pod), each must be identical to the 07/02 run:
    `step2_plan` on the saved detections -> `plan.json` and tile md5s; prompts from `build_prompt` -> `prompts.json`;
    ComfyUI graphs -> the old graphs; Leonardo size -> 3456 x 1888; then 2b + paste -> the level 15 map.
A5. **`RUNBOOK.md`**: pod template (2x A40, torch 2.8 cu128, 300 GB), key `ppp`, then every command in order with
    what to look at. Commit on `feat/level-upscale`; merge only when the user says.

## Part B: Sunspine, by the runbook only
B1. User: original picture (placeholder above), object list, checklist, publish target.
B2. This PC: Leonardo x4 of the original (~$2.80). `keep.json` from the landmass polygon.
B3. **One pod session**, both GPUs busy throughout, no waiting on this PC:
    setup (Leonardo result uploaded meanwhile) -> pass 1 -> detection JPEG -> detect -> plan -> prompts ->
    regenerate -> download pass 1 + regenerated tiles -> **stop the pod**.
    Map 22473 x 12258 (if same as level 12): 220 tiles, ~151 touch land, ~80 min on 2 GPUs.
B4. This PC: user looks at pass 1; review page (confirm / remove / draw, Export main); approved plan; paste;
    user looks at the map; publish.
B5. An approved object no regenerated tile covers -> one short pod run of steps 3-4 for those tiles only.
B6. Anything the runbook missed is fixed in the runbook, not done by hand.

## Open (user decides)
1. Sunspine original picture (placeholder).
2. Objects to find and regenerate in Sunspine, and the checklist (the ice ones do not fit).
3. Objects over 900 px are dropped (`step2_plan.py:19`); the pyramid is larger. Keep the limit, or a rule for big
   objects?
4. Publish: new level (bare map: level 12's pyramid buildings, walls, enemies not carried over), or replace level
   12's ground picture (same size, keeps all of that)?
5. Direct route (no Leonardo) as well? Default: Leonardo only, as 07/02.
