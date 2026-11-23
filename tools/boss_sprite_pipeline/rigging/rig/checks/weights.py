"""Skin weights of a rig: loose skin, sudden jumps. The skin itself is handed in (blender/skin.weights).

Weights normalised per vertex; positions welded so UV-seam copies count once; jump = L1 distance of the weight vectors
across a welded edge (0..2). UniRig's barb: 1.95 % of edges jump > 0.3 (PROCESS_rigfix.md), those cut-offs are the
crinkles. 1.95 is that bad number, and only reports."""
from __future__ import annotations

import numpy as np

from ...blocks.check import Rule
from ...blocks.settings import Setting, defaults
from ...blocks.vectors import FINE, PERCENT

SETTINGS = [
    Setting("jump", "float", "a weight change across an edge bigger than this is a sudden jump", default=0.3, min=0.0, max=2.0),
    Setting("weld", "float", "positions closer than this share of the height are one", default=1e-6, min=0.0, max=0.01),
    Setting("influence", "float", "least normalised weight that counts as following a bone", default=1e-3, min=0.0, max=1.0),
    Setting("loose", "float", "total weight this small is no weight", default=1e-6, min=0.0, max=0.01),
    Setting("worst", "float", "share of edges below the reported worst jump", default=0.99, min=0.0, max=1.0),
]
LIMITS = {
    "loose": Rule("unweighted_verts", "==", 0, True),
    "parked": Rule("neutral_bone_verts", "==", 0, True),         # glTF's bone for skin that follows nothing
    "parked_reported": Rule("neutral_bone_verts", "==", 0, False),
    "jumps": Rule("edges_jump_over_0_3_pct", "<=", 1.95, False),
}
BLOCKS = True
PARKED = "neutral_bone"


def measure(co, weights, groups: list, edges, settings: dict | None = None) -> dict:
    """co (n, 3) world at rest; weights (n, groups); edges (m, 2) vertex pairs."""
    s = settings or defaults(SETTINGS)
    n = len(co)
    h = float(np.ptp(co[:, 2])) or 1.0
    raw_sum = weights.sum(1)
    parked = groups.index(PARKED) if PARKED in groups else None
    wn = weights / np.maximum(raw_sum[:, None], FINE)
    nz = (wn > s["influence"]).sum(1)
    _, wid = np.unique(np.round(co / (s["weld"] * h)).astype(np.int64), axis=0, return_inverse=True)
    wid = wid.ravel()
    rep = np.zeros(wid.max() + 1, np.int64)
    rep[wid] = np.arange(n)
    e = np.unique(np.sort(wid[edges], 1), axis=0)
    e = e[e[:, 0] != e[:, 1]]
    ww = wn[rep]
    jump = np.abs(ww[e[:, 0]] - ww[e[:, 1]]).sum(1) if len(e) else np.zeros(1)
    return {
        "verts": int(n),
        "groups": len(groups),
        "influences_mean": round(float(nz.mean()), 3),
        "influences_max": int(nz.max()) if n else 0,
        "unweighted_verts": int((raw_sum <= s["loose"]).sum()),
        "neutral_bone_verts": 0 if parked is None else int((weights[:, parked] > s["loose"]).sum()),
        "jump_median": round(float(np.median(jump)), 4),
        "jump_p99": round(float(np.quantile(jump, s["worst"])), 4),
        "edges_jump_over_0_3_pct": round(float(PERCENT * (jump > s["jump"]).mean()), 3),
    }

