"""R1 read-out (PLAN_move_library.md): how far each pinned joint lands from its target at the pinned frame.

    pin_report.py <targets.json> <run_dir> [<run_dir> ...]

Reads every <run_dir>/*.npz (posed_joints, 77 joints, metres) at targets.json's frame F and prints, per take and
joint, the distance to the target. The control's own takes (unpinned) are the baseline: a pin works when its
takes land much closer than the control's. Numpy only: runs on the pod or here after the sync.
"""
import glob
import json
import os
import sys

import numpy as np

# SOMASkeleton77.bone_order_names is needed to find a joint's column; it is saved beside targets.json by
# r_session_a.sh (names77.json) so this runs without Kimodo installed.
tg = json.load(open(sys.argv[1]))
names = json.load(open(os.path.join(os.path.dirname(os.path.abspath(sys.argv[1])), "names77.json")))
F = tg["F"]
rows = []
for run in sys.argv[2:]:
    for p in sorted(glob.glob(os.path.join(run, "*.npz"))):
        pos = np.load(p)["posed_joints"]
        if len(pos) != tg["frames"]:
            print("SKIP %s: %d frames, pins built for %d" % (os.path.basename(p), len(pos), tg["frames"]))
            continue
        for j, t in tg["joints"].items():
            dist = float(np.linalg.norm(pos[F, names.index(j)] - np.array(t["target"])))
            rows.append((os.path.basename(run), os.path.basename(p), j, dist))
for r in rows:
    print("PIN %-22s %-28s %-10s %.3f m" % r)
print("PIN_DONE %d takes x joints; control gap per joint:" % len(rows),
      {j: round(t["control_gap_m"], 3) for j, t in tg["joints"].items()})
