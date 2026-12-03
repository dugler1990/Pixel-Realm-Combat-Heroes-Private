"""Turn limb ends with their parent: the second part was turned from its copied rotation by the bend; the end turns by the same
share of it. 1 = the joint's own bend is the source's, 0 = the end faces where the source's faces in the world.
on: limbs (limb groups)."""
from __future__ import annotations

import numpy as np

from ...blocks.settings import Setting
from ...blocks.step import Step
from ...blocks.vectors import Y, aim_dir, mat_to_quat, quat_to_mat, slerp_from_identity, unit_or_zero

SETTINGS = [Setting("share", "float", "1 = the end's bend copied relative to its parent; 0 = it faces where the source's faces "
                    "in the world; between = blend", default=1.0, min=0.0, max=1.0)]


def run(pose, s, on):
    for group in on["limbs"]:
        for limb in pose.group(group):
            second, end = limb.parts[-2:]
            rows = []
            for i in range(pose.n):
                copied = pose.copied[second][i]
                turn = aim_dir(copied, limb.target[i] - limb.middle[i]) @ copied.T
                if s["share"] < 1:
                    turn = quat_to_mat(slerp_from_identity(mat_to_quat(turn), s["share"]))
                rows.append(turn @ pose.copied[end][i])
            limb.end_dir = np.array([unit_or_zero(m @ Y) for m in rows])
            pose.set_rot(end, np.array(rows))


STEP = Step(name="orient", doc="turn limb ends with their parent", run=run, settings=tuple(SETTINGS))
