#!/usr/bin/env bash
# Session E after the kicks, one model load for e0 + e1 (r_session_e.sh loaded the model once per cells file; 2026-12-06).
# Waits for the running kicks driver, then: e0 + e1 in one driver call, pass 2 pins, e2, copies.
set -uo pipefail
cd /workspace/kimodo_tools
export HF_HOME=/workspace/hf HF_TOKEN=$(cat /workspace/hf/token) HF_HUB_ENABLE_HF_TRANSFER=0
. /workspace/kimodo-venv/bin/activate
MODEL=Kimodo-SOMA-RP-v1
while pgrep -f "driver.py cells_session_e_kicks.json" > /dev/null; do sleep 5; done
python -c "import json; json.dump(json.load(open('cells_session_e0.json')) + json.load(open('cells_session_e1.json')), open('cells_session_e01.json', 'w'), indent=1)"
python driver.py cells_session_e01.json $MODEL
python make_armed_pass2.py cells_session_e1.json /workspace/runs poses /workspace/cons/e cells_session_e2.json || exit 1
python driver.py cells_session_e2.json $MODEL
cp -r /workspace/cons/e /workspace/runs/e_cons; cp cells_session_e2.json cells_session_e_kicks.json /workspace/runs/
echo SESSION_E_DONE
