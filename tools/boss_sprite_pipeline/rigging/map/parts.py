"""Body part sizes from skin weights (PLAN_rig_library.md order 7, source "weights"). Pure numpy.

Each role's part = the skin vertices whose strongest weight is its bone, at rest, as a capsule (rounded
tube): a = bone head, b = bone tail, r = a percentile of the vertices' distances to that segment. Two
parts reach past their bone: the hand takes the bones below it (fingers, undriven, rigid with the hand)
and ends at its far fingertips (icewiz: 1.3 / 1.58 of the hand bone); the head takes the bones below it
and ends at the top of its mesh (a UniRig head bone stops short)."""
from __future__ import annotations

import numpy as np

PCT = 95.0              # radius: percentile of the vertices' distances (80 let the nose and palms through)
REACH = 0.98            # share of a hand's vertices inside its capsule's length
WITH_BELOW = ("hand.L", "hand.R", "head")


def below(kids: dict, b: str) -> list:
    return [b] + [x for c in kids.get(b, []) for x in below(kids, c)]


def sizes(co, owner, ends: dict, kids: dict, roles: dict, head_top=None, pct: float = PCT) -> dict:
    """co: (n,3) world rest; owner: bone name per vertex; ends: {bone: (head, tail)} world rest.
    {role: {"a", "b", "r", "n"}}."""
    owner = np.asarray(owner)
    out = {}
    for role, bone in roles.items():
        if bone not in ends:
            continue
        group = below(kids, bone) if role in WITH_BELOW else [bone]
        p = co[np.isin(owner, group)]
        if not len(p):
            continue
        a, e = (np.asarray(x, float) for x in ends[bone])
        ab = e - a
        n2 = max(float(ab @ ab), 1e-12)
        if role.startswith("hand."):
            e = a + ab * float(np.quantile(((p - a) @ ab) / n2, REACH))
        elif role == "head" and head_top is not None:
            e = np.asarray(head_top, float)
        ab = e - a
        t = np.clip(((p - a) @ ab) / max(float(ab @ ab), 1e-12), 0.0, 1.0)
        d = np.linalg.norm(p - (a + t[:, None] * ab), axis=1)
        out[role] = {"a": a.tolist(), "b": e.tolist(), "r": float(np.percentile(d, pct)), "n": int(len(p))}
    return out
