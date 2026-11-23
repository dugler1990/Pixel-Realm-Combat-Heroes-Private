"""The one Blender entry point for library code. Always a fresh process (a rig change is verified in a
process that did not make it - NOTES_rig_jaw_sam3.md).

    .venv-bpy/Scripts/python.exe runner.py check <name> <glb> <out.json>
    .venv-bpy/Scripts/python.exe runner.py body <glb> <parts.json> <kind> <out.json>
    .venv-bpy/Scripts/python.exe runner.py shape <glb> <least weight> <out.json>
    .venv-bpy/Scripts/python.exe runner.py op <name> <in.glb> <params> <out.glb>     (numbers -> out.glb.json)
    .venv-bpy/Scripts/python.exe runner.py old_roles <glb> <out.json>                 (find_parts, old shape, for outfits)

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
    return importlib.import_module(f"{LIB}.blender.pose_io").shape(glb, float(least_weight))


def op(name, glb, params, out):
    steps = importlib.import_module(f"{LIB}.rig.steps").STEPS
    given = {s.name: s.default for s in steps[name].settings} if name in steps else {}
    given.update(_json(params))
    return importlib.import_module(f"{LIB}.blender.edit_rig").run(name, glb, given, out)


def old_roles(glb, out):
    find_parts = importlib.import_module(f"{LIB}.rig.steps.skeleton.find_parts")
    least = next(s.default for s in find_parts.SETTINGS if s.name == "least_weight")
    parts = find_parts.find(importlib.import_module(f"{LIB}.blender.pose_io").shape(glb, least))
    note = "%s - UniRig, parts found by find_parts. 'l' = his left = +X (he faces -Y)." % os.path.basename(glb)
    return {"_source": note, **find_parts.HUMAN.to_old(parts)}


JOBS = {f.__name__: f for f in (check, body, shape, op, old_roles)}


def main(argv):
    job = JOBS.get(argv[0]) if argv else None
    if job is None or len(argv) - 1 != job.__code__.co_argcount:
        raise SystemExit(__doc__)
    out = argv[-1]
    result = job(*argv[1:])
    with open(out + ".json" if job is op else out, "w") as f:
        json.dump(result, f, indent=1)
    print("RUNNER_OK", out, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
