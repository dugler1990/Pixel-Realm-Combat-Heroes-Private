"""Blender in and out: read rigs and clips, write animation, split a bake for the page, export the gargoyle's clips.

No maths here; rigging.map does that on plain numpy arrays.
"""
from __future__ import annotations

import os

import bpy
import numpy as np

from ..blocks.settings import Setting, defaults
from ..blocks.vectors import CM
from ..sources import gargoyle
from ..sources.bvh import frame_time

SETTINGS = [
    Setting("every", "int", "a mesh's height is read from every this many vertices", default=50, min=1),
    Setting("factor", "float", "corrective smooth on a bake: strength", default=1.0),
    Setting("iterations", "int", "corrective smooth on a bake: passes", default=25, min=0),
]
S = defaults(SETTINGS)


def _np(m) -> np.ndarray:
    return np.array([list(r) for r in m], dtype=float)


def _depth(bone) -> int:
    d = 0
    while bone.parent:
        bone, d = bone.parent, d + 1
    return d


def mesh_height(mesh) -> float:
    verts, mw = mesh.data.vertices, mesh.matrix_world
    zs = [(mw @ verts[i].co).z for i in range(0, len(verts), S["every"])]
    return float(max(zs) - min(zs))


def load_target(glb: str):
    """Factory scene + the rigged glb. Returns (armature, mesh, rig dict for transfer)."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb)
    for coll in [c for c in bpy.data.collections if c.name.startswith("glTF_not_exported")]:
        for o in list(coll.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(coll)
    tgt = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    mesh = [o for o in bpy.data.objects if o.type == "MESH"][0]
    for pb in tgt.pose.bones:
        pb.rotation_mode = "QUATERNION"
    bones = sorted(tgt.data.bones, key=_depth)
    rig = {
        "tw": _np(tgt.matrix_world),
        "rest_arm": {b.name: _np(b.matrix_local) for b in bones},
        "parent": {b.name: (b.parent.name if b.parent else None) for b in bones},
        "length": {b.name: float(b.length) for b in bones},
        "height": mesh_height(mesh),
        "order": [b.name for b in bones],
    }
    return tgt, mesh, rig


def shape(glb: str, least_weight: float) -> dict:
    """A rig's bones as the part finder wants them: {"bones": [{name, parent, head (world)}] in order, "mass": {bone: weight}}."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb)
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    mesh = [o for o in bpy.data.objects if o.type == "MESH"][0]
    names = {g.index: g.name for g in mesh.vertex_groups}
    mass: dict = {}
    for v in mesh.data.vertices:
        for g in v.groups:
            if g.weight > least_weight:
                b = names.get(g.group, "?")
                mass[b] = mass.get(b, 0.0) + g.weight
    return {"bones": [{"name": b.name, "parent": b.parent.name if b.parent else None,
                       "head": list(arm.matrix_world @ b.head_local)} for b in arm.data.bones], "mass": mass}


def read_clip(bvh_path: str) -> dict:
    """Import one BVH (cm -> m), read every joint's world matrix on every frame, then remove it."""
    before = set(bpy.data.objects)
    bpy.ops.import_anim.bvh(filepath=bvh_path, global_scale=CM, rotate_mode="NATIVE")
    src = [o for o in bpy.data.objects if o not in before and o.type == "ARMATURE"][0]
    act = src.animation_data.action if src.animation_data else None
    sc = bpy.context.scene
    if act:
        f0, f1 = (int(round(x)) for x in act.frame_range)
    else:
        f0, f1 = int(sc.frame_start), int(sc.frame_end)
    sc.frame_start, sc.frame_end = f0, f1
    names = [pb.name for pb in src.pose.bones]
    mw = src.matrix_world
    world = {}
    height_f0 = 0.0
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        bpy.context.view_layer.update()
        world[f] = {n: _np(mw @ src.pose.bones[n].matrix) for n in names}
        if f == f0:
            height_f0 = max((mw @ pb.head).z for pb in src.pose.bones)
    out = {
        "name": os.path.splitext(os.path.basename(bvh_path))[0],
        "frames": list(range(f0, f1 + 1)),
        "world": world,
        "rest_world": {n: _np(mw @ src.data.bones[n].matrix_local) for n in names},
        "parent": {n: (src.data.bones[n].parent.name if src.data.bones[n].parent else None) for n in names},
        "names": names,
        "height_f0": float(height_f0),
        "frame_time": frame_time(open(bvh_path, encoding="utf-8", errors="replace").read()),
    }
    bpy.data.objects.remove(src, do_unlink=True)
    if act:
        bpy.data.actions.remove(act)
    return out


def write_action(tgt, clip: str, frames: list, rot: dict, loc: dict, held: dict):
    """Key a mapped pose (Pose.keys) onto the armature as one action on a muted NLA track. held: {bone: quaternion}."""
    tgt.animation_data_clear()
    for t, qs in rot.items():
        pb = tgt.pose.bones[t]
        for i, f in enumerate(frames):
            pb.rotation_quaternion = tuple(qs[i])
            pb.keyframe_insert("rotation_quaternion", frame=f)
    for t, ls in loc.items():
        pb = tgt.pose.bones[t]
        for i, f in enumerate(frames):
            pb.location = tuple(ls[i])
            pb.keyframe_insert("location", frame=f)
    for t, q in held.items():
        pb = tgt.pose.bones[t]
        for f in frames:
            pb.rotation_quaternion = tuple(q)
            pb.keyframe_insert("rotation_quaternion", frame=f)
    action = tgt.animation_data.action
    action.name = clip
    action.use_fake_user = True
    action.use_frame_range = True
    action.frame_start, action.frame_end = frames[0], frames[-1]
    ad = tgt.animation_data
    ad.action = None
    track = ad.nla_tracks.new()
    track.name = clip
    track.strips.new(clip, frames[0], action)
    track.mute = True
    for pb in tgt.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
    return action


def finish(tgt, mesh, out_dir: str, skip_glb: bool = False, log=print) -> None:
    """Corrective smooth, pack images, save animated.blend, export animated.glb (all NLA tracks)."""
    if not any(m.type == "CORRECTIVE_SMOOTH" for m in mesh.modifiers):
        cs = mesh.modifiers.new("cs", "CORRECTIVE_SMOOTH")
        cs.factor, cs.iterations, cs.smooth_type = S["factor"], S["iterations"], "SIMPLE"
    for img in bpy.data.images:
        if img.users and not img.packed_file:
            try:
                img.pack()
            except RuntimeError:
                pass
    blend = os.path.join(out_dir, "animated.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    log("saved", blend)
    if skip_glb:
        log("skipped animated.glb")
        return
    try:
        for t in tgt.animation_data.nla_tracks:
            t.mute = False
        bpy.ops.object.select_all(action="DESELECT")
        mesh.select_set(True)
        tgt.select_set(True)
        bpy.context.view_layer.objects.active = tgt
        bpy.ops.export_scene.gltf(filepath=os.path.join(out_dir, "animated.glb"), use_selection=True,
                                  export_animations=True, export_animation_mode="NLA_TRACKS")
        log("exported animated.glb")
    except Exception as e:  # noqa: BLE001 - the blend is already saved; the glb is a convenience
        log("glb export skipped:", e)


def export_split(blend: str, out: str, clips_only: bool) -> None:
    """A baked .blend -> <out>/base.glb (mesh + armature, no animation, written once) and <out>/clips/<name>.glb (armature + one
    action). The page needs the mesh once; together they re-extract it and rewrite ~55 MB for every batch.

    The clips still go through Blender's glTF exporter: it converts Blender's Z-up, bone-local, W-first quaternions into glTF's
    Y-up node transforms, and redoing that by hand is what produces a demon lying on his side. Node names are the same in
    both files, so a clip plays against the skeleton loaded from base.glb."""
    bpy.ops.wm.open_mainfile(filepath=blend)
    os.makedirs(os.path.join(out, "clips"), exist_ok=True)
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    if not arms:
        raise RuntimeError(f"NO ARMATURE in {blend}")
    arm = arms[0]
    acts = sorted(bpy.data.actions, key=lambda a: a.name)

    def select(objs):
        bpy.ops.object.select_all(action="DESELECT")
        for o in objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]

    base = os.path.join(out, "base.glb")
    if not clips_only or not os.path.exists(base):
        # The mesh must be in the selection or the skin is dropped and the rig loads invisible.
        select([arm] + meshes)
        bpy.ops.export_scene.gltf(filepath=base, export_format="GLB", use_selection=True,
                                  export_animations=False, export_apply=False)
        print("BASE", base, flush=True)
    # The exporter samples the depsgraph once per frame, and an unselected mesh is still evaluated: 662k vertices of armature
    # deform per frame made a single clip take ~8 minutes. Hidden, it is not (measured 10x).
    for m in meshes:
        m.hide_viewport = True
    if arm.animation_data is None:
        arm.animation_data_create()
    for a in acts:
        arm.animation_data.action = a
        f0, f1 = (int(round(x)) for x in a.frame_range)
        bpy.context.scene.frame_start, bpy.context.scene.frame_end = f0, f1
        select([arm])
        p = os.path.join(out, "clips", "%s.glb" % a.name)
        # ACTIVE_ACTIONS: this clip only. "ACTIONS" put every action of the blend in each file (a 20-clip batch -> 20 per
        # file, and the page played the first: wrong clip)
        bpy.ops.export_scene.gltf(filepath=p, export_format="GLB", use_selection=True,
                                  export_animations=True, export_animation_mode="ACTIVE_ACTIONS",
                                  export_nla_strips=False, export_bake_animation=True,
                                  export_optimize_animation_size=False, export_apply=False)
        print("CLIP", a.name, f1 - f0 + 1, "frames", flush=True)
    print("SPLIT_DONE %d clips -> %s" % (len(acts), out), flush=True)


def gargoyle_to_bvh(glb: str, out: str) -> None:
    """The gargoyle's actions -> BVH files, so its clips go through the same pipeline as everything else."""
    s = defaults(gargoyle.SETTINGS)
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb)
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    ad, sc = arm.animation_data, bpy.context.scene
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    n = 0
    for act in sorted(bpy.data.actions, key=lambda a: a.name):
        name = gargoyle.clip_name(act.name)
        f0, f1 = (int(round(x)) for x in act.frame_range)
        if name is None or f1 - f0 < s["shortest"]:        # single-frame poses like Dead are not animation
            continue
        ad.action = act
        if hasattr(act, "slots") and hasattr(ad, "action_slot") and len(act.slots):
            ad.action_slot = act.slots[0]
        sc.frame_start, sc.frame_end = f0, f1
        bpy.ops.export_anim.bvh(filepath=os.path.join(out, name + ".bvh"), frame_start=f0, frame_end=f1, root_transform_only=False)
        print("exported", name, f1 - f0 + 1, "frames", flush=True)
        n += 1
        if n >= s["limit"]:
            break
    print("GARGOYLE_BVH_OK", n, "clips ->", out, flush=True)
