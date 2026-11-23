"""Parts short of their target: where each limb end landed against where it was sent, in limb lengths."""
from __future__ import annotations

import numpy as np

from ...blocks.vectors import FINE
from ...body.body_type import BodyType

LIMITS = {}                         # none set yet
BLOCKS = False


def measure(his: dict, targets: dict, frames: list, kind: BodyType) -> dict:
    """targets: {limb end: (n, 3)}."""
    if not targets:
        return {"skipped": "no targets (rot)"}
    out = {}
    chain_of = {parts[-1]: parts for parts in kind.limbs.values()}
    for end, sent in sorted(targets.items()):
        chain = chain_of.get(end, ())
        if end not in his or not chain or not all(n in his for n in chain):
            continue
        length = sum(float(np.linalg.norm(his[b][0] - his[a][0])) for a, b in zip(chain, chain[1:]))
        err = np.linalg.norm(his[end] - np.asarray(sent, float), axis=1) / max(length, FINE)
        i = int(np.argmax(err))
        out[end] = {"worst": round(float(err[i]), 3), "frame": frames[i], "mean": round(float(err.mean()), 3)}
    return out
