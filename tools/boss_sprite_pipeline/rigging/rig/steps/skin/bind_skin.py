"""New skin weights, same skeleton: voxel-remesh a watertight copy (voxel = % of height), Blender's bone heat on it,
transfer to the real mesh, strongest 4, normalise.

Barb 2026-11-01: 0.5 picked (clean in 6 poses, 33-43 s); UniRig's own crinkles (PROCESS_rigfix.md). Armour shells need
voxel 2.0 (0.5 does not fuse; PROCESS_explode2.md). attach_loose_skin runs after it: 0.5 on barb v1 left 146,277 vertices on
glTF's neutral_bone (2026-11-21), the original run on the painted barb 752.
"""
from __future__ import annotations

from ....blocks.settings import Setting
from ....blocks.step import Step
from ...checks import weights

SETTINGS = [
    Setting("voxel", "float", "voxel size, % of height (0.5 picked; 2.0 for armour)", default=0.5, min=0.1, max=10.0),
    Setting("strongest", "int", "bones kept per vertex", default=4, min=1, max=8),
    Setting("least", "float", "least weight kept", default=1e-3, min=0.0, max=0.1),
    Setting("levels", "int", "weights are rounded to this many levels", default=1000, min=10, max=100000),
]
LIMITS = ("loose", "jumps", "parked_reported")


def run(ctx) -> dict:
    out, _ = ctx.op("bind_skin", ctx.settings)
    ctx.check("weights", ctx.measure("weights", out))
    return {"glb": out, "roles": ctx.input_roles}


STEP = Step(name="bind_skin", doc="new skin weights on the same skeleton: bone heat on a voxel copy", run=run,
            settings=tuple(SETTINGS), kind="weights", checks={"weights": [weights.LIMITS[k] for k in LIMITS]})
