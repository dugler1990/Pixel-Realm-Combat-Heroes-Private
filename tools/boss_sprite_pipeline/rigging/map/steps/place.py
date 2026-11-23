"""Put parts where they go, by body size. on: way, and the parts each way measures from.

  root_height   the root follows the clip's travel, scaled by his height over the source's
  root_limb     ... scaled by a limb group's length, lifted so the lowest limb end stands on the floor
  blend         limb ends: the source's limb offset scaled by limb length from his limb's root, blended with the source's
                offset from its hips scaled by height from his (the old ik mode)
  contact       limb ends: near the trunk the end keeps its offset from between the limb roots, in the trunk's directions,
                scaled across / up / forward by half the width / trunk / limb; away from it, its offset from its own limb root
                scaled by limb length. Blended by the source end's distance from its trunk, in limb lengths
  floor         limb ends: the source's end scaled about the reference root by limb length, with root_limb's lift

contact and floor bend each limb as the source bends it this frame, falling back to `bend` (a trunk direction) as the
source's limb straightens; contact also starts each end's direction. Trunk directions are built from joints the same
way on both bodies, so they mean the same whatever the bones' axes."""
from __future__ import annotations

import numpy as np

from ...blocks.settings import Setting
from ...blocks.shapes import point_line
from ...blocks.smoothing import smoothstep
from ...blocks.step import Step
from ...blocks.vectors import FINE, SMALL, frames, unit_or_zero

SETTINGS = [
    Setting("follow", "bool", "the root follows the clip's travel; off pins it and takes rotation only", default=True),
    Setting("ik_body", "float", "blend: 0 limb-anchored (= rotation copy), 1 hip-anchored", default=0.35, min=0.0, max=1.0),
    Setting("near", "float", "contact: source end this close to its trunk (limb lengths), or closer, is placed from the trunk",
            default=0.25, min=0.0, max=2.0),
    Setting("far", "float", "contact: source end this far from its trunk (limb lengths), or further, is placed from its limb "
            "root; smooth between", default=0.6, min=0.0, max=2.0),
    Setting("straight", "float", "middle joint's offset from the limb's line (limb lengths) at which the source's bend side is "
            "followed fully; straighter falls back to `bend`", default=0.1, min=0.001, max=1.0),
    Setting("top_middle", "float", "contact: where between a top part's joint and its end the point lies that counts as it",
            default=0.5),
]


class MissingParts(ValueError):
    pass


def need(pose, parts):
    missing = [p for p in dict.fromkeys(parts) if p not in pose.bone_of]
    if missing:
        raise MissingParts(f"place needs parts {missing}")


def directions(at, on) -> np.ndarray:
    """A trunk's directions every frame. on: up (from, to), across (from, to)."""
    return frames(at(on["up"][1]) - at(on["up"][0]), at(on["across"][0]) - at(on["across"][1]))


def limb_lift(pose, group: str):
    """(limb length ratio, lift): the floor offset that puts his lowest limb end, at rest, where the source's scaled one is."""
    kind, root = pose.body.kind, pose.root
    ratio = pose.his_sizes[group] / pose.source_sizes[group]
    ends = [e for e in (kind.limbs[x][-1] for x in kind.limb_groups[group]) if e in pose.bone_of]
    lift = np.zeros(3)
    if ends:
        rest = lambda p: pose.body.rest[pose.bone_of[p]][2, 3]
        low = min(pose.source_at(e)[0, 2] for e in ends)
        lift[2] = min(rest(e) for e in ends) - (rest(root) + (low - pose.source_at(root)[0, 2]) * ratio)
    return ratio, lift


def noted(sizes: dict) -> dict:
    return {k: round(v, 4) for k, v in sizes.items()}


def travel(pose) -> float:
    return pose.body.height / max(pose.source.body.height, SMALL)


def root(pose, s, on):
    if pose.root not in pose.bone_of:
        return
    rest = pose.body.rest[pose.bone_of[pose.root]][:3, 3]
    if on["way"] == "root_limb":
        ratio, lift = limb_lift(pose, on["limbs"])
        pose.lengths = {"stick": noted(pose.source_sizes), "his": noted(pose.his_sizes), f"{on['limbs']}_ratio": round(ratio, 4),
                        "floor_lift": round(float(lift[2]), 4)}
    else:
        ratio, lift = travel(pose), 0
    if not s["follow"]:
        pose.set_root(np.tile(rest, (pose.n, 1)))
        return
    at = pose.source_at(pose.root)
    pose.set_root(rest + (at - at[0]) * ratio + lift)


def blend(pose, s, on):
    k_body, driven = travel(pose), pose.root in pose.bone_of
    for group in on["limbs"]:
        for limb in pose.group(group):
            up, mid, end = (pose.source_at(p) for p in limb.parts)
            a = pose.at(limb.parts[0])
            hips = pose.at(pose.root) if driven else a
            source_hips = pose.source_at(pose.root) if driven else 0
            size = float(np.linalg.norm(mid[0] - up[0]) + np.linalg.norm(end[0] - mid[0]))
            k = sum(limb.lengths) / max(size, SMALL)
            mix = lambda p: (a + (p - up) * k) * (1 - s["ik_body"]) + (hips + (p - source_hips) * k_body) * s["ik_body"]
            limb.place(mix(end), mix(mid))


def bend_side(up, mid, end, f_s, f_h, fallback, straight, size):
    """Bend direction (unit, world), from this frame only: the source's middle joint offset square to its limb's line,
    rebuilt in his directions, blended toward the fallback as the limb straightens. No memory, no flip."""
    u = unit_or_zero(end - up)
    off = (mid - up) - u * float((mid - up) @ u)
    n = float(np.linalg.norm(off))
    w = min(1.0, n / max(straight * size, FINE))
    d = f_h @ (f_s.T @ (off / n)) if n > FINE else np.zeros(3)
    return unit_or_zero(w * d + (1.0 - w) * (f_h @ np.asarray(fallback, float)))


def poles(pose, s, on, limb, a, f_s, f_h):
    up, mid, end = (pose.source_at(p) for p in limb.parts)
    size = pose.source_sizes[on["limbs"]]
    return np.array([a[i] + bend_side(up[i], mid[i], end[i], f_s[i], f_h[i], on["bend"], s["straight"], size)
                     * limb.lengths[0] for i in range(pose.n)])


def near_or_far(s_end, s_root, s_mid, distance, root, mid, f_s, f_h, scale, limb_scale, near, far):
    """One limb end's place: from between the limb roots when `distance` (limb lengths, source end to its trunk) is
    `near` or less, from its own limb root at `far` or more, smooth between."""
    near_t = mid + f_h @ ((f_s.T @ (s_end - s_mid)) * scale)
    far_t = root + f_h @ (f_s.T @ (s_end - s_root)) * limb_scale
    w = 1.0 if far <= near else smoothstep((far - distance) / (far - near))
    return far_t + (near_t - far_t) * w


def contact(pose, s, on):
    need(pose, (*on["up"], *on["across"], *on["trunk"]))
    f_s, f_h = directions(pose.source_at, on), directions(pose.at, on)
    group, (left, right) = on["limbs"], on["across"]
    ratio = lambda k: pose.his_sizes[k] / pose.source_sizes[k]
    scale, limb_scale = np.array([ratio(k) for k in on["scale"]]), ratio(group)
    s_mid = (pose.source_at(left) + pose.source_at(right)) / 2
    h_mid = (pose.at(left) + pose.at(right)) / 2
    top, top_end = on["top"]
    tip = pose.source_end(top_end) if top in pose.joint_of else None
    s_top = None if tip is None else pose.source_at(top) * (1 - s["top_middle"]) + tip * s["top_middle"]
    t0, t1 = (pose.source_at(p) for p in on["trunk"])
    for limb in pose.group(group):
        a = pose.at(limb.parts[0])
        s_root, s_end = pose.source_at(limb.parts[0]), pose.source_at(limb.end)
        rows = []
        for i in range(pose.n):
            d = float(point_line(s_end[i], t0[i], t1[i]))
            if s_top is not None:
                d = min(d, float(np.linalg.norm(s_end[i] - s_top[i])))
            rows.append(near_or_far(s_end[i], s_root[i], s_mid[i], d / pose.source_sizes[group], a[i], h_mid[i],
                                    f_s[i], f_h[i], scale, limb_scale, s["near"], s["far"]))
        limb.place(np.array(rows), poles(pose, s, on, limb, a, f_s, f_h))
        tip = pose.source_end(on["ends"][limb.end])
        out = s_end if tip is None else tip
        limb.end_dir = np.array([f_h[i] @ (f_s[i].T @ unit_or_zero(out[i] - s_end[i])) for i in range(pose.n)])


def floor(pose, s, on):
    need(pose, (*on["up"], *on["across"]))
    f_s, f_h = directions(pose.source_at, on), directions(pose.at, on)
    ratio, lift = limb_lift(pose, on["limbs"])
    base = pose.body.rest[pose.bone_of[pose.root]][:3, 3] + lift
    for limb in pose.group(on["limbs"]):
        target = base + (pose.source_at(limb.end) - pose.source_at(pose.root)[0]) * ratio
        limb.place(target, poles(pose, s, on, limb, pose.at(limb.parts[0]), f_s, f_h))


WAYS = {"root_height": root, "root_limb": root, "blend": blend, "contact": contact, "floor": floor}


def run(pose, s, on):
    WAYS[on["way"]](pose, s, on)


STEP = Step(name="place", doc="put parts where they go, by body size", run=run, settings=tuple(SETTINGS),
            ways={"root_height": ("follow",), "root_limb": ("follow",), "blend": ("ik_body",),
                  "contact": ("near", "far", "straight", "top_middle"), "floor": ("straight",)})
