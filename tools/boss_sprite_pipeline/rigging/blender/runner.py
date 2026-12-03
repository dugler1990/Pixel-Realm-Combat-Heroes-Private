"""The one Blender entry point for library code. Always a fresh process (a rig change is verified in a
process that did not make it - NOTES_rig_jaw_sam3.md).

    .venv-bpy/Scripts/python.exe runner.py check <name> <glb> <out.json>
    .venv-bpy/Scripts/python.exe runner.py body <glb> <parts.json> <kind> <out.json>
    .venv-bpy/Scripts/python.exe runner.py shape <glb> <least weight> <out.json>
    .venv-bpy/Scripts/python.exe runner.py op <name> <in.glb> <params> <out.glb>     (numbers -> out.glb.json)
    .venv-bpy/Scripts/python.exe runner.py old_roles <glb> <out.json>                 (find_parts, old shape, for outfits)
    .venv-bpy/Scripts/python.exe runner.py export_split <animated.blend> <clips only 0|1> <out_dir>
    .venv-bpy/Scripts/python.exe runner.py gargoyle_to_bvh <source.glb> <out_dir>
    .venv-bpy/Scripts/python.exe runner.py paint_crossing <character_id> <clip_id> <snapshot | -> <out.json>   (- = the live bake)
    .venv-bpy/Scripts/python.exe runner.py kinref_target <character_id> <out.json>   (its rig version's kinref/ folder)

<params>: a json file, or the json itself; a step's settings not given take their defaults. Prints RUNNER_OK <out> last.
"""
from __future__ import annotations

import importlib
import json
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
if REPO not in sys.path:
    sys.path.insert(0, REPO)
LIB = "tools.boss_sprite_pipeline.rigging"


def _json(arg):
    if arg.lstrip().startswith("{"):
        return json.loads(arg)
    with open(arg) as f:
        return json.load(f)


def check(name, glb, out):
    skin = importlib.import_module(f"{LIB}.blender.skin")
    return importlib.import_module(f"{LIB}.rig.checks.{name}").measure(*getattr(skin, name)(glb))


def body(glb, parts, kind, out):
    return importlib.import_module(f"{LIB}.blender.skin").measure(glb, _json(parts), kind)


def shape(glb, least_weight, out):
    return importlib.import_module(f"{LIB}.blender.read_write").shape(glb, float(least_weight))


def op(name, glb, params, out):
    steps = importlib.import_module(f"{LIB}.rig.steps").STEPS
    given = {s.name: s.default for s in steps[name].settings} if name in steps else {}
    given.update(_json(params))
    return importlib.import_module(f"{LIB}.blender.edit_rig").run(name, glb, given, out)


def old_roles(glb, out):
    find_parts = importlib.import_module(f"{LIB}.rig.steps.skeleton.find_parts")
    least = next(s.default for s in find_parts.SETTINGS if s.name == "least_weight")
    parts = find_parts.find(importlib.import_module(f"{LIB}.blender.read_write").shape(glb, least))
    note = "%s - UniRig, parts found by find_parts. 'l' = his left = +X (he faces -Y)." % os.path.basename(glb)
    return {"_source": note, **find_parts.HUMAN.to_old(parts)}


def export_split(blend, clips_only, out):
    importlib.import_module(f"{LIB}.blender.read_write").export_split(os.path.abspath(blend), os.path.abspath(out), clips_only == "1")


def gargoyle_to_bvh(glb, out):
    importlib.import_module(f"{LIB}.blender.read_write").gargoyle_to_bvh(os.path.abspath(glb), os.path.abspath(out))


def paint_crossing(character_id, clip_id, snapshot, out):
    path = importlib.import_module(f"{LIB}.bake.paint_crossing").paint(character_id, clip_id, None if snapshot == "-" else snapshot)
    return {"path": str(path)}


def kinref_target(character_id, out):
    return importlib.import_module(f"{LIB}.blender.kinref_target").build(character_id)


JOBS = {f.__name__: f for f in (check, body, shape, op, old_roles, export_split, gargoyle_to_bvh, paint_crossing,
                                kinref_target)}


def main(argv):
    job = JOBS.get(argv[0]) if argv else None
    if job is None or len(argv) - 1 != job.__code__.co_argcount:
        raise SystemExit(__doc__)
    out = argv[-1]
    result = job(*argv[1:])
    if result is not None:
        with open(out + ".json" if job is op else out, "w") as f:
            json.dump(result, f, indent=1)
    print("RUNNER_OK", out, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
