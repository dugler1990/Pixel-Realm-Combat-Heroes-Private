"""Keep-out: the elbow turned about the shoulder-wrist line (up to 45 deg) until the forearm (and the upper arm,
against the head) is clear; the wrist does not move. Pushing out and apart: blocks/shapes.py. Becomes map/steps/swivel."""
from __future__ import annotations

import math

import numpy as np

from ..blocks.shapes import closest
from ..blocks.vectors import FINE, SMALL

EVEN = 0.0005           # metres at which the split between two pushed hands stops caring


def swivel(a, target, mid, caps, head, r_fore, r_upper, span=45.0, step=7.5, keep=30.0, soft=0.012):
    """Degrees to turn the elbow (mid) about the a-target line so the arm clears best.

    Cost of an angle = (angle / keep)^2 + sum over parts of (how deep / soft)^2; the angles between -span
    and span are averaged by exp(-cost), so the choice moves smoothly from frame to frame. Parts: the
    forearm against caps, the upper arm against head. The last 15 % of the forearm is left out (the hand
    keeps itself out), and the first 25 % of the upper arm (attached)."""
    axis = target - a
    L = float(np.linalg.norm(axis))
    if L < SMALL:
        return 0.0
    u = axis / L
    foot = a + u * float((mid - a) @ u)
    e1 = mid - foot
    rad = float(np.linalg.norm(e1))
    if rad < 1e-5:
        return 0.0
    e1 = e1 / rad
    e2 = np.cross(u, e1)

    def depth(p, q, r, cs):
        s = 0.0
        for ca, cb, rc in cs:
            x, y = closest(p, q, ca, cb)
            s += (max(0.0, (r + rc) - float(np.linalg.norm(x - y))) / soft) ** 2
        return s

    def cost(deg):
        th = math.radians(deg)
        m = foot + (e1 * math.cos(th) + e2 * math.sin(th)) * rad
        c = depth(m, m + (target - m) * 0.85, r_fore, caps)
        if head:
            c += depth(a + (m - a) * 0.25, m, r_upper, head)
        return c + (deg / keep) ** 2

    if cost(0.0) < FINE:
        return 0.0
    ds = np.arange(-span, span + 1e-6, step)
    cs = np.array([cost(d) for d in ds])
    w = np.exp(-(cs - cs.min()))
    return float((ds * w).sum() / w.sum())
