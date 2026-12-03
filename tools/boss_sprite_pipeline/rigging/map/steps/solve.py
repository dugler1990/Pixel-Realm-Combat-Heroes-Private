"""Bend limbs to their targets: the middle joint where two bones meet, then the first two parts turned along them. The second
aims at the target itself, not the eased one. Two-bone limbs. on: limbs (limb groups)."""
from __future__ import annotations

import numpy as np

from ...blocks.limb_bend import two_bone
from ...blocks.step import Step
from ...blocks.vectors import aim_dir


def run(pose, s, on):
    for group in on["limbs"]:
        for limb in pose.group(group):
            first, second, _ = limb.parts
            a = pose.at(first)
            limb.middle = np.array([two_bone(a[i], limb.sent[i], limb.pole[i], *limb.lengths) for i in range(pose.n)])
            pose.set_rot(first, np.array([aim_dir(m, limb.middle[i] - a[i]) for i, m in enumerate(pose.copied[first])]))
            pose.set_rot(second, np.array([aim_dir(m, limb.target[i] - limb.middle[i])
                                           for i, m in enumerate(pose.copied[second])]))


STEP = Step(name="solve", doc="bend limbs to their targets", run=run)
