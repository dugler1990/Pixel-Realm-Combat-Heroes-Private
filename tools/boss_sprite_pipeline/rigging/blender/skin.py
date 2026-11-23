"""A rig's skin, read in Blender: where each bit is at rest, which bone it follows most, every weight."""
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


def weights(glb: str):
    """(co (n, 3) world at rest, weights (n, groups), group names, edges (m, 2)) of the biggest mesh."""
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb)
    body = max((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: len(o.data.vertices))
    me = body.data
    n = len(me.vertices)
    co = np.empty(n * 3, np.float32)
    me.vertices.foreach_get("co", co)
    mw = np.array(body.matrix_world)
    co = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
    names = [g.name for g in body.vertex_groups]
    w = np.zeros((n, max(1, len(names))), np.float32)
    for v in me.vertices:
        for g in v.groups:
            w[v.index, g.group] = g.weight
    e = np.empty(len(me.edges) * 2, np.int64)
    me.edges.foreach_get("vertices", e)
    return co, w, names, e.reshape(-1, 2)
