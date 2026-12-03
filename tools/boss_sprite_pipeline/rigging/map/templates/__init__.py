"""The templates."""
from __future__ import annotations

from .demon import DEMON
from .human import HUMAN
from .human_ik import HUMAN_IK
from .human_kinref import HUMAN_KINREF
from .human_rot import HUMAN_ROT

TEMPLATES = {t.name: t for t in (HUMAN, HUMAN_IK, HUMAN_KINREF, HUMAN_ROT, DEMON)}
for _t in TEMPLATES.values():
    _t.check()


def get(name: str):
    if name not in TEMPLATES:
        raise ValueError(f"template {name!r}, have {sorted(TEMPLATES)}")
    return TEMPLATES[name]
