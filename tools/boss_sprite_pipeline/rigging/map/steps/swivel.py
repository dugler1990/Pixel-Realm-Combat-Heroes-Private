"""Turn a limb's middle joint clear, about the line from its root to its end; the end does not move.

  clear   each angle costs (angle / keep)^2 + the sum over tubes of (how deep / soft)^2; the angles between -span and span are
          averaged by exp(-cost), so the choice moves smoothly from frame to frame. The second part against the trunk, the
          first against `first_clear`. The second part's last share is left out (the end keeps itself out), and the first's
          first (attached)
  again   turn it by the swing it has (smoothed), and bend toward it from now on

on: way, limbs (one limb group), trunk (a group of the body type), first_clear (parts)."""
from __future__ import annotations

import math

import numpy as np

from ...blocks.settings import Setting
from ...blocks.shapes import around, closest
from ...blocks.step import Step
from ...blocks.vectors import FINE, SMALL, STRAIGHT

SETTINGS = [
    Setting("span", "float", "furthest it turns either way", default=45.0, unit="deg"),
    Setting("step", "float", "angle between the turns tried", default=7.5, min=1e-9, unit="deg"),
    Setting("keep", "float", "turn that costs one", default=30.0, min=1e-9, unit="deg"),
    Setting("soft", "float", "depth that costs one", default=0.012, min=1e-9, unit="m"),
    Setting("end_cut", "float", "share of the second part left out, at its end", default=0.15),
    Setting("start_cut", "float", "share of the first part left out, at its root", default=0.25),
]


def swing(a, target, middle, trunk, first_clear, r_second, r_first, s) -> float:
    axis = target - a
    length = float(np.linalg.norm(axis))
    if length < SMALL:
        return 0.0
    u = axis / length
    foot = a + u * float((middle - a) @ u)
    e1 = middle - foot
    rad = float(np.linalg.norm(e1))
    if rad < STRAIGHT:
        return 0.0
    e1 = e1 / rad
    e2 = np.cross(u, e1)

    def depth(p, q, r, tubes):
        total = 0.0
        for ca, cb, rc in tubes:
            x, y = closest(p, q, ca, cb)
            total += (max(0.0, (r + rc) - float(np.linalg.norm(x - y))) / s["soft"]) ** 2
        return total

    def cost(deg):
        th = math.radians(deg)
        m = foot + (e1 * math.cos(th) + e2 * math.sin(th)) * rad
        c = depth(m, m + (target - m) * (1.0 - s["end_cut"]), r_second, trunk)
        if first_clear:
            c += depth(a + (m - a) * s["start_cut"], m, r_first, first_clear)
        return c + (deg / s["keep"]) ** 2

    if cost(0.0) < FINE:
        return 0.0
    tried = np.arange(-s["span"], s["span"] + SMALL, s["step"])
    cs = np.array([cost(d) for d in tried])
    w = np.exp(-(cs - cs.min()))
    return float((tried * w).sum() / w.sum())


def run(pose, s, on):
    tubes = lambda parts: [t for t in (pose.tube(p) for p in parts) if t]
    radius = lambda p: pose.body.tubes[p].r if pose.has_tube(p) else 0.0
    if on["way"] == "clear":
        trunk, first_clear = tubes(getattr(pose.body.kind, on["trunk"])), tubes(on["first_clear"])
    for limb in pose.group(on["limbs"]):
        first, second, _ = limb.parts
        a = pose.at(first)
        if on["way"] == "clear":
            at = lambda ts, i: [(x[i], y[i], r) for x, y, r in ts]
            limb.swing = np.array([swing(a[i], limb.sent[i], limb.middle[i], at(trunk, i), at(first_clear, i),
                                         radius(second), radius(first), s) for i in range(pose.n)])
        limb.middle = np.array([around(a[i], limb.sent[i], m, limb.swing[i]) for i, m in enumerate(limb.middle)])
        if on["way"] == "again":
            limb.pole = limb.middle.copy()


STEP = Step(name="swivel", doc="turn a limb's middle joint clear", run=run, settings=tuple(SETTINGS),
            ways={"clear": tuple(x.name for x in SETTINGS), "again": ()})
