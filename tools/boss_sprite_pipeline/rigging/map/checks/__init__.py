"""The checks on a mapped motion. Each module: LIMITS, measure."""
from __future__ import annotations

import numpy as np

from ...body import measure as sizes
from ...body.measure.lengths import limb_lift, tall
from . import bend, crossing, gap, jolt, loop, mirror, pose, reach, slide


def points(mapped) -> tuple[dict, dict, bool]:
    """(his, the source's) {part or end: (n, 3)} of the paired parts, plus the ends both have; whether his head end is the top of his skin
    (a UniRig head bone stops short) or the bone's tail."""
    his = {p: mapped.at(p) for p, _, _ in mapped.pairs}
    source = {p: mapped.source_at(p) for p, _, _ in mapped.pairs}
    top = False
    for end, part in mapped.body.kind.ends:
        tip = mapped.source_end(end)
        if tip is None or part not in mapped.bone_of:
            continue
        b = mapped.bone_of[part]
        m = mapped.world()[b]
        if part in mapped.body.tops:
            top = True
            his[end] = (m @ (np.linalg.inv(mapped.body.rest[b]) @ np.array([*mapped.body.tops[part], 1.0])))[:, :3]
        else:
            his[end] = m[:, :3, 3] + m[:, :3, 1] * float(mapped.body.length[b]) * mapped.body.scale
        source[end] = tip
    return his, source, top


def lengths(mapped, template) -> dict | None:
    """Body sizes and lift, when the template sizes the root (proportion) and lifts it by a limb group."""
    group = next((u.on["lift"] for u in template.flat() if u.step == "proportion" and "limbs" not in u.on), None)
    if group is None:
        return None
    ratio, lift = limb_lift(mapped.source_joints(), mapped.his_joints(), mapped.body.kind, group)
    noted = lambda d: {k: round(v, 4) for k, v in d.items()}
    return {"stick": noted(mapped.source_sizes), "his": noted(mapped.his_sizes), f"{group}_ratio": round(ratio, 4),
            "floor_lift": round(float(lift[2]), 4)}


def measure(mapped, template, skin: tuple | None = None) -> dict:
    """One entry per check of a pose mapped by a template. skin: (pairs, rest) counted by blender/skin."""
    frames, dt, kind = mapped.source.frames, mapped.source.dt, mapped.body.kind
    his, source, top = points(mapped)
    paired = {p: (j, b) for p, j, b in mapped.pairs}
    out = {"pose": pose.measure(mapped.lines, paired, his, source, frames),
           "proportions": sizes.ratios(mapped.source_joints(), mapped.his_joints(), kind), "lengths": lengths(mapped, template)}
    cross = {} if skin is None else {"skin": crossing.skin(*skin, frames)}
    if not dt:
        off = {"skipped": "clip has no frame time"}
        out.update({k: off for k in ("bend", "reach", "gap", "mirror", "jolt", "slide", "loop")}, crossing={"tubes": off, **cross})
        return out
    targets = {limb.end: limb.target for limb in mapped.limbs.values() if limb.target is not None}
    carried = {p: mapped.tube(p) for p in mapped.body.tubes if mapped.has_tube(p)}
    out.update(
        bend=bend.measure(his, frames, kind, source),
        reach=reach.measure(his, targets, frames, kind),
        gap=gap.measure(his, frames, kind, source),
        crossing={"tubes": crossing.tubes(carried, his, frames, kind), **cross},
        mirror=mirror.measure(his, frames, kind, source),
        jolt=jolt.measure(his, frames, dt, source),
        slide=slide.measure(his, frames, dt, kind, source),
        loop=loop.measure(his, kind, source),
        frame_time=dt,
        height={"his": round(tall(his), 4), "stick": round(tall(source), 4)},
        head_end="mesh top" if top else "bone tail",
    )
    return out
