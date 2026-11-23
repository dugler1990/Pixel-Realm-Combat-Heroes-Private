"""Skin on no bone joins its neighbours: glTF parks it on "neutral_bone", which nothing moves; each such vertex takes the
weights of its nearest one on real bones. Barb: 752 loincloth vertices streaked behind him once the root travelled
(run, backstep). Runs after bind_skin.
"""
from __future__ import annotations

from ....blocks.settings import Setting
from ....blocks.step import Step
from ...checks import weights

SETTINGS = [
    Setting("parked_below", "float", "a vertex with less weight than this on neutral_bone can be a neighbour", default=1e-6, min=0.0, max=0.1),
    Setting("least", "float", "least weight handed over", default=1e-4, min=0.0, max=0.1),
]
LIMITS = ("parked", "loose")


def run(ctx) -> dict:
    out, _ = ctx.op("attach_loose_skin", ctx.settings)
    ctx.check("weights", ctx.measure("weights", out))
    return {"glb": out, "roles": ctx.input_roles}


STEP = Step(name="attach_loose_skin", doc="skin on no bone takes the weights of its nearest neighbours", run=run,
            settings=tuple(SETTINGS), kind="weights", checks={"weights": [weights.LIMITS[k] for k in LIMITS]})
