"""Bending a limb to reach a point."""
from __future__ import annotations

import math

import numpy as np

from .vectors import SMALL, Z, unit

SLACK = 1e-4            # metres kept off dead straight and off fully folded


def two_bone(a, target, pole, l1, l2):
    """Closed-form two-link limb from a to target; returns the middle joint, on the pole's side."""
    to = target - a
    d = float(np.linalg.norm(to))
    if d < SMALL:
        return a + np.array([0.0, 0.0, -l1])
    d = max(abs(l1 - l2) + SLACK, min(l1 + l2 - SLACK, d))
    n = unit(to)
    u = pole - a
    u = u - n * float(np.dot(u, n))
    if np.linalg.norm(u) < SMALL:
        u = np.cross(n, Z)
        if np.linalg.norm(u) < SMALL:
            u = np.cross(n, [1.0, 0.0, 0.0])
    u = unit(u)
    cos_a = max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2.0 * l1 * d)))
    ang = math.acos(cos_a)
    return a + l1 * (math.cos(ang) * n + math.sin(ang) * u)
