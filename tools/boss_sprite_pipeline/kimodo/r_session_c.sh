#!/usr/bin/env bash
# Move library pod session C (PLAN_move_library.md R3c): high and styled kicks, unpinned then guard-pinned, plus the
# foot-pin cell; guard idles for boxing, Shaolin and a plain stand. Needs in /workspace/kimodo_tools: driver.py,
# build_guard_pins.py, make_session_c2.py, cells_session_c1.json, guard.json.
set -uo pipefail
cd /workspace/kimodo_tools
export HF_HOME=/workspace/hf HF_TOKEN=$(cat /workspace/hf/token)
. /workspace/kimodo-venv/bin/activate
MODEL=Kimodo-SOMA-RP-v1
python driver.py cells_session_c1.json $MODEL
python make_session_c2.py cells_session_c1.json /workspace/runs guard.json /workspace/cons/c cells_session_c2.json || exit 1
python driver.py cells_session_c2.json $MODEL
cp -r /workspace/cons/c /workspace/runs/c_cons; cp cells_session_c2.json /workspace/runs/
echo SESSION_C_DONE
