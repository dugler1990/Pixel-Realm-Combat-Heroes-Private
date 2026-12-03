"""The Kimodo source (SOMA skin) as a MeshRet / Kinematic Refinement character, with clips on it. Moved to the library:
rigging/sources/kinref.py source_skin. Kept for the MeshRet and R2ET trials. Numpy only:

    python -m tools.boss_sprite_pipeline.meshret_try.source [--full] <out.npz> <clip id> [<clip id> ...]
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np

from ..rigging.sources.kinref import NAMES, source_skin as build


def main(argv):
    full = "--full" in argv
    argv = [a for a in argv if a != "--full"]
    out, ids = argv[0], argv[1:]
    root = Path(os.environ.get("ANIM_DATA_ROOT", r"C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss"))
    rows = {r["id"]: r["bvh"] for r in json.loads((root / "generated/bosses/anim_library/index.json").read_text(encoding="utf-8"))}
    clips = {}
    for cid in ids:
        path = root / "generated" / rows[cid]
        clips[cid] = (path if path.is_file() else root / rows[cid]).read_text(encoding="utf-8")
    d, checks = build(clips, full)
    np.savez(out, **d)
    print("WROTE", out, "verts", len(d["verts"]), flush=True)
    for cid, c in checks.items():
        print("CHECK", cid, c)
    cj = dict(zip(NAMES, d["vgrp_cors"]))
    for n in ("Hips", "HeadTop_End", "LeftArm", "LeftHand", "LeftUpLeg", "LeftFoot", "LeftToeBase", "LeftToe_End"):
        print(" ", n, np.round(cj[n], 1).tolist())


if __name__ == "__main__":
    main(sys.argv[1:])
