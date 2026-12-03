"""Pair the parts of two bodies: match is equality of part names."""
from __future__ import annotations

from .. import sources
from ..body.body import Body
from ..body.body_type import BodyType
from ..body.motion import Motion
from ..body.types import HUMAN
from .pose import Pose


def match(source: dict[str, str], target: dict[str, str], target_bones: list[str] | None = None,
          static: set[str] | frozenset = frozenset(), kind: BodyType = HUMAN) -> dict:
    """source: {joint: part}; target: {part: bone}. paired: part on both sides (static source joints excluded: nothing moves
    them). missing: source has it, target does not. unmapped: target bones with no part (stay at rest)."""
    src_of = {}
    for name, part in source.items():
        src_of.setdefault(part, name)
    paired = [{"role": p, "source": src_of[p], "target": target[p]}
              for p in sorted(set(src_of) & set(target)) if p not in static]
    missing = sorted(set(src_of) - set(target))
    labelled = set(target.values())
    bones = target_bones if target_bones is not None else list(labelled)
    return {
        "paired": paired,
        "missing": missing,
        "missing_required": sorted(p for p in missing if not kind.is_optional(p)),
        "unmapped": sorted(b for b in bones if b not in labelled),
        "static": sorted(p for p in static if p in src_of and p in target),
        "roles": [p["role"] for p in paired],
    }


def _paired_parent(name: str, parent: dict, names: set):
    p = parent.get(name)
    while p is not None and p not in names:
        p = parent.get(p)
    return p


def lines(pairs: list, source_parent: dict, parent: dict, kind: BodyType) -> dict:
    """{part: the paired part its line runs to}: along the body's chain (chest -> neck, collarbone -> upper arm), else its
    first paired child by name. A check that took whichever child came first in its bone table measured the demon's
    chest to the head and the barb's to the left collarbone (2026-11-21)."""
    bones, joints = {b for _, _, b in pairs}, {j for _, j, _ in pairs}
    out = {}
    for part, joint, bone in pairs:
        kids = [p for p, j, b in pairs if _paired_parent(b, parent, bones) == bone and _paired_parent(j, source_parent, joints) == joint]
        if kids:
            out[part] = next((c for c in kind.next_parts(part) if c in kids), sorted(kids)[0])
    return out


def pose_for(clip: dict, source: str, body: Body, reference: dict | None = None) -> tuple[Pose, dict]:
    """The working pose of one clip on one body, nothing mapped yet, and the match report.
    clip: {"frames", "world": {frame: {joint: 4x4}}, "rest_world", "parent", "height_f0", "frame_time"} (blender)."""
    mod = sources.get(source)
    first = clip["world"][clip["frames"][0]]
    labels = sources.label(clip.get("names") or list(first), source)
    m = match(labels, body.bones, body.order, static=mod.STATIC, kind=body.kind)
    depth = {}
    for b in body.order:
        depth[b] = depth.get(body.parent.get(b), -1) + 1
    pairs = sorted([(p["role"], p["source"], p["target"]) for p in m["paired"] if p["target"] in body.rest and p["source"] in first],
                   key=lambda u: depth[u[2]])
    stick = Body.from_source(clip, labels, body.kind, clip.get("ends") if "ends" in clip else getattr(mod, "ENDS", {}))
    pose = Pose(Motion.from_clip(clip, stick), body, pairs, lines(pairs, clip["parent"], body.parent, body.kind),
                dict(clip.get("rest_world") or {}), dict(reference or {}))
    return pose, {"paired": [list(u) for u in pairs], "missing": m["missing"], "missing_required": m["missing_required"],
                  "static": m["static"]}
