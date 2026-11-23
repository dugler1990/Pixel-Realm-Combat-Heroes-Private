"""Parts through each other, three ways. What is tested against what: the body type.

  tubes  how deep each arm part's tube goes into the head's or the trunk's, and the two arms' into each other; cm and % of height,
         0 = not inside
  skin   skin cutting through skin, per frame, so a crossing it lists is one the user can see, including one that lasts 0.2 s. Counted in
         Blender (blender/skin) and handed in: crossing triangle pairs per test and frame, those at rest taken off (robe, cloth
         against the body)
  own    the clip's own motion, before mapping: the source has no thickness, so an arm through its own head shows nothing until a
         character wears the clip (roll_back_00: forearm 2.9 cm from the middle of its head at f18). In head lengths (the source's head
         to head end, 16.2 cm): 0.43 = 7 cm from the head line, 0.37 = 6 cm from the trunk line is inside any human"""
from __future__ import annotations

import numpy as np

from ...blocks.check import Check
from ...blocks.shapes import line_line
from ...blocks.vectors import CM, PERCENT
from ...body.body_type import SIDES, BodyType
from ...body.measure.lengths import tall

LIMITS = {"pairs": Check("pairs", "<", 2, False),            # fewer pairs than this above rest are a graze
          "own_top": Check("head_lengths", ">=", 0.43, False),
          "own_trunk": Check("head_lengths", ">=", 0.37, False)}


def deepest(tubes: dict, pairs: list, frames: list, unit: float) -> dict:
    """tubes: {part: (a (n, 3), b (n, 3), r)}; pairs: [(part, part, what it is called)]."""
    best, frame, what = 0.0, None, None
    for x, y, name in pairs:
        if x not in tubes or y not in tubes:
            continue
        a0, a1, ra = tubes[x]
        b0, b1, rb = tubes[y]
        d = (ra + rb) - line_line(a0, a1, b0, b1)
        i = int(np.argmax(d))
        if d[i] > best:
            best, frame, what = float(d[i]), frames[i], name
    return {"cm": round(best / CM, 1), "pct": round(best / unit, 2), "frame": frame, "into": what}


def tubes(tubes: dict, his: dict, frames: list, kind: BodyType) -> dict:
    if not tubes:
        return {"skipped": "no part sizes"}
    unit = tall(his) / PERCENT
    data = kind.checks["crossing"]
    out = {}
    for part, against in data["tubes"].items():
        for side in SIDES:
            x = part + side
            if x in tubes:
                out[x] = deepest(tubes, [(x, y, y) for y in against], frames, unit)
    left, right = ([p + s for p in data["each_other"]] for s in SIDES)
    out[data["each_other_name"]] = deepest(tubes, [(x, y, f"{x} / {y}") for x in left for y in right], frames, unit)
    return out


def skin(pairs: dict, rest: dict, frames: list) -> dict:
    """pairs: {test: [crossing pairs per frame]}; rest: {test: pairs at rest}. {test: frames it crosses on, worst first}."""
    out = {}
    for label, rows in pairs.items():
        over = [(n - rest[label], f) for n, f in zip(rows, frames) if not LIMITS["pairs"].passes(n - rest[label])]
        if over:
            n, f = max(over)
            out[label] = {"frames": [x for _, x in over], "count": len(over), "worst": f, "pairs": n, "rest": rest[label]}
    return out


def spans(frames: list) -> str:
    out = []
    for f in frames:
        if out and f == out[-1][1] + 1:
            out[-1][1] = f
        else:
            out.append([f, f])
    return ", ".join(f"f{a}-{b}" if a != b else f"f{a}" for a, b in out)


def own(points: dict, kind: BodyType) -> list:
    """points: {part or end: (n, 3)} of the clip itself. [{"what", "frames", "span", "head_lengths": closest}], empty = possible."""
    data = kind.checks["crossing"]["own"]
    top, top_end = data["size"]
    if not all(k in points for line, _ in data["against"].values() for k in line):
        return []
    unit = float(np.linalg.norm(points[top_end][0] - points[top][0]))
    out = []
    for s in SIDES:
        for part, (a, b, against) in data["lines"].items():
            if a + s not in points or b + s not in points:
                continue
            for what in against:
                (c, d), limit = data["against"][what]
                dist = line_line(points[a + s], points[b + s], points[c], points[d])
                bad = np.flatnonzero([not LIMITS[limit].passes(d) for d in dist / unit])
                if len(bad):
                    fr = [int(i) + 1 for i in bad]
                    out.append({"what": f"{part}{s} in {what}", "frames": fr, "span": spans(fr),
                                "head_lengths": round(float(dist.min()) / unit, 2)})
    return out
