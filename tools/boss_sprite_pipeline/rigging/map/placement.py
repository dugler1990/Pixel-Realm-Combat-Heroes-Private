"""Hand and foot targets for the two-bone IK (PLAN_rig_library.md order 6). Pure numpy.

  ik    the target blended between limb-anchored (the stick's limb offset scaled by limb length,
        from his limb root) and hip-anchored (the stick's offset from its hips scaled by height,
        from his hips) by ik_body. Moved from transfer.py unchanged (2026-11-22); the locks hold.
"""
from __future__ import annotations

import numpy as np


def ik(a, hips, s_root, s_mid, s_end, s_hips, k, travel, ik_body):
    """Target and pole point for one limb in `ik` mode.

    a: his limb root (shoulder / hip joint) this frame; hips: his hips; s_*: the stick's limb root,
    middle, end and hips; k: his limb length / the stick's; travel: his height / the stick's."""
    lim_t = a + (s_end - s_root) * k
    lim_p = a + (s_mid - s_root) * k
    bod_t = hips + (s_end - s_hips) * travel
    bod_p = hips + (s_mid - s_hips) * travel
    return lim_t + (bod_t - lim_t) * ik_body, lim_p + (bod_p - lim_p) * ik_body
