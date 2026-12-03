"""Start from another method's result: its rotations (and the root's place) become the pose, as copied. The result is
handed in on the pose (`given`; bake/one.py --from), already in the rig's world: one rotation per frame for each part
it drives, None for the root's place. Parts it does not drive are left as they are."""
from __future__ import annotations

from ...blocks.step import Step


def run(pose, s, on):
    if not pose.given:
        raise ValueError("adopt: no result handed in (bake/one.py --from <results>)")
    for p in pose.bone_of:
        if p in pose.given:
            pose.copied[p] = pose.given[p]
            pose.set_rot(p, pose.given[p])
    if pose.given.get(None) is not None:
        pose.set_root(pose.given[None])


STEP = Step(name="adopt", doc="start from another method's result", run=run)
