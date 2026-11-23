"""Sizes of one body from its joints {part: (x, y, z)}, and of one body against another.

Never at a BVH's rest: Kimodo's lies along +X (every bone (1,0,0)). A source is measured at its reference pose."""
from __future__ import annotations

from ..body_type import BodyType
from . import lengths, widths


def sizes(joints: dict, kind: BodyType) -> dict:
    """half_shoulder, torso, and each limb group's length (both sides averaged); None where a part is missing.
    Lengths do not depend on the pose; the shoulder width does a little (collarbones)."""
    w = widths.width(joints, kind.widths["arms"])
    out = {"half_shoulder": None if w is None else w / 2, "torso": lengths.line(joints, *kind.torso)}
    out.update({g: lengths.limb(joints, kind, g) for g in kind.limb_groups})
    return out


def ratios(source: dict, target: dict, kind: BodyType) -> dict:
    """Widths and limb lengths over height, target / source, same pose convention on both."""
    sh, th = lengths.height(source), lengths.height(target)
    out = {"source_height": round(sh, 4), "target_height": round(th, 4)}
    if not lengths.measurable(sh, th):
        return out

    def ratio(fn):
        s, t = fn(source), fn(target)
        return None if not s or not t else round((t / th) / (s / sh), 4)

    out["shoulder_ratio"] = ratio(lambda w: widths.width(w, kind.widths["shoulder"]))
    for g in kind.limb_groups:
        out[f"{g}_ratio"] = ratio(lambda w, g=g: lengths.limb(w, kind, g))
    return out
