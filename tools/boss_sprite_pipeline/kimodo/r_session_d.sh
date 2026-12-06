#!/usr/bin/env bash
# Move library pod session D (PLAN_move_library.md phase 5 slice): the Muay Thai guard's gaps (move_tree), unpinned then
# guard-pinned whole-body on take 00's spot. Needs in /workspace/kimodo_tools: driver.py,
# build_guard_pins.py, make_session_c2.py, cells_session_d1.json, guard.json.
set -uo pipefail
cd /workspace/kimodo_tools
export HF_HOME=/workspace/hf HF_TOKEN=$(cat /workspace/hf/token)
. /workspace/kimodo-venv/bin/activate
MODEL=Kimodo-SOMA-RP-v1
python driver.py cells_session_d1.json $MODEL
python make_session_c2.py cells_session_d1.json /workspace/runs guard.json /workspace/cons/d cells_session_d2.json || exit 1
python driver.py cells_session_d2.json $MODEL
cp -r /workspace/cons/d /workspace/runs/d_cons; cp cells_session_d2.json /workspace/runs/
echo SESSION_D_DONE
