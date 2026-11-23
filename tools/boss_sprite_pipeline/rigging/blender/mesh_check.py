"""Real-mesh crossings of one baked clip: does one part of his skin cut through another part.

The body check's `inside` works on capsules (rounded tubes); this one works on the mesh, so a crossing
it lists is one the user can see, including one that lasts 0.2 s. Info only, in run.json beside the body
check. The mesh is thinned once per bake (MAX_VERTS) and posed by plain linear skinning from the
transfer's own world matrices; only the triangles of the parts below are tested (bpy's mathutils
BVHTree). Frames that only graze are listed too: `pairs` is the number of crossing triangle pairs.

  parts   each part = the vertices whose strongest weight is a bone of the part: hand = the hand bone
          and everything below it (fingers), forearm, head, torso (root, spine, spine2, chest, neck)
  tested  hand / hand, arm / arm (forearm + hand), each forearm and hand against the head and torso
  rest    crossing pairs in the rest pose are subtracted (robe, cloth against the body)
"""
from __future__ import annotations

import bpy  # first: bmesh and mathutils come with it
import bmesh
import numpy as np
from mathutils.bvhtree import BVHTree

MAX_VERTS = 60000
GRAZE = 2               # fewer crossing triangle pairs than this above rest are ignored
TORSO = ("root", "spine", "spine2", "chest", "neck")


def read(tgt, mesh, roles: dict) -> dict:
    """The thinned skin: verts (world rest), triangles, bone names, weights (strongest 4), part per vertex."""
    ob = mesh.copy()
    ob.data = mesh.data.copy()
    bpy.context.collection.objects.link(ob)
    ob.modifiers.clear()
    bm = bmesh.new()                            # a glb's vertices are split at every seam: weld, then thin
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bm.to_mesh(ob.data)
    bm.free()
    n = len(ob.data.vertices)
    if n > MAX_VERTS:
        mod = ob.modifiers.new("d", "DECIMATE")
        mod.ratio = MAX_VERTS / n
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
    idx = np.zeros((len(co), 4), np.int32)
    wt = np.zeros((len(co), 4))
    for i, v in enumerate(me.vertices):
        gs = sorted(((g.weight, names.get(g.group)) for g in v.groups if names.get(g.group) in at), reverse=True)[:4]
        if not gs:
            wt[i, 0] = 1.0                      # unweighted: follows the first bone
        tot = sum(w for w, _ in gs) or 1.0
        for k, (w, b) in enumerate(gs):
            idx[i, k], wt[i, k] = at[b], w / tot
    bpy.data.objects.remove(ob, do_unlink=True)
    kids: dict = {}
    for b in tgt.data.bones:
        kids.setdefault(b.parent.name if b.parent else None, []).append(b.name)

    def below(b):
        return [b] + [x for c in kids.get(b, []) for x in below(c)]

    part = np.full(len(co), -1, np.int32)
    owner = np.array(bones)[idx[:, 0]] if len(bones) else np.array([])
    groups = {}
    for s in (".L", ".R"):
        if roles.get("hand" + s):
            groups["hand" + s] = set(below(roles["hand" + s]))
        if roles.get("forearm" + s):
            groups["forearm" + s] = {roles["forearm" + s]}
    if roles.get("head"):
        groups["head"] = set(below(roles["head"]))
    groups["torso"] = {roles[r] for r in TORSO if roles.get(r)}
    order = list(groups)
    for k, g in enumerate(order):
        part[np.isin(owner, list(groups[g]))] = k
    return {"co": co, "tris": tris, "bones": bones, "idx": idx, "wt": wt, "part": part, "order": order}


def skin(geo, rest_inv, world):
    """Posed vertices: world / rest_inv = {bone: 4x4}."""
    m = np.stack([world[b] @ rest_inv[b] for b in geo["bones"]])
    h = np.concatenate([geo["co"], np.ones((len(geo["co"]), 1))], axis=1)
    out = np.zeros((len(h), 3))
    for k in range(4):
        out += np.einsum("nij,nj->ni", m[geo["idx"][:, k]][:, :3], h) * geo["wt"][:, k:k + 1]
    return out


def _tests(order):
    """(label, part list A, part list B)."""
    t = [("hands", ("hand.L",), ("hand.R",)), ("arms", ("hand.L", "forearm.L"), ("hand.R", "forearm.R"))]
    for s in (".L", ".R"):
        for p in ("hand", "forearm"):
            t.append((f"{p}{s} / head", (p + s,), ("head",)))
            t.append((f"{p}{s} / torso", (p + s,), ("torso",)))
    return [x for x in t if all(p in order for p in x[1] + x[2])]


def measure(geo: dict, rest_world: dict, world_by_frame: dict, frames: list, every: int = 1) -> dict:
    """{label: {"frames": [...], "worst": frame, "pairs": n, "rest": n}} of the parts that cross."""
    order = geo["order"]
    tri_part = geo["part"][geo["tris"]]
    own = np.where((tri_part == tri_part[:, :1]).all(axis=1), tri_part[:, 0], -1)
    faces = {p: geo["tris"][own == k] for k, p in enumerate(order)}
    inv = {b: np.linalg.inv(m) for b, m in rest_world.items()}

    def crossings(co):
        tri = {p: co[f] for p, f in faces.items()}                      # (n, 3, 3)
        box = {p: (v.min(axis=1), v.max(axis=1)) for p, v in tri.items() if len(v)}

        def between(x, y):
            """Crossing triangle pairs, searched only where the two parts' boxes overlap."""
            if x not in box or y not in box:
                return 0
            lo = np.maximum(box[x][0].min(axis=0), box[y][0].min(axis=0))
            hi = np.minimum(box[x][1].max(axis=0), box[y][1].max(axis=0))
            if (lo > hi).any():
                return 0
            trees = []
            for p in (x, y):
                near = ((box[p][0] <= hi) & (box[p][1] >= lo)).all(axis=1)
                if not near.any():
                    return 0
                v = tri[p][near].reshape(-1, 3)
                trees.append(BVHTree.FromPolygons(v.tolist(), np.arange(len(v)).reshape(-1, 3).tolist()))
            return len(trees[0].overlap(trees[1]))

        return {label: sum(between(x, y) for x in a for y in b) for label, a, b in _tests(order)}

    rest = crossings(geo["co"])
    per = {}
    for f in frames[::every]:
        co = skin(geo, inv, world_by_frame[f])
        for label, n in crossings(co).items():
            if n - rest[label] >= GRAZE:
                per.setdefault(label, []).append((n - rest[label], f))
    out = {}
    for label, v in per.items():
        n, f = max(v)
        out[label] = {"frames": [x for _, x in v], "count": len(v), "worst": f, "pairs": n, "rest": rest[label]}
    return out
