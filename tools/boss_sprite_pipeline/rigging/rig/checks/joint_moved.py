"""Did the joint really move: numbers from the edit (blender/edit_rig.move_joint), in metres."""
from __future__ import annotations

from ...blocks.check import Check

LIMITS = {"moved": Check("moved", ">", 0.0, True)}
BLOCKS = True


def measure(edit: dict) -> dict:
    return dict(edit)
