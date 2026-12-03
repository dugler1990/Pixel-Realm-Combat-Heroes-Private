"""One pose per character per tick (docs/ARCHITECTURE_mesh_pose.md R4, R5, R9).

A Pose is the finished skin matrices of a character now. The draw, the worn pieces, the hit shapes, the capsules,
the footprints and the stuck arrows read it; none of them reads a pack's frame itself. Numpy only.
"""
import numpy as np


class Pose:
    """`mats`: [bone slots, 4, 4] float32, the pack's bone order. `key`: names the matrices (the same key means
    the same matrices), for the caches of whatever reads the pose."""
    __slots__ = ("mats", "key")

    def __init__(self, mats, key):
        self.mats = mats
        self.key = key


def grip_hands(bone_names, grip):
    """The hands of a held weapon's `grip` (its pack's grip.json) that this skeleton has."""
    if grip is None or not bone_names:
        return []
    have = set(bone_names)
    return [h for h in grip["hands"] if h["hand"] in have and any(b in have for b in h["fingers"])]


def hero_pose(pack, frame, grip=None):
    """A hero's pose on stored frame `frame` of his body `pack`, his fingers closed on `grip` (a held weapon
    pack's .grip, or None): each finger bone's matrix is the hand's times the grip's closed matrix, so the fingers
    follow the hand through the clip. Key: (body, frame, the grip's id or None)."""
    pack = getattr(pack, "base", None) or pack
    frame = int(frame)
    mats = np.array(pack.skin_mats[frame], dtype=np.float32)          # a copy: the pack's frame is not touched
    hands = grip_hands(pack.bone_names, grip)
    if hands:
        index = {n: i for i, n in enumerate(pack.bone_names)}
        for h in hands:                                               # one hand, or both on a two-handed weapon
            hand = mats[index[h["hand"]]]
            for bone, closed in h["fingers"].items():
                if bone in index:
                    mats[index[bone]] = hand @ np.asarray(closed, dtype=np.float32)
    return Pose(mats, (pack.name, frame, grip["id"] if hands else None))
