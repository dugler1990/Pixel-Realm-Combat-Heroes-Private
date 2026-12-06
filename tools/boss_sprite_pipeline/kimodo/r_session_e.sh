#!/usr/bin/env bash
# Move library pod session E: poses to pick (crouch, down back, down front: unpinned idles); guard up / down
# (neutral/stand <-> muaythai/guard); the steps again, Muay Thai and sword, two wordings each (a: travel-side foot first,
# the other follows the same distance; b: the other foot first, a small step), the stance width in the wording; moves
# unpinned, then pinned at both ends (make_armed_pass2.py, build_pose_pins.py). Sword run and walk (carry row) again with
# a straight path: build_path_pins.py from pass 1's take 00 (refs/). Needs in /workspace/kimodo_tools: driver.py,
# make_armed_pass2.py, build_pose_pins.py, build_path_pins.py, cells_session_e0.json, cells_session_e1.json,
# cells_session_e_paths.json, cells_session_e_kicks.json (kick heights: build_guard_pins.py --pin-height), poses/<style>/<pose>.json (anim_library/poses), refs/<take>.npz.
set -uo pipefail
cd /workspace/kimodo_tools
export HF_HOME=/workspace/hf HF_TOKEN=$(cat /workspace/hf/token) HF_HUB_ENABLE_HF_TRANSFER=0
. /workspace/kimodo-venv/bin/activate
MODEL=Kimodo-SOMA-RP-v1
mkdir -p /workspace/cons/e
python - <<'PY'
import json, subprocess, sys, numpy as np
for c in json.load(open("cells_session_e_paths.json")):
    ref = "refs/%s.npz" % c["ref"]
    subprocess.run([sys.executable, "build_path_pins.py", ref, str(len(np.load(ref)["smooth_root_pos"])), c["constraints"]], check=True)
PY
python driver.py cells_session_e_paths.json $MODEL
python - <<'PY'
import json, subprocess, sys, numpy as np
for c in json.load(open("cells_session_e_kicks.json")):
    ref = "refs/%s.npz" % c["ref"]
    subprocess.run([sys.executable, "build_guard_pins.py", "poses/muaythai/guard.json", ref, str(len(np.load(ref)["smooth_root_pos"])),
                    c["constraints"], "--way", "fullbody", "--pin-joint", "RightFoot", "--pin-height", str(c["pin_height"])], check=True)
PY
python driver.py cells_session_e_kicks.json $MODEL
python driver.py cells_session_e0.json $MODEL
python driver.py cells_session_e1.json $MODEL
python make_armed_pass2.py cells_session_e1.json /workspace/runs poses /workspace/cons/e cells_session_e2.json || exit 1
python driver.py cells_session_e2.json $MODEL
cp -r /workspace/cons/e /workspace/runs/e_cons; cp cells_session_e2.json cells_session_e_kicks.json /workspace/runs/
echo SESSION_E_DONE
