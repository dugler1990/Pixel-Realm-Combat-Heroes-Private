"""Loops that don't join: when the first and last frames match (the source's when given, else its own; root travel taken out: a walk loop
moves forward), how far his do not, in % of his height."""
from __future__ import annotations

import numpy as np

from ...blocks.settings import Setting, defaults
from ...blocks.vectors import PERCENT
from ...body.body_type import BodyType
from ...body.measure.lengths import tall

SETTINGS = [Setting("near", "float", "first and last frames count as matching within this, of height", default=0.03)]
LIMITS = {}                         # none set yet
BLOCKS = False


def measure(his: dict, kind: BodyType, source: dict | None = None, settings: dict | None = None) -> dict:
    s = settings or defaults(SETTINGS)
    root = kind.core[0]
    ref = source if source is not None else his
    names = sorted(set(his) & set(ref))
    if root not in names:
        return {"skipped": "nothing tracked"}

    def seam(p, k):
        rel = lambda i: p[k][i] - p[root][i] if k != root else np.array([0.0, 0.0, p[root][i][2]])
        return float(np.linalg.norm(rel(-1) - rel(0)))

    gap = max(seam(ref, k) for k in names) / tall(ref)
    out = {"loop": bool(gap <= s["near"]), "stick": round(gap * PERCENT, 2)}
    if out["loop"]:
        gaps = {k: seam(his, k) / tall(his) * PERCENT for k in names}
        k = max(gaps, key=gaps.get)
        out.update(worst=round(gaps[k], 2), joint=k)
    return out
