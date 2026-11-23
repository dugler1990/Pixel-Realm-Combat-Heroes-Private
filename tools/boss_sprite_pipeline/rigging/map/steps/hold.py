"""Keep parts still: a part no clip moves, turned shut by an angle about its own sideways axis. on: part."""
from __future__ import annotations

import math

import numpy as np

from ...blocks.settings import Setting
from ...blocks.step import Step
from ...blocks.vectors import X, quat_axis_angle, unit

SETTINGS = [Setting("angle", "float", "degrees it is held shut when the rig has it; 0 = rest", default=0.0, min=0.0, max=60.0, unit="deg")]


def run(pose, s, on):
    bone = pose.body.bones.get(on["part"])
    if bone in pose.body.rest and s["angle"] > 0:
        axis = unit(np.linalg.inv(pose.body.rest[bone][:3, :3]) @ X)
        pose.held[on["part"]] = quat_axis_angle(axis, math.radians(-s["angle"]))


STEP = Step(name="hold", doc="keep parts still", run=run, settings=tuple(SETTINGS))
