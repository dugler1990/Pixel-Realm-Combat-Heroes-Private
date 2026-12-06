# Runbook: a level picture -> a playable full-size level (pass 1 + objects regenerated)

The 07/02 method (level 15, "Frostreach 07/02 Refined"), as scripts. No agent needed. Every number is in `config.py`
(the 07/02 values); everything about one level is in its file in `levels/`. History and what was tried: `NOTES.md`.
Proof the scripts reproduce 07/02: `check_0702.py` (last run: see the log at the bottom).

## The method
1. **Original**: the level's starting picture (the one that was split into the grid).
2. **Leonardo** x4 of the whole picture, one call (<= 105 MP).
3. **Pass 1** (pod): Leonardo result stretched to map size; Flux.1-dev redraws it in 1408 px tiles (overlap 256) from
   noise, held by the jasperai ControlNet at 0.6, no prompt; tiles blended. Only tiles that touch land are drawn.
4. **Find objects** (pod): Qwen2.5-VL-7B looks at the map piece by piece: yes/no per keyword, then boxes.
5. **You review** on your review page, the pod still on: take out wrong finds, draw missing ones. A keyword finds too
   little or too much: change its settings in the settings panel (wording, gate question, min / max size, view) and
   **Rerun Qwen** for that keyword. Then Export main.
6. **Redraw only what you approved** (pod), as a run (runs/NNN): refine tiles around your outlines, each with its
   keyword's recipe (`b2`: img2img 0.7 of pass 1 + jasperai 0.5) and draw scale (1), + a prompt from Qwen's yes/no
   checklist. An object too big for a tile gets its own large tile. Each run's redraws are versions in results.json.
7. **Paste**: each item's chosen version (choices.json) inside its outline; everything else stays pass 1 pixel for pixel.
8. **Publish** as a new playable level with the player spawn.

## Keyword settings (level file, per object; the settings panel writes them)
| setting | default | means |
|---|---|---|
| `ask` | (level file) | what Qwen is asked to find |
| `gate` | (level file) | yes/no question asked first; no "yes" = Qwen does not look for boxes there |
| `min_box` | 100 | finds with a side under this (map px) are dropped |
| `max_box` | none | finds with a side over this are dropped (07/02 ran with 900) |
| `view` | 1408 | map px Qwen sees at once; bigger sees big objects whole (and small ones less well) |
| `recipe` | `b2` | how its objects are redrawn: a name in config.py `RECIPES` (workflow + settings) |
| `draw_scale` | 1 | how big its objects are drawn vs the map: 2 = cut at half a tile, drawn at a full tile, shrunk back |

## What you need
- RunPod account; an A40 pod (any GPU count: the scripts count them; 2 halves the time), PyTorch template (torch 2.8, CUDA 12.8), **300 GB volume**.
- Hugging Face token of an account that accepted the FLUX.1-dev licence (copied to the clipboard when asked).
- Leonardo API key in env `LEONARDO_API_KEY`. About $2.80 a level.
- SSH key `C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Private\ppp` (the key RunPod has).
- Your review page `C:\Users\Douglas\sam3local-review-page` (branch feat/review-page) with its `.venv`.
- Time: setup ~15 min; pass 1 ~1 min a land tile per GPU (Sunspine ~151 land tiles: ~80 min); detection ~5 min;
  your review (pod on); regenerate ~15 min for ~25 tiles; pass 1 download ~30-60 min (runs during your review).

## Run it (PowerShell). Every step prints a DONE line or stops with the reason.
```powershell
# --- once per PowerShell window ---
$LU = "C:\Users\Douglas\Pixel-Realm-level-upscale\tools\painted_map_pipeline\level_upscale"   # after merge: the main checkout
$PY = "C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Private\Code\sprite_venv\Scripts\python.exe"
cd $LU
$env:LEVEL = "$LU\levels\sunspine_7x6.json"     # the level file; fill every TODO in it first (scripts refuse otherwise)
$NAME = "sunspine_7x6"                            # short name for this run's files
$WK = "$LU\work\$NAME"; New-Item -ItemType Directory -Force "$WK\review" | Out-Null

# 1. Leonardo (this PC, ~5 min, ~$2.80). LOOK: $WK\leonardo\OVERVIEW_10pct.png
& $PY -X utf8 leonardo.py $WK\leonardo
# 2. Land tiles (this PC). LOOK: $WK\keep_overview.png - green drawn, red skipped; no painted land in a red-only tile.
& $PY -X utf8 land_tiles.py $WK\keep.json

# 3. Pod: start it on RunPod; copy its Connect "SSH" line's user@host
$env:POD = "<id>@ssh.runpod.io"; $env:POD_KEY = "C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Private\ppp"
# if Connect shows "SSH over exposed TCP" (root@IP -p PORT): files go by scp, 373 MB in 25 s instead of ~45 min
$env:POD_DIRECT = "<IP>:<PORT>"
# copy the Hugging Face token to the clipboard, then:
& $PY -X utf8 -I pod.py secret /root/.hf_token
& $PY -X utf8 -I pod.py put pod_setup.sh /workspace/lu/pod_setup.sh
& $PY -X utf8 -I pod.py run "setsid nohup bash /workspace/lu/pod_setup.sh > /dev/null 2>&1 < /dev/null &"
# while setup runs (~15 min), upload the rest:
foreach ($f in "config.py","tiling.py","tiles_run.py","detect.py","finds.py","approved.py","prompts.py","refine.py","workflows.py","pod_pass1.sh","pod_objects.sh") { & $PY -X utf8 -I pod.py put $f /workspace/lu/$f }
& $PY -X utf8 -I pod.py put $env:LEVEL /workspace/lu/level.json
& $PY -X utf8 -I pod.py put $WK\keep.json /workspace/lu/keep.json
& $PY -X utf8 -I pod.py put (Get-ChildItem $WK\leonardo\leo_x4_raw.*).FullName /workspace/lu/in/input.png
# setup finished? last line must be SETUP_DONE (and TOKEN_FILE_REMOVED yes above it)
& $PY -X utf8 -I pod.py run "tail -4 /workspace/lu/setup.log"

# 4. Pass 1 + detection, one part per GPU (any count; ~1.5 h for Sunspine on 2, ~3 h on 1). Safe to start again after a crash: it resumes.
& $PY -X utf8 -I pod.py run "setsid nohup bash /workspace/lu/pod_pass1.sh $NAME > /dev/null 2>&1 < /dev/null &"
# progress (last line PASS1_DONE when finished, PASS1_FAILED + the line if not):
& $PY -X utf8 -I pod.py run "tail -2 /workspace/lu/pass1.log; tail -qn1 /workspace/lu/pass1_part*.log 2>/dev/null; nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader"

# 5. What the review needs (small), then start the pass-1 download in its own window (long; runs during the review).
$det = (& $PY -X utf8 -I pod.py run "cd /workspace/lu/work; ls detect_*.json") -split "\s+" | Where-Object { $_ -like "detect_*.json" }   # one per GPU
foreach ($f in @("finds.json","pass1_overview_10pct.jpg") + $det) { & $PY -X utf8 -I pod.py get "/workspace/lu/work/$f" "$WK\$f" }
& $PY -X utf8 -I pod.py get /workspace/lu/work/review_image.png $WK\review\whole_map.png
& $PY -X utf8 -I pod.py get /workspace/lu/versions.txt $WK\versions.txt
Start-Process powershell -ArgumentList "-NoExit","-Command","`$env:POD='$env:POD'; `$env:POD_KEY='$env:POD_KEY'; cd '$LU'; & '$PY' -X utf8 -I pod.py get /workspace/tile/out/$NAME.png '$WK\pass1.png'"

# 6. LOOK at pass 1 ($WK\pass1_overview_10pct.jpg). Then the review page (port 8771) + settings panel (port 8772):
& $PY -X utf8 -I review.py $WK --open
#    Review page, main tab: click wrong finds out, Ctrl + click to fix a shape, New object to draw a missing one.
#    Settings panel: change a keyword's settings, Rerun Qwen (pod, ~1-5 min), RELOAD the review page; repeat as needed.
#    Done: Export main on the review page.
#
# 7-9 ON THE PAGE, Result tab (the panel does the pod work; POD / POD_KEY / POD_DIRECT set before review.py):
#    Redraw all of main not done -> the pod redraws (a run, ~15 min on 2 GPUs; the log shows progress).
#    Each object then shows in place: click to step pass 1 / its redraws; ticks and New / Pass 1 per keyword.
#    More: click grey (not redrawn) objects or Draw area (land that does not match), pick a recipe / draw scale if
#    wanted, Redraw picked: only those go to the pod, as a new run; their new versions are added.
#    Accept: paste -> $WK\map.png. Publish: shows the game's level menu (taken cells with their card, not pickable);
#    click an open cell, check the slug and card name (a new slug is suggested), Publish here (~15 min).
#    A taken cell or a slug already in the game is refused: no level is ever replaced.
#    Stop the pod when no more redraws are wanted (Accept and Publish do not need it).
#
# 7-9 BY HAND (fallback, same steps):
# 7. Redraw what you approved (pod, ~15 min on 2 GPUs): the export becomes a run (runs/NNN), only it goes to the pod
$RUN = (& $PY -X utf8 -I runs.py export $WK) -replace "RUN ", ""
& $PY -X utf8 -I pod.py put $WK\runs\$RUN\items.json /workspace/lu/runs/$RUN/items.json
& $PY -X utf8 -I pod.py put $env:LEVEL /workspace/lu/level.json
& $PY -X utf8 -I pod.py run "setsid nohup bash /workspace/lu/pod_objects.sh $NAME $RUN > /dev/null 2>&1 < /dev/null &"
& $PY -X utf8 -I pod.py run "tail -3 /workspace/lu/objects_$RUN.log"   # wait for OBJECTS_DONE
& $PY -X utf8 -I pod.py get /workspace/lu/runs/$RUN/refined.tar $WK\runs\$RUN\refined.tar
cd $WK\runs\$RUN; tar -xf refined.tar; cd $LU
& $PY -X utf8 -I runs.py import $WK $RUN                               # its redraws become versions in results.json
# the pass-1 download window must say GOT ... (not MISMATCH) before you stop the pod
```
**Stop the pod now** (RunPod page). The volume keeps everything if you stop, not terminate.
```powershell
# 8. Paste: each item its chosen version ($WK\choices.json; not listed = its latest), or pass 1.
#    LOOK: $WK\map_q95.jpg and the BEFORE_AFTER pictures next to it.
& $PY -X utf8 -I paste.py $WK $WK\pass1.png $WK\map
# 9. Publish into the game as a new level (checkout in the level file's publish.repo; ~15 min). Then in that checkout
#    add levels/Frostreach/<slug>/ to .gitignore and commit Code/LevelSelection.py, Code/level_layouts.py, the card.
#    --slot ROW,COL is 0-based (row 3 column 3 of the menu = 2,2); refused if taken. --slug / --title override the
#    level file's. --replace rebuilds an existing slug in its own cell.
& $PY -X utf8 publish.py $WK\map.png --slug <new_slug> --title "<Card name>" --slot 2,2
```

## If something goes wrong
- `level file ... not finished`: fill the TODO fields in the level file.
- Pod gone or restarted: the volume `/workspace` keeps models, venvs, pieces and results. Run the setup line again
  (step 3; needs the token only if a model is missing), then the step you were at: it resumes.
- `PASS1_FAILED` / `OBJECTS_FAILED line N`: `pod.py run "tail -20 /workspace/lu/pass1.log"` (or objects.log) and the
  part logs in `/workspace/lu/`.
- A rerun says FAILED: the panel shows why; `/workspace/lu/rerun_<keyword>_0.log` on the pod.
- `MISMATCH` on put/get: run the same line again.
- Unicode errors in PowerShell output: keep `-X utf8`.
- Git Bash instead of PowerShell: prefix pod.py lines with `MSYS_NO_PATHCONV=1`.

## Files
| File | Where | Does |
|---|---|---|
| `config.py` | both | process settings (07/02 values), redraw recipes, keyword defaults, level file, grids, prompt, label rule |
| `tiling.py` | both | merging finds, refine tiles (normal and large, any draw scale), review outlines |
| `runs.py` | PC | runs (what goes to the pod), results.json (versions), choices |
| `workflows.py` | pod | recipe -> ComfyUI graph |
| `levels/*.json` | both | one per level: original, map size, land, keywords, checklist, prompt words, spawn, publish |
| `leonardo.py`, `land_tiles.py` | PC | steps 1-2 |
| `pod.py` | PC | run / put / get / secret through RunPod's SSH proxy |
| `pod_setup.sh` | pod | install (pinned) + start one ComfyUI per GPU |
| `pod_pass1.sh` | pod | pass 1, detection image, detection, finds |
| `tiles_run.py`, `detect.py`, `finds.py` | pod | pass 1 (draw per GPU, blend); Qwen detection; finds |
| `review.py` (+ `review_prefill.py`), `review_panel.py` | PC | finds on the review page; settings panel with Rerun Qwen |
| `pod_objects.sh` | pod | one run: tiles, prompts, redraw |
| `approved.py`, `prompts.py`, `refine.py` | pod | a run's tiles (per recipe and draw scale); prompts; redraw |
| `paste.py`, `publish.py` | PC | steps 7-8 |
| `menu.py` | PC | the game's level menu: open / taken cells, the no-replace checks of publish |
| `check_0702.py` | PC | proves the scripts reproduce 07/02 |

## Not covered
- Signposts, boats, paths: not regenerated on 07/02 (the polish did not improve them); add them as keywords to try.
- Detection and regeneration were tuned on ice objects only; a new level's keywords are untested until its review.
- Draw scale other than 1: untested on the pod (PLAN_result_tab.md step 5).
- Determinism: same inputs, same pinned versions -> same results was seen on 07/02 for one GPU; two GPUs giving the
  same tile as one was not measured. A rerun of one keyword asks Qwen about that keyword alone, which can differ from
  the first run that asked about all keywords of the same view together.

## Log
- 2026-12-03: built from the 07/02 scripts (`Downloads\open_models_test_2026-11-30\`). `check_0702.py`: CHECK_PASSED
  (settings, prompts, label rule, both ComfyUI requests, Leonardo size, 2-GPU split, detection image bytes, refine
  tiles, approved plan, final map = level 15 pixel for pixel). Found on the way: 07/02's detection image was made from
  pass 1's q95 JPEG (now the script's recipe). `land_tiles.py` on Sunspine's outline: 151 of 220 tiles.
- 2026-12-03: keyword settings (min/max size, view, wording; no max by default), large refine tiles (two ways),
  settings panel with Rerun Qwen, regenerate after the review. `check_0702.py`: CHECK_PASSED (adds: detection jobs,
  approved tiles from 07/02's export, large tile geometry). Panel's page update tested on the real review page with
  07/02's finds (keyword replaced, hand-drawn kept, other keywords kept).
  Not yet run: the pod scripts, `leonardo.py` (costs), `publish.py`, Rerun Qwen end to end (needs the pod).
- 2026-12-06: runs, recipes, draw scale, results/choices (PLAN_result_tab.md step 1); the bigger/shrink pair removed.
  `check_0702.py`: CHECK_PASSED (07/02's plan imported as a run, all chosen -> level 15 pixel for pixel). Sunspine:
  new tiles from the export = the pod's plan (37); paste all new = the old paste with "bigger" pixel for pixel; all
  pass 1 = pass 1. Sunspine's first redraw is run 001.
- 2026-12-06: Result tab (review page 0fa05fc+) and the panel's results / choose / accept / redraw / publish.
  Checked without a pod: the tab shows Sunspine's 79 redraws in place; choose steps pass 1 -> redraw; Accept with all
  new = the step-1 map pixel for pixel. Not yet run: Redraw from the page (needs a pod), draw scale 2, Publish.
- 2026-12-06: Publish from the page made Sunspine Refined (level 16, row 3 column 2). Then Publish got a menu picker
  (menu.py): the page shows the 3 x 4 menu with each taken cell's card; only an open cell can be picked. publish.py and
  the panel refuse a taken cell, a slug already in the game, a bad slug or card name, before building. Checked: the
  menu read from the game repo (11 taken, open: row 3 column 3); each refusal from publish.py and the panel. Not run: a
  publish through the picker (would add a level).
