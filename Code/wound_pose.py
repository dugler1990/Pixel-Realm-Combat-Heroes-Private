"""Posed-capsule limb pick, and the bone-matrix patch that hangs a broken arm or locks a broken leg.

Skin matrices are never written. A broken limb's bones are replaced, for that draw, by the parent
bone's matrix times a rest-pose hinge at the shoulder or the hip.
"""
from __future__ import annotations

import logging

import numpy as np

import mesh_boss
from wounds import LIMB_CHAINS, limb_of_bone

_log = logging.getLogger("wound_pose")
_RIGS = {}
_DOWN = np.array([0.0, 0.0, -1.0], dtype=np.float64)


def pick_limb(pack, frame_index, yaw_deg, scale, feet_xy, contact_xy, tol_px=6.0):
    """The limb whose posed, projected capsule is nearest the contact point, or None.

    `xy` from the capsule projection is relative to the feet. Candidates are capsules whose
    segment comes within radius + tol of the contact. The winner is the smallest axis distance,
    not axis minus radius (the fat torso capsule would otherwise win every arm hit drawn over it).
    A torso or head bone returns None.
    """
    _, xy, radii, *_ = mesh_boss._capsule_projection(pack, frame_index, yaw_deg, scale)
    p = np.asarray(contact_xy, dtype=np.float64) - np.asarray(feet_xy, dtype=np.float64)
    best = None
    best_axis = None
    for i, cap in enumerate(pack.capsules):
        a = xy[2 * i]
        b = xy[2 * i + 1]
        axis = _dist_point_segment(p, a, b)
        if axis > float(radii[i]) + tol_px:
            continue
        if best_axis is None or axis < best_axis:
            best = cap
            best_axis = axis
    if best is None:
        return None
    return limb_of_bone(best["bone"])


def limb_rig(pack):
    """Per-limb hinge for this pack, built once and cached by pack name."""
    rig = _RIGS.get(pack.name)
    if rig is None:
        rig = _build_rig(pack)
        _RIGS[pack.name] = rig
    return rig


def patched_mats(pack, frame_index, broken_limbs):
    """(30, 4, 4) float32 copy of this frame. Broken limbs take the parent's matrix times the hinge.

    `pack.skin_mats` is never written to.
    """
    mats = np.asarray(pack.skin_mats[int(frame_index)], dtype=np.float32).copy()
    if not broken_limbs:
        return mats
    rigs = limb_rig(pack)
    for limb in broken_limbs:
        rig = rigs[limb]
        m = mats[rig["parent"]] @ rig["P"]
        for b in LIMB_CHAINS[limb]:
            mats[b] = m
    return mats


def _build_rig(pack):
    owned = {bone for chain in LIMB_CHAINS.values() for bone in chain}
    candidates = [b for b in range(28) if b not in owned]
    mats = np.asarray(pack.skin_mats, dtype=np.float64)
    rig = {}
    for limb, chain in LIMB_CHAINS.items():
        pivot3 = _capsule_point(pack, chain[0], "a")
        pivot = np.array([pivot3[0], pivot3[1], pivot3[2], 1.0], dtype=np.float64)
        parent = _nearest_parent(mats, candidates, chain[0], pivot)
        if limb.startswith("arm"):
            tip = _capsule_point(pack, chain[2], "b")
            R = _rotation_onto(tip - pivot3, _DOWN)
        else:
            R = np.eye(3, dtype=np.float64)
        P = _hinge(pivot3, R)
        rig[limb] = {"parent": parent, "P": P, "pivot": pivot}
        _log.info("limb_rig pack=%s limb=%s parent=%s", pack.name, limb, parent)
    return rig


def _capsule_point(pack, bone, end):
    """Rest endpoint of `bone`. A worn piece has capsules only for its own bones; the hinge is the
    body's, in the same model space, so a missing bone uses the barb pack's capsule."""
    for cap in pack.capsules:
        if int(cap["bone"]) == int(bone):
            return np.asarray(cap[end], dtype=np.float64)
    if pack.name != "barb":
        return _capsule_point(_barb_pack(), bone, end)
    raise KeyError(f"{pack.name} has no capsule for bone {bone}")


def _barb_pack():
    global _BARB
    if _BARB is None:
        from mesh_boss import MeshBossPack
        _BARB = MeshBossPack("barb")
    return _BARB


_BARB = None


def _nearest_parent(mats, candidates, chain0, pivot):
    """Bone outside every limb chain whose posed pivot stays nearest this limb's pivot."""
    posed0 = np.einsum("fij,j->fi", mats[:, chain0], pivot)
    best = None
    best_mean = None
    for b in candidates:
        posed = np.einsum("fij,j->fi", mats[:, b], pivot)
        mean = float(np.mean(np.linalg.norm(posed - posed0, axis=1)))
        if best_mean is None or mean < best_mean:
            best = b
            best_mean = mean
    return best


def _hinge(pivot3, R):
    """4x4 that rotates about `pivot3` by R. Column-vector convention, float32."""
    T = np.eye(4, dtype=np.float64)
    T[:3, 3] = pivot3
    Ti = np.eye(4, dtype=np.float64)
    Ti[:3, 3] = -pivot3
    R4 = np.eye(4, dtype=np.float64)
    R4[:3, :3] = R
    return (T @ R4 @ Ti).astype(np.float32)


def _rotation_onto(src, dst):
    """Axis-angle rotation taking unit(src) onto unit(dst). Identity when they already agree."""
    a = np.asarray(src, dtype=np.float64)
    b = np.asarray(dst, dtype=np.float64)
    a = a / max(np.linalg.norm(a), 1e-12)
    b = b / max(np.linalg.norm(b), 1e-12)
    v = np.cross(a, b)
    c = float(np.dot(a, b))
    s = float(np.linalg.norm(v))
    if s < 1e-6:
        if c > 0.0:
            return np.eye(3, dtype=np.float64)
        axis = np.array([1.0, 0.0, 0.0]) if abs(a[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
        axis = axis - a * float(np.dot(axis, a))
        axis = axis / np.linalg.norm(axis)
        K = _skew(axis)
        return np.eye(3) + 2.0 * (K @ K)
    K = _skew(v)
    return np.eye(3) + K + (K @ K) * ((1.0 - c) / (s * s))


def _skew(v):
    x, y, z = v
    return np.array([[0.0, -z, y], [z, 0.0, -x], [-y, x, 0.0]], dtype=np.float64)


def _dist_point_segment(p, a, b):
    ab = b - a
    denom = float(np.dot(ab, ab))
    if denom <= 1e-12:
        return float(np.linalg.norm(p - a))
    t = float(np.dot(p - a, ab) / denom)
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    return float(np.linalg.norm(p - (a + t * ab)))
