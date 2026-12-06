"""Pass 2 pin files (PLAN_armed_clips.md step 6): one pose pinned on a clip's first frame, another (or the same) on its
last. build_guard_pins.py pins one pose on both; a draw or a sheathe starts on one stance and ends on another.

    build_pose_pins.py <start_pose.json|none> <end_pose.json|none> <ref.npz> <frames> <out.json>

Whole-body pins (FullBodyConstraintSet: a saved constraint keeps a whole pose only, PROCESS_move_library.md). Each
pose (anim_library/poses/...) is placed at the reference take's own spot and heading on its frame, as
build_guard_pins.py does: turned about up (y) to the reference's heading, moved to its smooth root (x, z); height
as the pose has it. The reference is the same cell's unpinned take. `none` leaves that end free (a hit starts
anywhere).
"""
import json
import sys

import numpy as np


def placed(pose, ref, f):
    """The pose's joints and rotations turned to the reference's heading and moved to its spot at frame f."""
    pj, pr = np.array(pose["posed_joints"], np.float32), np.array(pose["global_rot_mats"], np.float32)
    psr, ph = np.array(pose["smooth_root_pos"], np.float32), np.array(pose["global_root_heading"], np.float32)
    d = np.arctan2(ref["global_root_heading"][f][1], ref["global_root_heading"][f][0]) - np.arctan2(ph[1], ph[0])
    c, s = np.cos(d), np.sin(d)
    ry = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], np.float32)
    o_old = np.array([psr[0], 0, psr[2]], np.float32)
    o_new = np.array([ref["smooth_root_pos"][f][0], 0, ref["smooth_root_pos"][f][2]], np.float32)
    return (pj - o_old) @ ry.T + o_new, ry @ pr


def main(argv):
    if len(argv) != 5:
        raise SystemExit(__doc__)
    start, end, ref_path, frames, out = argv
    import torch
    import kimodo.constraints as kc
    from kimodo.skeleton import SOMASkeleton77
    ref, T = np.load(ref_path), int(frames)
    if len(ref["smooth_root_pos"]) != T:
        raise SystemExit("reference has %d frames, pins asked for %d" % (len(ref["smooth_root_pos"]), T))
    pins = [(f, json.load(open(p))) for f, p in ((0, start), (T - 1, end)) if p != "none"]
    if not pins:
        raise SystemExit("no pose given for either end")
    P = [placed(pose, ref, f) for f, pose in pins]
    cons = [kc.FullBodyConstraintSet(SOMASkeleton77(), torch.tensor([f for f, _ in pins]),
                                     torch.tensor(np.stack([x[0] for x in P])), torch.tensor(np.stack([x[1] for x in P])))]
    kc.save_constraints_lst(out, cons)
    print("POSE_PINS", [(f, pose["name"]) for f, pose in pins], "->", out, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
