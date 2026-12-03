"""Line parts up with the source: the orientation each part starts from, and the source pose that counts as its start.

  world rotation(t) = source(t) . source(start)^-1 . start

start is the part's rest rotation, turned (where bind is on) by the smallest rotation that lines it up with the source at the
reference pose. Bind off: the part keeps its rest orientation and plays the change from the reference on top.

Reference pose: "frame1" (the clip's first frame, graded good), "tpose" (the BVH header's rest), or an idle pose's
rotations, handed in."""
from __future__ import annotations

import numpy as np

from ...blocks.settings import Setting
from ...blocks.step import Step
from ...blocks.vectors import Y, ncols, rot_between, unit

SETTINGS = [
    Setting("reference_pose", "str", "pose the parts are lined up at: frame1, tpose, or an idle_pose.json path", default="frame1"),
    Setting("bind_default", "bool", "line every paired part up unless listed in bind", default=True),
    Setting("bind", "roles_bool", "per-part line-up, overriding bind_default", default={}),
    # bone_y folds the barb's hips (149.3 deg: UniRig's hip bone axis is not the source's); joint does not (2026-11-21)
    Setting("bind_axis", "choice", "bone_y: aim each bone's own +Y axis (graded barb bake); joint: aim the joint-to-joint "
            "line; a part with no line keeps the +Y rule", default="bone_y", choices=("bone_y", "joint")),
]


def run(pose, s, on):
    first = {p: pose.source.world[j][0] for p, j, _ in pose.pairs}
    ref = {p: pose.reference[j] for p, j, _ in pose.pairs if j in pose.reference}
    if s["reference_pose"] == "tpose" and not ref:
        ref = {p: ncols(pose.source_rest[j][:3, :3]) for p, j, _ in pose.pairs}
    for p, _, b in pose.pairs:
        bound = bool(s["bind"].get(p, s["bind_default"]))
        rest = ncols(pose.body.rest[b][:3, :3])
        pose.start[p] = rest
        pose.source_start[p] = np.linalg.inv(ncols(ref[p] if p in ref and bound else first[p][:3, :3]))
        if not bound:
            continue
        to = pose.lines.get(p)
        if s["bind_axis"] == "joint" and to:
            ds = unit(first[to][:3, 3] - first[p][:3, 3])
            dt = unit(pose.body.rest[pose.bone_of[to]][:3, 3] - pose.body.rest[b][:3, 3])
        else:
            ds = unit(ncols(ref[p] if p in ref else first[p][:3, :3]) @ Y)
            dt = unit(rest @ Y)
        pose.start[p] = rot_between(dt, ds) @ rest


STEP = Step(name="align", doc="line parts up with the source", run=run, settings=tuple(SETTINGS))
