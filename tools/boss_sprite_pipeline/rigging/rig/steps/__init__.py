"""The rig steps. A new technique is a new module with a STEP (blocks/step.py); nothing else changes."""
from __future__ import annotations

from ...blocks.step import registry
from . import add_bone, manual, move_pivot, rehome_orphans, reweight, roles_walk

STEPS = registry((roles_walk, reweight, rehome_orphans, move_pivot, add_bone, manual))


def get(name: str):
    if name not in STEPS:
        raise ValueError(f"step {name!r}, have {sorted(STEPS)}")
    return STEPS[name]
