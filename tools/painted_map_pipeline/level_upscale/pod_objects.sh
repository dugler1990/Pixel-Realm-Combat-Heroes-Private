#!/bin/bash
# POD, A REDRAW RUN: redraw only the items of one run (runs.py made its items.json on this PC).
#   bash /workspace/lu/pod_objects.sh <name> <run>          e.g. sunspine_7x6 001
# Needs: pass 1 at /workspace/tile/out/<name>.png; /workspace/lu/runs/<run>/items.json and level.json uploaded.
# approved.py (tiles per recipe and draw scale) -> prompts (Qwen, one part per GPU) -> redraw (one ComfyUI per GPU,
# each tile with its recipe) -> runs/<run>/refined.tar. Log /workspace/lu/objects_<run>.log, last line OBJECTS_DONE or
# OBJECTS_FAILED. Safe to run again (resumes).
NAME=$1
RUN=$2
L=/workspace/lu
W=$L/runs/$RUN
exec > $L/objects_$RUN.log 2>&1
set -e
trap 'echo OBJECTS_FAILED line $LINENO' ERR
cd /workspace
both() { local ok=0; for p in $PIDS; do wait $p || ok=1; done; PIDS=; return $ok; }
G=$(nvidia-smi -L | wc -l)   # GPUs on this pod: one part per GPU, any count
P1=/workspace/tile/out/$NAME.png
. /workspace/comfy/venv/bin/activate
if [ "$(md5sum < $W/items.json)" != "$(cat $W/items.md5 2>/dev/null)" ]; then   # new items: new tiles
  rm -rf $W/tiles $W/refined $W/prompts*.json
  python3 -u $L/approved.py $W/items.json $P1 $W
  md5sum < $W/items.json > $W/items.md5
fi
deactivate
if [ ! -f $W/prompts.json ]; then
  . /workspace/vlm/bin/activate
  rm -f $W/prompts_*.json
  for i in $(seq 0 $((G - 1))); do CUDA_VISIBLE_DEVICES=$i python3 -u $L/prompts.py $W/tiles $W/prompts_$i.json $i $G > $L/prompts_${RUN}_$i.log 2>&1 & PIDS="$PIDS $!"; done
  both || { tail -3 $L/prompts_${RUN}_*.log; false; }
  python3 -u $L/prompts.py merge $W/prompts.json $W/prompts_*.json
  deactivate
fi
. /workspace/comfy/venv/bin/activate
python3 -u $L/refine.py $W $(for i in $(seq 0 $((G - 1))); do echo http://127.0.0.1:$((8188 + i)); done) | tee $L/refine_$RUN.log
grep -q REFINE_DONE $L/refine_$RUN.log
cd $W && tar -cf refined.tar refined plan.json prompts.json
echo OBJECTS_DONE
