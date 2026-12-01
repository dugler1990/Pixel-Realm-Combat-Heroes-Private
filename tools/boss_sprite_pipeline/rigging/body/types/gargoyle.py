"""Gargoyle: the winged source's body (sources/gargoyle.py). No neck, no hands; wings in two parts."""
from __future__ import annotations

from dataclasses import replace

from ..body_type import SIDES, both
from .human import HUMAN

CORE = ("pelvis", "spine", "chest", "head")
LIMBS = {f"leg{s}": (f"thigh{s}", f"shin{s}", f"ankle{s}") for s in SIDES}
LIMBS.update({f"wing{s}": (f"wing{s}", f"wing{s}.tip") for s in SIDES})

GARGOYLE = replace(
    HUMAN,
    name="gargoyle",
    core=CORE,
    parts=CORE + both("clavicle", "upper_arm", "forearm", "thigh", "shin", "ankle", "wing")
    + tuple(f"wing{s}.tip" for s in SIDES),
    limbs=LIMBS,
    limb_groups={g: tuple(g + s for s in SIDES) for g in ("leg", "wing")},
    face=(),
    tops=(), tips=(), ends=(), old_names={}, old_limb_names={},
)
