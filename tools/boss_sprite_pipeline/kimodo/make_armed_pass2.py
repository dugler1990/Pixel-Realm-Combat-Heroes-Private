"""Armed clips pass 2, the pinned half (PLAN_armed_clips.md step 7): from the unpinned takes of cells_armed_moves.json,
build each cell's pins and write the pinned cells.

    python make_armed_pass2.py <cells_armed_moves.json> <runs_dir> <poses_dir> <cons_dir> <out_cells.json>

Each cell names `start_pose` and `end_pose` (null = that end free), files <poses_dir>/<pose>.json. Its pinned cell
<name>_pin keeps the prompt / duration / samples / seed and pins the poses whole-body on the first and last frame,
placed on take 00's own spot and heading (build_pose_pins.py). As make_session_c2.py does for the kicks.
"""
import json
import os
import subprocess
import sys

import numpy as np

c1, runs, poses, cons, out = sys.argv[1:6]
os.makedirs(cons, exist_ok=True)
c2 = []
for c in json.load(open(c1)):
    ends = [os.path.join(poses, p + ".json") if p else "none" for p in (c.get("start_pose"), c.get("end_pose"))]
    missing = [p for p in ends if p != "none" and not os.path.isfile(p)]
    if missing:
        print("SKIP", c["name"], "no pose file", missing)
        continue
    takes = sorted(f for f in os.listdir(os.path.join(runs, c["name"])) if f.endswith(".npz"))
    ref = os.path.join(runs, c["name"], takes[0])
    frames = len(np.load(ref)["smooth_root_pos"])
    path = os.path.join(cons, c["name"] + "_pin.json")
    r = subprocess.run([sys.executable, "build_pose_pins.py", *ends, ref, str(frames), path], capture_output=True, text=True)
    print("\n".join(l for l in (r.stdout + r.stderr).splitlines() if "POSE_PINS" in l or "Error" in l or "frames" in l))
    if r.returncode == 0:
        c2.append({**{k: c[k] for k in ("prompt", "duration", "samples", "seed")}, "name": c["name"] + "_pin", "constraints": path})
json.dump(c2, open(out, "w"), indent=1)
print("PASS2_CELLS", len(c2), "->", out)
