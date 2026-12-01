"""A rig's skin, read in Blender: where each bit is at rest, which bone it follows most, every weight."""
from __future__ import annotations

import numpy as np

from ..body.body import measure_skin
from ..blocks.settings import Setting, defaults
from ..body.label.from_skin import below, kids_of
from ..body.types import TYPES


SETTINGS = [
    Setting("verts", "int", "vertices the skin is thinned to for the crossing count", default=60000, min=1),
    Setting("weld", "float", "positions closer than this are one (a glb's vertices are split at every seam)", default=1e-6, unit="m"),
    Setting("strongest", "int", "weights kept per vertex when posing it", default=4, min=1),
]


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
    from . import read_write
    tgt, mesh, rig = read_write.load_target(glb)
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


def thinned(tgt, mesh, bones_of: dict, kind, settings: dict | None = None) -> dict:
    """The skin for counting crossings: welded, thinned, with its strongest weights and which tested part each vertex follows most.
    bones_of: {part: bone}; the tested parts are the body type's."""
    import bmesh
    import bpy
    s = settings or defaults(SETTINGS)
    ob = mesh.copy()
    ob.data = mesh.data.copy()
    bpy.context.collection.objects.link(ob)
    ob.modifiers.clear()
    bm = bmesh.new()                            # a glb's vertices are split at every seam: weld, then thin
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=s["weld"])
    bm.to_mesh(ob.data)
    bm.free()
    n = len(ob.data.vertices)
    if n > s["verts"]:
        mod = ob.modifiers.new("d", "DECIMATE")
        mod.ratio = s["verts"] / n
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    names = {g.index: g.name for g in ob.vertex_groups}
    mw = np.array(mesh.matrix_world)
    co = np.array([tuple(v.co) for v in me.vertices])
    co = co @ mw[:3, :3].T + mw[:3, 3]
    me.calc_loop_triangles()
    tris = np.array([tuple(t.vertices) for t in me.loop_triangles], dtype=np.int32)
    bones = [b.name for b in tgt.data.bones]
    at = {b: i for i, b in enumerate(bones)}
    idx = np.zeros((len(co), s["strongest"]), np.int32)
    wt = np.zeros((len(co), s["strongest"]))
    for i, v in enumerate(me.vertices):
        gs = sorted(((g.weight, names.get(g.group)) for g in v.groups if names.get(g.group) in at), reverse=True)[:s["strongest"]]
        if not gs:
            wt[i, 0] = 1.0                      # unweighted: follows the first bone
        tot = sum(w for w, _ in gs) or 1.0
        for k, (w, b) in enumerate(gs):
            idx[i, k], wt[i, k] = at[b], w / tot
    bpy.data.objects.remove(ob, do_unlink=True)
    parent = {b.name: (b.parent.name if b.parent else None) for b in tgt.data.bones}
    kids = kids_of(parent, bones)
    owner = np.array(bones)[idx[:, 0]] if len(bones) else np.array([])
    part = np.full(len(co), -1, np.int32)
    order = []
    for name, (parts, with_below) in kind.checks["crossing"]["skin"].items():
        own = {x for p in parts if bones_of.get(p) for x in (below(kids, bones_of[p]) if with_below else [bones_of[p]])}
        if own:
            part[np.isin(owner, list(own))] = len(order)
            order.append(name)
    return {"co": co, "tris": tris, "bones": bones, "idx": idx, "wt": wt, "part": part, "order": order}


def posed(geo, rest_inv, world):
    """Posed vertices by plain linear skinning: world / rest_inv = {bone: 4x4}."""
    m = np.stack([world[b] @ rest_inv[b] for b in geo["bones"]])
    h = np.concatenate([geo["co"], np.ones((len(geo["co"]), 1))], axis=1)
    out = np.zeros((len(h), 3))
    for k in range(geo["idx"].shape[1]):
        out += np.einsum("nij,nj->ni", m[geo["idx"][:, k]][:, :3], h) * geo["wt"][:, k:k + 1]
    return out


def crossings(geo: dict, rest_world: dict, world: dict, kind, frames: int,
             only: list[int] | None = None, return_faces: bool = False) -> tuple:
    """({test: [crossing triangle pairs per frame]}, {test: pairs at rest}).

    world: {bone: (n, 4, 4)}. frames = n. only: optional 0-based frame indices (None = all).
    return_faces: also return {test: [face_vert_index_arrays per frame]} for triangles in the cut;
    default False keeps counts and speed as before.
    """
    from mathutils.bvhtree import BVHTree
    order = geo["order"]
    tri_part = geo["part"][geo["tris"]]
    own = np.where((tri_part == tri_part[:, :1]).all(axis=1), tri_part[:, 0], -1)
    faces = {p: geo["tris"][own == k] for k, p in enumerate(order)}
    tests = [x for x in kind.checks["crossing"]["skin_tests"] if all(p in order for p in x[1] + x[2])]
    inv = {b: np.linalg.inv(m) for b, m in rest_world.items()}
    which = list(range(frames)) if only is None else list(only)

    def crossings_at(co):
        tri = {p: co[f] for p, f in faces.items()}                      # (n, 3, 3)
        box = {p: (v.min(axis=1), v.max(axis=1)) for p, v in tri.items() if len(v)}

        def between(x, y):
            """Crossing triangle pairs, searched only where the two parts' boxes overlap."""
            empty = (0, np.zeros((0, 3), np.int32), np.zeros((0, 3), np.int32))
            if x not in box or y not in box:
                return empty
            lo = np.maximum(box[x][0].min(axis=0), box[y][0].min(axis=0))
            hi = np.minimum(box[x][1].max(axis=0), box[y][1].max(axis=0))
            if (lo > hi).any():
                return empty
            nears, trees = [], []
            for p in (x, y):
                near = ((box[p][0] <= hi) & (box[p][1] >= lo)).all(axis=1)
                ix = np.flatnonzero(near)
                if not len(ix):
                    return empty
                nears.append(ix)
                v = tri[p][ix].reshape(-1, 3)
                trees.append(BVHTree.FromPolygons(v.tolist(), np.arange(len(v)).reshape(-1, 3).tolist()))
            pairs = trees[0].overlap(trees[1])
            if not return_faces:
                return len(pairs), empty[1], empty[2]
            if not pairs:
                return 0, empty[1], empty[2]
            ia = np.array([a for a, _ in pairs], np.int32)
            ib = np.array([b for _, b in pairs], np.int32)
            return len(pairs), faces[x][nears[0][ia]], faces[y][nears[1][ib]]

        counts, face_hits = {}, {}
        for label, a, b in tests:
            n, fa, fb = 0, [], []
            for x in a:
                for y in b:
                    c, f1, f2 = between(x, y)
                    n += c
                    if return_faces and c:
                        fa.append(f1)
                        fb.append(f2)
            counts[label] = n
            if return_faces:
                if fa:
                    face_hits[label] = (np.unique(np.concatenate(fa), axis=0),
                                        np.unique(np.concatenate(fb), axis=0))
                else:
                    face_hits[label] = (np.zeros((0, 3), np.int32), np.zeros((0, 3), np.int32))
        return counts if not return_faces else (counts, face_hits)

    if return_faces:
        rest_c, rest_f = crossings_at(geo["co"])
        out = {label: [] for label in rest_c}
        out_f = {label: [] for label in rest_c}
        for i in which:
            counts, face_hits = crossings_at(posed(geo, inv, {b: m[i] for b, m in world.items()}))
            for label in rest_c:
                out[label].append(counts[label])
                out_f[label].append(face_hits[label])
        return out, rest_c, out_f, rest_f

    rest = crossings_at(geo["co"])
    out = {label: [] for label in rest}
    for i in which:
        for label, n in crossings_at(posed(geo, inv, {b: m[i] for b, m in world.items()})).items():
            out[label].append(n)
    return out, rest
