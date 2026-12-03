"""What a bake would give, without Blender: the character's template, with the page's unsaved settings, on the clip and rig
read once in Blender (capture.py). The whole clip runs, as in a bake (smoothing reads the frames around one); one frame is
returned: each bone's move from rest, in the world, in glTF's axes (Y up), so the page can pose its mesh with it whatever
the bones' own axes."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ..blocks import paths
from ..body.body import Body
from ..map import character as C
from ..map.match import pose_for
from ..rig import version as V
from . import capture, one

Y_UP = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], dtype=float)   # Blender's z up -> glTF's y up


def cache(cid: str, rig: int, clip: str) -> Path:
    """Where one clip's capture on one rig version is kept."""
    return paths.character_dir(cid) / "preview" / f"v{rig}" / f"{clip}.npz"


def moves(char: C.Character, captured: Path) -> tuple:
    """(frames, {bone: (n, 4, 4) its move from rest every frame, glTF axes}) of the character, as it is, on a capture."""
    src, rig, _roles, source = capture.load(captured)
    rec = V.load(char.id, int(char.rig))
    template = char.steps()
    vals = char.values(source)
    body = Body.from_rig(rig, rec["roles"], template.kind, rec["body"])
    pose, _ = pose_for(src, source, body, one.reference(vals))
    template.run(pose, vals, char.off)
    world = pose.world()
    return pose.n, {b: Y_UP @ world[b] @ np.linalg.inv(body.rest[b]) @ Y_UP.T for b in body.order}


def frame(cid: str, captured: Path, patch: dict, i: int) -> dict:
    """{bone: 4x4 rows} at frame i (0-based, clamped) of the character with the page's patch, unsaved."""
    n, out = moves(C.Character.load(cid).patched(patch), captured)
    i = min(max(int(i), 0), n - 1)
    return {b: m[i].tolist() for b, m in out.items()}
