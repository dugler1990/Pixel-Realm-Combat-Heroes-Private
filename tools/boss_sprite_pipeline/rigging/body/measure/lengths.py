"""Lengths: height, lines between joints, limbs."""
from __future__ import annotations

import math

import numpy as np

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


def tall(points: dict) -> float:
    """Skeleton height at the first frame, {name: (n, 3)} (not the mesh: a hat would count)."""
    return height({k: v[0] for k, v in points.items()})


def limb_lift(source: dict, his: dict, kind: BodyType, group: str) -> tuple:
    """(limb length ratio, lift): the floor offset that puts his lowest limb end, at rest, where the source's scaled one is."""
    root = kind.core[0]
    ratio = limb(his, kind, group) / limb(source, kind, group)
    ends = [e for e in (kind.limbs[x][-1] for x in kind.limb_groups[group]) if e in his]
    lift = np.zeros(3)
    if ends:
        lift[2] = min(his[e][2] for e in ends) - (his[root][2] + (min(source[e][2] for e in ends) - source[root][2]) * ratio)
    return ratio, lift
