"""NOTES_retarget_options.md option 8 (Kinematic Refinement): our MeshRet-format npz (to_meshret.py, source.py) -> BVH
the way their loader wants it: frame 0 the T-pose (their motion_normalize_h2s takes frame 0 as the T-pose and drops
it), then the clip. Body joints only (their 25 minus the ends): HeadTop_End, Toe_End and the hand tip become End Sites
(their loader reads End Sites as joints). Joints at identity in the T-pose, so each frame's channels are the local
turns from the T-pose as stored; root position the stored translation (cm). A target with no clip: two T-pose frames.

    python -m tools.boss_sprite_pipeline.meshret_try.to_bvh <in.npz> <out.bvh> [<clip id>]

Check (printed, with a clip): joints read back by rigging/sources/bvh vs the npz's own forward kinematics, every frame.
"""
from __future__ import annotations

import sys

import numpy as np
from scipy.spatial.transform import Rotation

from .to_meshret import NAMES, PARENTS

BODY = [n for n in NAMES if ("Hand" not in n or n.endswith("Hand")) and not n.endswith("_End")]
END = {"Head": "HeadTop_End", "LeftToeBase": "LeftToe_End", "RightToeBase": "RightToe_End",
       "LeftHand": "LeftHandMiddle1", "RightHand": "RightHandMiddle1"}   # hand tip: where to_meshret put the fingers


def write(z, out, clip=None) -> np.ndarray:
    c = z["vgrp_cors"].astype(float)
    ix = {n: i for i, n in enumerate(NAMES)}
    kids = {n: [m for m in BODY if PARENTS[ix[m]] >= 0 and NAMES[PARENTS[ix[m]]] == n] for n in BODY}
    lines = ["HIERARCHY"]

    def joint(n, depth):
        pad = "  " * depth
        off = c[ix[n]] - c[PARENTS[ix[n]]] if PARENTS[ix[n]] >= 0 else np.zeros(3)   # root: 0, the channels place it
        lines.append(f"{pad}{'ROOT' if depth == 0 else 'JOINT'} {n}")
        lines.append(f"{pad}{{")
        lines.append(f"{pad}  OFFSET {off[0]:.6f} {off[1]:.6f} {off[2]:.6f}")
        lines.append(f"{pad}  CHANNELS " + ("6 Xposition Yposition Zposition " if depth == 0 else "3 ") + "Zrotation Xrotation Yrotation")
        for k in kids[n]:
            joint(k, depth + 1)
        if not kids[n]:
            e = c[ix[END[n]]] - c[ix[n]]
            lines.extend([f"{pad}  End Site", f"{pad}  {{", f"{pad}    OFFSET {e[0]:.6f} {e[1]:.6f} {e[2]:.6f}", f"{pad}  }}"])
        lines.append(f"{pad}}}")
    joint("Hips", 0)

    if clip:
        L = z[f"motion_poses__{clip}"].astype(float)[:, [ix[n] for n in BODY]]
        root = z[f"motion_translations__{clip}"].astype(float)[:, 0]
    else:
        L, root = np.zeros((1, len(BODY), 3, 3)) + np.eye(3), c[None, 0]
    L = np.concatenate([np.zeros((1, len(BODY), 3, 3)) + np.eye(3), L])        # frame 0: the T-pose
    root = np.concatenate([[[root[0][0], c[0][1], root[0][2]]], root])          # T-pose standing where the clip starts
    eul = Rotation.from_matrix(L.reshape(-1, 3, 3)).as_euler("ZXY", degrees=True).reshape(len(L), len(BODY), 3)
    lines += ["MOTION", f"Frames: {len(L)}", "Frame Time: 0.0333333"]
    for f in range(len(L)):
        lines.append(" ".join(f"{v:.6f}" for v in [*root[f], *eul[f].ravel()]))
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    return L


def main(argv):
    src, out = argv[0], argv[1]
    clip = argv[2] if len(argv) > 2 else None
    z = np.load(src)
    L = write(z, out, clip)
    print("BVH", out, len(L), "frames", len(BODY), "joints", flush=True)
    if clip:                                                        # read back vs the npz's own FK
        from ..rigging.sources import bvh
        _, P = bvh.world(bvh.read(open(out, encoding="utf-8").read()))
        c = z["vgrp_cors"].astype(float)
        Lf = z[f"motion_poses__{clip}"].astype(float)
        root = z[f"motion_translations__{clip}"].astype(float)[:, 0]
        G = [None] * len(NAMES)
        pos = np.zeros((len(Lf), len(NAMES), 3))
        for k in range(len(NAMES)):
            p = PARENTS[k]
            G[k] = Lf[:, k] if p < 0 else np.einsum("nij,njk->nik", G[p], Lf[:, k])
            pos[:, k] = root if p < 0 else pos[:, p] + np.einsum("nij,j->ni", G[p], c[k] - c[p])
        err = {n: float(np.linalg.norm(P[n][1:] - pos[:, NAMES.index(n)], axis=1).max()) for n in BODY}
        print("CHECK read back vs npz FK (cm, worst)", {k: round(v, 4) for k, v in sorted(err.items(), key=lambda x: -x[1])[:4]})


if __name__ == "__main__":
    main(sys.argv[1:])
