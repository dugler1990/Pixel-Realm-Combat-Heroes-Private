"""The map steps, each one change to the working pose. A new technique is a new module with a STEP."""
from __future__ import annotations

from ...blocks.step import registry
from . import align, copy, hold, limit, orient, place, push, smooth, solve, swivel

STEPS = registry((align, copy, place, push, swivel, limit, solve, orient, hold, smooth))
