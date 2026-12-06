#!/bin/bash
# POD, PART 1: pass 1 and object detection, both GPUs busy, no waiting on this PC.
#   bash /workspace/lu/pod_pass1.sh <name> [pass1_only]   (start it with setsid nohup, see RUNBOOK.md; pass1_only: stop
#   after pass 1 and its overview, no detection)
# Needs: pod_setup.sh done; /workspace/lu/{*.py, level.json, keep.json, in/input.png} uploaded.
# 1 pass 1, one part per GPU (any count) -> blend -> /workspace/tile/out/<name>.png
# 2 detection image (half, q90) + review image (quarter) -> free ComfyUI's GPU memory -> Qwen, one part per GPU -> finds.json
# Every step skips what is already done: after a crash, run it again. Log /workspace/lu/pass1.log, last line
# PASS1_DONE or PASS1_FAILED. The pod then stays on for the review (reruns of Qwen from the settings panel).
NAME=$1
L=/workspace/lu
W=$L/work
exec > $L/pass1.log 2>&1
set -e
trap 'echo PASS1_FAILED line $LINENO' ERR
mkdir -p $W
cd /workspace
comfy() { . /workspace/comfy/venv/bin/activate; }
vlm() { . /workspace/vlm/bin/activate; }
both() { local ok=0; for p in $PIDS; do wait $p || ok=1; done; PIDS=; return $ok; }   # wait for every part
G=$(nvidia-smi -L | wc -l)   # GPUs on this pod: one part per GPU, any count
P1=/workspace/tile/out/$NAME.png
echo "== $(date -u +%T) pass 1 on $G GPU(s)"
if [ ! -f $P1 ]; then
  comfy
  for i in $(seq 0 $((G - 1))); do python3 -u $L/tiles_run.py draw $NAME $L/in/input.png $L/keep.json $i $G $((8188 + i)) > $L/pass1_part$i.log 2>&1 & PIDS="$PIDS $!"; done
  both || { tail -3 $L/pass1_part*.log; false; }
  python3 -u $L/tiles_run.py blend $NAME $L/in/input.png $L/keep.json
  deactivate
fi
echo "== $(date -u +%T) images"
comfy
[ -f $W/review_image.png ] || python3 -u $L/detect.py image $P1 $W/detect_image.jpg $W/review_image.png
python3 - <<PY
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
im = Image.open("$W/review_image.png"); im.resize((im.width * 4 // 10, im.height * 4 // 10), Image.LANCZOS).save("$W/pass1_overview_10pct.jpg", quality=90)
PY
deactivate
if [ "$2" = "pass1_only" ]; then md5sum $P1; echo PASS1_DONE; exit 0; fi   # no detection (setup ran pass1_only)
echo "== $(date -u +%T) detection"
if [ "$(ls $W/detect_*.json 2>/dev/null | wc -l)" != "$G" ]; then
  rm -f $W/detect_*.json
  for i in $(seq 0 $((G - 1))); do curl -s -X POST -H 'Content-Type: application/json' -d '{"unload_models": true, "free_memory": true}' 127.0.0.1:$((8188 + i))/free; done
  sleep 5
  vlm
  for i in $(seq 0 $((G - 1))); do CUDA_VISIBLE_DEVICES=$i python3 -u $L/detect.py level $W/detect_image.jpg $L/keep.json $W/detect_$i.json $i $G > $L/detect_$i.log 2>&1 & PIDS="$PIDS $!"; done
  both || { tail -3 $L/detect_*.log; false; }
  deactivate
fi
comfy; python3 -u $L/finds.py $W/finds.json $W/detect_*.json; deactivate
md5sum $P1
echo PASS1_DONE
