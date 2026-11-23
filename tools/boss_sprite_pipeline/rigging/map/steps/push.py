"""Move limb ends out of the trunk's tubes, then out of each other, always from where they were placed.

Each end is a line (its tube's length, along end_dir) with its tube's radius. Apart: along the direction the source's two
ends lie apart, the one the trunk pushed less moving more; never further apart than the source's own are (a grip stays a
grip). on: limbs (one limb group), trunk (a group of the body type), up / across (the trunk's directions), ends."""
from __future__ import annotations

import numpy as np

from ...blocks.settings import Setting
from ...blocks.shapes import closest, push_apart, push_out
from ...blocks.step import Step
from ...blocks.vectors import frames, unit_or_zero

SETTINGS = [
    Setting("margin", "float", "share of the clearance over which the push eases in (no kink)", default=0.25, min=0.0, max=1.0),
    Setting("even", "float", "pushes smaller than this barely change how the push apart is split", default=0.0005, unit="m"),
    Setting("sure", "float", "least length of the source ends' direction apart that counts as one", default=0.5),
]


def run(pose, s, on):
    limbs = pose.group(on["limbs"])
    trunk = [t for t in (pose.tube(p) for p in getattr(pose.body.kind, on["trunk"])) if t]
    way = lambda at: frames(at(on["up"][1]) - at(on["up"][0]), at(on["across"][0]) - at(on["across"][1]))
    f_s, f_h = way(pose.source_at), way(pose.at)
    tube = {limb.name: pose.body.tubes[limb.end] for limb in limbs}
    for limb in limbs:
        t = tube[limb.name]
        limb.push = np.array([push_out(p, p + limb.end_dir[i] * t.length, t.r, [(a[i], b[i], r) for a, b, r in trunk],
                                       s["margin"], f_h[i][:, 2]) for i, p in enumerate(limb.placed)])
        limb.target = limb.placed + limb.push
        limb.eased = None
    if len(limbs) == 2:
        apart(pose, s, on, *limbs, tube, f_s, f_h)


def apart(pose, s, on, left, right, tube, f_s, f_h):
    ratio = pose.his_sizes[on["limbs"]] / pose.source_sizes[on["limbs"]]

    def source_line(limb):
        a, tip = pose.source_at(limb.end), pose.source_end(on["ends"][limb.end])
        return a, a if tip is None else tip

    (la, lb), (ra, rb) = source_line(left), source_line(right)
    for i in range(pose.n):
        x, y = closest(la[i], lb[i], ra[i], rb[i])
        to = f_h[i] @ (f_s[i].T @ unit_or_zero((ra[i] + rb[i]) / 2 - (la[i] + lb[i]) / 2))
        if not np.linalg.norm(to) > s["sure"]:
            continue
        line = lambda limb: (limb.target[i], limb.target[i] + limb.end_dir[i] * tube[limb.name].length)
        size = lambda v: float(np.linalg.norm(v))
        ml, mr = push_apart(line(left), line(right), tube[left.name].r + tube[right.name].r, to, size(y - x) * ratio,
                            size(left.push[i]), size(right.push[i]), s["margin"], s["even"])
        left.target[i], right.target[i] = left.target[i] + ml, right.target[i] + mr


STEP = Step(name="push", doc="move parts out of each other", run=run, settings=tuple(SETTINGS))
