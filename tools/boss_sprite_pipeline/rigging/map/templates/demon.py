"""Demon: rotation copy, nothing lined up, arms capped (his armpit is fused: a full raise tears), jaw held shut.

Arm cap 35 is what the page sent him before 2026-11-21; jaw 14 was set with the hinge fix (the old roles file said 18).
The old code always skipped the key "neck", which on him is the skull."""
from __future__ import annotations

import dataclasses

from ...body.types import DEMON as KIND
from ..template import Template
from .human_rot import SETTINGS, USES

VALUES = {"bind_default": False, "bind": {"head": False}, "arm_cap": 35.0, "jaw_closed": 14.0}

DEMON = Template("demon", KIND, tuple(dataclasses.replace(s, default=VALUES.get(s.name, s.default)) for s in SETTINGS), USES)
