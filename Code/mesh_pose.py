"""One pose per character per tick (docs/ARCHITECTURE_mesh_pose.md R4, R5, R9).

A Pose is the finished skin matrices of a character now. The draw, the worn pieces, the hit shapes, the capsules,
the footprints and the stuck arrows read it; none of them reads a pack's frame itself. Numpy only.
"""
import numpy as np


class Pose:
    """`mats`: [slots, 4, 4] float32: the pack's bone slots in its bone order, then one slot per thing he holds.
    `key`: names the matrices (the same key means the same matrices), for the caches of whatever reads the
    pose. `attach`: {a held rigid pack's name: its slot in `mats`} (R4 step 5)."""
    __slots__ = ("mats", "key", "attach")

    def __init__(self, mats, key, attach=None):
        self.mats = mats
        self.key = key
        self.attach = attach or {}


def attach_slot(pack):
    """The slot of body `pack`'s pose that places what he holds: the first one past his bone slots."""
    return int(np.asarray(pack.skin_mats).shape[1])


def rigid_reach(pack):
    """(centre, radius) of a rigid pack's shape in its own space, measured once."""
    found = getattr(pack, "_rigid_reach", None)
    if found is None:
        shape = np.asarray(pack.rest_pos, dtype=np.float64)
        centre = (shape.min(axis=0) + shape.max(axis=0)) / 2.0
        found = pack._rigid_reach = (centre, float(np.linalg.norm(shape - centre, axis=1).max()))
    return found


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
        if getattr(pack, "rigid", False):                 # a held weapon: its slot's place, out to its reach
            slot = pose.attach.get(pack.name)
            if slot is not None:
                centre, reach = rigid_reach(pack)
                placed = mats[slot, :3, :3] @ centre + mats[slot, :3, 3]
                reach *= float(np.linalg.norm(mats[slot, :3, 0]))           # the slot's size
                lo, hi = np.minimum(lo, placed - reach), np.maximum(hi, placed + reach)
            continue
        centre, radius = bone_reach(pack, skeleton)
        used = radius >= 0
        if not used.any():
            continue
        m = mats[:len(used)][used]                         # his bone slots; what he holds comes after them
        placed = np.einsum("bij,bj->bi", m[:, :3, :3], centre[used]) + m[:, :3, 3]
        reach = radius[used][:, None]
        lo, hi = np.minimum(lo, (placed - reach).min(axis=0)), np.maximum(hi, (placed + reach).max(axis=0))
    return lo, hi


def grip_hands(bone_names, grip):
    """The hands of a held weapon's `grip` (grips.py) that this skeleton has."""
    if grip is None or not bone_names:
        return []
    have = set(bone_names)
    return [h for h in grip["hands"] if h["hand"] in have and any(b in have for b in h["fingers"])]


DOWN = (0.0, 0.0, -1.0)            # model space: the floor is under him


def _turn_onto(src, dst):
    """The 3x3 turn that takes direction `src` onto direction `dst` the short way."""
    a = np.asarray(src, dtype=np.float64)
    b = np.asarray(dst, dtype=np.float64)
    a, b = a / max(np.linalg.norm(a), 1e-12), b / max(np.linalg.norm(b), 1e-12)
    axis, cos = np.cross(a, b), float(a @ b)
    sin = float(np.linalg.norm(axis))
    if sin < 1e-9:
        if cos > 0.0:
            return np.eye(3)
        side = np.cross(a, (1.0, 0.0, 0.0) if abs(a[0]) < 0.9 else (0.0, 1.0, 0.0))   # opposite: half a turn
        side /= np.linalg.norm(side)
        return 2.0 * np.outer(side, side) - np.eye(3)
    k = np.array([[0.0, -axis[2], axis[1]], [axis[2], 0.0, -axis[0]], [-axis[1], axis[0], 0.0]])
    return np.eye(3) + k + (k @ k) * ((1.0 - cos) / (sin * sin))


def broken_limbs(pack, broken):
    """`broken` (limb names) as the pose takes it: the limbs the body's roles have, in roles.LIMBS order; ()
    for a body without a roles file."""
    from roles import LIMBS
    if not broken or getattr(pack, "roles", None) is None:
        return ()
    return tuple(limb for limb in LIMBS if limb in broken and limb in pack.roles.first)


def _break(mats, pack, limb):
    """A broken limb in `mats` (one pose, changed in place). Its first bone takes an override relative to its
    parent and every bone under it keeps its rest place relative to its own parent (R4 step 3), so the limb is
    rigid in its rest shape and all its bones share one skin matrix:
    - a leg is locked: the thigh at its rest place under the hip, which is the parent's own skin matrix;
    - an arm hangs: that, turned about the shoulder until shoulder -> hand points at the floor."""
    sk, roles = pack.skeleton, pack.roles
    first = roles.first[limb]
    parent = int(sk.parent[first])
    held = np.array(mats[parent], dtype=np.float64) if parent >= 0 else np.eye(4)
    hand = roles.hands.get(limb)
    if hand is not None:
        shoulder = held[:3, :3] @ sk.bind[first, :3, 3] + held[:3, 3]
        wrist = held[:3, :3] @ sk.bind[hand, :3, 3] + held[:3, 3]
        turn = np.eye(4)
        turn[:3, :3] = _turn_onto(wrist - shoulder, DOWN)
        turn[:3, 3] = shoulder - turn[:3, :3] @ shoulder
        held = turn @ held
    mats[list(roles.limb_bones(limb))] = held.astype(np.float32)


def base_local(pack, frame, blend=None):
    """The hero's pose before wounds and grip, each bone relative to its parent ([bones, 4, 4]): stored frame
    `frame` of his body `pack`, or with `blend` (locals to blend from, weight of the frame: 0 the locals, 1 the
    frame) the pose between the two (skeleton.blend_local). What a later blend starts from."""
    from skeleton import blend_local
    local = pack.skeleton.to_local(pack.skin_mats[int(frame)])
    return local if blend is None else blend_local(blend[0], local, blend[1])


def hero_pose(pack, frame, grip=None, broken=(), blend=None):
    """A hero's pose on stored frame `frame` of his body `pack`. In this order (R4):
    - `blend` (None, or (locals to blend from, weight of the frame), base_local): the crossfade, relative to the
      parent, before every override below; a body without a skeleton takes none;
    - `broken`: his broken limbs (wounds.py; names from roles.py) hang or lock (_break);
    - `grip` (his grip for the weapon he holds, grips.py, or None): each finger bone's matrix is the hand's times
      the grip's closed matrix, so the fingers follow the hand through the clip;
    - the weapon: one more slot, the carrying hand's finished matrix x the grip's socket x its size (R4 step 5,
      R7), so a hanging hand keeps its weapon. `attach` names the slot.
    Key: (body, frame, the grip's id or None, the broken limbs); for a blended pose the frame's place holds
    ("blend", frame, a hash of the blended numbers) (R9)."""
    frame = int(frame)
    mats = np.array(pack.skin_mats[frame], dtype=np.float32)          # a copy: the pack's frame is not touched
    shown = frame
    if blend is not None and getattr(pack, "skeleton", None) is not None:
        sk = pack.skeleton
        local = base_local(pack, frame, blend)
        mats[:sk.count] = sk.from_local(local)
        shown = ("blend", frame, hash(local.tobytes()))
    broken = broken_limbs(pack, broken)
    for limb in broken:
        _break(mats, pack, limb)
    hands = grip_hands(pack.bone_names, grip)
    if hands:
        index = {n: i for i, n in enumerate(pack.bone_names)}
        for h in hands:                                               # one hand, or both on a two-handed weapon
            hand = mats[index[h["hand"]]]
            for bone, closed in h["fingers"].items():
                if bone in index:
                    mats[index[bone]] = hand @ np.asarray(closed, dtype=np.float32)
    attach = {}
    carrying = next((h for h in hands if h.get("socket") is not None), None)
    if carrying is not None:
        placed = np.asarray(mats[index[carrying["hand"]]], dtype=np.float64) @ carrying["socket"]
        placed[:3, :3] *= float(grip.get("size", 1.0))
        attach[grip["id"]] = attach_slot(pack)
        mats = np.concatenate([mats, placed[None].astype(np.float32)])
    return Pose(mats, (pack.name, shown, grip["id"] if hands else None, broken), attach)
