"""Keep-out (PLAN_rig_library.md order 7): an arm out of his own body, and his hands out of each other.
Pure numpy. Body parts are capsules (a, b, r) (map/parts.py).

  push_segment  a hand (segment + radius) out of the body parts: one push per part, each eased in
  separate      two hands out of each other, along the direction the stick's hands lie apart, the hand the
                body pushed less moving more; never further apart than the stick's own hands are (a grip
                stays a grip)
  swivel        the elbow turned about the shoulder-wrist line (up to 45 deg) until the forearm (and the upper
                arm, against the head) is clear; the wrist does not move
  smooth        every push and turn is blurred over neighbouring frames: a limb passing behind the head would
                otherwise switch sides in one frame"""
from __future__ import annotations

import math

import numpy as np


def _unit(v):
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-12 else v * 0.0


def soft_floor(d, m, k):
    """d, but never below m: eased over m - k .. m + k (slope continuous), so a push has no kink."""
    x = d - m
    if k <= 0.0:
        return max(d, m)
    if x >= k:
        return d
    if x <= -k:
        return m
    return m + (x + k) ** 2 / (4.0 * k)


def closest(p, q, r, s):
    """Closest points of segments p-q and r-s: (point on pq, point on rs)."""
    d1, d2, w = q - p, s - r, p - r
    a, e, f = float(d1 @ d1), float(d2 @ d2), float(d2 @ w)
    if a < 1e-12 and e < 1e-12:
        return p, r
    if a < 1e-12:
        sc, tc = 0.0, min(1.0, max(0.0, f / e))
    else:
        c = float(d1 @ w)
        if e < 1e-12:
            sc, tc = min(1.0, max(0.0, -c / a)), 0.0
        else:
            b = float(d1 @ d2)
            den = a * e - b * b
            sc = min(1.0, max(0.0, (b * f - c * e) / den)) if den > 1e-12 else 0.5
            tc = (b * sc + f) / e
            if tc < 0.0:
                tc, sc = 0.0, min(1.0, max(0.0, -c / a))
            elif tc > 1.0:
                tc, sc = 1.0, min(1.0, max(0.0, (b - c) / a))
    return p + d1 * sc, r + d2 * tc


def push_segment(p, q, r, caps, margin, fallback):
    """How far the segment p-q (radius r) moves, as one piece, to clear every capsule: one pass, each part
    once (the eased floor is not idempotent). fallback: direction when the segment crosses an axis."""
    move = np.zeros(3)
    for a, b, rc in caps:
        x, y = closest(p + move, q + move, a, b)
        v = x - y
        d = float(np.linalg.norm(v))
        m = r + rc
        if d >= m * (1.0 + margin):
            continue
        n = v / d if d > 1e-6 else _unit(np.asarray(fallback, float))
        move = move + n * (soft_floor(d, m, m * margin) - d)
    return move


def separate(segL, segR, r, apart, stick_gap, pushed_l, pushed_r, margin, even=0.0005):
    """Moves (left, right) that take two hands r (sum of radii) apart.

    apart: unit direction from the stick's left hand to its right hand, in his frame. stick_gap: the
    stick's own hand-to-hand distance, scaled to him: the clearance asked for is never more than that.
    pushed_*: how far the body already pushed each hand; the less pushed one moves more (even: metres at
    which the split stops caring)."""
    m = min(r, stick_gap)
    zero = np.zeros(3)
    if m <= 1e-4:
        return zero, zero
    x, y = closest(*segL, *segR)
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


def turned(a, target, mid, deg):
    """mid turned about the a-target line by deg."""
    u = _unit(target - a)
    foot = a + u * float((mid - a) @ u)
    e1 = mid - foot
    th = math.radians(deg)
    return foot + e1 * math.cos(th) + np.cross(u, e1) * math.sin(th)


def swivel(a, target, mid, caps, head, r_fore, r_upper, span=45.0, step=7.5, keep=30.0, soft=0.012):
    """Degrees to turn the elbow (mid) about the a-target line so the arm clears best.

    Cost of an angle = (angle / keep)^2 + sum over parts of (how deep / soft)^2; the angles between -span
    and span are averaged by exp(-cost), so the choice moves smoothly from frame to frame. Parts: the
    forearm against caps, the upper arm against head. The last 15 % of the forearm is left out (the hand
    keeps itself out), and the first 25 % of the upper arm (attached)."""
    axis = target - a
    L = float(np.linalg.norm(axis))
    if L < 1e-6:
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

    if cost(0.0) < 1e-9:
        return 0.0
    ds = np.arange(-span, span + 1e-6, step)
    cs = np.array([cost(d) for d in ds])
    w = np.exp(-(cs - cs.min()))
    return float((ds * w).sum() / w.sum())


def smooth(rows, sigma):
    """rows (n, k) blurred over frames (Gaussian, sigma in frames; the ends use what is inside the clip)."""
    rows = np.asarray(rows, float)
    if sigma <= 0.0 or len(rows) < 2:
        return rows
    i = np.arange(len(rows))
    w = np.exp(-0.5 * ((i[:, None] - i[None]) / sigma) ** 2)
    return (w / w.sum(axis=1, keepdims=True)) @ rows
