"""Widths across the body.

Shoulders from the upper arms' joints, not the collarbones': SOMA's collarbones start near the midline,
UniRig's do not, which read as 4.4x wider on the barb (2026-11-21)."""
from __future__ import annotations

import math


def width(joints: dict, pairs) -> float | None:
    """Between the first pair of parts that is there."""
    for a, b in pairs:
        if a in joints and b in joints:
            return math.dist(joints[a], joints[b])
    return None
