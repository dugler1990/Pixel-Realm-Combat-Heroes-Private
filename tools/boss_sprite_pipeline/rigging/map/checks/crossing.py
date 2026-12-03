"""Parts through each other, three ways. What is tested against what: the body type.

  tubes  how deep each arm part's tube goes into the head's or the trunk's, and the two arms' into each other; cm and % of height,
         0 = not inside
  skin   skin cutting through skin, per frame, so a crossing it lists is one the user can see, including one that lasts 0.2 s. Counted in
         Blender (blender/skin) and handed in: crossing triangle pairs per test and frame, those at rest taken off (robe, cloth
         against the body)
  own    the clip's own motion, before mapping. method=tubes: assumed tubes on the source (marked assumed).
         method=mesh: Kimodo SOMA skin (sources/soma_body; needs Blender BVHTree). Depth past mesh_cm = inside.
         Joined parts skipped; hands-together and bent-limb self-press listed aside, not a fault."""
from __future__ import annotations

import numpy as np

from ...blocks.check import Check
from ...blocks.settings import Setting, defaults
from ...blocks.shapes import line_line
from ...blocks.vectors import CM, PERCENT, SMALL
from ...body.body_type import SIDES, BodyType
from ...body.measure.lengths import tall

SETTINGS = [
    Setting("method", "choice", "source-own body: assumed tubes, or Kimodo SOMA mesh",
            default="mesh", choices=("tubes", "mesh")),
    Setting("margin", "float",
            "tubes: depth into the thinner assumed tube at or below this (share of that radius) is contact noise; above = inside",
            default=1.0, min=0.0, max=5.0),
    Setting("mesh_cm", "float", "mesh: depth into the other part at or below this (cm) is contact noise; above = inside",
            default=2.0, min=0.0, max=50.0),
    Setting("frames", "int", "shortest run of inside frames that counts (single-frame grazes dropped)",
            default=2, min=1),
]
LIMITS = {"pairs": Check("pairs", "<", 2, False),            # fewer pairs than this above rest are a graze
          "own_depth": Check("radii", ">", 1.0, False)}     # matches SETTINGS margin default; own() uses the setting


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


def _kept_runs(fr: list, min_len: int) -> list:
    kept, run = [], []
    for f in fr:
        if run and f == run[-1] + 1:
            run.append(f)
        else:
            if len(run) >= min_len:
                kept.extend(run)
            run = [f]
    if len(run) >= min_len:
        kept.extend(run)
    return kept


def own_tubes(points: dict, kind: BodyType, settings: dict) -> list:
    """Assumed tubes (body type's assumed_r × each segment's length)."""
    data = kind.checks["crossing"]["own"]
    segs_spec, assumed_r, aside = data["segments"], data["assumed_r"], set(data["aside"])
    joined = kind.joined()

    missing = sorted({j for label, a, b, _ in segs_spec for j in (a, b) if j not in points})
    segs = []
    for label, a, b, group in segs_spec:
        if a not in points or b not in points:
            continue
        length = float(np.linalg.norm(points[a][0] - points[b][0]))
        if length < SMALL:
            continue
        r = float(assumed_r[group]) * length
        segs.append((label, a, b, points[a], points[b], r))

    out = []
    if missing:
        out.append({"what": f"missing {', '.join(missing)} (skipped those pairs)", "frames": [], "span": "-",
                    "assumed": True})

    margin = float(settings["margin"])
    for i in range(len(segs)):
        for j in range(i + 1, len(segs)):
            la, ja0, ja1, a0, a1, ra = segs[i]
            lb, jb0, jb1, b0, b1, rb = segs[j]
            pair = frozenset((la, lb))
            share_joint = bool({ja0, ja1} & {jb0, jb1})
            if pair in aside or pair in joined or share_joint:
                continue
            depth = (ra + rb) - line_line(a0, a1, b0, b1)
            thin = min(ra, rb)
            if thin < SMALL:
                continue
            depth_r = depth / thin
            bad = np.flatnonzero(depth_r > margin)
            fr = [int(k) + 1 for k in bad]
            kept = _kept_runs(fr, int(settings["frames"]))
            if kept:
                i_worst = int(np.argmax(depth_r))
                out.append({"what": f"{la} in {lb}", "frames": kept, "span": spans(kept),
                            "depth_radii": round(float(depth_r[i_worst]), 2), "frame": int(i_worst) + 1,
                            "assumed": True})
    return out


def own_mesh(text: str, kind: BodyType, settings: dict) -> list:
    """Kimodo SOMA skin through itself. Needs bpy. text = BVH file contents."""
    from ...sources import soma_body
    data = kind.checks["crossing"]["own"]
    aside = set(data["aside"]) | set(data.get("mesh_aside", ()))
    joined = kind.joined()
    thr = float(settings["mesh_cm"])
    min_fr = int(settings["frames"])
    out = []
    for label, hit in soma_body.clip_cross(text).items():
        a, b = [x.strip() for x in label.split("/", 1)]
        pair = frozenset((a, b))
        if pair in aside or pair in joined:
            continue
        if hit["cm"] <= thr:
            continue
        kept = _kept_runs(hit["frames"], min_fr)
        if not kept:
            continue
        out.append({"what": f"{a} in {b}", "frames": kept, "span": spans(kept),
                    "depth_cm": hit["cm"], "frame": hit["at"], "assumed": False})
    return out


def own(points: dict, kind: BodyType, settings: dict | None = None, text: str | None = None) -> list:
    """points: {part or end: (n, 3)} of the clip itself (tubes). text: BVH contents (mesh).

    Returns problems [{"what", "frames", "span", ...}] plus optional missing notes; empty = possible."""
    s = settings or defaults(SETTINGS)
    if s["method"] == "mesh":
        if text is None:
            raise ValueError("crossing.own method=mesh needs the BVH text")
        return own_mesh(text, kind, s)
    return own_tubes(points, kind, s)
