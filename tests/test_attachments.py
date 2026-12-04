"""Weapons as rigid attachments (docs/PLAN_mesh_pose_step4.md): the shape in grip space (Graphics/Meshes/weapons)
and the barb's grip for it (Graphics/Meshes/barb/grips), on the real packs, numbers only. No GL."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = REPO_ROOT / "Code"
for p in (CODE_DIR, REPO_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
os.chdir(CODE_DIR)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((64, 64))

import grips  # noqa: E402
from mesh_boss import MeshBossPack  # noqa: E402

MESHES = REPO_ROOT / "Graphics" / "Meshes"
WEAPONS = sorted(p.parent.name for p in (MESHES / "weapons").glob("*/pack.json"))
OLD = "barb_weapons"               # the packs skinned to his hand, with his animation inside (until 4.3)


@pytest.fixture(scope="module")
def barb():
    pack = MeshBossPack.get("barb")
    if pack.roles is None:
        pytest.skip("barb has no roles.json (tools/boss_sprite_pipeline/export_roles.py)")
    return pack


def socket_of(grip):
    return next(h for h in grip["hands"] if h["socket"] is not None)


def test_there_are_weapons():
    assert len(WEAPONS) >= 13


@pytest.mark.parametrize("weapon", WEAPONS)
def test_a_rigid_pack_is_a_shape_and_nothing_else(weapon):
    pack = MeshBossPack.get(f"weapons/{weapon}")
    assert pack.rigid and pack.skinned and pack.skin_mats is None and pack.skeleton is None and pack.ranges == {}
    assert not np.asarray(pack.joints).any()
    weights = np.asarray(pack.weights, dtype=np.float64)
    assert (weights[:, 0] == 1.0).all() and not weights[:, 1:].any()
    pos = np.asarray(pack.rest_pos, dtype=np.float64)
    assert pos.dtype == np.float64 and np.asarray(pack.rest_pos).dtype == np.float32
    lo, hi = pos.min(axis=0), pos.max(axis=0)
    assert lo[2] < 0.0 < hi[2]                                   # the grip point is on the weapon, along its length
    assert hi[2] - lo[2] == pytest.approx(pack.meta["length"]) and hi[2] > -lo[2] * 3   # the long end is the tip
    assert max(hi[0] - lo[0], hi[1] - lo[1]) < 0.6 * (hi[2] - lo[2])       # +Z is its length
    lengths = np.linalg.norm(np.asarray(pack.rest_nrm, dtype=np.float64) / 127.0, axis=1)
    assert np.abs(lengths[lengths > 0] - 1.0).max() < 0.02       # 0: a vertex the source gave no normal
    assert sorted(os.listdir(pack.root)) == ["albedo.png", "body.json", "pack.json", "shape.npz"]


@pytest.mark.parametrize("weapon", WEAPONS)
def test_the_barbs_grip_names_his_sword_hand_by_role(barb, weapon):
    grip = grips.grip_for(barb, f"weapons/{weapon}")
    assert grip["id"] == f"weapons/{weapon}" and grip["size"] == 1.0
    hand = socket_of(grip)
    assert hand["role"] == "arm_r" and hand["hand"] == barb.skeleton.names[barb.roles.hands["arm_r"]]
    turn = hand["socket"][:3, :3]
    assert np.abs(turn @ turn.T - np.eye(3)).max() < 1e-6 and np.linalg.det(turn) == pytest.approx(1.0)
    assert all(barb.roles.limb_of(barb.skeleton.names.index(bone)) == "arm_r" for bone in hand["fingers"])
    # the grip point sits at his hand: within a hand's length of the hand bone at rest
    reach = np.linalg.norm(hand["socket"][:3, 3] - barb.skeleton.bind[barb.roles.hands["arm_r"], :3, 3])
    assert reach < 0.12 * barb.skeleton.height


def test_a_grip_for_another_skeleton_or_weapon_is_refused(barb):
    path = Path(grips.path_of(barb, "weapons/sword"))
    data = json.loads(path.read_text(encoding="utf-8"))
    assert grips.read(dict(data), barb, "weapons/sword")["id"] == "weapons/sword"
    with pytest.raises(ValueError, match="made for skeleton"):
        grips.read(dict(data, stamp="0" * 12), barb, "weapons/sword")
    with pytest.raises(ValueError, match="it is the grip for"):
        grips.read(dict(data), barb, "weapons/club")
    with pytest.raises(ValueError, match="version"):
        grips.read(dict(data, version=0), barb, "weapons/sword")
    no_socket = dict(data, hands=[{k: v for k, v in h.items() if k != "socket"} for h in data["hands"]])
    with pytest.raises(ValueError, match="exactly one hand carries"):
        grips.read(no_socket, barb, "weapons/sword")
    other_hand = dict(data, hands=[dict(h, role="arm_x") for h in data["hands"]])
    with pytest.raises(ValueError, match="no hand for"):
        grips.read(other_hand, barb, "weapons/sword")
    assert grips.grip_for(barb, "weapons/no_such_weapon") is None


# --- against the packs skinned to his hand (removed with them in 4.3) ----------------------------------------

@pytest.mark.parametrize("weapon", WEAPONS)
def test_hand_x_socket_x_shape_is_todays_weapon_on_every_frame(barb, weapon):
    if not (MESHES / OLD / weapon / "skin.npz").is_file():
        pytest.skip(f"{OLD}/{weapon} is gone")
    old, new = MeshBossPack.get(f"{OLD}/{weapon}"), MeshBossPack.get(f"weapons/{weapon}")
    grip = grips.grip_for(barb, f"weapons/{weapon}")
    hand = socket_of(grip)
    bone = barb.bone_names.index(hand["hand"])
    assert np.array_equal(np.asarray(old.skin_mats), np.asarray(barb.skin_mats))
    was = np.asarray(old.rest_pos, dtype=np.float32)
    now = np.asarray(new.rest_pos, dtype=np.float32)
    assert was.shape == now.shape and np.array_equal(old.indices, new.indices) and np.array_equal(old.uv, new.uv)
    worst = 0.0
    for frame in range(len(barb.skin_mats)):
        held = np.asarray(barb.skin_mats[frame, bone], dtype=np.float32)
        slot = (held.astype(np.float64) @ hand["socket"]).astype(np.float32)        # as the pose will hold it
        before = was @ held[:3, :3].T + held[:3, 3]
        after = now @ slot[:3, :3].T + slot[:3, 3]
        worst = max(worst, float(np.abs(before - after).max()))
    print(f"\n{weapon}: {len(now)} vertices x {len(barb.skin_mats)} frames, worst {worst:.2e}")
    assert worst < 1e-6
    # normals: the same turn as the positions (stored as int8, so within its rounding)
    turned = (np.asarray(new.rest_nrm, dtype=np.float64) / 127.0) @ hand["socket"][:3, :3].T
    stored = np.asarray(old.rest_nrm, dtype=np.float64) / 127.0
    has = np.linalg.norm(stored, axis=1) > 0
    assert not turned[~has].any()                                 # no normal before, none now
    cos = (turned[has] * stored[has]).sum(axis=1) / (
        np.linalg.norm(turned[has], axis=1) * np.linalg.norm(stored[has], axis=1))
    assert np.degrees(np.arccos(np.clip(cos, -1.0, 1.0))).max() < 1.0
    # its capsule, and the closed fingers
    for was_cap, now_cap in zip(old.capsules, new.capsules, strict=True):
        assert was_cap["bone"] == bone and now_cap["bone"] == 0 and was_cap["radius"] == now_cap["radius"]
        for end in ("a", "b"):
            placed = hand["socket"][:3, :3] @ now_cap[end] + hand["socket"][:3, 3]
            assert np.abs(placed - was_cap[end]).max() < 1e-7       # the run's turn is float32: square to 3e-08
    (was_hand,) = old.grip["hands"]
    assert was_hand["hand"] == hand["hand"] and set(was_hand["fingers"]) == set(hand["fingers"])
    for name, closed in was_hand["fingers"].items():
        assert np.array_equal(np.asarray(closed, dtype=np.float32), hand["fingers"][name])
