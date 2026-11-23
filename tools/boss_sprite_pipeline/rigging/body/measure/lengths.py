"""Lengths: height, lines between joints, limbs."""
from __future__ import annotations

import math

from ...blocks.vectors import LEAST_HEIGHT
from ..body_type import BodyType


def line(joints: dict, a: str, b: str) -> float | None:
    return math.dist(joints[a], joints[b]) if a in joints and b in joints else None


def chain(joints: dict, names) -> float | None:
    """Length along a row of joints; None when one is missing."""
    if not all(n in joints for n in names):
        return None
    return sum(math.dist(joints[a], joints[b]) for a, b in zip(names, names[1:]))


def limb(joints: dict, kind: BodyType, group: str) -> float | None:
    """A limb group's length, both sides averaged, from the sides that are there."""
    found = [v for v in (chain(joints, kind.limbs[name]) for name in kind.limb_groups[group]) if v]
    return sum(found) / len(found) if found else None


def height(joints: dict) -> float:
    """Highest joint minus lowest."""
    if len(joints) < 2:
        return 0.0
    zs = [p[2] for p in joints.values()]
    return max(zs) - min(zs)


def measurable(*heights) -> bool:
    return all(h >= LEAST_HEIGHT for h in heights)
