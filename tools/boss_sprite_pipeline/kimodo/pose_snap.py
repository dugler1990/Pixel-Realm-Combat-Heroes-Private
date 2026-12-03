"""Pose snap (PLAN_move_library.md §6): ease a clip's first and last frames onto named poses, on the BVH.

    pose_snap.py <clip.bvh> <start_pose.json|-> <end_pose.json|-> <out.bvh> [--snap-frames N]

Poses are anim_library/poses/<style>/<pose>.json (`bvh_frame`: one frame of the same Kimodo BVH skeleton).
- every joint by local rotation (slerp); Hips: the pose's rotation with the clip's own heading (turn about up, y);
- Hips height eases to the pose's; where he stands (x, z) stays the clip's;
- frame 0 is the start pose exactly, easing into the clip by frame N; the last frame is the end pose exactly;
- `-` for a pose leaves that end of the clip as it is.
Settings (kimodo/move_settings.json): snap_frames (N), snap_ease; --snap-frames overrides N for a trial.
Prints SNAP_CHECK: the largest joint correction (deg) at the first and last frame, and per foot the slide added
over each snap window (cm of horizontal travel, after minus before).
"""
import argparse
import json
import os

import numpy as np
from scipy.spatial.transform import Rotation as Rot, Slerp

HERE = os.path.dirname(os.path.abspath(__file__))
FEET = ("LeftFoot", "RightFoot")


def read_bvh(path):
    lines = open(path).read().split("\n")
    m = next(i for i, l in enumerate(lines) if l.strip() == "MOTION")
    joints, parents, offsets, chans, stack = [], [], [], [], []
    for l in lines[:m]:
        t = l.split()
        if not t:
            continue
        if t[0] in ("ROOT", "JOINT"):
            joints.append(t[1]); parents.append(stack[-1] if stack else -1); offsets.append(None); chans.append([])
            pending = len(joints) - 1
        elif t[0] == "End":
            pending = None
        elif t[0] == "{":
            stack.append(pending if pending is not None else -2)
        elif t[0] == "}":
            stack.pop()
        elif t[0] == "OFFSET" and pending is not None and offsets[pending] is None:
            offsets[pending] = [float(v) for v in t[1:4]]
        elif t[0] == "CHANNELS":
            chans[pending] = t[2:]
    parents = [p if p >= 0 else -1 for p in parents]
    data = np.array([[float(v) for v in l.split()] for l in lines[m + 3:] if l.strip()])
    return {"head": lines[:m + 3], "joints": joints, "parents": parents, "offsets": np.array(offsets),
            "chans": chans, "data": data}


def split(b, data=None):
    """data rows -> per joint (rotation, position or None)."""
    data = b["data"] if data is None else data
    rots, poss, col = [], [], 0
    for ch in b["chans"]:
        rc = [c[0] for c in ch if c.endswith("rotation")]
        ri = [col + k for k, c in enumerate(ch) if c.endswith("rotation")]
        pi = [col + k for k, c in enumerate(ch) if c.endswith("position")]
        rots.append(Rot.from_euler("".join(rc), data[:, ri], degrees=True))
        poss.append(data[:, pi] if pi else None)
        col += len(ch)
    return rots, poss


def join(b, rots, poss):
    cols = []
    for ch, r, p in zip(b["chans"], rots, poss):
        order = "".join(c[0] for c in ch if c.endswith("rotation"))
        e, k = r.as_euler(order, degrees=True), 0
        for c in ch:
            if c.endswith("position"):
                cols.append(p[:, "XYZ".index(c[0])])
            else:
                cols.append(e[:, k]); k += 1
    return np.stack(cols, 1)


def fk(b, rots, poss):
    T, J = len(b["data"]), len(b["joints"])
    gr, gp = [None] * J, np.zeros((T, J, 3))
    for j in range(J):
        p = b["parents"][j]
        loc = poss[j] if poss[j] is not None else np.tile(b["offsets"][j], (T, 1))
        if p < 0:
            gr[j], gp[:, j] = rots[j], loc
        else:
            gr[j] = gr[p] * rots[j]
            gp[:, j] = gp[:, p] + gr[p].apply(loc)
    return gp


def yaw(r):
    """Turn about up (y) of each rotation: the twist part about y."""
    q = r.as_quat()                                   # x y z w
    tw = np.stack([np.zeros(len(q)), q[:, 1], np.zeros(len(q)), q[:, 3]], 1)
    return Rot.from_quat(tw / np.linalg.norm(tw, axis=1, keepdims=True))


def ease(x, kind):
    if kind == "smoothstep":
        return x * x * (3 - 2 * x)
    if kind == "linear":
        return x
    raise SystemExit("snap_ease %r unknown" % kind)


def pose_rows(b, pose_path):
    if pose_path == "-":
        return None
    row = np.array([[float(v) for v in json.load(open(pose_path))["bvh_frame"].split()]])
    if row.shape[1] != b["data"].shape[1]:
        raise SystemExit("pose %s has %d channels, clip %d" % (pose_path, row.shape[1], b["data"].shape[1]))
    return split(b, row)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clip"); ap.add_argument("start"); ap.add_argument("end"); ap.add_argument("out")
    ap.add_argument("--snap-frames", type=int)
    a = ap.parse_args()
    st = json.load(open(os.path.join(HERE, "move_settings.json")))
    N = a.snap_frames or st["snap_frames"]
    if not isinstance(N, int):
        raise SystemExit("snap_frames is not set (R2 sets it): pass --snap-frames for a trial")
    b = read_bvh(a.clip)
    T = len(b["data"])
    rots, poss = split(b)
    hips = b["joints"].index("Hips")
    before = fk(b, rots, poss)
    new_r = [Rot.from_quat(r.as_quat()) for r in rots]
    new_p = [None if p is None else p.copy() for p in poss]
    check = {}
    for end, path in (("start", a.start), ("end", a.end)):
        pr = pose_rows(b, path)
        if pr is None:
            continue
        prot, ppos = pr
        frames = np.arange(N + 1) if end == "start" else np.arange(T - 1 - N, T)
        w = ease(np.linspace(0, 1, N + 1), st["snap_ease"])      # weight of the clip
        if end == "end":
            w = w[::-1]
        worst = (0.0, "")
        edge = 0 if end == "start" else T - 1
        for j in range(len(b["joints"])):
            target = prot[j][np.zeros(len(frames), int)]
            if j == hips:                                            # the pose's body, the clip's heading
                target = yaw(rots[j][frames]) * yaw(prot[j]).inv()[np.zeros(len(frames), int)] * target
            src = rots[j][frames]
            q = []
            for k in range(len(frames)):
                pair = Rot.from_quat(np.stack([target[k].as_quat(), src[k].as_quat()]))
                q.append(Slerp([0, 1], pair)([w[k]]).as_quat()[0])
            q = np.array(q)
            all_q = new_r[j].as_quat(); all_q[frames] = q; new_r[j] = Rot.from_quat(all_q)
            if j != b["joints"].index("Root"):
                deg = np.degrees((rots[j][edge] * target[0 if end == "start" else -1].inv()).magnitude())
                if deg > worst[0]:
                    worst = (float(deg), b["joints"][j])
            if poss[j] is not None and j == hips:                    # height eases, x / z stay
                new_p[j][frames, 1] = w * poss[j][frames, 1] + (1 - w) * ppos[j][0, 1]
        after = fk(b, new_r, new_p)
        slide = {}
        for f in FEET:
            i = b["joints"].index(f)
            tb = np.linalg.norm(np.diff(before[frames][:, i][:, [0, 2]], axis=0), axis=1).sum()
            ta = np.linalg.norm(np.diff(after[frames][:, i][:, [0, 2]], axis=0), axis=1).sum()
            slide[f] = round(float(ta - tb), 1)
        check[end] = {"worst_deg": round(worst[0], 1), "joint": worst[1], "slide_added_cm": slide}
    rows = join(b, new_r, new_p)
    with open(a.out, "w") as fh:
        fh.write("\n".join(b["head"]) + "\n")
        for r in rows:
            fh.write(" ".join("%.6f" % v for v in r) + "\n")
    print("SNAP_CHECK %s N=%d %s" % (os.path.basename(a.out), N, json.dumps(check)), flush=True)


if __name__ == "__main__":
    main()
