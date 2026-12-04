#!/bin/bash
# POD, PART 2 (after your review): regenerate only the objects you approved.
#   bash /workspace/lu/pod_objects.sh <name>
# Needs: pod_pass1.sh done; /workspace/lu/work/polygons.json (your Export main) and level.json uploaded.
# approved.py (refine tiles, large ones cut twice) -> prompts (Qwen, one part per GPU) -> regenerate (one ComfyUI per GPU)
# -> refined.tar. Log /workspace/lu/objects.log, last line OBJECTS_DONE or OBJECTS_FAILED. Safe to run again.
NAME=$1
L=/workspace/lu
W=$L/work
exec > $L/objects.log 2>&1
set -e
trap 'echo OBJECTS_FAILED line $LINENO' ERR
cd /workspace
both() { local ok=0; for p in $PIDS; do wait $p || ok=1; done; PIDS=; return $ok; }
G=$(nvidia-smi -L | wc -l)   # GPUs on this pod: one part per GPU, any count
P1=/workspace/tile/out/$NAME.png
. /workspace/comfy/venv/bin/activate
if [ "$(md5sum < $W/polygons.json)" != "$(cat $W/approved.md5 2>/dev/null)" ]; then   # a new approval: new tiles
  rm -rf $W/tiles $W/refined $W/prompts*.json
  python3 -u $L/approved.py $W/polygons.json $P1 $W
  md5sum < $W/polygons.json > $W/approved.md5
fi
deactivate
if [ ! -f $W/prompts.json ]; then
  . /workspace/vlm/bin/activate
  rm -f $W/prompts_*.json
  for i in $(seq 0 $((G - 1))); do CUDA_VISIBLE_DEVICES=$i python3 -u $L/prompts.py $W/tiles $W/prompts_$i.json $i $G > $L/prompts_$i.log 2>&1 & PIDS="$PIDS $!"; done
  both || { tail -3 $L/prompts_*.log; false; }
  python3 -u $L/prompts.py merge $W/prompts.json $W/prompts_*.json
  deactivate
fi
. /workspace/comfy/venv/bin/activate
python3 -u $L/refine.py $W/tiles $W/prompts.json $W/refined $(for i in $(seq 0 $((G - 1))); do echo http://127.0.0.1:$((8188 + i)); done) | tee $L/refine.log
grep -q REFINE_DONE $L/refine.log
cd $W && tar -cf refined.tar refined plan_approved.json prompts.json
echo OBJECTS_DONE
