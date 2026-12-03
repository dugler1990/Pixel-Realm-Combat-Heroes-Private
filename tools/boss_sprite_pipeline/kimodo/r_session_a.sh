#!/usr/bin/env bash
# Move library pod session A (PLAN_move_library.md phase 2): R1 pins, R2 unpinned cells, the Muay Thai guard idle.
# Two driver runs (the pins are built from the first run's control take), then the pin report.
set -uo pipefail
cd /workspace/kimodo_tools
export HF_HOME=/workspace/hf HF_TOKEN=$(cat /workspace/hf/token)
. /workspace/kimodo-venv/bin/activate
MODEL=Kimodo-SOMA-RP-v1          # the model the barb batches used (gpu_box/pod_session.sh)
mkdir -p /workspace/cons/r1

python driver.py cells_session_a.json $MODEL
python build_pins.py /workspace/runs/r1_control/r1_control_00.npz /workspace/cons/r1 2>&1 | grep -E 'PINS|TARGETS|Error|missing'
python -c "from kimodo.skeleton import SOMASkeleton77 as S; import json; json.dump(list(S().bone_order_names), open('/workspace/cons/r1/names77.json', 'w'))"
python driver.py cells_r1_pins.json $MODEL
python pin_report.py /workspace/cons/r1/targets.json /workspace/runs/r1_control /workspace/runs/r1_control_nopost \
  /workspace/runs/r1_pin_s30_post /workspace/runs/r1_pin_s30_nopost /workspace/runs/r1_pin_s77_post /workspace/runs/r1_pin_s77_nopost \
  | tee /workspace/runs/r1_pin_report.txt
cp -r /workspace/cons/r1 /workspace/runs/r1_cons
echo SESSION_A_DONE
