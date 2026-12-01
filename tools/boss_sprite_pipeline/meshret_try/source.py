"""PLAN_meshret.md step 3: the Kimodo source (SOMA skin, sources/soma_skin/) as a MeshRet character, with clips on it.
Trial, not in the library. Numpy only:

    python -m tools.boss_sprite_pipeline.meshret_try.source [--full] <out.npz> <clip id> [<clip id> ...]

Same rules as to_meshret.py (barb): T-pose from the skin's bind pose (upper arm, forearm, hand along the side's x;
thigh, shin down; joints below a hand follow it; the rest keep their bind angle in the world), joints by roles (soma.JOINTS
-> to_meshret.ROLE_JOINT), weights of unmapped joints to the nearest mapped ancestor, HeadTop_End / Toe_End from the
mesh, cm, ground at y 0. Kimodo's axes are already theirs (y up, facing +z, left +x).
Motion as their fbx2motion gives it: per joint the world turn from the T-pose G (frames, 3, 3); stored local,
G_parent^T G; the root's translation is the clip's Hips position. A joint they have and SOMA lacks turns with its parent.
Check (printed): their forward kinematics on the stored motion vs the clip's own joints, every frame.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np

from ..rigging.sources import soma, soma_body
from .to_meshret import FULL_UP, NAMES, PARENTS, ROLE_JOINT

CM = 100.0


def turn(a, b) -> np.ndarray:
    """The shortest rotation taking direction a to direction b."""
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    v, c = np.cross(a, b), float(a @ b)
    if np.linalg.norm(v) < 1e-12:
        return np.eye(3)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


def build(clips: dict, full: bool = False) -> tuple:
    sk = soma_body.load()
    names, M, Minv, O, V, F, LI, LW = (sk[k] for k in ("names", "M", "Minv", "O", "V", "F", "LI", "LW"))
    ix = {n: i for i, n in enumerate(names)}
    parent = {}
    for a, b in soma_body.np.load(soma_body.SKIN_NPZ)["rig_joint_connections"]:
        parent[names[b]] = names[a]
    role = {j: r for j, r in soma.JOINTS.items()}
    joint = {role[j]: j for j in role}                              # role -> soma joint
    mix = {j: ROLE_JOINT[r] for j, r in role.items() if r in ROLE_JOINT}   # soma joint -> their joint

    # T-pose from bind: D[k] world turn from bind, p[k] position
    child = {}
    for s in (".L", ".R"):
        side = "Left" if s == ".L" else "Right"
        child.update({joint[f"upper_arm{s}"]: joint[f"forearm{s}"], joint[f"forearm{s}"]: joint[f"hand{s}"],
                      joint[f"hand{s}"]: f"{side}HandMiddle1",
                      joint[f"thigh{s}"]: joint[f"shin{s}"], joint[f"shin{s}"]: joint[f"ankle{s}"]})
    aim = {}
    for s, x in ((".L", 1.0), (".R", -1.0)):
        aim.update({joint[f"{r}{s}"]: np.array([x, 0, 0]) for r in ("upper_arm", "forearm", "hand")})
        aim.update({joint[f"{r}{s}"]: np.array([0, -1.0, 0]) for r in ("thigh", "shin")})
        if full:                                                    # as to_meshret --full
            child[joint[f"clavicle{s}"]] = joint[f"upper_arm{s}"]
            aim[joint[f"clavicle{s}"]] = np.array([x, 0, 0])
    if full:                                                        # SOMA's chain, each to the next, up
        chain = [joint[r] for r in ("spine", "spine2", "chest", "neck", "neck2", "head")] + ["HeadEnd"]
        assert set(FULL_UP) | {"head"} >= {soma.JOINTS[j] for j in chain[:-1]}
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
    for j in names:                                                 # names are parent first
        up = parent.get(j)
        Dp = D[up] if up else np.eye(3)
        p[j] = bind_p[ix[j]] if up is None else p[up] + Dp @ (bind_p[ix[j]] - bind_p[ix[up]])
        if j in aim:
            D[j] = turn(Dp @ (bind_p[ix[child[j]]] - bind_p[ix[j]]), aim[j]) @ Dp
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

    # their joints; weights folded to the nearest mapped ancestor
    def owner(j):
        while j is not None and j not in mix:
            j = parent.get(j)
        return NAMES.index(mix[j]) if j is not None else 0
    col = np.array([owner(j) for j in names])
    w = np.zeros((len(V), len(NAMES)))
    np.add.at(w, (np.repeat(np.arange(len(V)), LI.shape[1]), col[LI].ravel()), LW.ravel())
    w /= np.maximum(w.sum(1, keepdims=True), 1e-12)
    on = lambda j: (LW * (LI == ix[j])).sum(1) > 0.5
    J = {m: p[j] for j, m in mix.items()}
    J["HeadTop_End"] = np.array([J["Head"][0], verts[on(joint["head"]), 1].max(), J["Head"][2]])
    for side, s in (("Left", ".L"), ("Right", ".R")):
        b = J[f"{side}ToeBase"]
        J[f"{side}Toe_End"] = np.array([b[0], b[1], verts[on(joint[f"foot{s}"]), 2].max()])   # front of the toes, +z
        for f in ("Thumb", "Index", "Middle", "Ring", "Pinky"):
            for i in (1, 2, 3, 4):
                J[f"{side}Hand{f}{i}"] = p[f"{side}HandMiddleEnd"]
    floor = np.array([0, verts[:, 1].min(), 0])
    verts, cors = verts - floor, np.array([J[n] for n in NAMES]) - floor
    out = {"verts": (verts * CM).astype(np.float32), "faces": F.astype(np.int64), "lbs_weights": w.astype(np.float32),
           "vgrp_label": np.array([f"mixamorig:{n}" for n in NAMES]), "vgrp_cors": (cors * CM).astype(np.float32),
           "vgrp_parents": np.array(PARENTS)}

    # motions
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
        root = (P[joint["pelvis"]] * CM)[:, None, :]
        out[f"motion_poses__{cid}"] = L.astype(np.float32)
        out[f"motion_translations__{cid}"] = root.astype(np.float32)
        # check: their FK (T-pose joints, local turns, root) vs the clip's own joints
        c = out["vgrp_cors"].astype(float)
        Gw, pos = [None] * len(NAMES), np.zeros((n, len(NAMES), 3))
        for k in range(len(NAMES)):
            up = PARENTS[k]
            if up < 0:
                Gw[k], pos[:, k] = L[:, k], root[:, 0]
            else:
                Gw[k] = Gw[up] @ L[:, k]
                pos[:, k] = pos[:, up] + np.einsum("nij,j->ni", Gw[up], c[k] - c[up])
        err = {m: np.linalg.norm(pos[:, NAMES.index(m)] - P[j] * CM, axis=1) for m, j in src_of.items()}
        checks[cid] = {"frames": n, "worst_cm": {m: round(float(e.max()), 3) for m, e in sorted(err.items(), key=lambda x: -x[1].max())[:6]}}
    return out, checks


def main(argv):
    full = "--full" in argv
    argv = [a for a in argv if a != "--full"]
    out, ids = argv[0], argv[1:]
    root = Path(os.environ.get("ANIM_DATA_ROOT", r"C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss"))
    rows = {r["id"]: r["bvh"] for r in json.loads((root / "generated/bosses/anim_library/index.json").read_text(encoding="utf-8"))}
    clips = {}
    for cid in ids:
        path = root / "generated" / rows[cid]
        clips[cid] = (path if path.is_file() else root / rows[cid]).read_text(encoding="utf-8")
    d, checks = build(clips, full)
    np.savez(out, **d)
    print("WROTE", out, "verts", len(d["verts"]), flush=True)
    for cid, c in checks.items():
        print("CHECK", cid, c)
    cj = dict(zip(NAMES, d["vgrp_cors"]))
    for n in ("Hips", "HeadTop_End", "LeftArm", "LeftHand", "LeftUpLeg", "LeftFoot", "LeftToeBase", "LeftToe_End"):
        print(" ", n, np.round(cj[n], 1).tolist())


if __name__ == "__main__":
    main(sys.argv[1:])
