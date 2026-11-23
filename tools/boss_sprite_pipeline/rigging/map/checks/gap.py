"""Parts too close to the body: per limb part, its closest distance to the head point (the middle of the head) or the trunk line, in %
of height: his closest approach over the clip (0 = touching the line or point), the source's gap on that frame, and his minus
the source's. Ranked by his closest: his minus the source's alone mostly measures proportions. Not head lengths: a
UniRig head bone stops short. Parts attached to the trunk are measured against the head only, or not at all. The two
arms against each other too (wrists through each other). What is measured against what: the body type."""
from __future__ import annotations

import numpy as np

from ...blocks.shapes import line_line, point_line
from ...blocks.vectors import PERCENT
from ...body.body_type import SIDES, BodyType
from ...body.measure.lengths import height

LIMITS = {}                         # none set yet
BLOCKS = False


def tall(points: dict) -> float:
    """Skeleton height at the first frame (not the mesh: a hat would count)."""
    return height({k: v[0] for k, v in points.items()})


def gaps(points: dict, kind: BodyType):
    """{part: (n,) gap in % of height}; None when the head or the trunk is not tracked."""
    data = kind.checks["gap"]
    (top, top_end), (low, high) = data["top"], data["trunk"]
    if not all(k in points for k in (top, top_end, low, high)):
        return None
    unit = tall(points) / PERCENT
    middle = (points[top] + points[top_end]) / 2
    out = {}
    for part, (a, b, against) in data["lines"].items():
        for s in SIDES:
            if a + s not in points or b + s not in points:
                continue
            line = points[a + s], points[b + s]
            d = []
            if data["point"] in against:
                d.append(point_line(middle, *line))
            if data["line"] in against:
                d.append(line_line(*line, points[low], points[high]))
            out[part + s] = np.min(d, axis=0) / unit
    sides = {s: [(points[a + s], points[b + s]) for a, b, _ in (data["lines"][k] for k in data["each_other"])
                 if a + s in points and b + s in points] for s in SIDES}
    left, right = (sides[s] for s in SIDES)
    if left and right:
        out[data["each_other_name"]] = np.min([line_line(a0, a1, b0, b1) for a0, a1 in left for b0, b1 in right], axis=0) / unit
    return out


def measure(his: dict, frames: list, kind: BodyType, source: dict) -> dict:
    g_h, g_s = gaps(his, kind), gaps(source, kind)
    if g_h is None or g_s is None:
        return {"skipped": "head or head end not tracked"}
    out = {}
    for k in g_h:
        if k in g_s:
            i = int(np.argmin(g_h[k]))
            out[k] = {"closest": round(float(g_h[k][i]), 2), "frame": frames[i],
                      "stick": round(float(g_s[k][i]), 2), "diff": round(float(g_h[k][i] - g_s[k][i]), 2)}
    return out
