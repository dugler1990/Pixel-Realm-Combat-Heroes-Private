"""A character as Kinematic Refinement's target (sources/kinref): its rig posed to the T-pose, as skeleton and skinned
mesh in kinref's axes and units. Stored with the rig version: characters/<id>/rig/v<n>/kinref/ (target.npz, tpose.json).
Was meshret_try/to_meshret.py.

T-pose: upper arm, forearm, hand along the side's x; thigh, shin straight down; bones below a hand follow it; every other
bone keeps its rest angle in the world (feet too). `full`: also the trunk, neck and head straight up and the clavicles
level (graded worse, 2026-11-29). The posed mesh, welded and decimated to about `verts`, is its rest (fewer than ~20k
loses arm vertices). Weights of bones with no kinref joint go to the nearest ancestor that has one.

  target.npz   verts, faces, lbs_weights, vgrp_label, vgrp_cors, vgrp_parents (kinref's npz fields), n_verts_full, unweighted
  tpose.json   {bone: 4x4 in the armature} of every role bone in the T-pose: sources/kinref.given keys the result from it
"""
from __future__ import annotations

import json

import bpy  # first: bmesh loads with it
import bmesh
import numpy as np
from mathutils import Matrix, Vector

from ..blocks.settings import Setting, defaults
from ..blocks.vectors import CM, TINY
from ..map import character as C
from ..rig import version as V
from ..sources.kinref import FINGERS, FOLDER, FULL_UP, NAMES, PARENTS, ROLE_JOINT, TARGET, TO_THEIRS, TPOSE

SETTINGS = [
    Setting("verts", "int", "the posed mesh is decimated to about this many vertices", default=25000, min=1),
    Setting("weld", "float", "vertices closer than this are one (the glb splits them at UV seams)", default=1e-6, min=0.0,
            unit="m"),
    Setting("full", "bool", "full T-pose: trunk, neck, head up, clavicles level", default=False),
]
S = defaults(SETTINGS)
SIDES = ((".L", "Left", 1.0), (".R", "Right", -1.0))


def folder(cid: str, n: int):
    return V.vdir(cid, n) / FOLDER


def t_pose(arm, roles: dict, full: bool) -> None:
    """Pose the armature (parent first) to kinref's T-pose; see the module doc."""
    aim = {}
    for s, _, x in SIDES:
        aim.update({roles[f"{r}{s}"]: Vector((x, 0, 0)) for r in ("upper_arm", "forearm", "hand") if f"{r}{s}" in roles})
        aim.update({roles[f"{r}{s}"]: Vector((0, 0, -1)) for r in ("thigh", "shin") if f"{r}{s}" in roles})
        if full and f"clavicle{s}" in roles:
            aim[roles[f"clavicle{s}"]] = Vector((x, 0, 0))
    if full:
        aim.update({roles[r]: Vector((0, 0, 1)) for r in FULL_UP if r in roles})
    hands = {roles[f"hand{s}"] for s, _, _ in SIDES if f"hand{s}" in roles}
    order = []

    def walk(b):
        order.append(b)
        for c in b.children:
            walk(c)
    for b in arm.data.bones:
        if b.parent is None:
            walk(b)
    for b in order:
        if b.parent is not None and any(a.name in hands for a in b.parent_recursive):
            continue                                                 # below a hand: follows the hand (fingers)
        pb = arm.pose.bones[b.name]
        bpy.context.view_layer.update()
        m = pb.matrix.copy()
        if b.name in aim:
            q = m.col[1].to_3d().normalized().rotation_difference(aim[b.name]) @ m.to_quaternion()
        else:
            q = b.matrix_local.to_quaternion()                       # its rest angle, in the armature
        pb.matrix = Matrix.Translation(m.translation) @ q.to_matrix().to_4x4()
    bpy.context.view_layer.update()


def build(cid: str, s: dict | None = None, out=None) -> dict:
    """Write the character's target files for its current rig version (or to `out`); returns a short report."""
    s = {**S, **(s or {})}
    n = int(C.Character.load(cid).rig)
    rec = V.load(cid, n)
    roles = rec["roles"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(rec["glb_path"]))
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    body = max((o for o in bpy.data.objects if o.type == "MESH" and o.vertex_groups), key=lambda o: len(o.data.vertices))
    t_pose(arm, roles, bool(s["full"]))
    tpose = {b: [list(r) for r in arm.pose.bones[b].matrix] for b in roles.values() if b in arm.pose.bones}

    # posed mesh as a new object, weights kept, welded, decimated
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(body.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    obj = bpy.data.objects.new("posed", me)
    bpy.context.scene.collection.objects.link(obj)
    for g in body.vertex_groups:
        obj.vertex_groups.new(name=g.name)
    for v_src, v in zip(body.data.vertices, me.vertices):         # same vertices, before decimating
        for g in v_src.groups:
            obj.vertex_groups[g.group].add([v.index], g.weight, "REPLACE")
    obj.matrix_world = body.matrix_world.copy()
    n0 = len(me.vertices)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=float(s["weld"]))
    bm.to_mesh(me)
    bm.free()
    bpy.context.view_layer.objects.active = obj
    d = obj.modifiers.new("dec", "DECIMATE")
    d.ratio = min(1.0, int(s["verts"]) / len(me.vertices))
    t = obj.modifiers.new("tri", "TRIANGULATE")
    bpy.ops.object.modifier_apply(modifier=d.name)
    bpy.ops.object.modifier_apply(modifier=t.name)
    me = obj.data

    # joints at the posed role bones' heads; head top, toe tips and fingers from the posed bones and mesh
    head = {b: np.array(arm.matrix_world @ arm.pose.bones[b].head) for b in arm.pose.bones.keys()}
    tail = {b: np.array(arm.matrix_world @ arm.pose.bones[b].tail) for b in arm.pose.bones.keys()}
    verts = np.array([obj.matrix_world @ v.co for v in me.vertices])
    j = {ROLE_JOINT[r]: head[b] for r, b in roles.items() if r in ROLE_JOINT}
    gi = {g.name: g.index for g in obj.vertex_groups}
    dom = np.array([max(v.groups, key=lambda g: g.weight).group if len(v.groups) else -1 for v in me.vertices])

    def on(bone):
        """Vertices whose strongest bone is this one or one below it."""
        under = {bone} | {c.name for c in arm.data.bones[bone].children_recursive}
        return np.isin(dom, [gi[b] for b in under if b in gi])

    def far(bone, axis, pick):                                      # that set's extreme on an axis; none: the bone's tail
        m = on(bone)
        return pick(verts[m, axis]) if m.any() else tail[bone][axis]
    up, back = 2, 1                                                 # Blender axes: z up, -y forward
    j["HeadTop_End"] = np.array([*j["Head"][:up], far(roles["head"], up, np.max)])
    for s_, side, _ in SIDES:
        base = j[f"{side}ToeBase"]                                  # toe tip: most forward vertex, at the ball's height
        j[f"{side}Toe_End"] = np.array([base[0], far(roles[f"foot{s_}"], back, np.min), base[up]])
        for f in FINGERS:
            j[f"{side}Hand{f}"] = tail[roles[f"hand{s_}"]]
    chain = ["Hips", "Spine", "Spine1", "Spine2", "Neck", "Head"]   # a joint the rig lacks: evenly between neighbours
    have = [i for i, x in enumerate(chain) if x in j]
    placed = []
    for a, b in zip(have, have[1:]):
        for i in range(a + 1, b):
            j[chain[i]] = j[chain[a]] + (j[chain[b]] - j[chain[a]]) * (i - a) / (b - a)
            placed.append(chain[i])
    missing = [x for x in NAMES if x not in j]
    if missing:
        raise ValueError(f"no joint for {missing}")

    joint_of_bone = {b: NAMES.index(ROLE_JOINT[r]) for r, b in roles.items() if r in ROLE_JOINT}

    def owner(name):
        b = arm.data.bones.get(name)
        while b is not None and b.name not in joint_of_bone:
            b = b.parent
        return joint_of_bone[b.name] if b is not None else 0          # no ancestor (a loose bone): the hips
    col = {g.index: owner(g.name) for g in obj.vertex_groups}
    w = np.zeros((len(me.vertices), len(NAMES)), dtype=np.float32)
    for v in me.vertices:
        for g in v.groups:
            w[v.index, col[g.group]] += g.weight
    total = w.sum(1, keepdims=True)
    unweighted = int((total[:, 0] == 0).sum())
    w = np.where(total > 0, w / np.maximum(total, TINY), 0.0).astype(np.float32)

    faces = np.array([p.vertices[:] for p in me.polygons], dtype=np.int64)
    floor = np.array([0, 0, verts[:, up].min()])                    # ground at 0, as in its data
    verts, cors = verts - floor, np.array([j[x] for x in NAMES]) - floor
    z = {"verts": (verts @ TO_THEIRS.T / CM).astype(np.float32), "faces": faces, "lbs_weights": w,
         "vgrp_label": np.array([f"mixamorig:{x}" for x in NAMES]), "vgrp_cors": (cors @ TO_THEIRS.T / CM).astype(np.float32),
         "vgrp_parents": np.array(PARENTS), "n_verts_full": n0, "unweighted": unweighted}
    out = folder(cid, n) if out is None else out
    out.mkdir(parents=True, exist_ok=True)
    np.savez(out / TARGET, **z)
    (out / TPOSE).write_text(json.dumps({"settings": s, "bones": tpose}, indent=1), encoding="utf-8")
    return {"folder": str(out), "verts": len(z["verts"]), "of": n0, "faces": len(faces), "unweighted": unweighted,
            "placed": placed}
