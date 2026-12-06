#!/usr/bin/env bash
# Armed clips pass 2 on the pod (PLAN_armed_clips.md step 7): moves unpinned, pins built from them, moves pinned.
# Needs in /workspace/kimodo_tools: driver.py, build_pose_pins.py, make_armed_pass2.py, cells_armed_moves.json,
# poses/<style>/<pose>.json (anim_library/poses).
set -uo pipefail
cd /workspace/kimodo_tools
export HF_HOME=/workspace/hf HF_TOKEN=$(cat /workspace/hf/token) HF_HUB_ENABLE_HF_TRANSFER=0
. /workspace/kimodo-venv/bin/activate
MODEL=Kimodo-SOMA-RP-v1
python driver.py cells_armed_moves.json $MODEL
python make_armed_pass2.py cells_armed_moves.json /workspace/runs poses /workspace/cons/armed cells_armed_moves_pin.json || exit 1
python driver.py cells_armed_moves_pin.json $MODEL
cp -r /workspace/cons/armed /workspace/runs/armed_cons; cp cells_armed_moves_pin.json /workspace/runs/
echo ARMED_PASS2_DONE
