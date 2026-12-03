"""Copy parts' rotation from the source, all of it or a share. on: parts = "all" or a group of the body type."""
from __future__ import annotations

import numpy as np

from ...blocks.settings import Setting
from ...blocks.step import Step
from ...blocks.vectors import mat_to_quat, ncols, quat_to_mat, slerp_from_identity

SETTINGS = [Setting("share", "float", "share of the source's rotation copied; 1 = all", default=1.0, min=0.0, max=1.0)]


def run(pose, s, on):
    which = set(pose.bone_of) if on["parts"] == "all" else set(getattr(pose.body.kind, on["parts"]))
    for p, _, _ in pose.pairs:
        if p not in which:
            continue
        rows = []
        for m in pose.source_rot(p):
            delta = ncols(m) @ pose.source_start[p]
            if s["share"] < 1:
                delta = quat_to_mat(slerp_from_identity(mat_to_quat(delta), s["share"]))
            rows.append(delta @ pose.start[p])
        pose.copied[p] = np.array(rows)
        pose.set_rot(p, pose.copied[p])


STEP = Step(name="copy", doc="copy parts' rotation", run=run, settings=tuple(SETTINGS))
