"""mesh_pose.py: the hero's one pose per tick (docs/ARCHITECTURE_mesh_pose.md R4), checked number against number
with what the game draws today (the pack's frame; a held weapon's gripped copy). No GL."""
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

from mesh_boss import MeshBossPack  # noqa: E402
from mesh_pose import hero_pose  # noqa: E402
from player_mesh import PlayerMesh  # noqa: E402

WEAPONS = sorted("barb_weapons/" + p.parent.name
                 for p in (REPO_ROOT / "Graphics" / "Meshes" / "barb_weapons").glob("*/grip.json"))
SAME = 1e-6          # the pose against today's matrices: the same numbers


def test_without_a_weapon_the_pose_is_the_packs_frame():
    body = MeshBossPack.get("barb")
    stored = np.asarray(body.skin_mats, dtype=np.float32)
    for frame in range(len(stored)):
        pose = hero_pose(body, frame)
        assert np.array_equal(pose.mats, stored[frame])
        assert pose.key == ("barb", frame, None)


def test_with_each_weapon_the_pose_is_the_gripped_copys_frame():
    if not WEAPONS:
        pytest.skip("no barb weapon with a grip installed")
    body = MeshBossPack.get("barb")
    worst = 0.0
    for name in WEAPONS:
        grip = MeshBossPack.get(name).grip
        today = np.asarray(body.gripped(grip).skin_mats, dtype=np.float32)
        assert not np.array_equal(today, np.asarray(body.skin_mats, dtype=np.float32)), name   # the grip closes a hand
        for frame in range(len(today)):
            pose = hero_pose(body, frame, grip)
            worst = max(worst, float(np.abs(pose.mats - today[frame]).max()))
            assert pose.key == ("barb", frame, name)
    print(f"pose against gripped copies, {len(WEAPONS)} weapons x {len(today)} frames: max difference {worst:.2e}")
    assert worst <= SAME


def test_the_pose_is_a_copy_and_takes_a_gripped_pack_as_its_body():
    if not WEAPONS:
        pytest.skip("no barb weapon with a grip installed")
    body = MeshBossPack.get("barb")
    grip = MeshBossPack.get(WEAPONS[0]).grip
    before = np.array(body.skin_mats[3], dtype=np.float32)
    pose = hero_pose(body.gripped(grip), 3, grip)                  # the copy's own pack is used, not closed twice
    assert np.abs(pose.mats - np.asarray(body.gripped(grip).skin_mats[3])).max() <= SAME
    pose.mats[:] = 0.0
    assert np.array_equal(np.asarray(body.skin_mats[3], dtype=np.float32), before)


def test_the_mesh_players_pose_is_what_it_draws_today_and_is_kept_per_frame():
    if not WEAPONS:
        pytest.skip("no barb weapon with a grip installed")
    mesh = PlayerMesh("barb", 56)
    bare = mesh.pose()
    assert np.array_equal(bare.mats, np.asarray(mesh.skin.pack.skin_mats[mesh.skin.frame_index], dtype=np.float32))
    assert mesh.pose() is bare                                     # the same tick: made once
    mesh.set_pieces([WEAPONS[0]])
    held = mesh.pose()
    assert held is not bare and held.key[2] == WEAPONS[0]
    for clip in mesh.skin.pack.ranges:
        mesh.skin.set_action(clip)
        for step in (0, 1, 5):
            mesh.skin.frame = float(step)
            drawn = np.asarray(mesh.skin.pack.skin_mats[mesh.skin.frame_index], dtype=np.float32)   # the gripped copy
            assert np.abs(mesh.pose().mats - drawn).max() <= SAME
    mesh.set_pieces([])
    assert mesh.pose().key[2] is None
