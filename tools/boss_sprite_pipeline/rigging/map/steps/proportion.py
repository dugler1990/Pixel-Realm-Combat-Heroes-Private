"""Size the root's travel, or the limb ends' places, to his body. The source's offset from a point, in the trunk's directions
(across, up, forward), times his `base` size over the source's; then each correction times one direction by his `size` over
his `per`, over the same on the source, times `spread` (1 = as measured). Rebuilt in his trunk's directions from his own point. An offset from a moving point
is read in each frame's trunk directions; from the root's first place, in the first frame's (read each frame, a planted
foot's fixed offset would be sized differently as the hips turn, and slide). Sizes only: what a place hangs from, and how a
limb bends, are anchor's.

on: base, corrections ({axis, size, per}, ...), up / across (the trunk's directions: (from, to) parts), lift (a limb group:
his lowest end of it stands, at rest, where the source's sized one does), and limbs (a limb group) with from (the points its
ends are measured from), or no limbs: the root, from its own first place.
  start     the root's first place (his: at rest, lifted)
  limb      the limb's first part
  between   between the two `across` parts
The root is set; each limb end's place from each point is kept on the limb (`scaled`) for anchor."""
from __future__ import annotations

import numpy as np

from ...blocks.settings import Setting
from ...blocks.step import MissingParts, Step, need
from ...body.measure.lengths import lift

AXES = ("across", "up", "forward")

SETTINGS = [
    Setting("spread", "float", "each corrected direction times this: 1 = as measured, less pulls in, more pushes out",
            default=1.0, min=0.0, max=3.0),
]


def ratio(pose, key: str) -> float:
    """His size over the source's."""
    his, source = pose.his_sizes.get(key), pose.source_sizes.get(key)
    if not his or not source:
        raise MissingParts(f"proportion needs the size {key!r} on both bodies")
    return his / source


def times(pose, on, spread: float = 1.0) -> np.ndarray:
    """What each trunk direction is multiplied by: the base, then each correction on its one direction, times spread."""
    out = np.full(len(AXES), ratio(pose, on["base"]))
    for c in on.get("corrections", ()):
        out[AXES.index(c["axis"])] *= ratio(pose, c["size"]) / ratio(pose, c["per"]) * spread
    return out


def sized(offset, f_s, f_h, k) -> np.ndarray:
    """Offsets (n, 3) on the source, read in its trunk's directions, each direction times k, rebuilt in his."""
    return np.array([h @ ((s.T @ d) * k) for d, s, h in zip(offset, f_s, f_h)])


def start(pose, on, k) -> tuple:
    """(the source's, his) first place of the root; his at rest, lifted."""
    rest = pose.body.rest[pose.bone_of[pose.root]][:3, 3]
    up = lift(pose.source_joints(), pose.his_joints(), pose.body.kind, on["lift"], float(k[AXES.index("up")]))
    return pose.source_at(pose.root)[0], rest + up


def point(pose, on, name: str, limb, k) -> tuple:
    """(the source's, his) point every frame."""
    if name == "start":
        s, h = start(pose, on, k)
        return np.tile(s, (pose.n, 1)), np.tile(h, (pose.n, 1))
    if name == "limb":
        return pose.source_at(limb.parts[0]), pose.at(limb.parts[0])
    if name == "between":
        a, b = on["across"]
        return (pose.source_at(a) + pose.source_at(b)) / 2, (pose.at(a) + pose.at(b)) / 2
    raise ValueError(f"proportion: no point {name!r}")


def run(pose, s, on):
    root = "limbs" not in on or "start" in on["from"]
    need("proportion", pose.bone_of, (*on["up"], *on["across"], *((pose.root,) if root else ())))
    each = pose.directions(on["up"], on["across"])
    first = tuple(np.repeat(f[:1], pose.n, axis=0) for f in each)
    k = times(pose, on, s["spread"])
    if "limbs" not in on:
        s0, h0 = start(pose, on, k)
        pose.set_root(h0 + sized(pose.source_at(pose.root) - s0, *first, k))
        return
    for limb in pose.group(on["limbs"]):
        end = pose.source_at(limb.end)
        for name in on["from"]:
            s_at, h_at = point(pose, on, name, limb, k)
            limb.scaled[name] = h_at + sized(end - s_at, *(first if name == "start" else each), k)


STEP = Step(name="proportion", doc="size the root's travel and the limb ends' places to his body", run=run,
            settings=tuple(SETTINGS))
