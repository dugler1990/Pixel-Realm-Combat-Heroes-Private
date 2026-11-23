"""Unitree G1 robot motion (Kimodo's robot mode). No head, neck or collarbones: those stay at rest.

    python -m tools.boss_sprite_pipeline.rigging.sources.g1 <motion.npz> <out.bvh> [fps]

The converter: Kimodo writes a 34-joint G1 skeleton (local_rot_mats (frames, 34, 3, 3), root_positions), not SOMA's 77; it goes out as
a BVH with the G1's own joint names. g1_skel.json was dumped from kimodo.skeleton.G1Skeleton34, so names, parents and
rest offsets cannot drift from the model's own. Its joints are single-axis: a hip is three joints (pitch / roll / yaw), so
the whole rotation only exists at the last of the three, which is the one labelled below."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from ..blocks.settings import Setting, defaults
from ..blocks.vectors import CM, euler_zyx

NAME = "g1"
CONVERTER = "sources/g1.py"
SKELETON = Path(__file__).with_name("g1_skel.json")
SETTINGS = [
    Setting("fps", "float", "frames a second of the motion", default=30.0, min=1.0, max=240.0),
    Setting("end_site", "float", "length of the end every last joint gets (a BVH must have one)", default=5.0, min=0.1, max=50.0, unit="cm"),
]
REST = "g1_skel.json"
STATIC = set()

JOINTS = {
    "pelvis_skel": "root",
    "waist_yaw_skel": "spine",
    "waist_pitch_skel": "chest",
    "left_shoulder_yaw_skel": "upper_arm.L",
    "left_elbow_skel": "forearm.L",
    "left_wrist_roll_skel": "hand.L",
    "right_shoulder_yaw_skel": "upper_arm.R",
    "right_elbow_skel": "forearm.R",
    "right_wrist_roll_skel": "hand.R",
    "left_hip_yaw_skel": "thigh.L",
    "left_knee_skel": "shin.L",
    "left_ankle_roll_skel": "ankle.L",
    "left_toe_base": "foot.L",
    "right_hip_yaw_skel": "thigh.R",
    "right_knee_skel": "shin.R",
    "right_ankle_roll_skel": "ankle.R",
    "right_toe_base": "foot.R",
}


def to_bvh(local, root, settings: dict | None = None) -> str:
    """local: (frames, joints, 3, 3) rotations; root: (frames, 3) metres. The BVH's text, in centimetres."""
    s = settings or defaults(SETTINGS)
    skel = json.loads(SKELETON.read_text(encoding="utf-8"))
    names, parents = skel["names"], skel["parents"]
    neutral = np.asarray(skel["neutral"], float)
    if local.shape[1] != len(names):
        raise ValueError(f"expected {len(names)} joints, got {local.shape[1]}")
    offsets = np.array([neutral[j] if p < 0 else neutral[j] - neutral[p] for j, p in enumerate(parents)]) / CM
    lines, order = ["HIERARCHY"], []
    rotations = "Zrotation Yrotation Xrotation"

    def emit(j, depth):
        pad = "  " * depth
        kids = [k for k, p in enumerate(parents) if p == j]
        at_root = parents[j] < 0
        lines.extend([f"{pad}{'ROOT' if at_root else 'JOINT'} {names[j]}", pad + "{",
                      "%s  OFFSET %.6f %.6f %.6f" % (pad, *offsets[j]),
                      pad + (f"  CHANNELS 6 Xposition Yposition Zposition {rotations}" if at_root
                             else f"  CHANNELS 3 {rotations}")])
        order.append(j)
        for k in kids:
            emit(k, depth + 1)
        if not kids:
            lines.extend([pad + "  End Site", pad + "  {", "%s    OFFSET 0.000000 %.6f 0.000000" % (pad, s["end_site"]), pad + "  }"])
        lines.append(pad + "}")

    emit(skel["root_idx"], 0)
    lines += ["MOTION", "Frames: %d" % len(local), "Frame Time: %.9f" % (1 / s["fps"])]
    for f in range(len(local)):
        row = []
        for j in order:
            if parents[j] < 0:
                row += ["%.6f" % v for v in root[f] / CM]
            row += ["%.6f" % v for v in euler_zyx(local[f, j])]
        lines.append(" ".join(row))
    return "\n".join(lines) + "\n"


def main(argv):
    d = np.load(argv[0], allow_pickle=True)
    s = defaults(SETTINGS)
    if len(argv) > 2:
        s["fps"] = float(argv[2])
    out = Path(argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    text = to_bvh(np.asarray(d["local_rot_mats"], float), np.asarray(d["root_positions"], float), s)
    out.write_text(text, encoding="utf-8", newline="")
    print("WROTE", out)


if __name__ == "__main__":
    main(sys.argv[1:])
