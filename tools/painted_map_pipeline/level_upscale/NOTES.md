# Notes: level upscale + polish (07/02, Frostreach). Read before proposing anything.

Started 2026-12-02 after a day lost to a method that could not work. One file for the whole effort: what works,
what broke, what was tried. Detail per test: the PLAN_*.md files in this folder and `FLUX_JASPERAI_HANDOFF\README.md`.

## Method that works
- **Pass 1 = your own `tiles_run.py`** (`FLUX_JASPERAI_HANDOFF\`): input stretched (Lanczos) to map size, Flux.1-dev +
  jasperai Upscaler ControlNet 0.6, from noise (denoise 1.0), empty prompt, 28 steps, guidance 3.5, seed 5227,
  1408 tiles, overlap 256, linear-ramp blend (weights sum to 1, the input never shows). No visible seams (user, full
  level). Full level 220 tiles ~3.7 h on one A40 (~61 s a tile); land skip (`keep_0702.json`) ~48 % fewer tiles.
  Result: `upscale\FULL_LEVEL_LEO104_PASS1\` (Leonardo x4 input). Good base; weak point: objects (igloos etc.).
- **Yesterday's good igloo (2026-12-01), what it really was** (`upscale\TILE_CN_TEST\15_SHEET_ALL_igloo_100pct.png`, a
  100 % crop around one igloo): row A = jasperai 0.5 + igloo prompt from the composed stretch, then polish; row B =
  polish 0.55-0.7 (img2img, NO ControlNet, igloo prompt) of a pass-1 tile. In both rows the igloo comes out well but the
  mountain behind it is redrawn into a different cliff: a polish without ControlNet redraws the whole tile. It looked
  good because the crop was the igloo. Re-run of row A step 1 on 2026-12-02: pixel-identical (max 0).
- **Best whole-tile polish so far (2026-12-02, Claude's look, user to confirm): polish 0.7 of pass 1 WITH jasperai
  ControlNet 0.5 on the pass-1 tile + a prompt built from a yes/no checklist** (`upscale\CHECKLIST_POLISH_TEST\`, B2):
  layout kept, igloos get small arched doors, cave kept. Seen so far: signposts turned into small figures on S1, ground
  texture gets blotchier. Not yet run with tile joins or on the full level.
- **Two GPUs:** independent tiles split across GPUs give ~2x (measured with Distributed: 126-146 s vs 242-285 s per
  4 tiles). For your script: one ComfyUI per GPU, each half the tiles, blend once at the end. Not built yet.
- **Pod recipe (2x A40, RunPod):** `scripts_2026-12-02\setup_usdu.sh` (ComfyUI pinned 3b9177116cf5, models without
  token) + `dl_flux1.sh` (Flux.1-dev with the HF token sent from the clipboard by `podio.py secret`, token file deleted
  after). ~10 min. Files in/out: `podio.py put` (2 MB pieces) and `scripts_2026-12-02\getchunks.py` (2 MB pieces,
  md5 checked); ~13 MB PNG in ~2 min.
- **Judging:** by eye at 100 %, side by side, files named in plain words, each opened and its window title checked.

## Known errors
- Started a run before its input finished uploading (8.4 of 11.5 MB): compare md5 pod vs local before every run.
- review.py took 4.6-8 min before the page opened (07/01b, 07/03b, 2026-12-06): review_prefill imported ReviewSession,
  i.e. torch + transformers (2,839 files; 10 s warm, minutes cold after big image work) for 0.07 s of state writing.
  Fixed: it calls the page's create_review_state directly. Sunspine's 150 finds: same review.json as before (only the
  folder path differs), 0.4 s instead of 10.2 s warm.
- Pass 1 tiles kept only on the pod, downloaded after the end: blend killed (memory, ComfyUI still loaded), pod gone,
  70 min of tiles lost (07/01b, 2026-12-06). Fix needed, NOT yet in pod_pass1.sh / tiles_run.py: copy each tile home as
  it is drawn, `/free` ComfyUI before the blend; the container limit is 100 GB (`/sys/fs/cgroup/memory.max`), blend +
  loaded ComfyUI passes it. 07/01b and 07/03b (2026-12-06) were run by a one-off PC script that does both (scratch
  run_01c.ps1: draw per GPU, scp new pieces every 2 min, /free, blend, md5 check).
- `~/.ssh/id_ed25519` does not exist on this PC: the pod key is `Pixel-Realm-Combat-Heroes-Private\ppp`.
- `podio.py run` crashes on non-cp1252 output (ComfyUI log colours, tqdm): set `PYTHONIOENCODING=utf-8`.
- Big PNGs (13 MB+) open slowly or not at all in Photos: save a JPEG q92 copy and open that.
- `Start-Process` / `explorer` can return without the image opening: check `Get-Process Photos` window titles.
- A "detail on the join line" number read a seam where the eye saw none (USDU 0.35): numbers don't replace looking.
- ssitu USDU (ComfyUI): `seam_fix_denoise` is never read (seam pass runs at the main denoise); canvas rounded to a
  multiple of 8 (input resized otherwise); each tile drawn at tile + padding. ComfyUI runs all 28 steps even at
  denoise 0.35 (no time saved).
- Distributed: B only uses GPU 1 when queued via `POST /distributed/queue` with the worker started first
  (`/distributed/config/update_worker` local port 8189 cuda_device 1, then `/distributed/launch_worker`).
- Qwen2.5-VL captions: called the igloos "translucent material, possibly glass or plastic" and the polish drew glass
  domes with signs; captions often start "The image shows a top-down view of a fantasy RPG game map" (map/text words
  leak into the picture: fake lettering, watermarks).

## Log
- 2026-11-30 to 2026-12-01: open-model tests (FLUX.2 Tiled Diffusion, Qwen + Fun ControlNet Canny, Z-Image tile,
  SDXL tile, Leonardo), see PLAN_standard_upscale.md, PLAN_tile_controlnet_test.md, PLAN_leo_then_qwen.md.
  Flux.1 + jasperai picked on single tiles; `tiles_run.py` written after Tiled Diffusion stalled with jasperai.
- 2026-12-01 night: full level pass 1 (Leonardo x4 input, 220 tiles, ~3.7 h): good, no visible seams.
  Then 0.7 polish over the whole level with ONE general prompt (12,361 s): changed content (igloos, water hole,
  objects added). `upscale\FULL_LEVEL_LEO104_POLISH0.7\`.
- 2026-12-02 morning (another Claude session, 10:38-10:58): called USDU "the most widely used upscaling node", said it
  should have been used instead of `tiles_run.py`, "most promising to try first", seam-fix pass its "real extra";
  ComfyUI-Distributed for multi-GPU. Not checked against how the settings draw tiles. Plan `PLAN_usdu_test.md` written.
- 2026-12-02: plan reviewed (this session + a subagent), changed to 8 tiles (two 2 x 2 blocks), one 2-GPU pod.
  Runs at the approved settings (from noise, 1.0): A0 (USDU 1 GPU) = B (Distributed 2 GPUs) pixel for pixel, clear seam
  at the joins (user); A (seam pass 0.35) reduced it, still visible (user). Cause: USDU pastes each tile with a narrow
  blurred edge over the input; at 1.0 neighbours disagree. USDU is built for light redraw; this setup was its wrong use,
  readable in its code before running.
- 2026-12-02: USDU at its standard settings (0.35, border 128, blur 32): no seam (user), almost no added detail
  (fine detail 11.4 vs input 10.9 vs pass 1 23.7). Distributed 2 GPUs at 0.35-0.7: ~145 s vs 285 s, no visible join at
  the crossing (Claude's look), detail 11.3-15.6: a clean-up, not a creative upscale; igloos stay as Leonardo drew them.
  Files `upscale\USDU_TEST\`.
- 2026-12-02: polish prompt test (`upscale\POLISH_PROMPT_TEST\`, README inside), pass 1 input, polish 0.7, 2 x 2 tiles,
  both blocks: (1) yesterday's general prompt: fails again (cave -> stone arch, water hole gone, figures, fake text,
  ghosting at joins); (2) Qwen2.5-VL caption per tile: keeps more but invents (glass domes with signs, watermark text);
  (3) general prompt + jasperai 0.6: keeps everything, adds almost nothing. User: all poor.
- 2026-12-02 next (user's direction): back to pass 1 + polish with a correct, specific prompt per area; test whether
  hand-written prompts (like the igloo one) work at other kinds of spots before automating. Alternative track noted:
  find objects (SAM), generate them separately, put them back.
- 2026-12-02 evening: 6-spot polish prompt test (`upscale\POLISH_SPOTS_TEST\`), single 1408 tiles from pass 1, polish 0.7,
  4 prompts each: (1) hand-written per tile (Claude), (2) minimal style-only, (3) one level-wide list of the level's
  things, (4) Qwen2.5-VL caption given the level overview with the tile boxed + the level's word list. 2 ComfyUI (one per
  GPU), ~15 min. Context captions: igloos now "dome-shaped structures made of ice" / "igloo" (better), but an
  "ice-fishing hole" invented on S5 and S6 and floes on S4 (word list leaks), "Image 2" in the text.
  Claude's look at S1 only: all four keep the igloos as domes in place but change the style; every one adds a fake
  watermark (bottom right) despite "no text"; 2 and 3 add objects (wall, tent, grid lines, a pond); 4 adds least.
  User's verdict pending.
- 2026-12-02 late: yesterday's 0.5 recipe re-run (`upscale\JASPER05_TEST\`, sheets with plain names): R0 = yesterday's
  igloo tile, identical to yesterday (max 0/255). Then on 6 spots from the Leonardo-stretched input with Claude's
  hand-written prompts. S1 (Claude's look): igloo layout, path and mountains kept; igloos become clean ice-block igloos
  with arched doors; picture lighter/hazier than pass 1. Other spots and user's verdict pending.
- 2026-12-02 late: same 6 spots, jasperai ON from scratch, Leonardo input (`upscale\JASPER05_TEST\* - SHEET 2 - *.jpg`):
  B = 0.5 + one level-wide general prompt, C = 0.5 + Qwen context caption ("Image 2" removed), D = 0.4 + general prompt.
  Claude's look at S6 only: A, B, C keep the layout (C's caption claimed a fishing hole: none drawn, the ControlNet held
  it); B shows a faint brick-like texture; D (0.4) breaks: adds water and buildings. User's verdict pending.
- 2026-12-02 night, two tests in parallel on pass-1 spots (GPU 0 / GPU 1):
  - Objects only (`upscale\OBJECTS_ONLY_TEST\`, `scripts_2026-12-02\objects_polish.py`): img2img 0.7 inside hand-placed
    feathered masks, one fixed prompt per object type, pasted back. Outside the masks 0 pixels changed (checked); no
    visible edge. But the redraw is unreliable: S1 only 2 of 6 igloos got a door and the ice-block look was lost; S3 the
    cave and one igloo were erased and the other igloo came out in a different style.
  - Checklist prompts (`upscale\CHECKLIST_POLISH_TEST\`): Qwen2.5-VL answers 8 yes/no questions per tile, prompt built from
    fixed phrases (`checklist.py`). 46 of 48 answers right (two false "ice-fishing hole": S2, S5). B1 = polish 0.6 no
    ControlNet: still redraws everything (new mountains, tents, people, watermark). B2 = polish 0.7 + jasperai 0.5: see Method.
- 2026-12-02 night, user's verdicts (100 %, one image at a time):
  - B2 on S1 igloos: works. B2 on S3: fails as a whole-tile polish: positions kept, objects better, but the snow floor
    is worse (snow mounds gone, a mesh pattern laid in lines).
  - **Combined = pass 1 everywhere + B2 only inside object masks** (`upscale\COMBINED_TEST\`, made locally from existing
    files, hand masks feathered 12 px): passes on S3 and S1. Same ground; objects slightly better and more coherent;
    gain is marginal on these tiles. No visible join reported.

## Tried and dropped
- **USDU (ssitu) as the main tiler, from noise (1.0):** seams; its seam pass only partly hides them. Wrong use.
- **USDU / Distributed at standard light settings (0.35-0.7):** no seams, ~2x on 2 GPUs, but adds little detail and
  keeps the input's objects. Not a creative upscale. Dropped for this job.
- **Polish 0.7 of pass 1, any prompt (general, automatic captions, hand-written, level-wide, minimal):** changes
  structure, adds objects and fake watermarks. Dropped. (The working recipe is jasperai 0.5 + prompt, see Method.)
- **Polish 0.7 with automatic captions (Qwen2.5-VL-7B, as asked):** wrong materials -> wrong objects, text leaks.
  Dropped as is; a caption limited to a fixed word list was not tried.
- **Polish 0.7 + jasperai 0.6 with a general prompt:** content kept, almost no change. (At ControlNet 0.5 with a checklist prompt it does change objects: see Method.)
- **Polish 0.6, no ControlNet, correct checklist prompt:** still redraws the whole tile. Dropped.
- **Objects-only redraw at 0.7 per tile (hand masks):** blends cleanly but objects come out inconsistent or vanish. Not usable as is; the user's idea of one generated asset per object type, reused, is untested.
- **Tiled Diffusion (DazzleNodes) + jasperai:** stalled at step 0 (re-encodes the whole ControlNet image per tile).
  Tiled Diffusion itself ran with FLUX.2 (U1/U2) and Qwen + Fun ControlNet Canny (U4/U5/C10/L4/L5), see their plans.
- **Z-Image + Fun Tile 2.1 / lite, SDXL + xinsir Tile:** photo-rock look / mosaic shards (2026-12-01).
- **Scripts of 2026-12-02:** `scripts_2026-12-02\` (pod setup, USDU/Distributed runner, compare, chunked download,
  captioner, polish test, labelling).
