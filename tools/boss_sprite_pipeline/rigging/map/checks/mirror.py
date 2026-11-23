"""Left and right uneven: on frames where the source's limb ends mirror each other across its body midline, how far his do not, in %
of his height."""
from __future__ import annotations

import numpy as np

from ...blocks.settings import Setting, defaults
from ...blocks.vectors import PERCENT, TINY
from ...body.body_type import BodyType
from ...body.measure.lengths import tall

SETTINGS = [Setting("near", "float", "the source's limb ends count as mirrored within this, of height", default=0.05)]
LIMITS = {}                         # none set yet
BLOCKS = False


def error(points: dict, kind: BodyType):
    data = kind.checks["mirror"]
    (low, high), (left, right), (left_end, right_end) = data["trunk"], data["across"], data["ends"]
    if not all(k in points for k in (low, high, left, right, left_end, right_end)):
        return None
    centre = (points[low] + points[high]) / 2
    up = points[high] - points[low]
    up = up / np.maximum(np.linalg.norm(up, axis=1, keepdims=True), TINY)
    n = points[left] - points[right]
    n = n - up * np.einsum("ij,ij->i", n, up)[:, None]
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), TINY)
    p = points[left_end]
    m = p - 2.0 * np.einsum("ij,ij->i", p - centre, n)[:, None] * n
    return np.linalg.norm(m - points[right_end], axis=1)


def measure(his: dict, frames: list, kind: BodyType, source: dict, settings: dict | None = None) -> dict:
    s = settings or defaults(SETTINGS)
    e_h, e_s = error(his, kind), error(source, kind)
    if e_h is None or e_s is None:
        return {"skipped": "hands, shoulders or torso not tracked"}
    on = e_s / tall(source) < s["near"]
    if not on.any():
        return {"frames": 0}
    pct = e_h / tall(his) * PERCENT
    idx = np.flatnonzero(on)
    i = int(idx[np.argmax(pct[idx])])
    return {"frames": int(on.sum()), "worst": round(float(pct[i]), 2), "frame": frames[i],
            "mean": round(float(pct[idx].mean()), 2)}
