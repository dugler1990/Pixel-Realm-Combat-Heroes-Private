"""Hang limb ends from what they are near, and start how the limb bends. Each end has proportion's sized places: with one point
it hangs from that one; with two (near, far), from the near one while the source's end is `near` or nearer to its trunk (in the
source's limb lengths), from the far one at `far` or further, smooth between. Then the limb bends as the source's bends this
frame, falling back to `bend` (a trunk direction) as the source's limb straightens; given ends, its end starts pointing as the
source's does. No sizes: they are proportion's.

on: limbs (a limb group), from (proportion's points: one, or near then far), up / across (the trunk's directions: (from, to)
parts), bend; with two points also trunk (the trunk's line: from, to parts) and top (a part and its end: being near a point
between them counts as being near the trunk); ends ({end part: its end point}) for the end's direction.
Trunk directions are built from joints the same way on both bodies, so they mean the same whatever the bones' axes."""
from __future__ import annotations

import numpy as np

from ...blocks.settings import Setting
from ...blocks.shapes import point_line
from ...blocks.smoothing import smoothstep
from ...blocks.step import Step, need
from ...blocks.vectors import FINE, unit_or_zero

SETTINGS = [
    Setting("near", "float", "source end this close to its trunk (limb lengths), or closer, hangs from the near point",
            default=0.25, min=0.0, max=2.0),
    Setting("far", "float", "source end this far from its trunk (limb lengths), or further, hangs from the far point; smooth "
            "between", default=0.6, min=0.0, max=2.0),
    Setting("straight", "float", "middle joint's offset from the limb's line (limb lengths) at which the source's bend side is "
            "followed fully; straighter falls back to `bend`", default=0.1, min=0.001, max=1.0),
    Setting("top_middle", "float", "where between a top part's joint and its end the point lies that counts as it",
            default=0.5),
]


def bend_side(up, mid, end, f_s, f_h, fallback, straight, size):
    """Bend direction (unit, world), from this frame only: the source's middle joint offset square to its limb's line,
    rebuilt in his directions, blended toward the fallback as the limb straightens. No memory, no flip."""
    u = unit_or_zero(end - up)
    off = (mid - up) - u * float((mid - up) @ u)
    n = float(np.linalg.norm(off))
    w = min(1.0, n / max(straight * size, FINE))
    d = f_h @ (f_s.T @ (off / n)) if n > FINE else np.zeros(3)
    return unit_or_zero(w * d + (1.0 - w) * (f_h @ np.asarray(fallback, float)))


def poles(pose, s, on, limb, f_s, f_h) -> np.ndarray:
    """A point on the side the limb bends toward, every frame: one first part's length from his limb root."""
    a = pose.at(limb.parts[0])
    up, mid, end = (pose.source_at(p) for p in limb.parts)
    size = pose.source_sizes[on["limbs"]]
    return np.array([a[i] + bend_side(up[i], mid[i], end[i], f_s[i], f_h[i], on["bend"], s["straight"], size)
                     * limb.lengths[0] for i in range(pose.n)])


def nearness(pose, s, on, limb) -> np.ndarray:
    """Share of the near place every frame: 1 at `near` or nearer, 0 at `far` or further."""
    t0, t1 = (pose.source_at(p) for p in on["trunk"])
    top, top_end = on["top"]
    tip = pose.source_end(top_end) if top in pose.joint_of else None
    s_top = None if tip is None else pose.source_at(top) * (1 - s["top_middle"]) + tip * s["top_middle"]
    s_end, size = pose.source_at(limb.end), pose.source_sizes[on["limbs"]]
    out = []
    for i in range(pose.n):
        d = float(point_line(s_end[i], t0[i], t1[i]))
        if s_top is not None:
            d = min(d, float(np.linalg.norm(s_end[i] - s_top[i])))
        out.append(1.0 if s["far"] <= s["near"] else smoothstep((s["far"] - d / size) / (s["far"] - s["near"])))
    return np.array(out)


def run(pose, s, on):
    need("anchor", pose.bone_of, (*on["up"], *on["across"], *on.get("trunk", ())))
    f_s, f_h = pose.directions(on["up"], on["across"])
    for limb in pose.group(on["limbs"]):
        unsized = [p for p in on["from"] if p not in limb.scaled]
        if unsized:
            raise ValueError(f"anchor: proportion has not sized {limb.name} from {unsized}")
        places = [limb.scaled[p] for p in on["from"]]
        if len(places) == 1:
            target = places[0]
        else:
            near, far = places
            target = far + (near - far) * nearness(pose, s, on, limb)[:, None]
        limb.place(target, poles(pose, s, on, limb, f_s, f_h))
        if "ends" in on:
            s_end, tip = pose.source_at(limb.end), pose.source_end(on["ends"][limb.end])
            out = s_end if tip is None else tip
            limb.end_dir = np.array([f_h[i] @ (f_s[i].T @ unit_or_zero(out[i] - s_end[i])) for i in range(pose.n)])


STEP = Step(name="anchor", doc="hang limb ends from the trunk or their own limb root; how they bend", run=run,
            settings=tuple(SETTINGS))
