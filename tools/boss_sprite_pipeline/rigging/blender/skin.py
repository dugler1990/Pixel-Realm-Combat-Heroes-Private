"""A rig's skin, read in Blender: where each bit is at rest and which bone it follows most."""
from __future__ import annotations

import numpy as np

from ..body.body import measure_skin
from ..body.types import TYPES


def read(mesh):
    """(co (n, 3) world at rest, owner: bone name each) of the vertices that follow a bone at all."""
    names = {g.index: g.name for g in mesh.vertex_groups}
    mw = mesh.matrix_world
    co, owner = [], []
    for v in mesh.data.vertices:
        if v.groups:
            co.append(tuple(mw @ v.co))
            owner.append(names.get(max(v.groups, key=lambda x: x.weight).group, ""))
    return np.array(co), owner


def measure(glb: str, bones: dict, kind: str) -> dict:
    """The body.json of a rig file: tubes and tops, from its skin."""
    from . import pose_io
    tgt, mesh, rig = pose_io.load_target(glb)
    co, owner = read(mesh)
    aw = tgt.matrix_world
    lines = {b.name: (np.array(aw @ b.head_local), np.array(aw @ b.tail_local)) for b in tgt.data.bones}
    order = [b.name for b in tgt.data.bones]
    return measure_skin(co, owner, lines, rig["parent"], order, bones, TYPES[kind])
