"""Write a character's skeleton for the game: <pack dir>/skeleton.json (docs/ARCHITECTURE_mesh_pose.md R1, R2, R8).

    .venv-bpy/Scripts/python.exe export_skeleton.py <pack dir> --character <c>

Reads the character's clips blend (outfits/<c>/character.json "clips_blend"; opened, never saved), its game rig
("rig_game"), its roles file ("roles": which bone is the root) and the body pack's skin.npz. Paths: relative to OUTFIT_DATA_ROOT (the Boss folder), else this repo.

skeleton.json:
  stamp           the rig's bone hash (rigging/rig/glb.py bone_hash of rig_game: names, parents, rest). Every file
                  made for this skeleton carries it; the game refuses a mismatch.
  bones           the skinning bones in the pack's order (the armature's deform bones): name, parent (index, -1 at
                  the root), rest (the bone's rest matrix in armature space, 4x4)
  armature_world  the armature's world matrix (skin matrix = world x pose x rest^-1 x world^-1)
  root            the root bone (the roles file's "root"), an index into bones
  origin          the character's place: the floor point under the root bone in the rest pose (x, y of the root's
                  rest head; z = the lowest point of the pack's rest shape)
  height          the rest shape's height

Stops when the blend's bones or parents are not the rig's, or its bone order is not the pack's.
"""
import json
import os
import sys
from pathlib import Path

import bpy
import numpy as np

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
if "--character" not in ARGS or len(ARGS) != 3:
    sys.exit("export_skeleton.py <pack dir> --character <c>")
_i = ARGS.index("--character")
CHARACTER = ARGS[_i + 1]
del ARGS[_i:_i + 2]
PACK = Path(ARGS[0]).resolve()
TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import characters  # noqa: E402
from rigging.rig import glb as rig_glb  # noqa: E402

ROOT_DIR = Path(os.environ.get("OUTFIT_DATA_ROOT") or TOOLS.parents[1])
CHAR = characters.load(CHARACTER)
BLEND = ROOT_DIR / characters.need(CHAR, CHARACTER, "clips_blend")
RIG = ROOT_DIR / characters.need(CHAR, CHARACTER, "rig_game")
ROLES = ROOT_DIR / characters.need(CHAR, CHARACTER, "roles")
IDENTITY = "__identity__"


def stop(msg):
    sys.exit(f"export_skeleton.py: {msg}")


rig_bones = rig_glb.skeleton(RIG)
if not rig_bones:
    stop(f"no skeleton in {RIG}")
stamp = rig_glb.bone_hash(rig_bones)
rig_parent = {b["name"]: b["parent"] for b in rig_bones}

bpy.ops.wm.open_mainfile(filepath=str(BLEND))
arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
if len(arms) != 1:
    stop(f"{BLEND} has {len(arms)} armatures, expected 1")
arm = arms[0]
deform = [b for b in arm.data.bones if b.use_deform]
names = [b.name for b in deform]


def deform_parent(bone):
    p = bone.parent
    while p is not None and not p.use_deform:
        p = p.parent
    return p.name if p is not None else None


parents = {b.name: deform_parent(b) for b in deform}
if set(names) != set(rig_parent):
    stop(f"bones differ from the rig {RIG.name}: only in the blend {sorted(set(names) - set(rig_parent))}, "
         f"only in the rig {sorted(set(rig_parent) - set(names))}")
wrong = {n: (parents[n], rig_parent[n]) for n in names if parents[n] != rig_parent[n]}
if wrong:
    stop(f"parents differ from the rig (bone: blend, rig): {wrong}")

skin = np.load(PACK / "skin.npz")
pack_names = [str(n) for n in skin["bone_names"]]
if pack_names not in (names, names + [IDENTITY]):
    stop(f"the pack's bone order is not the blend's deform bones: {pack_names} against {names}")
root = json.loads(ROLES.read_text(encoding="utf-8")).get("root")
if root not in names or parents[root] is not None:
    stop(f"the roles file's root {root!r} is not a parentless skinning bone ({ROLES})")

world = np.array(arm.matrix_world, dtype=np.float64)
root_head = world @ np.append(np.array(arm.data.bones[root].head_local, dtype=np.float64), 1.0)
rest_z = np.asarray(skin["rest_pos"], dtype=np.float64)[:, 2]
out = {
    "version": 1,
    "stamp": stamp,
    "character": CHARACTER,
    "made_by": f"tools/boss_sprite_pipeline/export_skeleton.py --character {CHARACTER}: "
               f"{characters.need(CHAR, CHARACTER, 'clips_blend')}, rig {characters.need(CHAR, CHARACTER, 'rig_game')}",
    "armature_world": [[float(v) for v in row] for row in world],
    "bones": [{"name": b.name, "parent": names.index(parents[b.name]) if parents[b.name] else -1,
               "rest": [[float(v) for v in row] for row in b.matrix_local]} for b in deform],
    "root": names.index(root),
    "origin": [float(root_head[0]), float(root_head[1]), float(rest_z.min())],
    "height": float(rest_z.max() - rest_z.min()),
}
with open(PACK / "skeleton.json", "w", encoding="utf-8") as fh:
    json.dump(out, fh, indent=1)
    fh.write("\n")
print("SKELETON_OK", PACK / "skeleton.json", "stamp", stamp, "bones", len(names), "root", root,
      "origin", [round(v, 4) for v in out["origin"]], "height", round(out["height"], 4), flush=True)
