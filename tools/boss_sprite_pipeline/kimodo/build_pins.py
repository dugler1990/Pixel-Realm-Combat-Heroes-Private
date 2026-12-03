"""R1 pin files (PLAN_move_library.md): one joint pinned at the control's middle frame F to where the control put it
at another frame G. No typed targets: every number comes from the control clip.

    build_pins.py <control.npz> <out_dir> [--joints RightHand,RightFoot]

Kimodo's saved constraint keeps local joint rotations and the root position only; joint positions are recomputed
from them when the file is loaded (seen in kimodo/constraints.py and in the saved json, 2026-12-03). So a pin
cannot move one joint's position alone: the file must hold a whole real pose whose rotations put the joint there.
For each joint, G = the frame where it is farthest from its own position at F; pins_<joint>.json pins that joint at
frame F with the control's full pose of frame G (all rotations, root, root path). targets.json holds F, G, the
target and the control's position at F, for pin_report.py.
"""
import argparse
import json
import os

import numpy as np
import torch
import kimodo.constraints as kc
from kimodo.skeleton import SOMASkeleton77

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
skel = SOMASkeleton77()
names = list(skel.bone_order_names)
if pos.shape[1] != len(names):
    raise SystemExit("npz has %d joints, SOMASkeleton77 has %d" % (pos.shape[1], len(names)))

targets = {}
for j in a.joints.split(","):
    i = names.index(j)
    G = int(np.argmax(np.linalg.norm(pos[:, i] - pos[F, i], axis=1)))
    targets[j] = {"G": G, "target": pos[G, i].tolist(), "control_at_F": pos[F, i].tolist(),
                  "control_gap_m": float(np.linalg.norm(pos[G, i] - pos[F, i]))}
    cs = kc.EndEffectorConstraintSet(skel, torch.tensor([F]), torch.tensor(pos[G:G + 1]), torch.tensor(rot[G:G + 1]),
                                     torch.tensor(root2d[G:G + 1]), joint_names=[j])
    p = os.path.join(a.out_dir, "pins_%s.json" % j)
    kc.save_constraints_lst(p, [cs])
    print("PINS", j, "frame", F, "<- pose of frame", G, "->", p, flush=True)

json.dump({"control": os.path.abspath(a.npz), "frames": T, "F": F, "joints": targets},
          open(os.path.join(a.out_dir, "targets.json"), "w"), indent=1)
print("TARGETS F=%d of %d:" % (F, T), {j: (t["G"], round(t["control_gap_m"], 3)) for j, t in targets.items()}, flush=True)
