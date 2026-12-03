"""R1 pin files (PLAN_move_library.md): joints pinned at one mid-clip frame to where the control clip put them
at another frame. No typed targets: every number comes from the control clip.

    build_pins.py <control.npz> <out_dir> [--joints RightHand,RightFoot]

F = the control's middle frame (frames // 2). For each joint, G = the frame where it is farthest from its own
position at F; the pin puts it at F where it was at G, with its rotation at G (position and rotation from one
frame). The root path at F is the control's own. The same pins are written built on each skeleton:
  pins_s30.json  on SOMASkeleton30: what driver.py's header says constraint files are built against
  pins_s77.json  on SOMASkeleton77: what build_cons.py, build_cons2.py and build_twohand_cons.py use
plus targets.json (F, G, target, control position at F, per joint) for pin_report.py.
"""
import argparse
import json
import os

import numpy as np
import torch
import kimodo.constraints as kc
from kimodo.skeleton import SOMASkeleton30, SOMASkeleton77

ap = argparse.ArgumentParser()
ap.add_argument("npz")
ap.add_argument("out_dir")
ap.add_argument("--joints", default="RightHand,RightFoot")
a = ap.parse_args()
os.makedirs(a.out_dir, exist_ok=True)

d = np.load(a.npz, allow_pickle=True)
pos = np.asarray(d["posed_joints"], dtype=np.float32)        # (T, 77, 3)
rot = np.asarray(d["global_rot_mats"], dtype=np.float32)     # (T, 77, 3, 3)
root2d = np.asarray(d["smooth_root_pos"], dtype=np.float32)[:, [0, 2]]
T = len(pos)
F = T // 2
s77 = SOMASkeleton77()
n77 = list(s77.bone_order_names)
if pos.shape[1] != len(n77):
    raise SystemExit("npz has %d joints, SOMASkeleton77 has %d" % (pos.shape[1], len(n77)))
joints = a.joints.split(",")

tpos, trot, targets = pos[F].copy(), rot[F].copy(), {}
for j in joints:
    i = n77.index(j)
    G = int(np.argmax(np.linalg.norm(pos[:, i] - pos[F, i], axis=1)))
    tpos[i], trot[i] = pos[G, i], rot[G, i]
    targets[j] = {"G": G, "target": pos[G, i].tolist(), "control_at_F": pos[F, i].tolist(),
                  "control_gap_m": float(np.linalg.norm(pos[G, i] - pos[F, i]))}

idx = torch.tensor([F])
sr = torch.tensor(root2d[F:F + 1])
for tag, skel in (("s30", SOMASkeleton30()), ("s77", s77)):
    names = list(skel.bone_order_names)
    missing = [n for n in names if n not in n77]
    if missing:
        raise SystemExit("%s joints not in the 77: %s" % (tag, missing))
    sel = [n77.index(n) for n in names]
    gp = torch.tensor(tpos[sel])[None]
    gr = torch.tensor(trot[sel])[None]
    cs = kc.EndEffectorConstraintSet(skel, idx, gp, gr, sr, joint_names=joints)
    p = os.path.join(a.out_dir, "pins_%s.json" % tag)
    kc.save_constraints_lst(p, [cs])
    print("PINS", tag, len(names), "joints ->", p, flush=True)

json.dump({"control": os.path.abspath(a.npz), "frames": T, "F": F, "joints": targets},
          open(os.path.join(a.out_dir, "targets.json"), "w"), indent=1)
print("TARGETS F=%d of %d:" % (F, T), {j: (t["G"], round(t["control_gap_m"], 3)) for j, t in targets.items()}, flush=True)
