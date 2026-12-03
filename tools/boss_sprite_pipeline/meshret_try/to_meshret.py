"""PLAN_meshret.md step 2: a character of ours as a MeshRet character (their preprocess_fbx output, without the FBX).
Not in the library: a trial. Under the Boss .venv-bpy python:

    python -m tools.boss_sprite_pipeline.meshret_try.to_meshret --character barb --verts 25000 [--full] <out.npz>

The rig and roles come from the library (rig version of the character file). Posed to MeshRet's T-pose: upper arm,
forearm, hand along the side's x; thigh, shin straight down; bones below a hand follow it; every other bone keeps its
rest angle in the world (feet too). The posed mesh, decimated to about --verts (their meshes: XBot 24,754, Aj 4,202), is the rest. Weights of bones
with no Mixamo joint go to the nearest ancestor that has one (as their extract_mesh_data does). Axes and units as
theirs: y up, facing +z, left +x, cm. Saved as npz (no pickle: numpy differs here and on the pod); npz_to_pkl.py
writes their <name>_motion.pkl on the pod.
"""
from __future__ import annotations

import sys

import numpy as np

# MeshRet's joint order and parents (run/preprocess_fbx.py EXTENDED_JOINT_NAMES / _PARENTS), without "mixamorig:"
NAMES = ("Hips", "Spine", "Spine1", "Spine2", "Neck", "Head", "HeadTop_End",
         *[f"Left{n}" for n in ("Shoulder", "Arm", "ForeArm", "Hand")],
         *[f"LeftHand{f}{i}" for f in ("Thumb", "Index", "Middle", "Ring", "Pinky") for i in (1, 2, 3, 4)],
         *[f"Right{n}" for n in ("Shoulder", "Arm", "ForeArm", "Hand")],
         *[f"RightHand{f}{i}" for f in ("Thumb", "Index", "Middle", "Ring", "Pinky") for i in (1, 2, 3, 4)],
         *[f"Left{n}" for n in ("UpLeg", "Leg", "Foot", "ToeBase", "Toe_End")],
         *[f"Right{n}" for n in ("UpLeg", "Leg", "Foot", "ToeBase", "Toe_End")])
PARENTS = (-1, 0, 1, 2, 3, 4, 5, 3, 7, 8, 9, 10, 11, 12, 13, 10, 15, 16, 17, 10, 19, 20, 21, 10, 23, 24, 25, 10, 27, 28,
           29, 3, 31, 32, 33, 34, 35, 36, 37, 34, 39, 40, 41, 34, 43, 44, 45, 34, 47, 48, 49, 34, 51, 52, 53, 0, 55, 56,
           57, 58, 0, 60, 61, 62, 63)
# our roles -> their joints (a joint sits at the role bone's head)
ROLE_JOINT = {"pelvis": "Hips", "spine": "Spine", "spine2": "Spine1", "chest": "Spine2", "neck": "Neck", "head": "Head"}
for s, side in ((".L", "Left"), (".R", "Right")):
    ROLE_JOINT.update({f"clavicle{s}": f"{side}Shoulder", f"upper_arm{s}": f"{side}Arm", f"forearm{s}": f"{side}ForeArm",
                       f"hand{s}": f"{side}Hand", f"thigh{s}": f"{side}UpLeg", f"shin{s}": f"{side}Leg",
                       f"ankle{s}": f"{side}Foot", f"foot{s}": f"{side}ToeBase"})
TO_THEIRS = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], dtype=float) * 100.0   # Blender z up, -y forward, m -> theirs


FULL_UP = ("spine", "spine2", "neck2", "chest", "neck", "head")     # --full: these straight up too, clavicles level


def t_pose(arm, roles: dict, full: bool = False) -> None:
    """Pose the armature (parent first) to MeshRet's T-pose; see the module doc. full: also the spine, neck and head
    straight up and the clavicles level, out to the side (Mixamo's T-pose has both)."""
    import bpy
    from mathutils import Matrix, Vector
    aim = {}
    for s, x in ((".L", 1.0), (".R", -1.0)):
        aim.update({roles[f"{r}{s}"]: Vector((x, 0, 0)) for r in ("upper_arm", "forearm", "hand") if f"{r}{s}" in roles})
        aim.update({roles[f"{r}{s}"]: Vector((0, 0, -1)) for r in ("thigh", "shin") if f"{r}{s}" in roles})
        if full and f"clavicle{s}" in roles:
            aim[roles[f"clavicle{s}"]] = Vector((x, 0, 0))
    if full:
        aim.update({roles[r]: Vector((0, 0, 1)) for r in FULL_UP if r in roles})
    hands = {roles[f"hand{s}"] for s in (".L", ".R") if f"hand{s}" in roles}
    order = []
    def walk(b):
        order.append(b); [walk(c) for c in b.children]
    [walk(b) for b in arm.data.bones if b.parent is None]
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


def build(cid: str, n_verts: int, full: bool = False) -> dict:
    import bpy
    from ..rigging.rig import version as V
    from ..rigging.map import character as C
    rec = V.load(cid, int(C.Character.load(cid).rig))
    roles = rec["roles"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=rec["glb_path"])
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    body = max((o for o in bpy.data.objects if o.type == "MESH" and o.vertex_groups), key=lambda o: len(o.data.vertices))
    t_pose(arm, roles, full)

    # posed mesh as a new object, weights kept, decimated
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(body.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    obj = bpy.data.objects.new("posed", me); bpy.context.scene.collection.objects.link(obj)
    for g in body.vertex_groups:
        obj.vertex_groups.new(name=g.name)
    for v_src, v in zip(body.data.vertices, me.vertices):         # same vertices, before decimating
        for g in v_src.groups:
            obj.vertex_groups[g.group].add([v.index], g.weight, "REPLACE")
    obj.matrix_world = body.matrix_world.copy()
    n0 = len(me.vertices)
    import bmesh                                                   # the glb splits vertices at UV seams: weld first
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6); bm.to_mesh(me); bm.free()
    bpy.context.view_layer.objects.active = obj
    d = obj.modifiers.new("dec", "DECIMATE"); d.ratio = min(1.0, n_verts / len(me.vertices))
    t = obj.modifiers.new("tri", "TRIANGULATE")
    bpy.ops.object.modifier_apply(modifier=d.name); bpy.ops.object.modifier_apply(modifier=t.name)
    me = obj.data

    # joints at the posed role bones' heads; HeadTop_End, Toe_End and the fingers from the posed bones and mesh
    head = {b: np.array(arm.matrix_world @ arm.pose.bones[b].head) for b in arm.pose.bones.keys()}
    tail = {b: np.array(arm.matrix_world @ arm.pose.bones[b].tail) for b in arm.pose.bones.keys()}
    verts = np.array([obj.matrix_world @ v.co for v in me.vertices])
    j = {ROLE_JOINT[r]: head[b] for r, b in roles.items() if r in ROLE_JOINT}
    gi = {g.name: g.index for g in obj.vertex_groups}
    dom = np.array([max(v.groups, key=lambda g: g.weight).group if len(v.groups) else -1 for v in me.vertices])
    def on(bone):
        """Vertices whose strongest bone is this one or one below it (> 0.5 on the bone itself found none on icewiz /
        anun: spread weights, or the weight sits on a child)."""
        under = {bone} | {c.name for c in arm.data.bones[bone].children_recursive}
        return np.isin(dom, [gi[b] for b in under if b in gi])
    def far(bone, axis, pick):                                      # that set's extreme on an axis; none: the bone's tail
        m = on(bone)
        return pick(verts[m, axis]) if m.any() else tail[bone][axis]
    j["HeadTop_End"] = np.array([*j["Head"][:2], far(roles["head"], 2, np.max)])
    for side, s in (("Left", ".L"), ("Right", ".R")):
        # the toe tip: the foot's most forward vertex (-y here), at the ball's height (the bone's tail is under the sole)
        j[f"{side}Toe_End"] = np.array([*j[f"{side}ToeBase"][:1], far(roles[f"foot{s}"], 1, np.min), j[f"{side}ToeBase"][2]])
        for f in ("Thumb", "Index", "Middle", "Ring", "Pinky"):
            for i in (1, 2, 3, 4):
                j[f"{side}Hand{f}{i}"] = tail[roles[f"hand{s}"]]  # no weight on them; body-only network
    # a trunk joint whose role the rig lacks (demon: no spine2, no neck): evenly between its present chain neighbours
    chain = ["Hips", "Spine", "Spine1", "Spine2", "Neck", "Head"]
    have = [i for i, n in enumerate(chain) if n in j]
    for a_, b_ in zip(have, have[1:]):
        for i in range(a_ + 1, b_):
            j[chain[i]] = j[chain[a_]] + (j[chain[b_]] - j[chain[a_]]) * (i - a_) / (b_ - a_)
            print("PLACED", chain[i], "between", chain[a_], chain[b_], flush=True)
    missing = [n for n in NAMES if n not in j]
    if missing:
        raise SystemExit(f"no joint for {missing}")

    # weights: each bone to its own joint, else its nearest ancestor's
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
    s = w.sum(1, keepdims=True)
    unweighted = int((s[:, 0] == 0).sum())
    w = np.where(s > 0, w / np.maximum(s, 1e-12), 0.0).astype(np.float32)

    faces = np.array([p.vertices[:] for p in me.polygons], dtype=np.int64)
    floor = np.array([0, 0, verts[:, 2].min()])                     # ground at y = 0, as in their data
    verts, cors = verts - floor, np.array([j[n] for n in NAMES]) - floor
    return {"verts": (verts @ TO_THEIRS.T).astype(np.float32), "faces": faces, "lbs_weights": w,
            "vgrp_label": np.array([f"mixamorig:{n}" for n in NAMES]), "vgrp_cors": (cors @ TO_THEIRS.T).astype(np.float32),
            "vgrp_parents": np.array(PARENTS), "n_verts_full": n0, "unweighted": unweighted}


def main(argv):
    args = list(argv)
    cid = args[args.index("--character") + 1]
    n = int(args[args.index("--verts") + 1])
    out = args[-1]
    d = build(cid, n, "--full" in args)
    np.savez(out, **d)
    c = dict(zip(NAMES, d["vgrp_cors"]))
    print("WROTE", out, "verts", len(d["verts"]), "of", d["n_verts_full"], "faces", len(d["faces"]),
          "unweighted", d["unweighted"], flush=True)
    for n in ("Hips", "HeadTop_End", "LeftArm", "LeftHand", "LeftUpLeg", "LeftFoot", "LeftToeBase", "LeftToe_End", "RightHand"):
        print(" ", n, np.round(c[n], 1).tolist())


if __name__ == "__main__":
    main(sys.argv[1:])
