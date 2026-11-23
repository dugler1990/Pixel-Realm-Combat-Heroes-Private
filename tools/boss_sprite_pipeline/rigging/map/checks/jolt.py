"""Jumps the source doesn't make: each joint's peak speed (heights / s) and acceleration (heights / s^2), his against the
source's; flagged when his acceleration peak is over the limit times the source's."""
from __future__ import annotations

import numpy as np

from ...blocks.check import Check
from ...blocks.settings import Setting, defaults
from .gap import tall

SETTINGS = [Setting("floor", "float", "a source peak below this counts as this (heights / s^2; no divide by ~0)", default=2.0, min=1e-9)]
LIMITS = {"ratio": Check("ratio", "<=", 2.0, False)}
BLOCKS = False


def speed(p, dt):
    v = np.zeros(len(p))
    if len(p) > 1:
        d = np.linalg.norm(np.diff(p, axis=0), axis=1) / dt
        v[0], v[-1] = d[0], d[-1]
        v[1:-1] = (d[:-1] + d[1:]) / 2
    return v


def acceleration(p, dt):
    a = np.zeros(len(p))
    if len(p) > 2:
        a[1:-1] = np.linalg.norm(p[2:] - 2.0 * p[1:-1] + p[:-2], axis=1) / (dt * dt)
    return a


def measure(his: dict, frames: list, dt: float, source: dict | None = None, settings: dict | None = None) -> dict:
    s = settings or defaults(SETTINGS)
    by, flagged = {}, []
    hh, hs = tall(his), tall(source) if source is not None else None
    for k in sorted(set(his) & set(source) if source is not None else his):
        sp_h, ac_h = speed(his[k], dt) / hh, acceleration(his[k], dt) / hh
        i = int(np.argmax(ac_h))
        row = {"speed": [round(float(sp_h.max()), 2)], "acc": [round(float(ac_h[i]), 1)], "frame": frames[i]}
        if source is not None:
            sp_s, ac_s = speed(source[k], dt) / hs, acceleration(source[k], dt) / hs
            ratio = float(ac_h[i]) / max(float(ac_s.max()), s["floor"])
            row["speed"].append(round(float(sp_s.max()), 2))
            row["acc"].append(round(float(ac_s.max()), 1))
            row["ratio"] = round(ratio, 2)
            if ratio > LIMITS["ratio"].value:
                flagged.append(k)
        by[k] = row
    return {"flagged": flagged, "by_joint": by}
