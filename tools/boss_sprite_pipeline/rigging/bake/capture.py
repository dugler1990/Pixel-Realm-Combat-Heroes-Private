"""A clip and a rig as plain arrays, read once in Blender and saved, so the map steps run on them without it: the page's
preview (preview.py) and the test fixtures (tests/fixtures/make_rig_fixture.py).

    .venv-bpy python -m tools.boss_sprite_pipeline.rigging.bake.capture --character <id> --version <N> --source <source>
                     <clip.bvh> <out.npz>
"""
from __future__ import annotations

import json
import sys

import numpy as np

from .. import sources

MODULE = "tools.boss_sprite_pipeline.rigging.bake.capture"


def save(rig: dict, clip: dict, roles: dict, source: str, out, keep=None, **meta) -> tuple:
    """rig, clip: as blender/read_write reads them. keep: the source joints to save (default all). meta: more to keep
    beside them (the fixtures' rig_head_top, rig_parts). Returns the shape of the saved world matrices."""
    ends = {k: j for k, j in getattr(sources.get(source), "ENDS", {}).items() if j in clip["rest_world"]}
    keep = sorted(keep or clip["rest_world"])
    frames = clip["frames"]
    world = np.array([[clip["world"][f][j] for j in keep] for f in frames], dtype=np.float64)
    rest = np.array([clip["rest_world"][j] for j in keep])
    meta = {"source": source, "joints": keep, "frames": frames, "src_parent": clip["parent"], "height_f0": clip["height_f0"],
            "frame_time": clip["frame_time"], "ends": ends, "rig_order": rig["order"], "rig_parent": rig["parent"],
            "rig_length": rig["length"], "rig_height": rig["height"], "roles": roles, **meta}
    np.savez_compressed(out, world=world, rest=rest, tw=rig["tw"],
                        rest_arm=np.array([rig["rest_arm"][b] for b in rig["order"]]), meta=json.dumps(meta))
    return world.shape


def load(path) -> tuple:
    """(source clip, rig, roles as saved, source name), shaped as the bake reads them from Blender."""
    with np.load(path) as f:
        z = {k: f[k] for k in f.files}          # each array read once: f[k] unpacks it again every time
    meta = json.loads(str(z["meta"]))
    joints, frames = meta["joints"], meta["frames"]
    world = {f: {j: z["world"][i, k] for k, j in enumerate(joints)} for i, f in enumerate(frames)}
    src = {"frames": frames, "world": world, "rest_world": {j: z["rest"][k] for k, j in enumerate(joints)},
           "parent": meta["src_parent"], "height_f0": meta["height_f0"],
           "frame_time": meta.get("frame_time"), "ends": meta.get("ends")}
    rig = {"tw": z["tw"], "rest_arm": {b: z["rest_arm"][i] for i, b in enumerate(meta["rig_order"])},
           "parent": meta["rig_parent"], "length": meta["rig_length"], "height": meta["rig_height"],
           "order": meta["rig_order"], "head_top": meta.get("rig_head_top"), "parts": meta.get("rig_parts")}
    return src, rig, meta["roles"], meta.get("source", "soma")


def main(argv):
    from ..blender import read_write            # Blender only here, so load() runs without it
    from ..rig import version as V
    args = list(argv)
    opt = {k: args[args.index(k) + 1] for k in ("--character", "--version", "--source")}
    bvh, out = args[-2:]
    rec = V.load(opt["--character"], int(opt["--version"]))
    _tgt, _mesh, rig = read_write.load_target(rec["glb_path"])
    clip = read_write.read_clip(bvh)
    print("CAPTURED", out, save(rig, clip, rec["roles"], opt["--source"], out), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
