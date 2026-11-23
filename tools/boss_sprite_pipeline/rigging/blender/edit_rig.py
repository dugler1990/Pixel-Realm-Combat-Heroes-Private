"""Rig edits applied in Blender. Each op: open the glb, change the armature, export to a new glb, return numbers.

move_joint: only the bone's head moves; direction, length and every weight are untouched. The joint is not derived
            from any weight cut (tying the two together cancelled the demon's pivot raise).
add_bone: a bone where the source clip's joint is, relative to its parent joint, at the clip's
          first frame (never the BVH rest, which lies along +X), scaled by target / source height.
          No weights: the region stays on the parent until a weight step moves it.
bind_skin, smooth_skin, attach_loose_skin: the skin steps (rig/steps/skin).
"""
from __future__ import annotations

import bpy
import numpy as np
from mathutils import Vector

from ..blocks.vectors import PERCENT
from ..rig.checks.weights import PARKED


def _open(glb):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb)
    for coll in [c for c in bpy.data.collections if c.name.startswith("glTF_not_exported")]:
        for o in list(coll.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(coll)
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    mesh = max((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: len(o.data.vertices))
    return arm, mesh


def _export(arm, mesh, out):
    for img in bpy.data.images:
        if img.users and not img.packed_file:
            try:
                img.pack()
            except RuntimeError:
                pass
    bpy.ops.object.select_all(action="DESELECT")
    mesh.select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.gltf(filepath=out, use_selection=True)


def _weighted_points(mesh, bone, min_w):
    vg = mesh.vertex_groups.get(bone)
    if vg is None:
        return np.zeros((0, 3))
    mw = mesh.matrix_world
    pts = [mw @ v.co for v in mesh.data.vertices for g in v.groups if g.group == vg.index and g.weight >= min_w]
    return np.array([list(p) for p in pts]) if pts else np.zeros((0, 3))


def move_joint(glb, p, out):
    """p: bone, target ("geometry_top" | "geometry_bottom" | "point"), point [x,y,z] world, percentile, weight_share."""
    arm, mesh = _open(glb)
    bone = p["bone"]
    if bone not in arm.data.bones:
        raise ValueError(f"no bone {bone}")
    was = arm.matrix_world @ arm.data.bones[bone].head_local
    if p["target"] == "point":
        z = None
        new_world = Vector(p["point"])
    else:
        pts = _weighted_points(mesh, bone, p["weight_share"])
        if not len(pts):
            raise ValueError(f"no vertices weighted enough to {bone}")
        q = float(p["percentile"])
        z = np.percentile(pts[:, 2], q if p["target"] == "geometry_top" else 100 - q)
        new_world = Vector((was.x, was.y, float(z)))
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones[bone]
    eb.use_connect = False
    d = eb.tail - eb.head
    eb.head = arm.matrix_world.inverted() @ new_world
    eb.tail = eb.head + d
    bpy.ops.object.mode_set(mode="OBJECT")
    now = arm.matrix_world @ arm.data.bones[bone].head_local
    _export(arm, mesh, out)
    return {"bone": bone, "was": [round(x, 4) for x in was], "now": [round(x, 4) for x in now],
            "moved": round((now - was).length, 4)}


def add_bone(glb, p, out):
    """p: name, parent (bone), parent_joint, joint (source joint names), bvh, length_frac."""
    from . import pose_io
    clip = pose_io.read_clip(p["bvh"])
    f0 = clip["frames"][0]
    W = clip["world"][f0]
    for j in (p["parent_joint"], p["joint"]):
        if j not in W:
            raise ValueError(f"clip has no joint {j}")
    off = W[p["joint"]][:3, 3] - W[p["parent_joint"]][:3, 3]
    arm, mesh = _open(glb)
    if p["name"] in arm.data.bones:
        raise ValueError(f"{p['name']} exists")
    verts = mesh.data.vertices
    zs = [(mesh.matrix_world @ verts[i].co).z for i in range(0, len(verts), 50)]
    scale = (max(zs) - min(zs)) / max(clip["height_f0"], 1e-6)
    parent_head = arm.matrix_world @ arm.data.bones[p["parent"]].head_local
    head = parent_head + Vector((off * scale).tolist())
    d = Vector((off * scale).tolist())
    length = max(d.length * float(p["length_frac"]), 1e-3)
    tail = head + (d.normalized() if d.length > 1e-6 else Vector((0, -1, 0))) * length
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones.new(p["name"])
    inv = arm.matrix_world.inverted()
    eb.head, eb.tail = inv @ head, inv @ tail
    eb.parent = arm.data.edit_bones[p["parent"]]
    eb.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    mesh.vertex_groups.new(name=p["name"])          # empty: weights stay on the parent
    _export(arm, mesh, out)
    return {"bone": p["name"], "head": [round(x, 4) for x in head], "tail": [round(x, 4) for x in tail],
            "offset_scaled": [round(x, 4) for x in d], "scale": round(scale, 4)}


def _read_weights(o, names):
    gn = [g.name for g in o.vertex_groups]
    w = np.zeros((len(o.data.vertices), len(names)), np.float32)
    for v in o.data.vertices:
        for g in v.groups:
            w[v.index, names.index(gn[g.group])] = g.weight
    return w


def _write_weights(o, names, w, p):
    """The strongest weights of each vertex, normalised, in levels."""
    w = w.copy()
    top = np.argsort(-w, 1)[:, :p["strongest"]]
    keep = np.zeros_like(w, bool)
    np.put_along_axis(keep, top, True, 1)
    w[~keep] = 0
    w /= np.maximum(w.sum(1, keepdims=True), 1e-9)
    for g in list(o.vertex_groups):
        o.vertex_groups.remove(g)
    for gi, name in enumerate(names):
        vg = o.vertex_groups.new(name=name)
        nz = np.nonzero(w[:, gi] > p["least"])[0]
        q = np.round(w[nz, gi] * p["levels"]).astype(int)
        for level in np.unique(q):
            vg.add(nz[q == level].tolist(), level / p["levels"], "REPLACE")


def _coords(mesh):
    co = np.empty(len(mesh.data.vertices) * 3, np.float32)
    mesh.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def bind_skin(glb, p, out):
    """p: cube_size (% of height), strongest, least, levels."""
    arm, body = _open(glb)
    names = [g.name for g in body.vertex_groups]
    h = float(np.ptp(_coords(body)[:, 2]))
    proxy = body.copy()
    proxy.data = body.data.copy()
    proxy.name = "proxy"
    bpy.context.scene.collection.objects.link(proxy)
    for m in list(proxy.modifiers):
        proxy.modifiers.remove(m)
    for g in list(proxy.vertex_groups):
        proxy.vertex_groups.remove(g)
    proxy.parent = None
    proxy.matrix_world = body.matrix_world.copy()
    rm = proxy.modifiers.new("remesh", "REMESH")
    rm.mode = "VOXEL"
    rm.voxel_size = p["cube_size"] / PERCENT * h
    bpy.context.view_layer.objects.active = proxy
    bpy.ops.object.select_all(action="DESELECT")
    proxy.select_set(True)
    bpy.ops.object.modifier_apply(modifier="remesh")
    bpy.ops.object.select_all(action="DESELECT")
    proxy.select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    if not proxy.vertex_groups:
        raise RuntimeError("bone heat produced no weights")
    for g in list(body.vertex_groups):
        body.vertex_groups.remove(g)
    for name in names:
        body.vertex_groups.new(name=name)
    dt = body.modifiers.new("dt", "DATA_TRANSFER")
    dt.object = proxy
    dt.use_vert_data = True
    dt.data_types_verts = {"VGROUP_WEIGHTS"}
    dt.vert_mapping = "POLYINTERP_NEAREST"
    dt.layers_vgroup_select_src = "ALL"
    dt.layers_vgroup_select_dst = "NAME"
    bpy.ops.object.select_all(action="DESELECT")
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    while body.modifiers[0].name != "dt":
        bpy.ops.object.modifier_move_up(modifier="dt")
    bpy.ops.object.modifier_apply(modifier="dt")
    _write_weights(body, names, _read_weights(body, names), p)
    verts = len(proxy.data.vertices)
    bpy.data.objects.remove(proxy, do_unlink=True)
    _export(arm, body, out)
    return {"proxy_verts": verts, "verts": len(body.data.vertices)}


def smooth_skin(glb, p, out):
    """p: passes, mix, weld, strongest, least, levels."""
    arm, body = _open(glb)
    names = [g.name for g in body.vertex_groups]
    co = _coords(body)
    n, h = len(co), float(np.ptp(co[:, 2]))
    _, wid = np.unique(np.round(co / (p["weld"] * h)).astype(np.int64), axis=0, return_inverse=True)
    wid = wid.ravel()
    count = wid.max() + 1
    rep = np.zeros(count, np.int64)
    rep[wid] = np.arange(n)
    e = np.empty(len(body.data.edges) * 2, np.int64)
    body.data.edges.foreach_get("vertices", e)
    e = np.unique(np.sort(wid[e.reshape(-1, 2)], 1), axis=0)
    e = e[e[:, 0] != e[:, 1]]
    deg = np.bincount(e[:, 0], minlength=count) + np.bincount(e[:, 1], minlength=count)
    ww = _read_weights(body, names)[rep]
    for _ in range(p["passes"]):
        s = np.zeros_like(ww)
        for j in range(ww.shape[1]):
            s[:, j] = (np.bincount(e[:, 0], weights=ww[e[:, 1], j], minlength=count)
                       + np.bincount(e[:, 1], weights=ww[e[:, 0], j], minlength=count))
        ww = (1 - p["mix"]) * ww + p["mix"] * s / np.maximum(deg, 1)[:, None]
    _write_weights(body, names, ww[wid], p)
    _export(arm, body, out)
    return {"verts": n, "passes": p["passes"]}


def attach_loose_skin(glb, p, out):
    """p: parked_below, least. A rig with no neutral_bone has no loose skin and is refused."""
    from scipy.spatial import cKDTree
    arm, body = _open(glb)
    names = [g.name for g in body.vertex_groups]
    parked = names.index(PARKED)
    w = _read_weights(body, names)
    bad = w.argmax(1) == parked
    co = _coords(body)
    good = np.nonzero(~bad & (w[:, parked] < p["parked_below"]))[0]
    _, idx = cKDTree(co[good]).query(co[bad], workers=-1)
    w[bad] = w[good[idx]]
    for gi, g in enumerate(body.vertex_groups):
        if gi == parked:
            continue
        sel = np.nonzero(bad & (w[:, gi] > p["least"]))[0].tolist()
        if sel:
            g.remove(sel)
            for i in sel:
                g.add([i], float(w[i, gi]), "REPLACE")
    body.vertex_groups.remove(body.vertex_groups[parked])
    _export(arm, body, out)
    return {"attached": int(bad.sum())}


OPS = {f.__name__: f for f in (move_joint, add_bone, bind_skin, smooth_skin, attach_loose_skin)}


def run(name, glb, params, out):
    return OPS[name](glb, params, out)
