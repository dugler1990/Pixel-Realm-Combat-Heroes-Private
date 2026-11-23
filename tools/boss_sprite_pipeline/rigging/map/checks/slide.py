"""Planted feet moving: while a limb end is planted (slow and low: the source's when given, else its own), how far it drifts along the
floor from where it was first planted, in % of the limb's length."""
from __future__ import annotations

import numpy as np

from ...blocks.settings import Setting, defaults
from ...blocks.smoothing import speed
from ...blocks.vectors import PERCENT
from ...body.body_type import BodyType
from ...body.measure import lengths

SETTINGS = [
    Setting("speed", "float", "planted below this, limb lengths a second", default=0.3),
    Setting("height", "float", "planted below this above the clip's lowest end, limb lengths", default=0.1),
    Setting("frames", "int", "shortest plant", default=2, min=1),
]
LIMITS = {}                         # none set yet
BLOCKS = False


def runs(mask, shortest: int) -> list:
    out, start = [], None
    for i, v in enumerate(mask):
        if v and start is None:
            start = i
        elif not v and start is not None:
            out.append((start, i))
            start = None
    if start is not None:
        out.append((start, len(mask)))
    return [(a, b) for a, b in out if b - a >= shortest]


def measure(his: dict, frames: list, dt: float, kind: BodyType, source: dict | None = None, settings: dict | None = None) -> dict:
    s = settings or defaults(SETTINGS)
    group = kind.checks["slide"]["limbs"]
    ref = source if source is not None else his
    size = lambda p: lengths.limb({k: v[0] for k, v in p.items()}, kind, group)
    leg_h, leg_r = size(his), size(ref)
    if not leg_h or not leg_r:
        return {"skipped": "legs not tracked"}
    ends = [e for e in (kind.limbs[x][-1] for x in kind.limb_groups[group]) if e in his and e in ref]
    if not ends:
        return {"skipped": "ankles not tracked"}
    floor = min(float(ref[e][:, 2].min()) for e in ends)
    out = {}
    for e in ends:
        planted = (speed(ref[e], dt) / leg_r < s["speed"]) & (ref[e][:, 2] - floor < s["height"] * leg_r)
        worst, worst_f, ref_worst, n = 0.0, None, 0.0, 0
        for b, stop in runs(planted, s["frames"]):
            n += 1
            drift = lambda p, leg: np.linalg.norm((p[e][b:stop] - p[e][b])[:, :2], axis=1) / leg * PERCENT
            sh = drift(his, leg_h)
            if sh.max() > worst:
                worst, worst_f = float(sh.max()), frames[b + int(np.argmax(sh))]
            ref_worst = max(ref_worst, float(drift(ref, leg_r).max()))
        out[e] = {"plants": n, "worst": round(worst, 2), "frame": worst_f}
        if source is not None:
            out[e]["stick_worst"] = round(ref_worst, 2)
    return out
