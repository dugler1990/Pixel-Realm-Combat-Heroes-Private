"""Our MeshRet-format npz -> the BVH Kinematic Refinement's loader wants (frame 0 the T-pose). Moved to the library:
rigging/sources/kinref.py write_bvh. Kept for the R2ET trial (r2et_prep.py). Numpy only:

    python -m tools.boss_sprite_pipeline.meshret_try.to_bvh <in.npz> <out.bvh> [<clip id>]
"""
from __future__ import annotations

import sys

import numpy as np

from ..rigging.sources.kinref import BODY, END, write_bvh  # noqa: F401

FRAME_TIME = 1 / 30                    # npz written before source_skin stored each clip's own


def write(z, out, clip=None) -> str:
    key = f"frame_time__{clip}"
    text = write_bvh(z, clip, None if clip and key in z else FRAME_TIME)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return text


def main(argv):
    text = write(dict(np.load(argv[0])), argv[1], argv[2] if len(argv) > 2 else None)
    print("BVH", argv[1], text.split("Frames:")[1].split()[0], "frames", len(BODY), "joints", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
