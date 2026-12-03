"""Spread changes over time: each limb's push and swing blurred over neighbouring frames, so a limb passing behind a part does
not switch sides in one frame. on: limbs (limb groups)."""
from __future__ import annotations

import numpy as np

from ...blocks.settings import Setting
from ...blocks.smoothing import blur
from ...blocks.step import Step

SETTINGS = [
    Setting("seconds", "float", "time each push and swing is spread over (a Gaussian's width)", default=0.03, min=0.0, max=0.5, unit="s"),
    Setting("fps", "float", "frames a second when the clip does not say", default=30.0, min=1e-9),
]


def run(pose, s, on):
    sigma = s["seconds"] / (pose.source.dt or 1 / s["fps"])
    for group in on["limbs"]:
        for limb in pose.group(group):
            rows = blur(np.column_stack([limb.target - limb.placed, limb.swing]), sigma)
            limb.push, limb.swing = rows[:, :3], rows[:, 3]
            limb.target = limb.placed + limb.push
            limb.eased = None


STEP = Step(name="smooth", doc="spread changes over time", run=run, settings=tuple(SETTINGS))
