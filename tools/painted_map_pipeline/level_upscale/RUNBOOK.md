# Runbook: a level picture -> a playable full-size level (pass 1 + objects regenerated)

The 07/02 method (level 15, "Frostreach 07/02 Refined"), as scripts. No agent needed. Every number is in `config.py`
(the 07/02 values); everything about one level is in its file in `levels/`. History and what was tried: `NOTES.md`.
Proof the scripts reproduce 07/02: `check_0702.py` (last run: see the log at the bottom).

## The method
1. **Original**: the level's starting picture (the one that was split into the grid).
2. **Leonardo** x4 of the whole picture, one call (<= 105 MP).
3. **Pass 1** (pod): Leonardo result stretched to map size; Flux.1-dev redraws it in 1408 px tiles (overlap 256) from
   noise, held by the jasperai ControlNet at 0.6, no prompt; tiles blended. Only tiles that touch land are drawn.
4. **Find objects** (pod): Qwen2.5-VL-7B on each land tile: yes/no per object type, then boxes.
5. **Regenerate the objects** (pod): per refine tile, img2img 0.7 of pass 1 + jasperai 0.5 + a prompt from Qwen's
   yes/no checklist.
6. **You confirm** on your review page: take out wrong finds, draw missing ones, Export main.
7. **Paste**: only the approved outlines go into pass 1; everything else stays pass 1 pixel for pixel.
8. **Publish** as a playable level with the player spawn.

## What you need
- RunPod account; a 2x A40 pod, PyTorch template (torch 2.8, CUDA 12.8), **300 GB volume**.
- Hugging Face token of an account that accepted the FLUX.1-dev licence (copied to the clipboard when asked).
- Leonardo API key in env `LEONARDO_API_KEY`. About $2.80 a level.
- SSH key `C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Private\ppp` (the key RunPod has).
- Your review page `C:\Users\Douglas\sam3local-review-page` (branch feat/review-page) with its `.venv`.
- Time: setup ~15 min; pass 1 ~1 min a land tile per GPU (Sunspine ~151 land tiles: ~80 min); objects ~20 min;
  downloads ~30-60 min (pass 1 is ~350 MB through the SSH proxy). Publish ~15 min.

## Run it (PowerShell). Every step prints a DONE line or stops with the reason.
```powershell
# --- once per PowerShell window ---
$LU = "C:\Users\Douglas\Pixel-Realm-level-upscale\tools\painted_map_pipeline\level_upscale"   # after merge: the main checkout
$PY = "C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Private\Code\sprite_venv\Scripts\python.exe"
cd $LU
$env:LEVEL = "$LU\levels\sunspine_7x6.json"     # the level file; fill every TODO in it first (scripts refuse otherwise)
$NAME = "sunspine_7x6"                            # short name for this run's files
$WK = "$LU\work\$NAME"; New-Item -ItemType Directory -Force $WK | Out-Null

# 1. Leonardo (this PC, ~5 min, ~$2.80). LOOK: $WK\leonardo\OVERVIEW_10pct.png
& $PY -X utf8 leonardo.py $WK\leonardo
# 2. Land tiles (this PC). LOOK: $WK\keep_overview.png - green drawn, red skipped; no painted land in a red tile.
& $PY -X utf8 land_tiles.py $WK\keep.json

# 3. Pod: start it on RunPod; copy its Connect "SSH" line's user@host
$env:POD = "<id>@ssh.runpod.io"; $env:POD_KEY = "C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Private\ppp"
# copy the Hugging Face token to the clipboard, then:
& $PY -X utf8 -I pod.py secret /root/.hf_token
& $PY -X utf8 -I pod.py put pod_setup.sh /workspace/lu/pod_setup.sh
& $PY -X utf8 -I pod.py run "setsid nohup bash /workspace/lu/pod_setup.sh > /dev/null 2>&1 < /dev/null &"
# while setup runs (~15 min), upload the rest:
foreach ($f in "config.py","tiles_run.py","detect.py","plan_tiles.py","prompts.py","refine.py","pod_run.sh","pod_new_tiles.sh") { & $PY -X utf8 -I pod.py put $f /workspace/lu/$f }
& $PY -X utf8 -I pod.py put $env:LEVEL /workspace/lu/level.json
& $PY -X utf8 -I pod.py put $WK\keep.json /workspace/lu/keep.json
& $PY -X utf8 -I pod.py put (Get-ChildItem $WK\leonardo\leo_x4_raw.*).FullName /workspace/lu/in/input.png
# setup finished? last line must be SETUP_DONE (and TOKEN_FILE_REMOVED yes above it)
& $PY -X utf8 -I pod.py run "tail -4 /workspace/lu/setup.log"

# 4. Everything on the GPUs in one go (~2 h for Sunspine). Safe to start again after a crash: it resumes.
& $PY -X utf8 -I pod.py run "setsid nohup bash /workspace/lu/pod_run.sh $NAME > /dev/null 2>&1 < /dev/null &"
# progress (last line RUN_DONE when finished, RUN_FAILED + the line if not):
& $PY -X utf8 -I pod.py run "tail -2 /workspace/lu/run.log; tail -qn1 /workspace/lu/pass1_part*.log /workspace/lu/refine.log 2>/dev/null; nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader"

# 5. Download (pass 1 is the big one), then STOP THE POD on RunPod.
foreach ($f in "pass1_overview_10pct.jpg","plan.json","prompts.json","detect_0.json","detect_1.json","tiles.tar","refined.tar","OVERVIEW objects found.jpg") { & $PY -X utf8 -I pod.py get "/workspace/lu/work/$f" "$WK\$f" }
& $PY -X utf8 -I pod.py get /workspace/lu/versions.txt $WK\versions.txt
& $PY -X utf8 -I pod.py get /workspace/tile/out/$NAME.png $WK\pass1.png
```
**Stop the pod now** (RunPod page). The volume keeps the setup if you stop, not terminate.
```powershell
cd $WK; tar -xf tiles.tar; tar -xf refined.tar; cd $LU
# 6. LOOK at pass 1 ($WK\pass1_overview_10pct.jpg). Then your review page with Qwen's finds (port 8771):
& $PY -X utf8 -I review.py $WK\pass1.png $WK --open
#    On the page, main tab: click wrong finds out, Ctrl + click to fix a shape, New object to draw, then Export main.
# 7. Approved plan
& $PY -X utf8 -I approved.py $WK $WK\pass1.png
#    If it says "need a new refine tile first: N" (N > 0): see "Objects you drew" below, then come back here.
# 8. Paste. LOOK: $WK\map_q95.jpg and the BEFORE_AFTER pictures next to it.
& $PY -X utf8 -I paste.py $WK $WK\pass1.png $WK\map
# 9. Publish into the game (checkout in the level file's publish.repo; ~15 min). Then in that checkout add
#    levels/Frostreach/<slug>/ to .gitignore and commit Code/LevelSelection.py, Code/level_layouts.py, the card.
& $PY -X utf8 publish.py $WK\map.png
```

## Objects you drew where no refine tile was (only if step 7 says so)
`approved.py` has cut their tiles into `$WK\tiles_new\`. Start the pod again (same volume), then:
```powershell
& $PY -X utf8 -I pod.py run "setsid nohup bash /workspace/lu/pod_setup.sh > /dev/null 2>&1 < /dev/null &"   # restarts ComfyUI; installs nothing new
cd $WK; tar -cf tiles_new.tar tiles_new; cd $LU
& $PY -X utf8 -I pod.py put $WK\tiles_new.tar /workspace/lu/work/tiles_new.tar
& $PY -X utf8 -I pod.py run "tail -1 /workspace/lu/setup.log"        # wait for SETUP_DONE
& $PY -X utf8 -I pod.py run "setsid nohup bash /workspace/lu/pod_new_tiles.sh > /dev/null 2>&1 < /dev/null &"
& $PY -X utf8 -I pod.py run "tail -1 /workspace/lu/new_tiles.log"    # wait for NEW_DONE
& $PY -X utf8 -I pod.py get /workspace/lu/work/refined_new.tar $WK\refined_new.tar
# STOP THE POD. Then:
cd $WK; tar -xf refined_new.tar; Copy-Item refined_new\*.png refined\; cd $LU
# go on with step 8 (paste)
```

## If something goes wrong
- `level file ... not finished`: fill the TODO fields in the level file.
- Pod gone or restarted: the volume `/workspace` keeps models, venvs, pieces and results. Run the setup line again
  (step 3, needs the token only if a model is missing), then step 4 again: it resumes where it stopped.
- `RUN_FAILED line N`: `pod.py run "tail -20 /workspace/lu/run.log"` and the part logs in `/workspace/lu/`.
- `MISMATCH` on put/get: run the same line again.
- Unicode errors in PowerShell output: keep `-X utf8`.
- Git Bash instead of PowerShell: prefix pod.py lines with `MSYS_NO_PATHCONV=1`.

## Files
| File | Where | Does |
|---|---|---|
| `config.py` | both | process settings (07/02 values), level file loading, tile grid, prompt, label rule |
| `levels/*.json` | both | one per level: original, map size, land, objects, checklist, prompt words, spawn, publish |
| `leonardo.py` | PC | step 1 |
| `land_tiles.py` | PC | step 2 |
| `pod.py` | PC | run / put / get / secret through RunPod's SSH proxy |
| `pod_setup.sh` | pod | install (pinned) + start one ComfyUI per GPU |
| `pod_run.sh` | pod | pass 1, detection, plan, prompts, regenerate |
| `tiles_run.py` | pod | pass 1 (draw per GPU, blend) |
| `detect.py`, `plan_tiles.py`, `prompts.py`, `refine.py` | pod | steps 4-5 |
| `review.py` (+ `review_prefill.py`) | PC | step 6: finds onto the review page |
| `approved.py`, `paste.py`, `publish.py` | PC | steps 7-9 |
| `pod_new_tiles.sh` | pod | objects drawn where no refine tile was |
| `check_0702.py` | PC | proves the scripts reproduce 07/02 |

## Not covered
- Objects over 900 px (`MAX_BOX`) are dropped (a large building stays pass 1). Changing that is a new rule: ask first.
- Signposts, boats, paths: not regenerated (the polish did not improve them on 07/02).
- Detection and refine were tuned on ice objects only; a new level's object list is untested until its review.
- Determinism: same inputs, same pinned versions -> same results was seen on 07/02 for one GPU; two GPUs giving the
  same tile as one was not measured.

## Log
- 2026-12-03: built from the 07/02 scripts (`Downloads\open_models_test_2026-11-30\`). `check_0702.py`: CHECK_PASSED
  (settings, prompts, label rule, both ComfyUI requests, Leonardo size, 2-GPU split, detection image bytes, refine
  tiles, approved plan, final map = level 15 pixel for pixel). Found on the way: 07/02's detection image was made from
  pass 1's q95 JPEG (now the script's recipe). `land_tiles.py` on Sunspine's outline: 151 of 220 tiles.
  Not yet run: the pod scripts (`pod_setup.sh`, `pod_run.sh`, 2-GPU pass 1), `leonardo.py` (costs), `publish.py`.
