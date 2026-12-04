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


def bone_reach(pack, skeleton):
    """(centre [bone slots, 3], radius [bone slots]) of a skinned pack on `skeleton`: per bone, the bone's place
    at rest and how far the rest shape's vertices it moves lie from it; radius -1 for a bone that moves none.
    Measured once per pack. A slot past the skeleton's bones (the identity slot) is centred on its vertices."""
    found = getattr(pack, "_bone_reach", None)
    if found is None:
        rest = np.asarray(pack.rest_pos, dtype=np.float64)
        joints, weights = np.asarray(pack.joints), np.asarray(pack.weights)
        slots = np.asarray(pack.skin_mats).shape[1]
        centre, radius = np.zeros((slots, 3)), np.full(slots, -1.0)
        for b in range(slots):
            moved = rest[np.any((joints == b) & (weights > 0), axis=1)]
            if len(moved):
                centre[b] = skeleton.bind[b, :3, 3] if b < skeleton.count else moved.mean(axis=0)
                radius[b] = np.linalg.norm(moved - centre[b], axis=1).max()
        found = pack._bone_reach = (centre, radius)
    return found


def pose_box(packs, skeleton, pose):
    """(lo, hi), the model-space box that holds the skin of every pack in `packs` (a body and what it wears, all
    on `skeleton`) in `pose`: each bone's posed place, out to its radius (R8: the box comes from the posed
    bones, so it holds for a pose no stored frame has). A bone only turns and moves its vertices, and a vertex
    on several bones lies between where each would put it, so no vertex leaves the box."""
    mats = np.asarray(pose.mats, dtype=np.float64)
    lo, hi = np.full(3, np.inf), np.full(3, -np.inf)
    for pack in packs:
        centre, radius = bone_reach(pack, skeleton)
        used = radius >= 0
        if not used.any():
            continue
        m = mats[used]
        placed = np.einsum("bij,bj->bi", m[:, :3, :3], centre[used]) + m[:, :3, 3]
        reach = radius[used][:, None]
        lo, hi = np.minimum(lo, (placed - reach).min(axis=0)), np.maximum(hi, (placed + reach).max(axis=0))
    return lo, hi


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
