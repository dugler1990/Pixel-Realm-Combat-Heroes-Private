#!/bin/bash
# POD RUN: everything that needs a GPU, in one go, both GPUs busy, no waiting on this PC.
#   bash /workspace/lu/pod_run.sh <name>        (start it with setsid nohup, see RUNBOOK.md)
# Needs: pod_setup.sh done; /workspace/lu/{*.py, level.json, keep.json, in/input.png} uploaded.
# 1 pass 1, two halves (one per GPU) -> blend -> /workspace/tile/out/<name>.png
# 2 detection image (half size, q90) -> free ComfyUI's GPU memory -> Qwen detection, two halves (one per GPU)
# 3 plan of refine tiles -> prompts (Qwen, two halves) -> regenerate (both ComfyUI servers)
# 4 small files for this PC: pass-1 overview, tiles.tar, refined.tar
# Every step skips what is already done: after a crash, run it again. Log /workspace/lu/run.log, last line RUN_DONE or RUN_FAILED.
NAME=$1
L=/workspace/lu
W=$L/work
exec > $L/run.log 2>&1
set -e
trap 'echo RUN_FAILED line $LINENO' ERR
mkdir -p $W
cd /workspace
comfy() { . /workspace/comfy/venv/bin/activate; }
vlm() { . /workspace/vlm/bin/activate; }
both() { local ok=0; for p in $PIDS; do wait $p || ok=1; done; PIDS=; return $ok; }   # wait for the two halves
P1=/workspace/tile/out/$NAME.png
echo "== $(date -u +%T) pass 1"
if [ ! -f $P1 ]; then
  comfy
  for i in 0 1; do python3 -u $L/tiles_run.py draw $NAME $L/in/input.png $L/keep.json $i 2 $((8188 + i)) > $L/pass1_part$i.log 2>&1 & PIDS="$PIDS $!"; done
  both || { tail -3 $L/pass1_part*.log; false; }
  python3 -u $L/tiles_run.py blend $NAME $L/in/input.png $L/keep.json
  deactivate
fi
echo "== $(date -u +%T) detection"
if [ ! -f $W/detect_0.json ] || [ ! -f $W/detect_1.json ]; then
  comfy; [ -f $W/detect_image.jpg ] || python3 -u $L/detect.py image $P1 $W/detect_image.jpg; deactivate
  for port in 8188 8189; do curl -s -X POST -H 'Content-Type: application/json' -d '{"unload_models": true, "free_memory": true}' 127.0.0.1:$port/free; done
  sleep 5
  vlm
  for i in 0 1; do CUDA_VISIBLE_DEVICES=$i python3 -u $L/detect.py level $W/detect_image.jpg $L/keep.json $W/detect_$i.json $i 2 > $L/detect_$i.log 2>&1 & PIDS="$PIDS $!"; done
  both || { tail -3 $L/detect_*.log; false; }
  deactivate
fi
echo "== $(date -u +%T) plan"
comfy; [ -f $W/plan.json ] || python3 -u $L/plan_tiles.py $P1 $W $W/detect_0.json $W/detect_1.json; deactivate
echo "== $(date -u +%T) prompts"
if [ ! -f $W/prompts.json ]; then
  vlm
  for i in 0 1; do CUDA_VISIBLE_DEVICES=$i python3 -u $L/prompts.py $W/tiles $W/prompts_$i.json $i 2 > $L/prompts_$i.log 2>&1 & PIDS="$PIDS $!"; done
  both || { tail -3 $L/prompts_*.log; false; }
  python3 -u $L/prompts.py merge $W/prompts.json $W/prompts_0.json $W/prompts_1.json
  deactivate
fi
echo "== $(date -u +%T) regenerate objects"
comfy
python3 -u $L/refine.py $W/tiles $W/prompts.json $W/refined http://127.0.0.1:8188 http://127.0.0.1:8189 | tee $L/refine.log
grep -q REFINE_DONE $L/refine.log
echo "== $(date -u +%T) files for this PC"
python3 - <<PY
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
im = Image.open("$P1"); im.resize((im.width // 10, im.height // 10), Image.LANCZOS).save("$W/pass1_overview_10pct.jpg", quality=90)
PY
cd $W && tar -cf tiles.tar tiles && tar -cf refined.tar refined
md5sum $P1
echo RUN_DONE
