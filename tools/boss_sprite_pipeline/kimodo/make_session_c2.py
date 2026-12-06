"""Pod session C, pass 2 (PLAN_move_library.md R3c): from pass 1's unpinned takes, build the guard pins for every
kick cell and the foot-pin cell, and write cells_session_c2.json.

    python make_session_c2.py <cells_session_c1.json> <runs_dir> <guard.json> <cons_dir> <out_cells.json>

- each kick cell (a "kick" field): same prompt / duration / seed, the guard pinned whole-body on its first and last
  frame, placed on take 00's own spot and heading (build_guard_pins.py --way fullbody);
- c_footpin: the standing-kick take whose right foot goes highest; its own cell's prompt / duration, seed
  FOOTPIN_SEED, the guard pins plus the right foot pinned at that take's highest-foot frame with that take's own pose
  (--pin-joint RightFoot), so every sample reaches that height.
"""
import json
import os
import subprocess
import sys

import numpy as np

FOOTPIN_SEED = 777            # a seed of its own: not the take the pose came from
c1, runs, guard, cons, out = sys.argv[1:6]
cells = json.load(open(c1))
os.makedirs(cons, exist_ok=True)


def pins(ref, frames, name, extra=()):
    path = os.path.join(cons, name + ".json")
    r = subprocess.run([sys.executable, "build_guard_pins.py", guard, ref, str(frames), path, "--way", "fullbody", *extra],
                       capture_output=True, text=True)
    print("\n".join(l for l in (r.stdout + r.stderr).splitlines() if "GUARD_PINS" in l or "Error" in l or "highest" in l))
    return path if r.returncode == 0 else None


def peak(npz, joint=None):
    z = np.load(npz)
    return float(z["posed_joints"][:, joint, 1].max())


from kimodo.skeleton import SOMASkeleton77
RF = list(SOMASkeleton77().bone_order_names).index("RightFoot")

c2, best = [], None
for c in cells:
    if "kick" not in c:
        continue
    takes = sorted(f for f in os.listdir(os.path.join(runs, c["name"])) if f.endswith(".npz"))
    ref = os.path.join(runs, c["name"], takes[0])
    frames = len(np.load(ref)["smooth_root_pos"])
    p = pins(ref, frames, c["name"] + "_pin")
    if p:
        c2.append({**{k: c[k] for k in ("prompt", "duration", "samples", "seed")}, "name": c["name"] + "_pin", "constraints": p})
    if c["kick"] == "standing":
        for t in takes:
            h = peak(os.path.join(runs, c["name"], t), RF)
            print("PEAK", c["name"], t, "right foot %.2f m" % h)
            if best is None or h > best[0]:
                best = (h, c, os.path.join(runs, c["name"], t))
if best is None:
    json.dump(c2, open(sys.argv[5], "w"), indent=1); print("CELLS_C2", len(c2), "->", sys.argv[5]); sys.exit(0)
h, c, ref = best
frames = len(np.load(ref)["smooth_root_pos"])
p = pins(ref, frames, "c_footpin", ("--pin-joint", "RightFoot"))
print("FOOTPIN from", os.path.basename(ref), "right foot %.2f m" % h)
if p:
    c2.append({"name": "c_footpin", "prompt": c["prompt"], "duration": c["duration"], "samples": c["samples"],
               "seed": FOOTPIN_SEED, "constraints": p, "foot_from": os.path.basename(ref)})
json.dump(c2, open(out, "w"), indent=1)
print("CELLS_C2", len(c2), "->", out)
