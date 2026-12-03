#!/usr/bin/env bash
# Move library pod session B (PLAN_move_library.md phase 3): R2 pinned (guard at first / last frame, two ways, two
# lengths) and R3a (roundhouse low / mid / high by prompt wording). Needs in /workspace/kimodo_tools: driver.py,
# build_guard_pins.py, cells_session_b.json, jobs_session_b.txt, guard.json, and session A's reference takes
# (r2_*_none_*_00.npz) in /workspace/ref.
set -uo pipefail
cd /workspace/kimodo_tools
export HF_HOME=/workspace/hf HF_TOKEN=$(cat /workspace/hf/token)
. /workspace/kimodo-venv/bin/activate
MODEL=Kimodo-SOMA-RP-v1
mkdir -p /workspace/cons/b
while read way ref frames name; do
  [ -z "$way" ] && continue
  python build_guard_pins.py guard.json /workspace/ref/$ref $frames /workspace/cons/b/$name.json --way $way 2>&1 \
    | grep -E 'GUARD_PINS|Error|reference'
done < jobs_session_b.txt
python driver.py cells_session_b.json $MODEL
cp -r /workspace/cons/b /workspace/runs/b_cons
echo SESSION_B_DONE
