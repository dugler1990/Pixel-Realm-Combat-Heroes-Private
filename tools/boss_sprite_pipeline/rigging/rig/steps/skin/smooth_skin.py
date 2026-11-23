"""Soften the borders between bones: spread the weights over the surface (position-welded, so UV seams do not stop it), then
keep the strongest and renormalise: ragged cut-offs fade. Barb: 150 passes a close second to bind_skin (4.6 min)."""
from __future__ import annotations

from ....blocks.settings import Setting
from ....blocks.step import Step
from ...checks import weights

SETTINGS = [
    Setting("passes", "int", "how many times the weights are spread", min=1, max=500),
    Setting("mix", "float", "share of the neighbours' weights taken each pass", default=0.5, min=0.0, max=1.0),
    Setting("weld", "float", "positions closer than this share of the height are one", default=1e-6, min=0.0, max=0.01),
    Setting("strongest", "int", "bones kept per vertex", default=4, min=1, max=8),
    Setting("least", "float", "least weight kept", default=1e-3, min=0.0, max=0.1),
    Setting("levels", "int", "weights are rounded to this many levels", default=1000, min=10, max=100000),
]
LIMITS = ("loose", "jumps", "parked_reported")


def run(ctx) -> dict:
    out, _ = ctx.op("smooth_skin", ctx.settings)
    ctx.check("weights", ctx.measure("weights", out))
    return {"glb": out, "roles": ctx.input_roles}


STEP = Step(name="smooth_skin", doc="soften the borders between bones", run=run, settings=tuple(SETTINGS), kind="weights",
            checks={"weights": [weights.LIMITS[k] for k in LIMITS]})
