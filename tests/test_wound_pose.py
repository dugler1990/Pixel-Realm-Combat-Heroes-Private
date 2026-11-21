"""Limb pick and the bone patch, on the real barb pack. No GL."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = REPO_ROOT / "Code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))
os.chdir(CODE_DIR)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((64, 64))

import player_mesh  # noqa: E402
from mesh_boss import MeshBossPack, _capsule_projection  # noqa: E402
from wounds import LIMB_CHAINS  # noqa: E402
from wound_pose import limb_rig, patched_mats, pick_limb  # noqa: E402

_BARB = REPO_ROOT / "Graphics" / "Meshes" / "barb" / "skin.npz"
pytestmark = pytest.mark.skipif(not _BARB.is_file(), reason="barb pack is not in this tree")


def _pack(name):
    return MeshBossPack(name)


def _apply(M, p):
    v = np.array([p[0], p[1], p[2], 1.0], dtype=np.float64)
    return (np.asarray(M, dtype=np.float64) @ v)[:3]


def test_pick_names_the_arm_capsule_and_not_the_torso():
    pack = _pack("barb")
    yaw = player_mesh.yaw_for_heading(90.0)
    _, xy, radii, *_ = _capsule_projection(pack, 0, yaw, 100.0)
    mid = (xy[16] + xy[17]) * 0.5
    assert pick_limb(pack, 0, yaw, 100.0, (0.0, 0.0), mid) == "arm_r"
    torso = (xy[0] + xy[1]) * 0.5
    assert pick_limb(pack, 0, yaw, 100.0, (0.0, 0.0), torso) is None
    assert radii[8] > 0.0


def test_parents_are_outside_every_chain():
    pack = _pack("barb")
    owned = {bone for chain in LIMB_CHAINS.values() for bone in chain}
    rig = limb_rig(pack)
    for limb in LIMB_CHAINS:
        assert rig[limb]["parent"] not in owned


def test_a_broken_arm_hangs_below_its_pivot_on_attack_frames():
    pack = _pack("barb")
    lo, hi = pack.ranges["attack"]
    # The first frames of the chop, while the shoulder (bone 6) is still upright. The last frame
    # leans that bone, so the hand drifts sideways of the pivot; that is the parent carrying it.
    frames = [lo, (lo + hi) // 2]
    cap = pack.capsules
    pivot = cap[7]["a"]
    hand = cap[9]["b"]
    for frame in frames:
        mats = patched_mats(pack, frame, ("arm_r",))
        posed_hand = _apply(mats[9], hand)
        posed_pivot = _apply(mats[9], pivot)
        assert posed_hand[2] < posed_pivot[2]
        assert np.linalg.norm(posed_hand[:2] - posed_pivot[:2]) < 0.05


def test_a_broken_arm_does_not_change_any_other_bone():
    pack = _pack("barb")
    frame = pack.ranges["idle"][0]
    original = np.asarray(pack.skin_mats[frame], dtype=np.float32)
    mats = patched_mats(pack, frame, ("arm_r",))
    for b in range(30):
        if b in LIMB_CHAINS["arm_r"]:
            continue
        assert np.array_equal(mats[b], original[b])


def test_a_locked_leg_stays_put_in_hip_space_across_the_walk():
    pack = _pack("barb")
    lo, hi = pack.ranges["move"]
    parent = limb_rig(pack)["leg_r"]["parent"]
    toe = pack.capsules[23]["b"]
    first = None
    for frame in range(lo, hi + 1):
        mats = patched_mats(pack, frame, ("leg_r",))
        parent_m = np.asarray(mats[parent], dtype=np.float64)
        posed = _apply(mats[23], toe)
        hip = np.linalg.inv(parent_m) @ np.array([posed[0], posed[1], posed[2], 1.0])
        if first is None:
            first = hip
        assert np.allclose(hip, first, atol=1e-5)


def test_a_gauntlet_pack_patches_to_the_same_shape():
    # Bones 7-12 are this plan's arm_r. gauntlet_l is skinned to bones 8 and 9; gauntlet_r is the other arm.
    path = REPO_ROOT / "Graphics" / "Meshes" / "barb_fullplate" / "gauntlet_l" / "skin.npz"
    if not path.is_file():
        pytest.skip("gauntlet pack is not in this tree")
    pack = _pack("barb_fullplate/gauntlet_l")
    mats = patched_mats(pack, 0, ("arm_r",))
    assert mats.shape == (30, 4, 4)
    assert mats.dtype == np.float32
