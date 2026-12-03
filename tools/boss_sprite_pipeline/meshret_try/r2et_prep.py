"""NOTES_retarget_options.md option 9 (R2ET, CVPR 2023, github.com/Kebii/R2ET): inputs for its inference_bvh.py, here.
Numpy only.

    python -m tools.boss_sprite_pipeline.meshret_try.r2et_prep <out dir> <source npz> <source bvh dir> <clips,...>
           <char>=<npz> [<char>=<npz> ...]

- <out>/shape/<name>.npz: what its inference reads of a character (datasets/extract_shape.py): full_width (the mesh's
  x/y/z extent) and joint_shape (22 x 3: the extent of the vertices whose strongest joint is each of its 22 joints, in
  its order). From our MeshRet-format npz (weights already folded into body joints; y up, cm).
- <out>/src/<clip>.bvh: the source clip (to_bvh output, frame 0 the T-pose: its skeleton is read from frame 0).
- <out>/<char>/<clip>.bvh: the target skeleton, its T-pose for as many frames as the source (its inference writes the
  result onto the target BVH's frames; their demo gives the same motion on the target).
- <out>/pairs.txt: "<clip>,<char>" per line.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import numpy as np

from .to_bvh import write

R2ET_JOINTS = ["Hips", "Spine", "Spine1", "Spine2", "Neck", "Head", "LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase",
               "RightUpLeg", "RightLeg", "RightFoot", "RightToeBase", "LeftShoulder", "LeftArm", "LeftForeArm",
               "LeftHand", "RightShoulder", "RightArm", "RightForeArm", "RightHand"]       # its test_shape joint_names


def shape(z) -> dict:
    labels = [str(x).split(":")[-1] for x in z["vgrp_label"]]
    w = z["lbs_weights"][:, [labels.index(n) for n in R2ET_JOINTS]]
    v = z["verts"].astype(float)
    dom = w.argmax(1)
    ext = lambda p: p.max(0) - p.min(0) if len(p) else np.zeros(3)
    return {"full_width": ext(v), "joint_shape": np.stack([ext(v[dom == i]) for i in range(22)]),
            "joint_names": np.array(R2ET_JOINTS)}


def main(argv):
    out, src_npz, src_dir, clips = Path(argv[0]), argv[1], Path(argv[2]), argv[3].split(",")
    chars = dict(a.split("=", 1) for a in argv[4:])
    (out / "shape").mkdir(parents=True, exist_ok=True)
    (out / "src").mkdir(exist_ok=True)
    np.savez(out / "shape" / "src.npz", **shape(np.load(src_npz)))
    lines = []
    for c in clips:
        shutil.copy(src_dir / f"src_{c}.bvh", out / "src" / f"{c}.bvh")
        n = sum(1 for _ in open(out / "src" / f"{c}.bvh", encoding="utf-8")) - \
            next(i for i, l in enumerate(open(out / "src" / f"{c}.bvh", encoding="utf-8")) if l.startswith("Frame Time")) - 1
        for name, npz in chars.items():
            z = dict(np.load(npz))
            if c == clips[0]:
                np.savez(out / "shape" / f"{name}.npz", **shape(z))
            (out / name).mkdir(exist_ok=True)
            z["motion_poses__still"] = np.tile(np.eye(3), (n - 1, len(z["vgrp_label"]), 1, 1))
            z["motion_translations__still"] = np.tile(z["vgrp_cors"][0], (n - 1, 1, 1))
            write(z, out / name / f"{c}.bvh", "still")             # T-pose frame + n-1 still frames = n
            lines.append(f"{c},{name}")
    (out / "pairs.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("R2ET inputs", out, len(lines), "pairs", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
