"""Skin matrices of every action in a blend, in a game pack's bone order: the frames a pack stores, baked from the
armature alone (the matrix export_mesh_runtime.bake_skin writes: world x pose x rest inverse x world inverse).

    .venv-bpy/Scripts/python.exe -u bake_clip_frames.py -- <blend> <pack dir> <out.npz>

<blend>: a player_clips.py blend (actions = clips) or a rigging bake's animated.blend (NLA tracks = clips).
<pack dir>: the body pack, for its skeleton.json (bone order). Prints the blend's armature world and first bone's
rest against the pack's: both must match (same rig). Every object that is not the armature is removed first
(nothing is saved): with the 107k-vertex mesh in the scene a frame takes seconds.
Out: skin_mats [frames, bones + 1, 4, 4] (last slot identity), ranges (json, clips in name order), bone_names.
Used by add_clip_frames.py (clips into a pack) and _checks/take_sheets.py (takes drawn for a pick)."""
import json, sys
import bpy, numpy as np
blend, pack, out = sys.argv[sys.argv.index("--") + 1:][:3]
bpy.ops.wm.open_mainfile(filepath=blend)
sk = json.load(open(pack + "/skeleton.json"))
names = [b["name"] for b in sk["bones"]]
for o in [o for o in bpy.data.objects if o.type != "ARMATURE"]:
    bpy.data.objects.remove(o, do_unlink=True)     # bones only: nothing is saved
arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
print("ARMATURES", flush=True); print("ARMATURES", [(a.name, len(a.data.bones)) for a in arms])
arm = max(arms, key=lambda a: sum(n in a.data.bones for n in names))
have = [n for n in names if n in arm.data.bones]
print("BONES", len(have), "of", len(names), "missing", [n for n in names if n not in arm.data.bones])
aw = np.array(arm.matrix_world)
print("ARM_WORLD_DIFF", float(np.abs(aw - np.array(sk["armature_world"])).max()))
print("SK_REST0", np.round(np.array(sk["bones"][0]["rest"]), 3).tolist())
print("BL_REST0", np.round(np.array(arm.data.bones[names[0]].matrix_local), 3).tolist())
print("BL_REST0_W", np.round(aw @ np.array(arm.data.bones[names[0]].matrix_local), 3).tolist())
scene = bpy.context.scene
ad = arm.animation_data or arm.animation_data_create()
acts = {}
for t in ad.nla_tracks:
    if t.strips and t.strips[0].action:
        acts[t.name] = t.strips[0].action
for a in bpy.data.actions:
    acts.setdefault(a.name, a)
print("ACTIONS", len(acts), sorted(acts)[:4])
for t in ad.nla_tracks:
    t.mute = True
arm_inv = arm.matrix_world.inverted()
rest_inv = {n: arm.data.bones[n].matrix_local.inverted() for n in names}
skin, ranges, i = [], {}, 0
for name in sorted(acts):
    act = acts[name]; ad.action = act
    if hasattr(act, "slots") and hasattr(ad, "action_slot") and len(act.slots):
        ad.action_slot = act.slots[0]
    f0, f1 = int(act.frame_start), int(act.frame_end); start = i
    for f in range(f0, f1 + 1):
        scene.frame_set(f); bpy.context.view_layer.update()
        mats = np.empty((len(names) + 1, 4, 4), np.float32)
        for k, n in enumerate(names):
            mats[k] = np.array(arm.matrix_world @ arm.pose.bones[n].matrix @ rest_inv[n] @ arm_inv)
        mats[-1] = np.eye(4)
        skin.append(mats); i += 1
    ranges[name] = [start, i - 1]
    print("CLIP", name, ranges[name], flush=True)
    ad.action = None
np.savez_compressed(out, skin_mats=np.stack(skin), ranges=json.dumps(ranges), bone_names=np.array(names + ["__identity__"]))
print("WROTE", out, np.stack(skin).shape, len(ranges))
