"""Move a bone's joint (the point it turns around); direction, length and weights stay.

Demon jaw 2026-09-26: the hinge floated at z 0.207 above the jaw's own span 0.118..0.193, so a close
swung it back and up; lowered to the jaw's top (0.193). geometry_top = that rule: a high percentile
of the z of the skin that mostly follows the bone. geometry_bottom: the sole of a foot or ankle.
"""
from __future__ import annotations

from ....blocks.settings import Setting
from ....blocks.step import Step
from ...checks import joint_moved

SETTINGS = [
    Setting("part", "str", "the bone's part, e.g. jaw, ankle.L"),
    Setting("target", "choice", "geometry_top: top of its own skin; geometry_bottom: its bottom (a sole); "
            "point: the given world point", default="geometry_top",
            choices=("geometry_top", "geometry_bottom", "point")),
    # 100 reproduces the demon hinge fix (0.1922 vs the hand value 0.193; 97 gave 0.181)
    Setting("percentile", "float", "how far into its skin's span counts as the top / bottom", default=100.0,
            min=50.0, max=100.0),
    Setting("weight_share", "float", "least weight of skin that counts as the bone's own", default=0.5, min=0.0, max=1.0),
    Setting("point", "str", "x,y,z world, for target point", default="", required=False),
]


def run(ctx) -> dict:
    s = ctx.settings
    bone = ctx.input_roles.get(s["part"])
    if not bone:
        raise ValueError(f"the rig has no part {s['part']!r}")
    params = {"bone": bone, "target": s["target"], "percentile": s["percentile"], "weight_share": s["weight_share"]}
    if s["target"] == "point":
        params["point"] = [float(x) for x in s["point"].split(",")]
    out, numbers = ctx.op("move_joint", params)
    ctx.check("joint_moved", joint_moved.measure(numbers))
    return {"glb": out, "roles": ctx.input_roles}


STEP = Step(name="move_joint", doc="move the point one bone turns around; direction, length and weights unchanged", run=run,
            settings=tuple(SETTINGS), kind="bone_set", checks={"joint_moved": [joint_moved.LIMITS["moved"]]})
