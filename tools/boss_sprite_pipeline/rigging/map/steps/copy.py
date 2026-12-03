"""Copy parts' rotation from the source, all of it or a share. on: parts = "all", a group of the body type, or a tuple of
parts (template data).

way "toward" (on a pose another step already made, e.g. adopt): each part turns `share` of the way from its rotation now
toward the copied one, and every part below it turns with it (a thigh lifted keeps the knee and foot it had). Parents
first, so a part turns from where its parent left it."""
from __future__ import annotations

import numpy as np

from ...blocks.settings import Setting
from ...blocks.step import Step
from ...blocks.vectors import mat_to_quat, ncols, quat_to_mat, slerp_from_identity, turn_toward

SETTINGS = [Setting("share", "float", "share of the source's rotation copied; 1 = all", default=1.0, min=0.0, max=1.0)]


def _which(pose, parts) -> set:
    if parts == "all":
        return set(pose.bone_of)
    return set(parts) if isinstance(parts, (tuple, list)) else set(getattr(pose.body.kind, parts))


def _below(pose, part) -> list:
    """Parts with a rotation whose bone hangs below this part's."""
    top, out = pose.bone_of[part], []
    for q in pose.rot:
        b = pose.body.parent.get(pose.bone_of[q])
        while b and b != top:
            b = pose.body.parent.get(b)
        if b == top:
            out.append(q)
    return out


def copied(pose, p) -> np.ndarray:
    return np.array([ncols(m) @ pose.source_start[p] @ pose.start[p] for m in pose.source_rot(p)])


def run(pose, s, on):
    which = _which(pose, on["parts"])
    if on.get("way") == "toward":
        for p, _, _ in pose.pairs:
            if p in which and p in pose.rot:
                turn = turn_toward(pose.rot[p], copied(pose, p), s["share"])
                for q in [p] + _below(pose, p):
                    pose.set_rot(q, turn @ pose.rot[q])
        return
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
