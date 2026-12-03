"""Kinematic Refinement (Hong et al., TOG 2026; NOTES_retarget_options.md option 8): its files, both ways. Numpy only.

Its skeleton is Mixamo's (MeshRet's joint order). A character or the Kimodo source is handed to it as a T-pose skeleton
(and, for its geo stage, a skinned mesh) in its axes and units: y up, facing +z, left +x, cm. Each joint is at identity
in the T-pose, so a joint's world rotation in its output is its turn from the T-pose.

  source_skin   the Kimodo SOMA skin posed to its T-pose, plus each clip's turns from it   (was meshret_try/source.py)
  write_bvh     a skeleton (and a clip) as the BVH its loader wants: frame 0 the T-pose    (was meshret_try/to_bvh.py)
  read_result   its output BVH: world turns per joint, hips path, scale to the target      (was meshret_try/back.py)
  given         that result as the working pose's starting rotations and root, in the rig's world   (back.py's keying)
  scaled        a target sized to the source's height (its geo stage works at human size)

Its loader drops the T-pose frame and the clip's first frame: a result has one frame fewer than the clip; `given`
repeats its first frame for the clip's first frame.
"""
from __future__ import annotations

import numpy as np

from ..blocks.settings import Setting, defaults
from ..blocks.vectors import CM, TINY, euler_zxy
from . import bvh, soma, soma_body

SETTINGS = [
    Setting("offset_tolerance", "float", "a result's joint offsets may differ from the target skeleton it was given by "
            "at most this (cm); more = a different skeleton", default=1e-3, min=0.0, unit="cm"),
    Setting("owned_weight", "float", "a vertex belongs to a joint when its skin weight on it is above this (the source's "
            "head top and toe tips are read from those vertices)", default=0.5, min=0.0, max=1.0),
]
S = defaults(SETTINGS)

# its joints and parents (MeshRet's run/preprocess_fbx.py EXTENDED_JOINT_NAMES / _PARENTS, without "mixamorig:")
FINGERS = [f"{f}{i}" for f in ("Thumb", "Index", "Middle", "Ring", "Pinky") for i in "1234"]
ARM = ("Shoulder", "Arm", "ForeArm", "Hand")
LEG = ("UpLeg", "Leg", "Foot", "ToeBase", "Toe_End")
TRUNK = ("Hips", "Spine", "Spine1", "Spine2", "Neck", "Head", "HeadTop_End")
NAMES = (*TRUNK, *[f"Left{n}" for n in ARM], *[f"LeftHand{f}" for f in FINGERS],
         *[f"Right{n}" for n in ARM], *[f"RightHand{f}" for f in FINGERS],
         *[f"Left{n}" for n in LEG], *[f"Right{n}" for n in LEG])


def _parent(name: str):
    if name in TRUNK:
        i = TRUNK.index(name)
        return TRUNK[i - 1] if i else None
    side = "Left" if name.startswith("Left") else "Right"
    rest = name[len(side):]
    for chain, top in ((ARM, "Spine2"), (LEG, "Hips")):
        if rest in chain:
            i = chain.index(rest)
            return side + chain[i - 1] if i else top
    finger = rest[len("Hand"):]                           # Thumb1 .. Pinky4
    return side + ("Hand" if finger.endswith("1") else "Hand" + finger[:-1] + str(int(finger[-1]) - 1))


PARENTS = tuple(NAMES.index(_parent(n)) if _parent(n) else -1 for n in NAMES)
# our parts -> its joints (a joint sits at the part bone's head)
ROLE_JOINT = {"pelvis": "Hips", "spine": "Spine", "spine2": "Spine1", "chest": "Spine2", "neck": "Neck", "head": "Head"}
for _s, _side in ((".L", "Left"), (".R", "Right")):
    ROLE_JOINT.update({f"clavicle{_s}": f"{_side}Shoulder", f"upper_arm{_s}": f"{_side}Arm", f"forearm{_s}": f"{_side}ForeArm",
                       f"hand{_s}": f"{_side}Hand", f"thigh{_s}": f"{_side}UpLeg", f"shin{_s}": f"{_side}Leg",
                       f"ankle{_s}": f"{_side}Foot", f"foot{_s}": f"{_side}ToeBase"})
# a rig's world (Blender: z up, -y forward, metres) -> its axes, a turn; its points are this x 1 / CM (cm)
TO_THEIRS = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], dtype=float)
FULL_UP = ("spine", "spine2", "neck2", "chest", "neck", "head")     # full T-pose: these straight up too, clavicles level
# BVH: body joints only; head top, toe tips and the hand tip are End Sites (its loader reads End Sites as joints)
BODY = [n for n in NAMES if ("Hand" not in n or n.endswith("Hand")) and not n.endswith("_End")]
FOLDER = "kinref"                  # a rig version's subfolder of target files (blender/kinref_target)
TARGET, TPOSE = "target.npz", "tpose.json"
END = {"Head": "HeadTop_End", "LeftToeBase": "LeftToe_End", "RightToeBase": "RightToe_End",
       "LeftHand": "LeftHandMiddle1", "RightHand": "RightHandMiddle1"}


def _turn(a, b) -> np.ndarray:
    """The shortest rotation taking direction a to direction b."""
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    v, c = np.cross(a, b), float(a @ b)
    if np.linalg.norm(v) < TINY:
        return np.eye(3)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


def source_skin(clips: dict, full: bool = False) -> tuple[dict, dict]:
    """clips: {id: Kimodo BVH text}. (its npz fields with every clip's motion and frame time, {id: check}).
    T-pose from the skin's bind pose: upper arm, forearm, hand along the side's x; thigh, shin down; joints below a hand
    follow it; the rest keep their bind angle in the world. Weights of joints it lacks go to the nearest one it has.
    Check: its forward kinematics on the stored motion vs the clip's own joints, every frame (cm)."""
    sk = soma_body.load()
    names, M, Minv, O, V, F, LI, LW = (sk[k] for k in ("names", "M", "Minv", "O", "V", "F", "LI", "LW"))
    ix = {n: i for i, n in enumerate(names)}
    parent = {}
    for a, b in np.load(soma_body.SKIN_NPZ)["rig_joint_connections"]:
        parent[names[b]] = names[a]
    joint = {r: j for j, r in soma.JOINTS.items()}                 # part -> soma joint
    mix = {j: ROLE_JOINT[r] for j, r in soma.JOINTS.items() if r in ROLE_JOINT}

    child, aim = {}, {}
    for s, x in ((".L", 1.0), (".R", -1.0)):
        side = "Left" if s == ".L" else "Right"
        child.update({joint[f"upper_arm{s}"]: joint[f"forearm{s}"], joint[f"forearm{s}"]: joint[f"hand{s}"],
                      joint[f"hand{s}"]: f"{side}HandMiddle1",
                      joint[f"thigh{s}"]: joint[f"shin{s}"], joint[f"shin{s}"]: joint[f"ankle{s}"]})
        aim.update({joint[f"{r}{s}"]: np.array([x, 0, 0]) for r in ("upper_arm", "forearm", "hand")})
        aim.update({joint[f"{r}{s}"]: np.array([0, -1.0, 0]) for r in ("thigh", "shin")})
        if full:
            child[joint[f"clavicle{s}"]] = joint[f"upper_arm{s}"]
            aim[joint[f"clavicle{s}"]] = np.array([x, 0, 0])
    if full:
        chain = [joint[r] for r in ("spine", "spine2", "chest", "neck", "neck2", "head")] + ["HeadEnd"]
        for j, k in zip(chain, chain[1:]):
            child[j], aim[j] = k, np.array([0, 1.0, 0])
    hands = {joint["hand.L"], joint["hand.R"]}

    def below_hand(j):
        j = parent.get(j)
        while j is not None:
            if j in hands:
                return True
            j = parent.get(j)
        return False

    bind_p, bind_r = M[:, :3, 3], M[:, :3, :3]
    D, p = {}, {}
    for j in names:                                                 # parents first
        up = parent.get(j)
        Dp = D[up] if up else np.eye(3)
        p[j] = bind_p[ix[j]] if up is None else p[up] + Dp @ (bind_p[ix[j]] - bind_p[ix[up]])
        if j in aim:
            D[j] = _turn(Dp @ (bind_p[ix[child[j]]] - bind_p[ix[j]]), aim[j]) @ Dp
        elif below_hand(j):
            D[j] = Dp
        else:
            D[j] = np.eye(3)
    T = np.tile(np.eye(4), (len(names), 1, 1))
    for j in names:
        T[ix[j], :3, :3] = D[j] @ bind_r[ix[j]]
        T[ix[j], :3, 3] = p[j]
    A = (T @ Minv)[:, :3]
    verts = np.einsum("vkij,vj,vk->vi", A[LI], np.c_[V, np.ones(len(V))], LW)

    def owner(j):
        while j is not None and j not in mix:
            j = parent.get(j)
        return NAMES.index(mix[j]) if j is not None else 0
    col = np.array([owner(j) for j in names])
    w = np.zeros((len(V), len(NAMES)))
    np.add.at(w, (np.repeat(np.arange(len(V)), LI.shape[1]), col[LI].ravel()), LW.ravel())
    w /= np.maximum(w.sum(1, keepdims=True), TINY)
    on = lambda j: (LW * (LI == ix[j])).sum(1) > S["owned_weight"]
    J = {m: p[j] for j, m in mix.items()}
    J["HeadTop_End"] = np.array([J["Head"][0], verts[on(joint["head"]), 1].max(), J["Head"][2]])
    for side, s in (("Left", ".L"), ("Right", ".R")):
        b = J[f"{side}ToeBase"]
        J[f"{side}Toe_End"] = np.array([b[0], b[1], verts[on(joint[f"foot{s}"]), 2].max()])   # front of the toes, +z
        for f in FINGERS:
            J[f"{side}Hand{f}"] = p[f"{side}HandMiddleEnd"]
    floor = np.array([0, verts[:, 1].min(), 0])
    verts, cors = verts - floor, np.array([J[n] for n in NAMES]) - floor
    out = {"verts": (verts / CM).astype(np.float32), "faces": F.astype(np.int64), "lbs_weights": w.astype(np.float32),
           "vgrp_label": np.array([f"mixamorig:{n}" for n in NAMES]), "vgrp_cors": (cors / CM).astype(np.float32),
           "vgrp_parents": np.array(PARENTS)}

    src_of = {m: j for j, m in mix.items()}
    checks = {}
    for cid, text in clips.items():
        R, P, n = soma_body.fk(text)
        G = {}
        for k, m in enumerate(NAMES):
            if m in src_of:
                j = src_of[m]
                G[m] = np.einsum("nij,kj,kl->nil", R[j], O[ix[j]], bind_r[ix[j]].T @ D[j].T)   # R O^T bind^T D^T
            else:
                G[m] = G[NAMES[PARENTS[k]]]
        L = np.stack([G[m] if PARENTS[k] < 0 else np.einsum("nji,njk->nik", G[NAMES[PARENTS[k]]], G[m])
                      for k, m in enumerate(NAMES)], 1)
        root = (P[joint["pelvis"]] / CM)[:, None, :]
        out[f"motion_poses__{cid}"] = L.astype(np.float32)
        out[f"motion_translations__{cid}"] = root.astype(np.float32)
        out[f"frame_time__{cid}"] = np.array(bvh.frame_time(text))
        c = out["vgrp_cors"].astype(float)
        Gw, pos = [None] * len(NAMES), np.zeros((n, len(NAMES), 3))
        for k in range(len(NAMES)):
            up = PARENTS[k]
            if up < 0:
                Gw[k], pos[:, k] = L[:, k], root[:, 0]
            else:
                Gw[k] = Gw[up] @ L[:, k]
                pos[:, k] = pos[:, up] + np.einsum("nij,j->ni", Gw[up], c[k] - c[up])
        err = {m: float(np.linalg.norm(pos[:, NAMES.index(m)] - P[j] / CM, axis=1).max()) for m, j in src_of.items()}
        checks[cid] = {"frames": n, "worst_cm": max(err.values()), "worst_joint": max(err, key=err.get)}
    return out, checks


def write_bvh(z: dict, clip: str | None = None, frame_time: float | None = None) -> str:
    """BVH text of a skeleton (its npz fields), with a clip's motion after a T-pose frame; no clip: two T-pose frames.
    frame_time: the clip's own (stored by source_skin) unless given; needed with no clip. Root OFFSET 0 (readers
    differ on adding it to the root's channels); the channels place the root."""
    c = np.asarray(z["vgrp_cors"], float)
    ix = {n: i for i, n in enumerate(NAMES)}
    kids = {n: [m for m in BODY if PARENTS[ix[m]] >= 0 and NAMES[PARENTS[ix[m]]] == n] for n in BODY}
    lines = ["HIERARCHY"]

    def joint(n, depth):
        pad = "  " * depth
        off = c[ix[n]] - c[PARENTS[ix[n]]] if PARENTS[ix[n]] >= 0 else np.zeros(3)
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
    joint(BODY[0], 0)

    if clip:
        L = np.asarray(z[f"motion_poses__{clip}"], float)[:, [ix[n] for n in BODY]]
        root = np.asarray(z[f"motion_translations__{clip}"], float)[:, 0]
        dt = float(z[f"frame_time__{clip}"]) if frame_time is None else float(frame_time)
    else:
        if frame_time is None:
            raise ValueError("a skeleton with no clip needs the clips' frame time")
        L, root, dt = np.zeros((1, len(BODY), 3, 3)) + np.eye(3), c[None, 0], float(frame_time)
    L = np.concatenate([np.zeros((1, len(BODY), 3, 3)) + np.eye(3), L])        # frame 0: the T-pose
    root = np.concatenate([[[root[0][0], c[0][1], root[0][2]]], root])          # standing where the clip starts
    eul = euler_zxy(L.reshape(-1, 3, 3)).reshape(len(L), len(BODY), 3)
    lines += ["MOTION", f"Frames: {len(L)}", f"Frame Time: {dt:.7f}"]
    for f in range(len(L)):
        lines.append(" ".join(f"{v:.6f}" for v in [*root[f], *eul[f].ravel()]))
    return "\n".join(lines) + "\n"


def read_result(text: str, names_text: str, cors_t: np.ndarray) -> tuple[list, np.ndarray, float]:
    """(world turn per joint (n, 3, 3) in NAMES order, hips path (n, 3) cm in its axes sized to cors_t, scale). Its
    output names joints joint_<id> in the order of the target skeleton it was given (names_text): mapped back by order,
    offsets checked the same up to size (the geo stage is given the target scaled to the source's height). A joint it
    does not output (fingers, ends) turns with its parent. Scale: cors_t's thigh + shin over the result's."""
    bv, ref = bvh.read(text), bvh.read(names_text)
    if len(ref.names) != len(bv.names):
        raise ValueError(f"result has {len(bv.names)} joints, the target skeleton {len(ref.names)}")
    m = dict(zip(bv.names, ref.names))
    bv.names = [m[x] for x in bv.names]
    bv.parent = {m[x]: (m[p] if p else None) for x, p in bv.parent.items()}
    bv.offset = {m[x]: v for x, v in bv.offset.items()}
    bv.channels = [(m[x], ch) for x, ch in bv.channels]
    leg = lambda off: float(np.linalg.norm(off["LeftLeg"]) + np.linalg.norm(off["LeftFoot"]))
    k = leg(ref.offset) / leg(bv.offset)
    worst = max(float(np.abs(bv.offset[x] * k - ref.offset[x]).max()) for x in bv.names[1:])
    if worst > S["offset_tolerance"]:
        raise ValueError(f"offsets differ from the target skeleton by {worst} cm (sized alike)")
    R, P = bvh.world(bv)
    G = [None] * len(NAMES)
    for i in range(len(NAMES)):
        G[i] = R[NAMES[i]] if NAMES[i] in R else G[PARENTS[i]]
    at = lambda x: cors_t[NAMES.index(x)]
    s = (np.linalg.norm(at("LeftLeg") - at("LeftUpLeg")) + np.linalg.norm(at("LeftFoot") - at("LeftLeg"))) / leg(bv.offset)
    return G, P[BODY[0]] * s, float(s)


def given(G: list, hips: np.ndarray, cors_t: np.ndarray, tpose: dict, bones: dict, frame: np.ndarray, n: int) -> dict:
    """The result as {part: (n, 3, 3) world rotations, None: (n, 3) the root's place}, in the rig's world (`frame` @
    armature). tpose: {bone: 4x4 in the armature, the rig posed to its T-pose} (blender/kinref_target). bones: {part:
    bone}. n: the clip's frames (the result's first frame repeated in front)."""
    pad = lambda a: np.concatenate([a[:1].repeat(n - len(a), 0), a]) if len(a) < n else a[:n]
    pelvis = bones["pelvis"]
    floor = np.asarray(tpose[pelvis], float)[:3, 3] - TO_THEIRS.T @ cors_t[0] * CM
    turn = frame[:3, :3] / np.linalg.norm(frame[:3, 0])            # the rig's turn alone; its scale moves points only
    out = {}
    for part, b in bones.items():
        if part in ROLE_JOINT and b in tpose:
            g = pad(G[NAMES.index(ROLE_JOINT[part])])
            out[part] = np.einsum("ij,jk,nkl,lm,mo->nio", turn, TO_THEIRS.T, g, TO_THEIRS, np.asarray(tpose[b], float)[:3, :3])
    arm_hips = np.einsum("ij,nj->ni", TO_THEIRS.T, pad(hips)) * CM + floor
    out[None] = arm_hips @ frame[:3, :3].T + frame[:3, 3]
    return out


def scaled(z: dict, source: dict) -> dict:
    """A target's fields sized to the source's height (head top over the floor): verts and joints."""
    top = NAMES.index("HeadTop_End")
    k = float(source["vgrp_cors"][top][1]) / float(z["vgrp_cors"][top][1])
    return {**z, "verts": (np.asarray(z["verts"], float) * k).astype(np.float32),
            "vgrp_cors": (np.asarray(z["vgrp_cors"], float) * k).astype(np.float32)}
