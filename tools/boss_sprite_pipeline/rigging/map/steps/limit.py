"""Cap an angle or a reach. on: way, limbs (limb groups).

  bone    a limb that was not placed: its first part may not point higher than `cap`; the rest of the limb rides the turn
  target  a placed limb: its target may not lie higher than `cap` above its root
  reach   a placed limb: its target eased to within reach (the target itself stays; Limb.eased)"""
from __future__ import annotations

import math

import numpy as np

from ...blocks.settings import Setting
from ...blocks.smoothing import soft_reach
from ...blocks.step import Step
from ...blocks.vectors import SMALL, X, Y, Z, axis_angle, unit, unit_or_zero

SETTINGS = [
    Setting("cap", "float", "highest the limb may point above horizontal; 90 = open", default=90.0, min=0.0, max=120.0, unit="deg"),
    Setting("soft", "float", "last share of a limb's reach eased in instead of a hard stop at full stretch (a hard stop pops); "
            "0 = hard stop", default=0.05, min=0.0, max=0.5),
]


def lowering(d, cap: float, straight_up=None):
    """The rotation that brings unit direction d down to `cap`; None when it is low enough, or straight up and no level
    direction is given to lean toward."""
    elev = math.degrees(math.asin(max(-1.0, min(1.0, d[2]))))
    if elev <= cap:
        return None
    level = np.array([d[0], d[1], 0.0])
    if np.linalg.norm(level) < SMALL:
        if straight_up is None:
            return None
        level = straight_up
    return axis_angle(unit(np.cross(unit(level), Z)), -math.radians(elev - cap))


def bone(pose, s, on):
    kind = pose.body.kind
    for group in on["limbs"]:
        for name in kind.limb_groups.get(group, ()):
            first, *rest = kind.limbs[name]
            if first not in pose.bone_of or (name in pose.limbs and pose.limbs[name].placed is not None):
                continue
            rows = {p: pose.rot[p].copy() for p in (first, *rest) if p in pose.bone_of}
            for i in range(pose.n):
                r = lowering(unit(rows[first][i] @ Y), s["cap"], X)
                if r is not None:
                    for m in rows.values():
                        m[i] = r @ m[i]
            for p, m in rows.items():
                pose.set_rot(p, m)


def target(pose, s, on):
    for group in on["limbs"]:
        for limb in pose.group(group):
            a = pose.at(limb.parts[0])
            for i in range(pose.n):
                to = limb.target[i] - a[i]
                r = lowering(unit(to), s["cap"])
                if r is not None:
                    limb.target[i] = a[i] + r @ to
            limb.eased = None


def reach(pose, s, on):
    for group in on["limbs"]:
        for limb in pose.group(group):
            a, full = pose.at(limb.parts[0]), sum(limb.lengths)
            rows = []
            for i, t in enumerate(limb.target):
                to = t - a[i]
                rows.append(a[i] + unit_or_zero(to) * min(soft_reach(float(np.linalg.norm(to)), full, s["soft"]), full))
            limb.eased = np.array(rows)


WAYS = {"bone": bone, "target": target, "reach": reach}


def run(pose, s, on):
    WAYS[on["way"]](pose, s, on)


STEP = Step(name="limit", doc="cap an angle or a reach", run=run, settings=tuple(SETTINGS),
            ways={"bone": ("cap",), "target": ("cap",), "reach": ("soft",)})
