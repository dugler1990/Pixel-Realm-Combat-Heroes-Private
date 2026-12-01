"""Save one clip's source matrices and one rig's rest data for the pure transfer tests. Runs under .venv-bpy.

    .venv-bpy/Scripts/python.exe tests/fixtures/make_rig_fixture.py <rig.glb> <canonical roles.json> <clip.bvh> <out.npz> [source]

Only the joints the source's match drives (default soma), plus its ENDS (body check), are kept, so the file
stays small.
"""
import json
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, REPO)

from tools.boss_sprite_pipeline.rigging import sources  # noqa: E402
from tools.boss_sprite_pipeline.rigging.bake import capture  # noqa: E402
from tools.boss_sprite_pipeline.rigging.blender import read_write, skin  # noqa: E402
from tools.boss_sprite_pipeline.rigging.map.match import match  # noqa: E402

rig_glb, roles_path, bvh, out = sys.argv[1:5]
source = sys.argv[5] if len(sys.argv) > 5 else "soma"
roles = json.load(open(roles_path))
measured = skin.measure(rig_glb, roles, "human")
head_top, parts = measured["tops"].get("head"), measured["tubes"]
_tgt, mesh, rig = read_write.load_target(rig_glb)
clip = read_write.read_clip(bvh)
m = match(sources.label(clip["names"], source), roles, rig["order"], static=sources.get(source).STATIC)
ends = {k: j for k, j in getattr(sources.get(source), "ENDS", {}).items() if j in clip["names"]}
keep = sorted({p["source"] for p in m["paired"]} | set(ends.values()))
print("FIXTURE", out, capture.save(rig, clip, roles, source, out, keep=keep, rig_head_top=head_top, rig_parts=parts))
