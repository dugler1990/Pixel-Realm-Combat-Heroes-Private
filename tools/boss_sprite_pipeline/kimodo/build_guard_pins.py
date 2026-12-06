"""R2 pin files (PLAN_move_library.md): a guard pose pinned at a clip's first and last frame.

    build_guard_pins.py <pose.json> <ref.npz> <frames> <out.json> --way fullbody|endeff

The pose (anim_library/poses/...) is placed at the reference take's own spot and heading on each pinned frame
(frame 0 and frames-1), so a travelling move (a roll) keeps its travel: turned about up (y) to the reference's
heading, moved to its smooth root (x, z); height as the pose has it. The reference is the same cell's unpinned take.
  fullbody  FullBodyConstraintSet: every joint
  endeff    EndEffectorConstraintSet on both hands and feet, plus Root2DConstraintSet (where he stands, heading)
A saved constraint keeps joint rotations and the root only (R1, 2026-12-03), so both pin a whole real pose.
  --pin-joint J   also pin joint J (EndEffector) at the reference's frame where J is highest, with the reference's
                  own pose of that frame (R3c: a kick's foot held at the best take's height).
  --pin-height H  with --pin-joint: that frame moved up or down so J is at height H (m, the reference's y). A saved
                  pin keeps rotations and the root only (R1), so the whole frame is moved, not the joint: FK then
                  puts J at H. Session E kick heights: H from the guard pose (low mid-thigh, mid chest, high head).
"""
import argparse
import json

import numpy as np
import torch
import kimodo.constraints as kc
from kimodo.skeleton import SOMASkeleton77

ap = argparse.ArgumentParser()
ap.add_argument("pose"); ap.add_argument("ref"); ap.add_argument("frames", type=int); ap.add_argument("out")
ap.add_argument("--way", required=True, choices=("fullbody", "endeff"))
ap.add_argument("--pin-joint")
ap.add_argument("--pin-height", type=float)
a = ap.parse_args()

p = json.load(open(a.pose))
pj, pr = np.array(p["posed_joints"], np.float32), np.array(p["global_rot_mats"], np.float32)
psr, ph = np.array(p["smooth_root_pos"], np.float32), np.array(p["global_root_heading"], np.float32)
r = np.load(a.ref)
T = a.frames
if len(r["smooth_root_pos"]) != T:
    raise SystemExit("reference has %d frames, pins asked for %d" % (len(r["smooth_root_pos"]), T))


def placed(f):
    """The pose turned to the reference's heading and moved to its spot at frame f."""
    d = np.arctan2(r["global_root_heading"][f][1], r["global_root_heading"][f][0]) - np.arctan2(ph[1], ph[0])
    c, s = np.cos(d), np.sin(d)
    ry = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], np.float32)
    o_old = np.array([psr[0], 0, psr[2]], np.float32)
    o_new = np.array([r["smooth_root_pos"][f][0], 0, r["smooth_root_pos"][f][2]], np.float32)
    return ((pj - o_old) @ ry.T + o_new, ry @ pr, o_new[[0, 2]],
            np.array([np.cos(np.arctan2(ph[1], ph[0]) + d), np.sin(np.arctan2(ph[1], ph[0]) + d)], np.float32))


frames = [0, T - 1]
P = [placed(f) for f in frames]
gp = torch.tensor(np.stack([x[0] for x in P])); gr = torch.tensor(np.stack([x[1] for x in P]))
sr = torch.tensor(np.stack([x[2] for x in P])); hd = torch.tensor(np.stack([x[3] for x in P]))
idx = torch.tensor(frames)
skel = SOMASkeleton77()
if a.way == "fullbody":
    cons = [kc.FullBodyConstraintSet(skel, idx, gp, gr)]
else:
    cons = [kc.EndEffectorConstraintSet(skel, idx, gp, gr, sr, joint_names=["LeftHand", "RightHand", "LeftFoot", "RightFoot"]),
            kc.Root2DConstraintSet(skel, idx, sr, global_root_heading=hd)]
msg = ""
if a.pin_joint:
    j = list(skel.bone_order_names).index(a.pin_joint)
    g = int(np.argmax(r["posed_joints"][:, j, 1]))
    if g in frames:
        raise SystemExit("%s is highest on a guard frame (%d)" % (a.pin_joint, g))
    at = r["posed_joints"][g:g + 1].astype(np.float32).copy()
    was = float(at[0, j, 1])
    if a.pin_height is not None:
        at[..., 1] += a.pin_height - was
    cons.append(kc.EndEffectorConstraintSet(
        skel, torch.tensor([g]), torch.tensor(at),
        torch.tensor(r["global_rot_mats"][g:g + 1].astype(np.float32)),
        torch.tensor(r["smooth_root_pos"][g:g + 1][:, [0, 2]].astype(np.float32)), joint_names=[a.pin_joint]))
    msg = " + %s at frame %d (%.2f m%s)" % (a.pin_joint, g, at[0, j, 1], "" if a.pin_height is None else ", ref %.2f" % was)
kc.save_constraints_lst(a.out, cons)
print("GUARD_PINS", a.way, "frames", frames, msg, "->", a.out, flush=True)
