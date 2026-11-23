"""Points, lines, tubes: distances, pushing apart. A tube is (a, b, r): a line and a radius."""
from __future__ import annotations

import math

import numpy as np

from .smoothing import soft_floor
from .vectors import SMALL, TINY, unit_or_zero

GRIP = 1e-4             # metres: lines asked to be nearer than this are left alone


def point_line(p, a, b):
    """Distance from p to the line a-b; on arrays (n, 3), one per row."""
    p, a, b = (np.asarray(x, float) for x in (p, a, b))
    ab = b - a
    t = np.einsum("...i,...i->...", p - a, ab) / np.maximum(np.einsum("...i,...i->...", ab, ab), TINY)
    return np.linalg.norm(p - (a + ab * np.clip(t, 0.0, 1.0)[..., None]), axis=-1)


def closest(p, q, r, s):
    """Closest points of lines p-q and r-s: (point on pq, point on rs)."""
    d1, d2, w = q - p, s - r, p - r
    a, e, f = float(d1 @ d1), float(d2 @ d2), float(d2 @ w)
    if a < TINY and e < TINY:
        return p, r
    if a < TINY:
        sc, tc = 0.0, min(1.0, max(0.0, f / e))
    else:
        c = float(d1 @ w)
        if e < TINY:
            sc, tc = min(1.0, max(0.0, -c / a)), 0.0
        else:
            b = float(d1 @ d2)
            den = a * e - b * b
            sc = min(1.0, max(0.0, (b * f - c * e) / den)) if den > TINY else 0.5
            tc = (b * sc + f) / e
            if tc < 0.0:
                tc, sc = 0.0, min(1.0, max(0.0, -c / a))
            elif tc > 1.0:
                tc, sc = 1.0, min(1.0, max(0.0, (b - c) / a))
    return p + d1 * sc, r + d2 * tc


def line_line(a0, a1, b0, b1):
    """Closest distance between lines a0-a1 and b0-b1, one per row of (n, 3) arrays."""
    out = np.empty(len(a0))
    for i in range(len(a0)):
        x, y = closest(a0[i], a1[i], b0[i], b1[i])
        out[i] = np.linalg.norm(x - y)
    return out


def push_out(p, q, r, tubes, margin, fallback):
    """How far the line p-q (radius r) moves, as one piece, to clear every tube: one pass, each tube
    once (the eased floor is not idempotent). fallback: direction when the line crosses an axis."""
    move = np.zeros(3)
    for a, b, rc in tubes:
        x, y = closest(p + move, q + move, a, b)
        v = x - y
        d = float(np.linalg.norm(v))
        m = r + rc
        if d >= m * (1.0 + margin):
            continue
        n = v / d if d > SMALL else unit_or_zero(np.asarray(fallback, float))
        move = move + n * (soft_floor(d, m, m * margin) - d)
    return move


def push_apart(left, right, r, apart, gap, pushed_l, pushed_r, margin, even):
    """Moves (left, right) that take two lines r (sum of radii) apart.

    apart: unit direction from left to right. gap: the clearance asked for is never more than this.
    pushed_*: how far each was already pushed; the less pushed one moves more (even: metres at which the
    split stops caring)."""
    m = min(r, gap)
    zero = np.zeros(3)
    if m <= GRIP:
        return zero, zero
    x, y = closest(*left, *right)
    v = y - x
    d = float(np.linalg.norm(v))
    k = m * margin
    if d >= m + k:
        return zero, zero
    want = soft_floor(d, m, k)
    b = float(v @ apart)
    t = -b + math.sqrt(max(b * b + want * want - d * d, 0.0))
    wl = (pushed_r + even) / (pushed_l + pushed_r + 2.0 * even)
    return -apart * (t * wl), apart * (t * (1.0 - wl))


def around(a, b, p, deg):
    """p turned about the line a-b by deg."""
    u = unit_or_zero(b - a)
    foot = a + u * float((p - a) @ u)
    e1 = p - foot
    th = math.radians(deg)
    return foot + e1 * math.cos(th) + np.cross(u, e1) * math.sin(th)


def weld(co, edges, size: float) -> tuple:
    """Points closer than `size` (share of the height) made one. (group of each point, a point of each group, edges between groups)."""
    h = float(np.ptp(co[:, 2])) or 1.0
    _, group = np.unique(np.round(co / (size * h)).astype(np.int64), axis=0, return_inverse=True)
    group = group.ravel()
    first = np.zeros(group.max() + 1, np.int64)
    first[group] = np.arange(len(co))
    e = np.unique(np.sort(group[edges], 1), axis=0)
    return group, first, e[e[:, 0] != e[:, 1]]
