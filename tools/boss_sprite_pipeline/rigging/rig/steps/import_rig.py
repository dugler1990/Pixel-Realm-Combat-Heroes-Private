"""A hand-made rig (Blender by hand, a repaint, an outside tool) enters the chain here, with the reason.

The glb is copied into the version folder. Parts carry over from the input unless a roles file is given (the old
arm_l / leg_l style, converted). Kind is decided by comparing the bone set with the input.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from ...blocks import paths
from ...blocks.settings import Setting
from ...blocks.step import Step
from ...body.types import HUMAN
from ..checks import weights

SETTINGS = [
    Setting("glb", "path", "the hand-made rigged glb (generated-relative or absolute)"),
    Setting("reason", "str", "who made it and why"),
    Setting("roles_file", "path", "optional old-style roles file; empty = keep the input's parts",
            default="", required=False),
]


def run(ctx) -> dict:
    src = paths.resolve(ctx.settings["glb"])
    if not Path(src).is_file():
        raise FileNotFoundError(src)
    out = ctx.dir / "rig.glb"
    shutil.copy(src, out)
    parts = ctx.input_roles
    if ctx.settings.get("roles_file"):
        parts = HUMAN.from_old(json.loads(paths.resolve(ctx.settings["roles_file"]).read_text(encoding="utf-8")))
    ctx.check("weights", ctx.measure("weights", out))
    return {"glb": out, "roles": parts}


STEP = Step(name="import_rig", doc="import a hand-edited glb, with who made it and why", run=run, settings=tuple(SETTINGS),
            kind="auto", checks={"weights": [weights.LIMITS["loose"]]})
