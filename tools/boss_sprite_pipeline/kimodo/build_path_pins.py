"""Straight-path pins for a run or walk (session E): he travels the way he faces.

    build_path_pins.py <ref.npz> <frames> <out.json>

The sword runs travelled 21-33 deg off his facing (2026-12-06, BVH FK: hips line at its mean, hips travel first to last
frame). The reference is the cell's own unpinned take: its start spot, its travel direction and its distance are kept;
on every frame Root2DConstraintSet pins where he stands on the straight line from that spot, evenly spaced, and his
heading to the travel direction. Only the root is pinned: legs, arms and the sword stay free.
The heading's own convention is read off the reference (its heading against its hips-line facing, mean over frames),
so the pinned heading faces the travel direction whatever the vector means.
"""
import sys

import numpy as np
import torch
import kimodo.constraints as kc
from kimodo.skeleton import SOMASkeleton77

ref, T, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
r = np.load(ref)
sr = r["smooth_root_pos"]
if len(sr) != T:
    raise SystemExit("reference has %d frames, pins asked for %d" % (len(sr), T))
skel = SOMASkeleton77()
names = list(skel.bone_order_names)
pj = r["posed_joints"]
lr = pj[:, names.index("RightLeg")][:, [0, 2]] - pj[:, names.index("LeftLeg")][:, [0, 2]]
facing = np.arctan2(lr[:, 1], -lr[:, 0])                  # forward = up x (right - left) = (lr.z, -lr.x); atan2(x, z)
hd = r["global_root_heading"]
off = np.angle(np.exp(1j * (np.arctan2(hd[:, 1], hd[:, 0]) - facing)).mean())   # heading angle - facing angle
start, end = sr[0, [0, 2]], sr[-1, [0, 2]]
d = end - start
travel = np.arctan2(d[0], d[1])                           # same convention as facing: (x, z) -> atan2(x, z)
k = np.linspace(0.0, 1.0, T)[:, None]
spots = (start[None] + k * d[None]).astype(np.float32)
a = travel + off
heading = np.tile(np.array([np.cos(a), np.sin(a)], np.float32), (T, 1))
was = np.degrees(np.angle(np.exp(1j * (travel - np.angle(np.exp(1j * facing).mean())))))
cons = [kc.Root2DConstraintSet(skel, torch.arange(T), torch.tensor(spots), global_root_heading=torch.tensor(heading))]
kc.save_constraints_lst(out, cons)
print("PATH_PINS frames %d, %.2f m, the reference travelled %+.1f deg off its facing -> %s" % (T, np.linalg.norm(d), was, out), flush=True)
