#!/usr/bin/env bash
# Move library pod session E: poses to pick (crouch, down back, down front: unpinned idles), guard up / down
# (neutral/stand <-> muaythai/guard) and the four Muay Thai steps again with the stance width in the wording (session D's
# went to 0.64-0.97 of his height from 0.46); moves unpinned, then pinned at both ends. Pins: the weapons chat's
# make_armed_pass2.py + build_pose_pins.py (feat/weapons kimodo/, uploaded, not copied). Needs in /workspace/kimodo_tools:
# driver.py, make_armed_pass2.py, build_pose_pins.py, cells_session_e0.json, cells_session_e1.json,
# poses/<style>/<pose>.json (anim_library/poses).
set -uo pipefail
cd /workspace/kimodo_tools
export HF_HOME=/workspace/hf HF_TOKEN=$(cat /workspace/hf/token) HF_HUB_ENABLE_HF_TRANSFER=0
. /workspace/kimodo-venv/bin/activate
MODEL=Kimodo-SOMA-RP-v1
python driver.py cells_session_e0.json $MODEL
python driver.py cells_session_e1.json $MODEL
python make_armed_pass2.py cells_session_e1.json /workspace/runs poses /workspace/cons/e cells_session_e2.json || exit 1
python driver.py cells_session_e2.json $MODEL
cp -r /workspace/cons/e /workspace/runs/e_cons; cp cells_session_e2.json /workspace/runs/
echo SESSION_E_DONE
