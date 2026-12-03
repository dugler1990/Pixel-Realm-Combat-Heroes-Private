"""The map steps, each one change to the working pose. A new technique is a new module with a STEP."""
from __future__ import annotations

from ...blocks.step import registry
from . import adopt, align, anchor, copy, hold, limit, orient, place, proportion, push, smooth, solve, swivel

STEPS = registry((align, adopt, copy, place, proportion, anchor, push, swivel, limit, solve, orient, hold, smooth))
