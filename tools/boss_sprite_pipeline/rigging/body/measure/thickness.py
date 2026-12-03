"""A tube around each part, from the skin that is the part's (body/label), at rest."""
from __future__ import annotations

import numpy as np

from ...blocks.settings import Setting, defaults
from ...blocks.vectors import TINY
from ..body_type import BodyType
from ..part import Tube

SETTINGS = [
    Setting("percentile", "float", "radius: this percentile of the skin's distances to the part's line (80 let the nose and "
            "palms through)", default=95.0, min=0.0, max=100.0, unit="%"),
    Setting("tip_reach", "float", "share of a hand's skin inside its tube's length", default=0.98, min=0.0, max=1.0),
]


def tubes(points: dict, lines: dict, kind: BodyType, tops: dict | None = None, settings: dict | None = None) -> dict:
    """points: {part: (n, 3) skin}; lines: {part: (bone head, bone tail)}; tops: {part: top of its own skin}.

    Two parts reach past their bone: a tip (hand) ends at the far end of its skin (icewiz: 1.3 / 1.58 of the hand
    bone), a top (head) at the top of its skin (a UniRig head bone stops short)."""
    s = settings or defaults(SETTINGS)
    out = {}
    for part, p in points.items():
        a, e = (np.asarray(x, float) for x in lines[part])
        ab = e - a
        n2 = max(float(ab @ ab), TINY)
        if part in kind.tips:
            e = a + ab * float(np.quantile(((p - a) @ ab) / n2, s["tip_reach"]))
        elif (tops or {}).get(part) is not None:
            e = np.asarray(tops[part], float)
        ab = e - a
        t = np.clip(((p - a) @ ab) / max(float(ab @ ab), TINY), 0.0, 1.0)
        d = np.linalg.norm(p - (a + t[:, None] * ab), axis=1)
        out[part] = Tube(tuple(a.tolist()), tuple(e.tolist()), float(np.percentile(d, s["percentile"])), int(len(p)))
    return out
