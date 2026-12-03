"""Put a weapon mesh in a character's hand: find its grip from its shape, size it to the holder, close his hand on it.

    .venv-bpy/Scripts/python.exe weapon_grip.py <weapon.glb> <body.glb> <roles.json> <out_dir>
        [--length 0.45] [--offset 0.12] [--hand r] [--handle bottom] [--save-blend <slot.blend>] [--no-sheet]

weapon.glb  the weapon on its own (the picked TRELLIS mesh), any size and placement
body.glb    the holder's rigged body (its rig_fit), roles.json its bone roles (arm_l / arm_r: hand); or his clips
            .blend (player_clips.py output: the armature with his clips and his body)
--save-blend  write a pack-ready blend: the weapon joined into one mesh, skinned 100 % to the hand bone, on the
            armature with its clips, the body removed (export_mesh_runtime.py --skin then makes the pack)
--length    the weapon's length as a share of the holder's height (dagger 0.2, sword 0.45, staff 1.0)
--offset    the grip point, as a share of the weapon's length from its handle end (0.12)
--hand      r | l: which hand (his right: arm_r)
--handle    bottom | top: which end of the drawing the handle is at (view_prompts/weapon.json asks for the bottom)

Steps (the geometry is grip_fit.py; PLAN_weapons.md D13, D15):
1. Load the holder (rest pose) and the weapon.
2. Weapon: long axis, handle end, grip point and handle radius (grip_fit.weapon_axis); scaled to --length.
3. Hand: its frame from its own verts (grip_fit.hand_frame); the grip point in the palm pocket (grip_fit.pocket); the
   handle along the knuckle line, the blade where his feet point, its flat along the hand.
4. Fingers: the finger chain curls, every finger bone by the same angle, until a finger's skin would enter the
   handle or the palm (steps FIST_STEPS, at most FIST_MAX_BEND per bone).
5. Measures: each finger bone's and the palm's gap to the handle surface (model units; negative = inside).
6. Writes <out_dir>/hand_grip.json ({"hands": [{hand, fingers: bone -> the closed hand's skin matrix at rest,
   bend_deg}]}, copied into the weapon's pack as grip.json; the game puts it after the hand's matrix on every frame:
   mesh_boss.MeshBossPack.gripped), <out_dir>/grip.json (the numbers and measures) and <out_dir>/GRIP_CHECK.png (rest
   and the cut pose, front / 3/4 / side and two close-ups of the hand, with the body), then --save-blend.
Prints GRIP_OK.
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grip_fit  # noqa: E402
from pose_render import apply_pose, cut_pose  # noqa: E402

RES = 640
FIST_STEPS = (4, 1)             # degrees per try while the fingers close: coarse, then fine (PLAN_weapons.md D15)
FIST_MAX_BEND = 120             # degrees: a finger bone bends no further, touching or not (D15)


def parse_args(argv):
    args = argv[argv.index("--") + 1:] if "--" in argv else argv[1:]

    def opt(name, default):
        return type(default)(args[args.index(name) + 1]) if name in args else default

    weapon, body, roles, out = (os.path.abspath(a) for a in args[:4])
    a = {"weapon": weapon, "body": body, "roles": roles, "out": out,
         "length": opt("--length", 0.45), "offset": opt("--offset", 0.12), "hand": opt("--hand", "r"),
         "handle": opt("--handle", "bottom"), "sheet": "--no-sheet" not in args,
         "save": os.path.abspath(opt("--save-blend", "")) if "--save-blend" in args else None}
    if a["handle"] not in ("bottom", "top"):
        sys.exit(f"--handle bottom | top, not {a['handle']}")
    return a


def world_verts(o):
    M = np.array(o.matrix_world)
    V = np.array([v.co[:] for v in o.data.vertices], np.float64)
    return V @ M[:3, :3].T + M[:3, 3]


def load(a):
    """The holder at rest (armature, body mesh) and the weapon's parts, free of the import's empties."""
    if a["body"].lower().endswith(".blend"):
        bpy.ops.wm.open_mainfile(filepath=a["body"])
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=a["body"])
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    arm.data.pose_position = "REST"                 # placed on the rest pose, whatever frame the file was saved at
    bpy.context.view_layer.update()
    body = max((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: len(o.data.vertices))
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=a["weapon"])
    parts = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    for o in bpy.data.objects:
        if o not in before and o.type != "MESH":
            o.select_set(False)
    if not parts:
        sys.exit(f"no mesh in {a['weapon']}")
    for o in parts:                                 # world placement kept
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = mw
    bpy.context.view_layer.update()
    return arm, body, parts


def main_bones(body):
    """Each body vertex's main bone name."""
    names = {g.index: g.name for g in body.vertex_groups}
    return np.array([names.get(max(v.groups, key=lambda g: g.weight).group, "") if len(v.groups) else ""
                     for v in body.data.vertices])


def fit(a, arm, body, parts, roles):
    """Steps 2-3: where the weapon goes. Returns the fit (a dict) after moving the parts into the hand."""
    shape = grip_fit.weapon_axis(np.concatenate([world_verts(o) for o in parts]), a["handle"], a["offset"])
    B = world_verts(body)
    height = float(np.ptp(B[:, 2]))
    scale = a["length"] * height / shape["length"]
    r = shape["radius"] * scale                     # the handle's radius at the grip, his size
    hb = arm.data.bones[roles["arm_r" if a["hand"] == "r" else "arm_l"]["hand"]]
    Mw = arm.matrix_world
    fingers = sorted(hb.children_recursive, key=lambda b: len(b.parent_recursive))   # from the hand out
    if not fingers:
        sys.exit(f"hand bone {hb.name} has no finger bones: no closed hand")
    # Forward: where his feet point (ankle -> toe bones, flattened), not an assumed axis.
    feet = [arm.data.bones[roles[leg]["foot"]] for leg in ("leg_l", "leg_r") if roles.get(leg, {}).get("foot")]
    fwd = sum(((Mw @ b.tail_local) - (Mw @ b.head_local) for b in feet), Vector((0, 0, 0)))
    fwd.z = 0
    forward = np.array((fwd.normalized() if fwd.length > 1e-6 else Vector((0, -1, 0)))[:])
    dom = main_bones(body)
    along, knuckles, palm = grip_fit.hand_frame(B[np.isin(dom, [hb.name] + [f.name for f in fingers])],
                                                (hb.tail_local - hb.head_local)[:], B.mean(0), forward)
    first = fingers[0]
    K = np.array((Mw @ first.head_local)[:])        # the finger base
    try:
        C, palm_s, finger_s = grip_fit.pocket(K, along, knuckles, palm, B[dom == hb.name], B[dom == first.name],
                                              first.length, r)
    except ValueError as exc:
        sys.exit(str(exc))

    def basis(u, v):
        u = grip_fit.unit(u)
        v = v - (v @ u) * u
        v = grip_fit.unit(v)
        return np.column_stack([u, v, np.cross(u, v)])

    R = Matrix((basis(knuckles, along) @ basis(shape["axis"], shape["side"]).T).tolist()).to_4x4()
    M = Matrix.Translation(Vector(C.tolist())) @ R @ Matrix.Diagonal((scale, scale, scale, 1)) @ \
        Matrix.Translation(-Vector(shape["grip"].tolist()))
    for o in parts:
        o.matrix_world = M @ o.matrix_world
    bpy.context.view_layer.update()
    return {"shape": shape, "B": B, "height": height, "scale": scale, "r": r, "hb": hb, "fingers": fingers,
            "dom": dom, "along": along, "knuckles": knuckles, "palm": palm, "K": K, "C": C, "palm_s": palm_s,
            "finger_s": finger_s, "M": M}


def close_hand(arm, body, f):
    """Step 4-5: the fingers curl round the handle; their closed-hand skin matrices, bends and the measures."""
    Mw = arm.matrix_world
    saved = arm.animation_data.action if arm.animation_data else None
    if arm.animation_data:
        arm.animation_data.action = None
    arm.data.pose_position = "POSE"
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    BM = np.array(body.matrix_world)

    def body_now():
        dg = bpy.context.evaluated_depsgraph_get()
        ev = body.evaluated_get(dg)
        me = ev.to_mesh()
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        ev.to_mesh_clear()
        return co.reshape(-1, 3) @ BM[:3, :3].T + BM[:3, 3]

    def bend(name, deg):
        pb = arm.pose.bones[name]
        h0 = Mw @ pb.head
        rot = Matrix.Translation(h0) @ Matrix.Rotation(math.radians(deg), 4, Vector(f["knuckles"].tolist())) @ \
            Matrix.Translation(-h0)
        pb.matrix = Mw.inverted() @ rot @ Mw @ pb.matrix
        bpy.context.view_layer.update()

    names = [b.name for b in f["fingers"]]
    signs = {}
    for name in names:                              # which way each bone turns towards the palm
        pb = arm.pose.bones[name]
        tail0 = np.array((Mw @ pb.tail)[:])
        bend(name, 5)
        signs[name] = 1 if (np.array((Mw @ pb.tail)[:]) - tail0) @ f["palm"] > 0 else -1
        bend(name, -5)
    mask = np.isin(f["dom"], names)
    outer = np.isin(f["dom"][mask], names[1:])     # the finger past its first bone: what can fold into the palm
    rest = body_now()[mask]
    in_palm0 = grip_fit.inside_palm(rest, f["K"], f["along"], f["palm"], f["palm_s"])   # skin already there at rest

    def blocked():
        P = body_now()[mask]
        return bool((grip_fit.handle_gap(P, f["C"], f["knuckles"], f["r"]) < 0).any() or
                    (grip_fit.inside_palm(P, f["K"], f["along"], f["palm"], f["palm_s"]) & ~in_palm0 & outer).any())

    def curl(deg):
        for name in reversed(names):                # tip first: each bend turns about its own (posed) joint
            bend(name, signs[name] * deg)

    total = 0
    if not blocked():
        for step in FIST_STEPS:
            while total + step <= FIST_MAX_BEND:
                curl(step)
                total += step
                if blocked():
                    curl(-step)
                    total -= step
                    break
    print("fingers curled", total, "deg each", flush=True)
    bent = {n: total for n in names}
    P = body_now()
    dom = f["dom"]
    gaps = {n: float(grip_fit.handle_gap(P[dom == n], f["C"], f["knuckles"], f["r"]).min()) for n in names}
    palm_gap = float(grip_fit.handle_gap(P[dom == f["hb"].name], f["C"], f["knuckles"], f["r"]).min())
    basis = {b.name: arm.pose.bones[b.name].matrix_basis.copy() for b in f["fingers"]}
    mats = {b.name: [list(row) for row in (Mw @ arm.pose.bones[b.name].matrix @ b.matrix_local.inverted()
                                           @ Mw.inverted())] for b in f["fingers"]}
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    if arm.animation_data:
        arm.animation_data.action = saved
    bpy.context.view_layer.update()
    return {"bent": bent, "basis": basis, "mats": mats,
            "measures": {"finger_gap": gaps, "palm_gap": palm_gap, "handle_radius": f["r"],
                         "units": "model units (his height %.4f); negative = inside the handle" % f["height"]}}


def attach(arm, parts, hb, save):
    """The weapon onto the hand: one mesh skinned 100 % to the hand bone (save), else parented to it."""
    if save:
        for o in bpy.data.objects:
            o.select_set(o in parts)
        bpy.context.view_layer.objects.active = parts[0]
        if len(parts) > 1:
            bpy.ops.object.join()
        weapon = bpy.context.view_layer.objects.active
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        g = weapon.vertex_groups.new(name=hb.name)
        g.add(list(range(len(weapon.data.vertices))), 1.0, "REPLACE")
        weapon.parent = arm
        weapon.matrix_parent_inverse = arm.matrix_world.inverted()
        mod = weapon.modifiers.new("Armature", "ARMATURE")
        mod.object = arm
        bpy.context.view_layer.update()
        parts = [weapon]
    else:
        for o in parts:
            mw = o.matrix_world.copy()
            o.parent = arm
            o.parent_type = "BONE"
            o.parent_bone = hb.name
            bpy.context.view_layer.update()
            o.matrix_world = mw
        bpy.context.view_layer.update()
    arm.data.pose_position = "POSE"
    return parts


def render_sheet(a, arm, roles, f, hand):
    """GRIP_CHECK.png: rest and the cut pose, front / 3/4 / side and two hand close-ups, the body in it. Leaves the
    pose at rest and no camera."""
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "TEXTURE"
    sc.display.shading.show_specular_highlight = False
    sc.render.resolution_x = sc.render.resolution_y = RES
    sc.world = bpy.data.worlds.new("w")
    sc.world.color = (0.3, 0.3, 0.32)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.type = "ORTHO"
    height, B, hb, Mw = f["height"], f["B"], f["hb"], arm.matrix_world
    mid = Vector(((B.min(0) + B.max(0)) / 2).tolist())
    views = {"front": (0, -1, 0), "3/4": (-0.7, -0.7, 0), "side": (1, 0, 0) if a["hand"] == "r" else (-1, 0, 0),
             "hand, back": tuple(-f["palm"]), "hand, fingertips": tuple(f["along"])}
    rest_hand = hb.matrix_local.to_3x3()
    poses = {"rest": [], "cut pose": cut_pose(roles)}
    label = 22
    sheet = Image.new("RGB", (RES * len(views), (RES + label) * len(poses)), (25, 25, 28))
    draw = ImageDraw.Draw(sheet)
    frames = os.path.join(a["out"], "grip_frames")
    os.makedirs(frames, exist_ok=True)
    m = hand["measures"]
    gaps = " ".join(f"{k} {v / f['r']:+.1f}r" for k, v in m["finger_gap"].items())
    for row, (pname, rots) in enumerate(poses.items()):
        apply_pose(arm, rots)
        for name, basis in hand["basis"].items():
            arm.pose.bones[name].matrix_basis = basis
        bpy.context.view_layer.update()
        pbh = arm.pose.bones[hb.name]
        turned = (Mw.to_3x3() @ pbh.matrix.to_3x3()) @ (Mw.to_3x3() @ rest_hand).inverted()
        hand_at = Mw @ (pbh.head + (pbh.tail - pbh.head) * 0.8)
        y = row * (RES + label)
        draw.text((6, y + 4), f"{pname} | length {a['length']}, grip {a['offset']} ({a['handle']}) | curl "
                  f"{next(iter(hand['bent'].values()))} deg | gap to handle: {gaps}, palm {m['palm_gap'] / f['r']:+.1f}r"
                  "      " + "   ".join(views), fill=(230, 230, 230))
        for c, (vname, v) in enumerate(views.items()):
            close = vname.startswith("hand")
            v = (turned @ Vector(v)).normalized() if close else Vector(v).normalized()
            cam.data.ortho_scale = height * (0.22 if close else 1.6)
            cam.location = (hand_at + v * height * 0.4) if close else (mid + v * height * 3)
            cam.rotation_euler = (-v).to_track_quat("-Z", "Y" if abs(v.z) < 0.9 else "X").to_euler()
            sc.render.filepath = os.path.join(frames, f"{pname}_{vname}.png".replace(" ", "_").replace("/", ""))
            bpy.ops.render.render(write_still=True)
            sheet.paste(Image.open(sc.render.filepath).convert("RGB"), (c * RES, y + label))
    for name in hand["basis"]:
        arm.pose.bones[name].matrix_basis = Matrix.Identity(4)
    sheet.save(os.path.join(a["out"], "GRIP_CHECK.png"))
    apply_pose(arm, [])
    sc.camera = None
    bpy.data.objects.remove(cam, do_unlink=True)


def main():
    a = parse_args(sys.argv)
    os.makedirs(a["out"], exist_ok=True)
    roles = json.load(open(a["roles"]))
    arm, body, parts = load(a)
    f = fit(a, arm, body, parts, roles)
    hand = close_hand(arm, body, f)
    hb = f["hb"]
    json.dump({"hands": [{"hand": hb.name, "fingers": hand["mats"], "bend_deg": hand["bent"]}],
               "made_by": f"weapon_grip.py {os.path.basename(a['weapon'])} on {os.path.basename(a['body'])}"},
              open(os.path.join(a["out"], "hand_grip.json"), "w"), indent=1)
    parts = attach(arm, parts, hb, a["save"])
    s = f["shape"]
    json.dump({"weapon": a["weapon"], "body": a["body"], "hand_bone": hb.name, "hand": a["hand"],
               "length_share": a["length"], "offset": a["offset"], "handle": a["handle"], "scale": f["scale"],
               "weapon_length_model": s["length"], "holder_height": f["height"], "handle_radius": f["r"],
               "grip_point": f["C"].tolist(), "knuckle_line": f["knuckles"].tolist(), "palm_normal": f["palm"].tolist(),
               "palm_surface": f["palm_s"], "finger_skin": f["finger_s"], "bend_deg": hand["bent"],
               "measures": hand["measures"], "axis_handle_to_tip": s["axis"].tolist(),
               "grip_point_model": s["grip"].tolist(), "handle_end_radius": s["end_radius"][0],
               "tip_end_radius": s["end_radius"][1], "matrix_world_rest": [list(r) for r in f["M"]]},
              open(os.path.join(a["out"], "grip.json"), "w"), indent=1)
    if a["sheet"]:
        render_sheet(a, arm, roles, f, hand)
    if a["save"]:                                   # the pack holds the weapon only
        for o in [o for o in bpy.data.objects if o.type == "MESH" and o not in parts]:
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.context.view_layer.update()
        bpy.ops.wm.save_as_mainfile(filepath=a["save"])
        print("SAVED", a["save"], flush=True)
    print("GRIP_OK", os.path.join(a["out"], "GRIP_CHECK.png" if a["sheet"] else "grip.json"), flush=True)


main()
