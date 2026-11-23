"""Which skin is which part, by the bone each bit of skin follows most."""
from __future__ import annotations

import numpy as np

from ..body_type import BodyType

LABEL = "skin"


def below(kids: dict, bone: str) -> list:
    return [bone] + [x for c in kids.get(bone, []) for x in below(kids, c)]


def kids_of(parent: dict, order: list) -> dict:
    """{bone: [children]} in the rig's order."""
    out: dict = {}
    for b in order:
        out.setdefault(parent.get(b), []).append(b)
    return out


def points(co, owner, kids: dict, bones: dict, kind: BodyType) -> dict:
    """co: (n, 3) skin at rest; owner: the bone each follows most; bones: {part: bone}. {part: its skin}; a part that
    owns the bones below it (fingers, undriven, rigid with the hand) takes their skin too."""
    owner = np.asarray(owner)
    out = {}
    for part, bone in bones.items():
        group = below(kids, bone) if part in kind.own_below else [bone]
        p = co[np.isin(owner, group)]
        if len(p):
            out[part] = p
    return out


def top(co, owner, bone: str):
    """Highest bit of skin that follows `bone` most: [x, y, z], None when there is none. A UniRig head bone stops
    short of the top of the head (icewiz 4.7 cm). Anything skinned to the head (a hat) would count."""
    mine = np.flatnonzero(np.asarray(owner) == bone)
    if not len(mine):
        return None
    return [float(x) for x in co[mine[int(np.argmax(co[mine, 2]))]]]
