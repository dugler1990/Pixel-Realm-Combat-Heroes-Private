"""Crossfade (docs/PLAN_mesh_pose_step6.md): a pose between two poses, blended relative to the parent
(skeleton.blend_local), as the first step of the hero's pose (mesh_pose.hero_pose, R4 step 2). Numbers only."""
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

import grips  # noqa: E402
from mesh_boss import MeshBossPack  # noqa: E402
from mesh_pose import _break, attach_slot, base_local, broken_limbs, hero_pose  # noqa: E402
from skeleton import blend_local  # noqa: E402

# (clip shown, clip switched to): the plan's eleven switches
SWITCHES = [("idle", "move"), ("move", "run"), ("idle", "attack"), ("attack", "idle"),
            ("sword_1h_idle", "sword_1h_move"), ("sword_1h_move", "sword_1h_run"), ("sword_1h_idle", "attack"),
            ("attack", "sword_1h_idle"), ("sword_1h_idle", "sword_1h_cast"), ("sword_1h_idle", "sword_1h_jump"),
            ("sword_1h_run", "sword_1h_idle")]


@pytest.fixture(scope="module")
def barb():
    return MeshBossPack.get("barb")


def _frames(pack, shown, to):
    """(the frame shown at the switch, the new clip's first frame): the middle of a loop, the end of the swing."""
    lo, hi = pack.ranges[shown]
    return (hi if shown == "attack" else (lo + hi) // 2), pack.ranges[to][0]


def test_weight_one_is_the_frame_and_no_blend_is_todays_pose(barb):
    frame = barb.ranges["attack"][0] + 7
    plain = hero_pose(barb, frame)
    assert plain.key == ("barb", frame, None, ())
    assert np.array_equal(plain.mats, np.asarray(barb.skin_mats[frame], dtype=np.float32))      # the same bytes
    source = base_local(barb, barb.ranges["idle"][0])
    full = hero_pose(barb, frame, blend=(source, 1.0))
    assert np.abs(full.mats - plain.mats).max() < 5e-6


@pytest.mark.parametrize("shown,to", SWITCHES)
def test_weight_zero_is_the_pose_shown(barb, shown, to):
    f0, f1 = _frames(barb, shown, to)
    pose = hero_pose(barb, f1, blend=(base_local(barb, f0), 0.0))
    sk = barb.skeleton
    assert np.abs(pose.mats[:sk.count] - np.asarray(barb.skin_mats[f0])[:sk.count]).max() < 5e-6


@pytest.mark.parametrize("shown,to", SWITCHES)
def test_a_blend_keeps_every_bone_on_its_rest_place_under_its_parent(barb, shown, to):
    sk = barb.skeleton
    f0, f1 = _frames(barb, shown, to)
    a, b = base_local(barb, f0), base_local(barb, f1)
    under = [i for i in range(sk.count) if sk.parent[i] >= 0]
    for w in (0.25, 0.5, 0.75):
        mid = blend_local(a, b, w)
        assert np.abs(mid[under, :3, 3] - sk.rest_local[under, :3, 3]).max() / sk.height < 1e-6
        rot = mid[:, :3, :3]                                         # still a turn: no shear, no scale
        assert np.abs(rot @ rot.transpose(0, 2, 1) - np.eye(3)).max() < 1e-9
        assert np.abs(np.linalg.det(rot) - 1.0).max() < 1e-9
        # the skin matrices built from it, read back relative to the parent, are the blend itself
        assert np.abs(sk.to_local(sk.from_local(mid)) - mid).max() < 1e-9


def test_a_blend_goes_the_short_way_and_lies_between_the_two(barb):
    sk = barb.skeleton
    f0, f1 = _frames(barb, "attack", "sword_1h_idle")                # the largest jump of the eleven
    a, b = base_local(barb, f0), base_local(barb, f1)

    def angle(x, y):
        """Per bone, the angle between two local rotations (radians)."""
        rel = x[:, :3, :3].transpose(0, 2, 1) @ y[:, :3, :3]
        return np.arccos(np.clip((np.trace(rel, axis1=1, axis2=2) - 1.0) / 2.0, -1.0, 1.0))

    # An angle read from float32-stored frames is good to about 1e-3 rad (the stored turns are orthogonal to
    # 3e-07, and near no turn the angle is the square root of that): measured 5.2e-04 on a bone that does not turn.
    near = 2e-3
    whole = angle(a, b)
    assert np.degrees(whole.max()) > 90.0                             # a real jump: one bone turns 98 degrees
    for w in (0.25, 0.5, 0.75):
        mid = blend_local(a, b, w)
        assert np.all(angle(a, mid) <= whole + near) and np.all(angle(mid, b) <= whole + near)
        assert np.abs(angle(a, mid) + angle(mid, b) - whole).max() < near       # on the arc between the two
    half = blend_local(a, b, 0.5)
    assert np.abs(angle(a, half) - whole / 2.0).max() < near


def test_wounds_grip_and_weapon_sit_on_the_blended_pose(barb):
    sk = barb.skeleton
    grip = grips.grip_for(barb, "weapons/sword")
    f0, f1 = _frames(barb, "sword_1h_run", "sword_1h_idle")
    blend = (base_local(barb, f0), 0.5)
    pose = hero_pose(barb, f1, grip, ("arm_l", "leg_r"), blend=blend)
    assert pose.key[0] == "barb" and pose.key[1][:2] == ("blend", f1)
    assert pose.key[2:] == ("weapons/sword", broken_limbs(barb, ("arm_l", "leg_r")))
    # the same overrides applied by hand to the blended skin matrices
    want = np.array(barb.skin_mats[f1], dtype=np.float32)
    want[:sk.count] = sk.from_local(blend_local(blend[0], base_local(barb, f1), 0.5))
    for limb in broken_limbs(barb, ("arm_l", "leg_r")):
        _break(want, barb, limb)
    index = {n: i for i, n in enumerate(barb.bone_names)}
    for h in grip["hands"]:
        for bone, closed in h["fingers"].items():
            want[index[bone]] = want[index[h["hand"]]] @ np.asarray(closed, dtype=np.float32)
    slot = attach_slot(barb)
    assert np.array_equal(pose.mats[:slot], want)
    carrying = next(h for h in grip["hands"] if h["socket"] is not None)
    placed = np.asarray(want[index[carrying["hand"]]], dtype=np.float64) @ carrying["socket"]
    placed[:3, :3] *= grip["size"]
    assert pose.attach == {"weapons/sword": slot} and np.array_equal(pose.mats[slot], placed.astype(np.float32))


def test_two_blends_have_two_keys_and_the_same_blend_one(barb):
    f0, f1 = _frames(barb, "idle", "move")
    source = base_local(barb, f0)
    a, b = hero_pose(barb, f1, blend=(source, 0.25)), hero_pose(barb, f1, blend=(source, 0.5))
    assert a.key != b.key and a.key == hero_pose(barb, f1, blend=(source, 0.25)).key
