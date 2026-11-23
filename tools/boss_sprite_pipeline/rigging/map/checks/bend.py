"""Joints past their limit: the angle between the line into a joint and the line out of it (0 = straight), from joint positions,
so it reads the same on any rig. Limits are the body type's. Flagged, not enforced; twist is not measured."""
from __future__ import annotations

import numpy as np

from ...blocks.vectors import TINY
from ...body.body_type import SIDES, BodyType

LIMITS = {}                         # each joint's own (body/types)
BLOCKS = False


def angle(points: dict, a: str, b: str, c: str) -> np.ndarray:
    u, v = points[b] - points[a], points[c] - points[b]
    cos = np.einsum("ij,ij->i", u, v) / np.maximum(np.linalg.norm(u, axis=1) * np.linalg.norm(v, axis=1), TINY)
    return np.degrees(np.arccos(np.clip(cos, -1.0, 1.0)))


def measure(his: dict, frames: list, kind: BodyType, source: dict | None = None) -> dict:
    out = {}
    for joint, j in kind.joints.items():
        for side in SIDES:
            names = (j.into + side, j.at + side, j.out + side)
            if not all(n in his and (source is None or n in source) for n in names):
                continue
            bh = angle(his, *names)
            i = int(np.argmax(bh))
            row = {"his": round(float(bh[i]), 1), "frame": frames[i]}
            if source is not None:
                row["stick"] = round(float(angle(source, *names).max()), 1)
            out[joint + side] = {**row, "limit": j.limit, "past": round(max(0.0, float(bh[i]) - j.limit), 1)}
    return out
