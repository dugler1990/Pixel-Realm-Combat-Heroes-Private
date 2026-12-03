"""Spreading over time, easing into limits."""
from __future__ import annotations

import math

import numpy as np


def blur(rows, sigma):
    """rows (n, k) blurred over frames (Gaussian, sigma in frames; the ends use what is inside the clip)."""
    rows = np.asarray(rows, float)
    if sigma <= 0.0 or len(rows) < 2:
        return rows
    i = np.arange(len(rows))
    w = np.exp(-0.5 * ((i[:, None] - i[None]) / sigma) ** 2)
    return (w / w.sum(axis=1, keepdims=True)) @ rows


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


def soft_reach(d, reach, soft):
    """Distance a limb is sent: d itself up to reach x (1 - soft), then easing toward the full reach
    instead of stopping dead at it (a hard stop is a kink: a pop the source does not have)."""
    knee = reach * (1.0 - soft)
    if soft <= 0.0 or d <= knee:
        return d
    span = reach * soft
    return knee + span * (1.0 - math.exp(-(d - knee) / span))


def smoothstep(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3.0 - 2.0 * x)


def speed(p, dt):
    """Speed of a point every frame, (n, 3) -> (n,): the mean of the steps before and after."""
    v = np.zeros(len(p))
    if len(p) > 1:
        d = np.linalg.norm(np.diff(p, axis=0), axis=1) / dt
        v[0], v[-1] = d[0], d[-1]
        v[1:-1] = (d[:-1] + d[1:]) / 2
    return v
