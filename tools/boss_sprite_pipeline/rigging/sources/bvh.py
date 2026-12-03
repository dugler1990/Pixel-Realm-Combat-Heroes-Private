"""Read a BVH file's text. Offsets are parent-local, in the file's units (centimetres), identity rest rotation.

Bakes read clips through Blender, which gives each joint bone axes of its own; this reader gives names and positions."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..blocks.vectors import rotation_about


@dataclass
class Bvh:
    names: list = field(default_factory=list)
    parent: dict = field(default_factory=dict)          # joint -> joint | None
    offset: dict = field(default_factory=dict)
    channels: list = field(default_factory=list)        # (joint, channel) in the file's column order
    frame_time: float | None = None
    lines: list = field(default_factory=list)           # the motion rows, unread


def frame_time(text: str) -> float | None:
    """Seconds per frame from the `Frame Time:` line (Kimodo: 1/30)."""
    for line in text.splitlines():
        if line.strip().startswith("Frame Time:"):
            return float(line.split(":", 1)[1])
    return None


def read(text: str) -> Bvh:
    b, stack = Bvh(frame_time=frame_time(text)), []
    rows = text.splitlines()
    k = 0
    while k < len(rows) and not rows[k].strip().startswith("MOTION"):
        w = rows[k].split()
        k += 1
        if not w:
            continue
        if w[0] in ("ROOT", "JOINT"):
            b.names.append(w[1])
            b.parent[w[1]] = stack[-1] if stack else None
            stack.append(w[1])
        elif w[0] == "End":
            stack.append(None)
        elif w[0] == "}":
            stack.pop()
        elif stack and stack[-1]:
            if w[0] == "OFFSET":
                b.offset[stack[-1]] = np.array([float(x) for x in w[1:4]])
            elif w[0] == "CHANNELS":
                b.channels += [(stack[-1], c) for c in w[2:]]
    if not b.names:
        raise ValueError("no joints in bvh")
    b.lines = [r for r in rows[k:] if r.strip() and r.strip().split(":")[0] not in ("MOTION", "Frames", "Frame Time")]
    return b


def world(b: Bvh) -> tuple[dict, dict]:
    """({joint: (frames, 3, 3) world rotation}, {joint: (frames, 3) position in file units})."""
    data = np.array([[float(x) for x in r.split()] for r in b.lines])
    col = {key: i for i, key in enumerate(b.channels)}
    by_joint = {j: [c for jj, c in b.channels if jj == j] for j in b.names}
    n = len(data)
    rot, pos = {}, {}
    for j in b.names:
        r = np.tile(np.eye(3), (n, 1, 1))
        t = np.tile(b.offset[j], (n, 1))
        for c in by_joint[j]:
            v = data[:, col[(j, c)]]
            if c.endswith("position"):
                t[:, "XYZ".index(c[0])] = v
            else:
                r = r @ rotation_about("XYZ".index(c[0]), np.radians(v))
        up = b.parent[j]
        if up is None:
            rot[j], pos[j] = r, t
        else:
            rot[j] = rot[up] @ r
            pos[j] = pos[up] + np.einsum("nij,nj->ni", rot[up], t)
    return rot, pos


def positions(b: Bvh) -> dict:
    """{joint: (frames, 3)} in the file's units and axes."""
    return world(b)[1]
