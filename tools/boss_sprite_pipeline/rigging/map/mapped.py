"""One clip mapped: the pose run through a template, and what the bake keeps of it. (Checks move to map/checks in step 6.)"""
from __future__ import annotations

import numpy as np

from ..body import measure
from . import body_check
from . import pose_check as PC


def run(template, pose, values, off=()):
    template.run(pose, values, off)
    rot, loc = pose.keys()
    world = pose.world()
    frames = pose.source.frames
    jaw = next(iter(pose.held.items()), None)
    return {
        "frames": frames, "rot": rot, "loc": loc,
        "jaw": None if jaw is None else {"bone": pose.body.bones[jaw[0]], "quat": jaw[1]},
        "pose_check": pose_check(pose), "segments": len(pose.lines),
        "proportions": measure.ratios(pose.source_joints(), pose.his_joints(), pose.body.kind),
        "body_check": body(pose),
        "lengths": lengths(pose, template),
        "world": {f: {b: m[i] for b, m in world.items()} for i, f in enumerate(frames)},
        "rest_world": pose.body.rest,
        "info": [f"driving {len(pose.pairs)} bones"],
    }


def pose_check(pose):
    segs = [(p, pose.joint_of[p], pose.bone_of[p], pose.joint_of[c], pose.bone_of[c]) for p, c in pose.lines.items()]
    worst, frames = {}, pose.source.frames
    for i, f in enumerate(frames):
        if PC.sample(f, frames[0], frames[-1]):
            PC.measure(segs, {j: pose.source_at(p)[i] for p, j, _ in pose.pairs}, {b: pose.at(p)[i] for p, _, b in pose.pairs}, worst, f)
    return PC.report(worst, pose.pairs)


def lengths(pose, template):
    if template.name != "human":
        return None
    from .steps.place import limb_lift
    ratio, lift = limb_lift(pose, "leg")
    r = lambda d: {k: round(v, 4) for k, v in d.items()}
    return {"stick": r(pose.source_sizes), "his": r(pose.his_sizes), "leg_ratio": round(ratio, 4), "floor_lift": round(float(lift[2]), 4)}


def body(pose):
    if not pose.source.dt:
        return {"skipped": "clip has no frame time"}
    his = {p: pose.at(p) for p, _, _ in pose.pairs}
    stick = {p: pose.source_at(p) for p, _, _ in pose.pairs}
    top = False
    for end, part in pose.body.kind.ends:
        tip = pose.source_end(end)
        if tip is None or part not in pose.bone_of:
            continue
        b = pose.bone_of[part]
        m = pose.world()[b]
        if part in pose.body.tops:
            top = True
            his[end] = (m @ (np.linalg.inv(pose.body.rest[b]) @ np.array([*pose.body.tops[part], 1.0])))[:, :3]
        else:
            his[end] = m[:, :3, 3] + m[:, :3, 1] * float(pose.body.length[b]) * pose.body.scale
        stick[end] = tip
    targets = {limb.end: limb.target for limb in pose.limbs.values() if limb.target is not None}
    tubes = {p: pose.tube(p) for p in pose.body.tubes if pose.has_tube(p)}
    parts = {p: {"seg": list(zip(a, b)), "r": r} for p, (a, b, r) in tubes.items()}
    return dict(body_check.measure(his, stick, pose.source.frames, pose.source.dt, targets=targets, parts=parts),
                head_end="mesh top" if top else "bone tail")
