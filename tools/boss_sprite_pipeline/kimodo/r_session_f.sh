#!/usr/bin/env bash
# Move library pod session F: his redo notes (session D) with pins instead of words (build_move_pins.py), the steps with
# travel and a mid-step guard, all in ONE driver call (one model load, PROCESS_move_library.md Method).
# Needs in /workspace/kimodo_tools: driver.py, build_move_pins.py, cells_session_f.json, poses/<style>/<pose>.json,
# refs/<ref>.npz (each cell's "ref": session D / E unpinned take).
set -uo pipefail
cd /workspace/kimodo_tools
export HF_HOME=/workspace/hf HF_TOKEN=$(cat /workspace/hf/token) HF_HUB_ENABLE_HF_TRANSFER=0
. /workspace/kimodo-venv/bin/activate
MODEL=Kimodo-SOMA-RP-v1
mkdir -p /workspace/cons/f
python - <<'PY'
import json, subprocess, sys, numpy as np
for c in json.load(open("cells_session_f.json")):
    ref = "refs/%s.npz" % c["ref"]
    subprocess.run([sys.executable, "build_move_pins.py", "poses", ref, str(len(np.load(ref)["smooth_root_pos"])), c["constraints"],
                    json.dumps(c["pins"])], check=True)
PY
python driver.py cells_session_f.json $MODEL
cp -r /workspace/cons/f /workspace/runs/f_cons; cp cells_session_f.json /workspace/runs/
echo SESSION_F_DONE
