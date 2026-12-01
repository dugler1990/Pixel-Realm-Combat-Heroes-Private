"""Demon: a human's limbs, no neck (the skull sits on the chest), wings, tail, a snout."""
from __future__ import annotations

from dataclasses import replace

from .human import HUMAN

CORE = ("pelvis", "spine", "spine2", "chest", "head")

DEMON = replace(
    HUMAN,
    name="demon",
    core=CORE,
    parts=tuple(p for p in HUMAN.parts if p != "neck"),
    # his hand-labelled file calls the skull "neck" and the snout "head"
    old_names={"pelvis": "root", **{p: p for p in ("spine", "spine2", "chest", "jaw")}, "head": "neck", "snout": "head"},
)
