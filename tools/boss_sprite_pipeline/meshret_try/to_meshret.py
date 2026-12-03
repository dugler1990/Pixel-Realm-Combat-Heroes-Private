"""A character as a MeshRet / Kinematic Refinement target. Moved to the library: rigging/blender/kinref_target.py (the
T-pose and target files), rigging/sources/kinref.py (joint tables). Kept for the MeshRet and R2ET trials. Under .venv-bpy:

    python -m tools.boss_sprite_pipeline.meshret_try.to_meshret --character barb --verts 25000 [--full] <out.npz>
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

from ..rigging.sources.kinref import FULL_UP, NAMES, PARENTS, ROLE_JOINT, TARGET, TO_THEIRS as _TURN  # noqa: F401

TO_THEIRS = _TURN * 100.0                                          # Blender metres -> its cm, for points


def t_pose(arm, roles: dict, full: bool = False) -> None:
    from ..rigging.blender.kinref_target import t_pose as pose
    pose(arm, roles, full)


def main(argv):
    from ..rigging.blender.kinref_target import build
    args = list(argv)
    cid, n, out = args[args.index("--character") + 1], int(args[args.index("--verts") + 1]), args[-1]
    with tempfile.TemporaryDirectory() as d:
        print("WROTE", out, build(cid, {"verts": n, "full": "--full" in args}, Path(d)), flush=True)
        shutil.copy(Path(d) / TARGET, out)


if __name__ == "__main__":
    main(sys.argv[1:])
