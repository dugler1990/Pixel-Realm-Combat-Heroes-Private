"""Angles off the source: each part's line, joint to its nearest paired child joint, on him against the same line on the source, in
world space. Positions, not bone axes, so roll and axis conventions do not enter. Measures how well motion transfers,
not where limbs land and not mesh damage.

barb_hit_heavy_01 (2026-11-21): human template peaks 29.4 (neck); bind on the hips 149.3 (hips); bind off 153.3 (right forearm)."""
from __future__ import annotations

import math

import numpy as np

from ...blocks.check import Check
from ...blocks.settings import Setting, defaults
from ...blocks.vectors import SMALL

SETTINGS = [Setting("every", "int", "frames from one measure to the next", default=5, min=1)]
LIMITS = {"deg": Check("deg", "<=", 40.0, False)}
BLOCKS = False


def measure(lines: dict, names: dict, his: dict, source: dict, frames: list, settings: dict | None = None) -> dict:
    """lines: {part: the part its line runs to}; names: {part: (source joint, bone)}; his, source: {part: (n, 3)}."""
    s = settings or defaults(SETTINGS)
    worst: dict = {}
    for i, f in enumerate(frames):
        if i % s["every"] and f != frames[-1]:
            continue
        for part, to in lines.items():
            ds, dt = source[to][i] - source[part][i], his[to][i] - his[part][i]
            ns, nt = np.linalg.norm(ds), np.linalg.norm(dt)
            if ns < SMALL or nt < SMALL:
                continue
            deg = math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(ds, dt) / (ns * nt))))))
            if deg > worst.get(part, (0.0, 0))[0]:
                worst[part] = (deg, f)
    limit = LIMITS["deg"].value
    rows = sorted(worst.items(), key=lambda kv: -kv[1][0])
    label = lambda p: f"{names[p][0]}>{names[p][1]}"
    bones = {label(p): [round(d, 1), f] for p, (d, f) in rows}
    return {"bones": bones, "by_role": {p: round(d, 1) for p, (d, _) in rows}, "limit": limit,
            "fail": [k for k, (d, _) in bones.items() if d > limit],
            "worst": {"bone": label(rows[0][0]), "deg": round(rows[0][1][0], 1), "frame": rows[0][1][1]} if rows else None}
