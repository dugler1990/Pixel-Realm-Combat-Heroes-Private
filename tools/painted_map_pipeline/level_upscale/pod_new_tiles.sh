#!/bin/bash
# POD, ONLY IF approved.py listed new tiles (objects the user drew where no refine tile was): prompts + regenerate for
# those tiles. Needs pod_setup.sh done and /workspace/lu/work/tiles_new.tar uploaded (RUNBOOK.md step 9).
# Log /workspace/lu/new_tiles.log, last line NEW_DONE or NEW_FAILED. Result: /workspace/lu/work/refined_new.tar
L=/workspace/lu
W=$L/work
exec > $L/new_tiles.log 2>&1
set -e
trap 'echo NEW_FAILED line $LINENO' ERR
cd $W && rm -rf tiles_new && tar -xf tiles_new.tar
. /workspace/vlm/bin/activate
CUDA_VISIBLE_DEVICES=0 python3 -u $L/prompts.py $W/tiles_new $W/prompts_new.json 0 1
deactivate
. /workspace/comfy/venv/bin/activate
python3 -u $L/refine.py $W/tiles_new $W/prompts_new.json $W/refined_new http://127.0.0.1:8188 http://127.0.0.1:8189 | tee $L/refine_new.log
grep -q REFINE_DONE $L/refine_new.log
cd $W && tar -cf refined_new.tar refined_new
echo NEW_DONE
