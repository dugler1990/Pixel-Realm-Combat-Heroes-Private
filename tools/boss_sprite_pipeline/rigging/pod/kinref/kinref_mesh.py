"""On the pod, run from Kinematic Refinement's src/ with its python: our npz (rigging/sources/kinref.source_skin, blender/kinref_target)
-> its mesh file (what src/preprocess/preprocess_mesh.py writes from an FBX through aPyOpenGL), without FBX or aPyOpenGL.

    python kinref_mesh.py <our.npz> <skeleton.bvh (sources/kinref.write_bvh, same npz)> <out.npz>

Joint order: the skeleton as their loader reads it (fairmotion, End Sites as joints, normalized to its T-pose), so the
weight columns follow it. Weights: by joint name (ours are their names); End-Site joints none. bind_xform_inv: the inverse
of each joint's T-pose transform in that normalized skeleton (identity turns). Normals: area-weighted face normals.
Body part per vertex: the part of its strongest joint (their JOINT_GROUPS, compute_vertex_part_indices). uv 0,
albedo 1 (their loader does not read them). Prints the joints' distance from our npz's own joints (should be 0).
"""
import sys

import numpy as np
from fairmotion.data import bvh

from utils.motion_utils import motion_normalize_h2s

NAMES_END = {"Head_End": "HeadTop_End", "LeftToeBase_End": "LeftToe_End", "RightToeBase_End": "RightToe_End",
             "LeftHand_End": "LeftHandMiddle1", "RightHand_End": "RightHandMiddle1"}   # as sources/kinref.END wrote them
JOINT_GROUPS = {                                                    # preprocess_mesh.py, verbatim
    "body": {"Hips", "Spine", "Spine1", "Spine2"},
    "head": {"Neck", "Head", "Head_End"},
    "lleg": {"LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToe", "LeftToeBase", "LeftToeBase_End"},
    "rleg": {"RightUpLeg", "RightLeg", "RightFoot", "RightToe", "RightToeBase", "RightToeBase_End"},
    "larm": {"LeftShoulder", "LeftArm", "LeftForeArm"},
    "lhand": {"LeftHand", "LeftHand_End"},
    "rarm": {"RightShoulder", "RightArm", "RightForeArm"},
    "rhand": {"RightHand", "RightHand_End"},
}
PART_NAME_TO_INDEX = {"body": 0, "head": 1, "larm": 2, "rarm": 3, "lleg": 4, "rleg": 5, "lhand": 6, "rhand": 7}


def main(src, skel_bvh, out):
    z = np.load(src)
    ours = [str(x).split(":")[-1] for x in z["vgrp_label"]]
    m = bvh.load(skel_bvh, ignore_root_skel=True, ee_as_joint=True)
    sk = motion_normalize_h2s(m, False)[0].skel
    names = [j.name for j in sk.joints]
    unknown = [n for n in names if n not in ours and n not in NAMES_END]
    assert not unknown, f"joints with no match: {unknown}"
    xg = np.array([j.xform_global for j in sk.joints])
    cors = z["vgrp_cors"].astype(float)
    shift = xg[0, :3, 3] - cors[ours.index("Hips")]                 # their normalize puts the root over the origin
    cors = cors + shift
    pos_err = max(float(np.linalg.norm(xg[i, :3, 3] - cors[ours.index(NAMES_END.get(n, n))])) for i, n in enumerate(names))
    w_ours = z["lbs_weights"].astype(np.float32)
    skin_w = np.zeros((len(w_ours), len(names)), np.float32)
    for i, n in enumerate(names):
        if n not in NAMES_END:
            skin_w[:, i] = w_ours[:, ours.index(n)]
    vp, face = (z["verts"] + shift).astype(np.float32), z["faces"].astype(np.int64)
    fn = np.cross(vp[face[:, 1]] - vp[face[:, 0]], vp[face[:, 2]] - vp[face[:, 0]])
    vn = np.zeros_like(vp)
    for k in range(3):
        np.add.at(vn, face[:, k], fn)
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
    part_of_joint = np.array([next(PART_NAME_TO_INDEX[p] for p, s in JOINT_GROUPS.items() if n in s) for n in names])
    vidx_part = part_of_joint[np.argmax(skin_w, axis=1)].astype(np.int32)
    joint_class = np.eye(8, dtype=np.float32)[part_of_joint]
    np.savez(out, vp=vp, vn=vn.astype(np.float32), skin_w=skin_w, uv=np.zeros((len(vp), 2), np.float32),
             albedo=np.ones((len(vp), 3), np.float32), bind_xform_inv=np.linalg.inv(xg).astype(np.float32),
             face=face.astype(np.int32), joint_class=joint_class, vidx_part=vidx_part)
    print("MESH", out, len(vp), "verts", len(names), "joints; shift", np.round(shift, 3).tolist(),
          "; joints vs our npz worst", round(pos_err, 4),
          "; parts", np.bincount(vidx_part, minlength=8).tolist(), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
