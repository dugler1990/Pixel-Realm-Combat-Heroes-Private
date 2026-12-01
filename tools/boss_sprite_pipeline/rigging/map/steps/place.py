"""Put the root and limb ends where they go, by height or a blend: the old modes (human_ik, human_rot). The human template
sizes with `proportion` and hangs with `anchor`. on: way, and the parts each way measures from.

  root_height   the root follows the clip's travel, scaled by his height over the source's
  blend         limb ends: the source's limb offset scaled by limb length from his limb's root, blended with the source's
                offset from its hips scaled by height from his (the old ik mode)"""
from __future__ import annotations

import numpy as np

from ...blocks.settings import Setting
from ...blocks.step import Step
from ...blocks.vectors import SMALL

SETTINGS = [
    Setting("follow", "bool", "the root follows the clip's travel; off pins it and takes rotation only", default=True),
    Setting("ik_body", "float", "blend: 0 limb-anchored (= rotation copy), 1 hip-anchored", default=0.35, min=0.0, max=1.0),
]


def travel(pose) -> float:
    return pose.body.height / max(pose.source.body.height, SMALL)


def root(pose, s, on):
    if pose.root not in pose.bone_of:
        return
    rest = pose.body.rest[pose.bone_of[pose.root]][:3, 3]
    if not s["follow"]:
        pose.set_root(np.tile(rest, (pose.n, 1)))
        return
    at = pose.source_at(pose.root)
    pose.set_root(rest + (at - at[0]) * travel(pose))


def blend(pose, s, on):
    k_body, driven = travel(pose), pose.root in pose.bone_of
    for group in on["limbs"]:
        for limb in pose.group(group):
            up, mid, end = (pose.source_at(p) for p in limb.parts)
            a = pose.at(limb.parts[0])
            hips = pose.at(pose.root) if driven else a
            source_hips = pose.source_at(pose.root) if driven else 0
            size = float(np.linalg.norm(mid[0] - up[0]) + np.linalg.norm(end[0] - mid[0]))
            k = sum(limb.lengths) / max(size, SMALL)
            mix = lambda p: (a + (p - up) * k) * (1 - s["ik_body"]) + (hips + (p - source_hips) * k_body) * s["ik_body"]
            limb.place(mix(end), mix(mid))


WAYS = {"root_height": root, "blend": blend}


def run(pose, s, on):
    WAYS[on["way"]](pose, s, on)


STEP = Step(name="place", doc="put the root and limb ends where they go, by height or a blend", run=run,
            settings=tuple(SETTINGS), ways={"root_height": ("follow",), "blend": ("ik_body",)})
