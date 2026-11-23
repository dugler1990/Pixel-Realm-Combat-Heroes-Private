"""The rig steps. A new technique is a new module with a STEP (blocks/step.py); nothing else changes."""
from __future__ import annotations

from ...blocks.step import registry
from . import import_rig
from .skeleton import add_bone, find_parts, move_joint
from .skin import attach_loose_skin, bind_skin, smooth_skin

STEPS = registry((find_parts, bind_skin, smooth_skin, attach_loose_skin, move_joint, add_bone, import_rig))


def get(name: str):
    if name not in STEPS:
        raise ValueError(f"step {name!r}, have {sorted(STEPS)}")
    return STEPS[name]
