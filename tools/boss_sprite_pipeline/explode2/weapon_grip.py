"""Put a weapon mesh in a character's hand: find its grip from its shape, size it to the holder, show it held.

    .venv-bpy/Scripts/python.exe weapon_grip.py <weapon.glb> <body.glb> <roles.json> <out_dir>
        [--length 0.45] [--offset 0.12] [--hand r] [--handle bottom] [--save-blend <slot.blend>] [--no-sheet]

weapon.glb  the weapon on its own (the picked TRELLIS mesh), any size and placement
body.glb    the holder's rigged body (its rig_fit), roles.json its bone roles (arm_l / arm_r: hand); or his clips
            .blend (player_clips.py output: the armature with idle / move / attack and his body)
--save-blend  write a pack-ready blend: the weapon joined into one mesh, skinned 100 % to the hand bone, on the
            armature with its clips, the body removed (export_mesh_runtime.py --skin then makes the pack)
--length    the weapon's length as a share of the holder's height (dagger 0.2, sword 0.45, staff 1.0)
--offset    the grip point, as a share of the weapon's length from its handle end (0.12)
--hand      r | l: which hand (his right: arm_r)
--handle    bottom | top: which end of the drawing the handle is at (view_prompts/weapon.json asks for the bottom;
            the glTF import keeps the drawing's up as +Z)

Shape: the long axis is the mesh's first principal direction; the handle is its end at --handle (the thinner end was
tried first: a pommel makes the hilt end the wider one, PROCESS_weapons.md); the handle's radius is read at the grip
point; scaled to --length.

Closed hand (PLAN_weapons.md D15). The hand's own shape gives its frame: the verts of the hand bone and its finger bones,
first principal direction = along the hand (wrist -> fingers), second = the knuckle line, third = the palm normal,
turned to face his body's middle (the palm faces his thigh in the reference pose). The handle lies along the knuckle
line, the blade towards where his feet point, its flat along the hand. Its grip point sits in the pocket where a
closed hand holds it: touching the palm (the palm surface, mid-hand, over the first finger bone's length before the
finger base) and just behind the folded first finger (that finger's skin towards the palm). Then each finger bone,
from the hand out, bends about the handle's direction until its own skin touches the handle (steps FIST_STEPS, at most
FIST_MAX_BEND). The weapon is skinned to the hand bone; the bent fingers are not baked into the clips: they go to
<out_dir>/hand_grip.json, per finger bone the skin matrix of the closed hand at rest, which the game puts after the
hand's own matrix on every frame (mesh_boss.MeshBossPack.gripped) while the weapon is worn.

Writes <out_dir>/grip.json (the numbers), <out_dir>/hand_grip.json (copied into the weapon's pack as grip.json) and
<out_dir>/GRIP_CHECK.png: rest and the cut pose (arms raised), front / 3/4 / side and two close-ups of the hand,
rendered with the body (before --save-blend removes it). Prints GRIP_OK.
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
from pose_render import apply_pose, cut_pose  # noqa: E402

RES = 640
FIST_STEPS = (4, 1)             # degrees per try while a finger bone closes: coarse, then fine (PLAN_weapons.md D15)
FIST_MAX_BEND = 120             # degrees: a finger bone bends no further, touching or not (D15)
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]


def opt(name, default):
    return type(default)(ARGS[ARGS.index(name) + 1]) if name in ARGS else default


WEAPON, BODY, ROLES, OUT = (os.path.abspath(a) for a in ARGS[:4])
LENGTH, OFFSET, HAND = opt("--length", 0.45), opt("--offset", 0.12), opt("--hand", "r")
HANDLE = opt("--handle", "bottom")
if HANDLE not in ("bottom", "top"):
    sys.exit(f"--handle bottom | top, not {HANDLE}")
os.makedirs(OUT, exist_ok=True)
roles = json.load(open(ROLES))

SAVE = os.path.abspath(ARGS[ARGS.index("--save-blend") + 1]) if "--save-blend" in ARGS else None
if BODY.lower().endswith(".blend"):
    bpy.ops.wm.open_mainfile(filepath=BODY)
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=BODY)
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
arm.data.pose_position = "REST"                     # placed on the rest pose, whatever frame the file was saved at
bpy.context.view_layer.update()
body = max((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: len(o.data.vertices))
before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=WEAPON)
parts = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
for o in bpy.data.objects:
    if o not in before and o.type != "MESH":
        o.select_set(False)
if not parts:
    sys.exit(f"no mesh in {WEAPON}")
for o in parts:                                     # free of the import's empties, world placement kept
    mw = o.matrix_world.copy()
    o.parent = None
    o.matrix_world = mw
bpy.context.view_layer.update()


def world_verts(o):
    M = np.array(o.matrix_world)
    V = np.array([v.co[:] for v in o.data.vertices], np.float64)
    return V @ M[:3, :3].T + M[:3, 3]


W = np.concatenate([world_verts(o) for o in parts])
centre = W.mean(0)
_, _, vt = np.linalg.svd(W - centre, full_matrices=False)
axis = vt[0]
t = (W - centre) @ axis
lo, hi = t.min(), t.max()
L = hi - lo
radial = np.linalg.norm((W - centre) - np.outer(t, axis), axis=1)
end_lo = radial[t < lo + 0.15 * L].mean()          # the ends' radii: for the record in grip.json
end_hi = radial[t > hi - 0.15 * L].mean()
if (axis[2] < 0) == (HANDLE == "bottom"):           # make the axis run handle -> tip
    axis, t, lo, hi, end_lo, end_hi = -axis, -t, -hi, -lo, end_hi, end_lo
grip_t = lo + OFFSET * L
near = np.abs(t - grip_t) < 0.03 * L
grip = W[near].mean(0) if near.any() else centre + axis * grip_t

B = world_verts(body)
height = float(np.ptp(B[:, 2]))
scale = LENGTH * height / L
r = float(np.median(radial[near])) * scale if near.any() else 0.0     # the handle's radius at the grip, his size
side = roles["arm_r" if HAND == "r" else "arm_l"]
hb = arm.data.bones[side["hand"]]
Mw = arm.matrix_world
fingers = sorted(hb.children_recursive, key=lambda b: len(b.parent_recursive))   # from the hand out
if not fingers:
    sys.exit(f"hand bone {hb.name} has no finger bones: no closed hand")
first = fingers[0]
# Forward: where his feet point (ankle -> toe bones, flattened), not an assumed axis.
feet = [arm.data.bones[roles[leg]["foot"]] for leg in ("leg_l", "leg_r") if roles.get(leg, {}).get("foot")]
forward = sum(((Mw @ b.tail_local) - (Mw @ b.head_local) for b in feet), Vector((0, 0, 0)))
forward.z = 0
forward = np.array((forward.normalized() if forward.length > 1e-6 else Vector((0, -1, 0)))[:])

names = {g.index: g.name for g in body.vertex_groups}
dom = np.array([names.get(max(v.groups, key=lambda g: g.weight).group, "") if len(v.groups) else ""
                for v in body.data.vertices])                          # each vertex's main bone
hand_names = [hb.name] + [f.name for f in fingers]
H = B[np.isin(dom, hand_names)]
hc = H.mean(0)
_, _, hv = np.linalg.svd(H - hc, full_matrices=False)
a_dir, x_dir, n_dir = hv[0], hv[1], hv[2]
if a_dir @ np.array((hb.tail_local - hb.head_local)[:]) < 0:         # wrist -> fingers
    a_dir = -a_dir
mid_dir = B.mean(0) - hc
mid_dir[2] = 0
if n_dir @ mid_dir < 0:                                               # the palm faces his body's middle
    n_dir = -n_dir
if x_dir @ forward < 0:                                               # the blade where his feet point
    x_dir = -x_dir
K = np.array((Mw @ first.head_local)[:])                              # the finger base
rel = B[dom == hb.name] - K
band = (rel @ a_dir > -first.length) & (rel @ a_dir < 0) & (np.abs(rel @ x_dir) < first.length / 2)
if not band.any():
    sys.exit("no palm skin before the finger base: no closed hand")
palm_s = float((rel[band] @ n_dir).max())                             # the palm surface, mid-hand
finger_s = float(((B[dom == first.name] - K) @ n_dir).max())          # the first finger's skin towards the palm
C = K + n_dir * (palm_s + r) - a_dir * (finger_s + r)                 # the grip point, in the pocket


def frame(u, v):
    u = u / np.linalg.norm(u)
    v = v - (v @ u) * u
    v = v / np.linalg.norm(v)
    return np.column_stack([u, v, np.cross(u, v)])


R = Matrix((frame(x_dir, a_dir) @ frame(axis, vt[1]).T).tolist()).to_4x4()   # handle along the knuckles, flat along the hand
M = Matrix.Translation(Vector(C.tolist())) @ R @ Matrix.Diagonal((scale, scale, scale, 1)) @ \
    Matrix.Translation(-Vector(grip.tolist()))
for o in parts:
    o.matrix_world = M @ o.matrix_world
bpy.context.view_layer.update()

# --- the closed hand: each finger bone bends about the handle's direction until its own skin touches the handle
saved_action = arm.animation_data.action if arm.animation_data else None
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


def touches(mask):
    q = body_now()[mask] - C
    return bool((np.linalg.norm(q - np.outer(q @ x_dir, x_dir), axis=1) < r).any())


def bend(name, deg):
    pb = arm.pose.bones[name]
    h0 = Mw @ pb.head
    rot = Matrix.Translation(h0) @ Matrix.Rotation(math.radians(deg), 4, Vector(x_dir.tolist())) @ \
        Matrix.Translation(-h0)
    pb.matrix = Mw.inverted() @ rot @ Mw @ pb.matrix
    bpy.context.view_layer.update()


bent = {}
for f in fingers:
    pb = arm.pose.bones[f.name]
    tail0 = np.array((Mw @ pb.tail)[:])
    bend(f.name, 5)
    sign = 1 if (np.array((Mw @ pb.tail)[:]) - tail0) @ n_dir > 0 else -1      # towards the palm
    bend(f.name, -5)
    mask = dom == f.name
    total = 0
    if not touches(mask):
        for step in FIST_STEPS:
            while total + step <= FIST_MAX_BEND:
                bend(f.name, sign * step)
                total += step
                if touches(mask):
                    bend(f.name, -sign * step)
                    total -= step
                    break
    bent[f.name] = total
    print("finger", f.name, "bent", total, "deg", flush=True)
fist_basis = {f.name: arm.pose.bones[f.name].matrix_basis.copy() for f in fingers}
fist_mats = {f.name: [list(row) for row in (Mw @ arm.pose.bones[f.name].matrix @ f.matrix_local.inverted()
                                            @ Mw.inverted())] for f in fingers}
for pb in arm.pose.bones:
    pb.matrix_basis = Matrix.Identity(4)
if arm.animation_data:
    arm.animation_data.action = saved_action
bpy.context.view_layer.update()
json.dump({"hand": hb.name, "fingers": fist_mats, "bend_deg": bent,
           "made_by": f"weapon_grip.py {os.path.basename(WEAPON)} on {os.path.basename(BODY)}"},
          open(os.path.join(OUT, "hand_grip.json"), "w"), indent=1)

if SAVE:                                            # one mesh, skinned to the hand bone (the body goes after the sheet)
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

info = {"weapon": WEAPON, "body": BODY, "hand_bone": hb.name, "hand": HAND, "length_share": LENGTH,
        "offset": OFFSET, "scale": scale, "weapon_length_model": float(L), "holder_height": height,
        "handle_radius": r, "grip_point": C.tolist(), "knuckle_line": x_dir.tolist(), "palm_normal": n_dir.tolist(),
        "palm_surface": palm_s, "finger_skin": finger_s, "bend_deg": bent,
        "axis_handle_to_tip": axis.tolist(), "grip_point_model": grip.tolist(),
        "handle": HANDLE, "handle_end_radius": float(end_lo), "tip_end_radius": float(end_hi),
        "matrix_world_rest": [list(r) for r in M]}
json.dump(info, open(os.path.join(OUT, "grip.json"), "w"), indent=1)


def render_sheet():
    """GRIP_CHECK.png: rest and the cut pose, front / 3/4 / side, the body in it. Leaves the pose at rest and no camera."""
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
    cam.data.ortho_scale = height * 1.6
    mid = Vector(((B.min(0) + B.max(0)) / 2).tolist())
    views = {"front": (0, -1, 0), "3/4": (-0.7, -0.7, 0), "side": (1, 0, 0) if HAND == "r" else (-1, 0, 0),
             "hand, back": tuple(-n_dir), "hand, fingertips": tuple(a_dir)}
    rest_hand = hb.matrix_local.to_3x3()
    poses = {"rest": [], "cut pose": cut_pose(roles)}
    label = 22
    sheet = Image.new("RGB", (RES * len(views), (RES + label) * len(poses)), (25, 25, 28))
    draw = ImageDraw.Draw(sheet)
    frames = os.path.join(OUT, "grip_frames")
    os.makedirs(frames, exist_ok=True)
    for row, (pname, rots) in enumerate(poses.items()):
        apply_pose(arm, rots)
        for name, basis in fist_basis.items():
            arm.pose.bones[name].matrix_basis = basis
        bpy.context.view_layer.update()
        pbh = arm.pose.bones[hb.name]
        turned = (Mw.to_3x3() @ pbh.matrix.to_3x3()) @ (Mw.to_3x3() @ rest_hand).inverted()
        hand_at = Mw @ (pbh.head + (pbh.tail - pbh.head) * 0.8)
        y = row * (RES + label)
        draw.text((6, y + 4), f"{pname} | length {LENGTH} of his height, grip {OFFSET} from the handle end "
                  f"({HANDLE}), fingers bent {bent}      " + "   ".join(views), fill=(230, 230, 230))
        for c, (vname, v) in enumerate(views.items()):
            close = vname.startswith("hand")
            v = (turned @ Vector(v)).normalized() if close else Vector(v).normalized()
            cam.data.ortho_scale = height * (0.22 if close else 1.6)
            cam.location = (hand_at + v * height * 0.4) if close else (mid + v * height * 3)
            cam.rotation_euler = (-v).to_track_quat("-Z", "Y" if abs(v.z) < 0.9 else "X").to_euler()
            sc.render.filepath = os.path.join(frames, f"{pname}_{vname}.png".replace(" ", "_").replace("/", ""))
            bpy.ops.render.render(write_still=True)
            sheet.paste(Image.open(sc.render.filepath).convert("RGB"), (c * RES, y + label))
    for name in fist_basis:
        arm.pose.bones[name].matrix_basis = Matrix.Identity(4)
    sheet.save(os.path.join(OUT, "GRIP_CHECK.png"))
    apply_pose(arm, [])
    sc.camera = None
    bpy.data.objects.remove(cam, do_unlink=True)


if "--no-sheet" not in ARGS:
    render_sheet()
if SAVE:                                            # the pack holds the weapon only
    for o in [o for o in bpy.data.objects if o.type == "MESH" and o not in parts]:
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=SAVE)
    print("SAVED", SAVE, flush=True)
done = "grip.json" if "--no-sheet" in ARGS else "GRIP_CHECK.png"
print("GRIP_OK", os.path.join(OUT, done), flush=True)
