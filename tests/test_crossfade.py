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


# --- the hero uses it (player_mesh.py): a switch of clip starts a blend from the pose shown --------------------

from types import SimpleNamespace  # noqa: E402

from player_mesh import PlayerMesh  # noqa: E402

TICK = 1 / 30


def _player(**kw):
    p = SimpleNamespace(attacking=False, distance_moved=0.0, direction=pygame.math.Vector2(),
                        status="down_idle", attack_time=None, attack_cooldown=400, weapon="sword")
    p.__dict__.update(kw)
    return p


def _hero(weapon=None, pack="barb"):
    mesh = PlayerMesh(pack, figure_px=56)
    if weapon:
        mesh.set_pieces([weapon])
    for _ in range(20):                                              # standing: any blend is over
        mesh.update(_player(), TICK)
    return mesh


def _joints(mesh):
    """His bones' places in the pose he shows now (model space)."""
    sk = mesh.skin.pack.skeleton
    return (np.asarray(mesh.pose().mats, dtype=np.float64)[:sk.count] @ sk.bind)[:, :3, 3]


def _walking(running=False, moved=2.0):
    return _player(distance_moved=moved, direction=pygame.math.Vector2(1, 0), status="right", running=running)


def test_the_barbs_blend_lengths():
    mesh = _hero()
    assert mesh.blend == {"ms": 267}                                 # one length for every switch (user 2026-12-07)
    assert [mesh.blend_ms(p) for p in ("idle", "move", "run", "jump", "attack", "cast")] == [267] * 6
    mesh.blend = {"ms": 133, "to": {"attack": 67}}                   # a length of its own for one kind of switch
    assert [mesh.blend_ms(p) for p in ("idle", "attack", "cast")] == [133, 67, 133]


@pytest.mark.parametrize("weapon", [None, "weapons/sword"])
def test_no_switch_no_blend(weapon):
    mesh = _hero(weapon)
    for _ in range(200):                                             # the idle loops, its seam included
        mesh.update(_player(), TICK)
        assert mesh.blend_now() is None and isinstance(mesh.pose().key[1], int)
    mesh.update(_walking(), TICK)                                    # into the walk: the first switch
    for _ in range(10):
        mesh.update(_walking(), TICK)
    for _ in range(200):                                             # the walk loops
        mesh.update(_walking(), TICK)
        assert mesh.blend_now() is None and isinstance(mesh.pose().key[1], int)


@pytest.mark.parametrize("weapon", [None, "weapons/sword"])
@pytest.mark.parametrize("to,ticks", [("move", 8), ("attack", 8)])               # 267 ms: eight ticks
def test_a_switch_eases_from_the_pose_shown_to_the_new_clip(weapon, to, ticks):
    mesh = _hero(weapon)
    before = _joints(mesh)
    step = _walking() if to == "move" else _player(attacking=True, attack_time=1000, status="down_attack")
    weights, steps, at = [], [], before
    for _ in range(ticks):
        mesh.update(step, TICK)
        weights.append(None if mesh.blend_now() is None else mesh.blend_now()[1])
        now = _joints(mesh)
        steps.append(np.linalg.norm(now - at, axis=1).max())
        at = now
    # the blend runs `ticks - 1` ticks with a rising weight, then the clip's own frame, byte for byte
    assert all(w is not None and 0.0 < w < 1.0 for w in weights[:-1]) and weights[:-1] == sorted(weights[:-1])
    assert weights[-1] is None
    pack = mesh.skin.pack
    assert mesh.pose().key[1] == mesh.skin.frame_index
    assert np.array_equal(mesh.pose().mats[:pack.skeleton.count],
                          np.asarray(pack.skin_mats[mesh.skin.frame_index])[:pack.skeleton.count]) or weapon
    # no tick moves a joint as far as the switch alone did before
    jump = np.linalg.norm((np.asarray(pack.skin_mats[pack.ranges[mesh.skin.action][0]], dtype=np.float64)
                           [:pack.skeleton.count] @ pack.skeleton.bind)[:, :3, 3] - before, axis=1).max()
    assert jump > 0.1 * pack.skeleton.height                         # there was a jump to ease
    assert steps[0] < 0.25 * jump                                    # the tick of the switch no longer jumps
    assert max(steps) < jump                                         # and no later tick moves as far as it did


def test_a_second_switch_starts_from_the_blended_pose_shown():
    mesh = _hero()
    sk = mesh.skin.pack.skeleton
    mesh.update(_walking(), TICK)
    mesh.update(_walking(), TICK)                                    # two ticks into idle -> walk
    assert mesh.blend_now() is not None
    shown = sk.to_local(mesh.pose().mats)                            # no wounds, no grip: the pose is its base
    mesh.update(_player(attacking=True, attack_time=1000, status="right_attack"), TICK)
    assert mesh.skin.action == "attack"
    assert np.abs(mesh._blend["from"] - shown).max() < 1e-5
    assert mesh._blend["len"] == pytest.approx(0.267)


def test_a_new_swing_blends_from_the_last_swings_pose():
    mesh = _hero("weapons/sword")
    swing = _player(attacking=True, attack_time=1000, status="down_attack")
    for _ in range(20):
        mesh.update(swing, TICK)                                     # the swing held on its last frame
    assert mesh.blend_now() is None
    swing.attack_time = 2000
    mesh.update(swing, TICK)                                         # the same clip from its start
    assert mesh.skin.action == "attack" and mesh.blend_now() is not None


@pytest.mark.parametrize("weapon", [None, "weapons/sword"])
def test_walk_to_run_and_back_keeps_the_same_foot_forward(weapon):
    mesh = _hero(weapon)
    pack = mesh.skin.pack
    sk, roles = pack.skeleton, pack.roles
    left, right = roles.limb_bones("leg_l")[-1], roles.limb_bones("leg_r")[-1]

    def ahead(frame):
        """How far his left foot is ahead of his right (he faces -Y), share of his height."""
        at = (np.asarray(pack.skin_mats[frame], dtype=np.float64)[:sk.count] @ sk.bind)[:, :3, 3]
        return -(at[left, 1] - at[right, 1]) / sk.height

    kept = clear = 0
    for a, b in (("move", "run"), ("run", "move")):
        first, second = mesh.clip_for(a), mesh.clip_for(b)
        lo, hi = pack.ranges[first]
        for k in range(hi - lo + 1):
            mesh._blend = None
            mesh.skin.set_action(first)
            mesh.skin.frame = float(k)
            mesh.update(_walking(running=b == "run", moved=1e-6), TICK)          # the switch, almost no ground
            assert mesh.skin.action == second and mesh.blend_now() is not None
            was, now = ahead(lo + k), ahead(mesh.skin.frame_index)
            if abs(was) > 0.05:                                      # feet clearly apart
                clear += 1
                kept += (was > 0) == (now > 0)
    assert clear >= 45 and kept >= clear - 2                         # measured: 91 of 93 over both heroes


def test_a_hero_without_blend_lengths_or_skeleton_switches_at_once():
    armour = _hero(pack="barb_armour")                               # no skeleton file, no blend entry
    assert armour.blend == {} and armour.skin.pack.skeleton is None
    armour.update(_walking(), TICK)
    assert armour.skin.action == "move" and armour.blend_now() is None
    mesh = _hero()
    mesh.blend = {}                                                  # a pack whose clips.json has no "blend"
    mesh.update(_walking(), TICK)
    assert mesh.skin.action == "move" and mesh.blend_now() is None and isinstance(mesh.pose().key[1], int)
    assert mesh.skin.frame == pytest.approx(2.0 / mesh.stride_px["move"])       # the stride from its first frame


def test_the_pose_is_kept_within_a_tick_and_new_each_tick_of_a_blend():
    mesh = _hero("weapons/sword")
    mesh.update(_walking(), TICK)
    first = mesh.pose()
    assert mesh.pose() is first                                      # asked twice in one tick: one pose
    mesh.update(_walking(), TICK)
    assert mesh.pose() is not first and mesh.pose().key != first.key
    assert first.key[2] == "weapons/sword" and "weapons/sword" in first.attach
