"""A broken limb on the hero's one pose (mesh_pose.hero_pose `broken`, docs/PLAN_mesh_pose_step3.md 3.2), on the
real barb: every stored frame, numbers only. An arm hangs from the shoulder, a leg is locked under the hip; the
body, a worn piece, the held weapon and the hit points all take it from the one pose. No GL."""
from __future__ import annotations

import os
import sys
import time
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
from mesh_pose import hero_pose, pose_box  # noqa: E402
from roles import LIMBS  # noqa: E402

MESHES = REPO_ROOT / "Graphics" / "Meshes"
ARMS, LEGS = ("arm_r", "arm_l"), ("leg_r", "leg_l")
SWORD, GAUNTLET = "weapons/sword", "barb_fullplate/gauntlet_r"


@pytest.fixture(scope="module")
def barb():
    pack = MeshBossPack.get("barb")
    if pack.roles is None:
        pytest.skip("barb has no roles.json (tools/boss_sprite_pipeline/export_roles.py)")
    return pack


def frames(pack):
    return range(len(pack.skin_mats))


def place(mats, point):
    """Where skin matrices [.., 4, 4] put one rest-shape point."""
    m = np.asarray(mats, dtype=np.float64)
    return m[..., :3, :3] @ np.asarray(point, dtype=np.float64) + m[..., :3, 3]


def skinned(pack, mats):
    """Every vertex of `pack` in the pose `mats`, written out (weights x bone matrices), model space."""
    rest = np.hstack([np.asarray(pack.rest_pos, dtype=np.float64), np.ones((len(pack.rest_pos), 1))])
    joints, weights = np.asarray(pack.joints).astype(np.int64), np.asarray(pack.weights, dtype=np.float64)
    m = np.asarray(mats, dtype=np.float64)
    out = np.zeros((len(rest), 3))
    for k in range(joints.shape[1]):
        out += weights[:, k:k + 1] * np.einsum("vij,vj->vi", m[joints[:, k]], rest)[:, :3]
    return out


def test_no_broken_limb_is_the_stored_frame_and_a_broken_one_changes_no_other_bone(barb):
    stored = np.asarray(barb.skin_mats, dtype=np.float32)
    worst = 0.0
    for f in frames(barb):
        assert np.array_equal(hero_pose(barb, f).mats, stored[f])
        assert np.array_equal(hero_pose(barb, f, broken=()).mats, stored[f])
        for limb in LIMBS:
            pose = hero_pose(barb, f, broken=(limb,))
            assert pose.key == ("barb", f, None, (limb,))
            other = [b for b in range(stored.shape[1]) if b not in barb.roles.limb_bones(limb)]
            worst = max(worst, float(np.abs(pose.mats[other] - stored[f][other]).max()))
    assert worst == 0.0
    assert hero_pose(barb, 0, broken=("leg_l", "arm_r", "no_such_limb")).key[3] == ("arm_r", "leg_l")


def test_a_broken_arm_hangs_straight_down_from_its_shoulder_on_every_frame(barb):
    sk, roles = barb.skeleton, barb.roles
    stored = np.asarray(barb.skin_mats, dtype=np.float64)
    report = {}
    for arm in ARMS:
        first, hand = roles.first[arm], roles.hands[arm]
        parent = int(sk.parent[first])
        shoulder_rest, wrist_rest = sk.bind[first, :3, 3], sk.bind[hand, :3, 3]
        length = float(np.linalg.norm(wrist_rest - shoulder_rest))
        off = gap = stretch = bend = 0.0
        for f in frames(barb):
            mats = np.asarray(hero_pose(barb, f, broken=(arm,)).mats, dtype=np.float64)
            limb = mats[list(roles.limb_bones(arm))]
            bend = max(bend, float(np.abs(limb - limb[0]).max()))                 # one rigid piece
            turn = limb[0][:3, :3]
            assert abs(np.linalg.det(turn) - 1.0) < 1e-5 and np.abs(turn @ turn.T - np.eye(3)).max() < 1e-5
            shoulder, wrist = place(mats[first], shoulder_rest), place(mats[hand], wrist_rest)
            gap = max(gap, float(np.linalg.norm(shoulder - place(stored[f, parent], shoulder_rest))))
            off = max(off, float(np.linalg.norm((wrist - shoulder)[:2])))
            stretch = max(stretch, abs(float(np.linalg.norm(wrist - shoulder)) - length))
            assert wrist[2] < shoulder[2]
        report[arm] = (off / sk.height, gap / sk.height, stretch / sk.height)
        assert bend == 0.0
        assert off < 0.01 * sk.height            # the plan's bound; the branch held this on 2 frames of 285
        assert gap < 1e-5 * sk.height            # the shoulder stays on the collarbone
        assert stretch < 1e-5 * sk.height
    print("broken arm, 285 frames, share of his height: " + "; ".join(
        f"{arm} hand off the line under the shoulder {o:.1e}, shoulder off the collarbone {g:.1e}, "
        f"length change {s:.1e}" for arm, (o, g, s) in report.items()))


def test_a_broken_limb_is_its_rest_shape_under_its_parent_by_the_skeletons_parents(barb):
    """The same pose built the long way: each bone relative to its parent (skeleton.py), the limb's bones under
    its first set to their rest, back to skin matrices. A leg's first bone too (locked under the hip)."""
    sk, roles = barb.skeleton, barb.roles
    worst = 0.0
    for f in list(barb.ranges["move"])[:1] + list(range(*barb.ranges["move"])) + list(range(*barb.ranges["run"])):
        local = sk.to_local(barb.skin_mats[f])
        for limb in LIMBS:
            mats = hero_pose(barb, f, broken=(limb,)).mats
            got = sk.to_local(mats)
            bones = roles.limb_bones(limb)
            under = list(bones[1:]) + ([bones[0]] if limb in LEGS else [])
            worst = max(worst, float(np.abs(got[under] - sk.rest_local[under]).max()))
            want = local.copy()
            want[under] = sk.rest_local[under]
            if limb in ARMS:
                want[bones[0]] = got[bones[0]]                                # the hang itself: the test above
            worst = max(worst, float(np.abs(sk.from_local(want) - mats[:sk.count]).max()))
    print(f"broken limb against the parents-first build, walk and run frames: max difference {worst:.2e}")
    assert worst < 1e-5


def test_the_sword_and_the_gauntlet_hang_with_the_arm(barb):
    """Worn packs are drawn and hit with the body's pose, so they need no code of their own: every gauntlet
    vertex on the arm's bones is carried by the hanging arm as one rigid piece, and so is the sword, placed by
    its slot of the pose (the hand's matrix x the grip's socket)."""
    import grips
    if not (MESHES / SWORD / "shape.npz").is_file() or not (MESHES / GAUNTLET / "skin.npz").is_file():
        pytest.skip("the sword and the plate gauntlet are not installed")
    sk, roles = barb.skeleton, barb.roles
    sword, gauntlet = MeshBossPack.get(SWORD), MeshBossPack.get(GAUNTLET)
    grip = grips.grip_for(barb, SWORD)
    carrying = next(h for h in grip["hands"] if h["socket"] is not None)
    arm = roles.hand_limb(carrying["hand"])
    assert arm == "arm_r"
    shape = np.asarray(sword.rest_pos, dtype=np.float64)
    bones = set(roles.limb_bones(arm))
    first, hand = roles.first[arm], roles.hands[arm]
    finger_bones = [b for b in bones if b != hand and roles._under(sk, b, hand)]
    assert len(finger_bones) == 3
    worst, counted = 0.0, {}
    for f in range(0, len(barb.skin_mats), 7):
        pose = hero_pose(barb, f, grip, broken=(arm,))
        assert pose.key == ("barb", f, SWORD, (arm,))
        carried = np.asarray(pose.mats[first], dtype=np.float64)
        slot = np.asarray(pose.mats[pose.attach[SWORD]], dtype=np.float64)
        blade = shape @ slot[:3, :3].T + slot[:3, 3]
        rigid_slot = carried @ carrying["socket"]                       # the arm's one matrix x the socket
        worst = max(worst, float(np.abs(blade - (shape @ rigid_slot[:3, :3].T + rigid_slot[:3, 3])).max()))
        counted[sword.name] = (len(shape), len(shape))
        for pack in (gauntlet,):
            joints, weights = np.asarray(pack.joints), np.asarray(pack.weights)
            on_arm = np.all(np.isin(joints, list(bones)) | (weights <= 0), axis=1)
            closed = np.any(np.isin(joints, finger_bones) & (weights > 0), axis=1)
            rigid = on_arm & ~closed                                    # the closed fingers move on the hand
            counted[pack.name] = (int(rigid.sum()), len(joints))
            assert rigid.sum() > 0.5 * len(joints), pack.name
            posed = skinned(pack, pose.mats)[rigid]
            rest = np.asarray(pack.rest_pos, dtype=np.float64)[rigid]
            total = np.asarray(weights, dtype=np.float64)[rigid].sum(axis=1, keepdims=True)   # float16: 1 +- 4e-4
            worst = max(worst, float(np.abs(posed - total * (rest @ carried[:3, :3].T + carried[:3, 3])).max()))
        shoulder = place(pose.mats[first], sk.bind[first, :3, 3])
        assert blade[:, 2].max() < shoulder[2]                               # the whole sword is below the shoulder
    print(f"sword and gauntlet on the hanging arm against one rigid matrix: max difference {worst:.2e} "
          f"(vertices off the fingers: {counted})")
    assert worst < 1e-5


def test_the_hit_points_hang_with_the_arm(barb):
    """Hit = draw: the hit shape's points on the broken arm are where the pose puts the arm."""
    import mesh_points
    sk, roles = barb.skeleton, barb.roles
    cloud = mesh_points.cloud(barb)
    arm = "arm_r"
    bones = list(roles.limb_bones(arm))
    first = roles.first[arm]
    on_arm = np.all(np.isin(cloud.joints, bones) | (cloud.weights <= 0), axis=1)
    off_arm = ~np.any(np.isin(cloud.joints, bones) & (cloud.weights > 0), axis=1)
    assert on_arm.sum() > 50
    for f in (0, 23, 46, 120, 200):
        whole, hurt = hero_pose(barb, f), hero_pose(barb, f, broken=(arm,))
        a, b = cloud.posed(whole), cloud.posed(hurt)
        assert np.array_equal(a[off_arm], b[off_arm])
        shoulder = place(hurt.mats[first], sk.bind[first, :3, 3]) - cloud.pivot
        reach = np.linalg.norm(sk.bind[roles.hands[arm], :3, 3] - sk.bind[first, :3, 3])
        side = np.linalg.norm((b[on_arm] - shoulder)[:, :2], axis=1)
        assert side.max() < 0.45 * reach                    # a column under the shoulder, the arm's own thickness
        assert b[on_arm][:, 2].max() < shoulder[2] + 0.2 * reach


def test_the_depth_clear_box_holds_him_with_every_limb_broken(barb):
    sk = barb.skeleton
    inside = np.inf
    for f in [(lo + hi) // 2 for lo, hi in barb.ranges.values()]:
        pose = hero_pose(barb, f, broken=LIMBS)
        lo, hi = pose_box([barb], sk, pose)
        posed = skinned(barb, pose.mats)
        inside = min(inside, float((posed - lo).min()), float((hi - posed).min()))
    assert inside >= 0.0


def test_the_hero_makes_a_new_pose_when_a_limb_breaks_and_what_it_costs(barb):
    from player_mesh import PlayerMesh
    mesh = PlayerMesh("barb", 82)
    whole = mesh.pose()
    assert whole.key[3] == () and mesh.pose() is whole
    mesh.broken = ("leg_l", "arm_r")
    hurt = mesh.pose()
    assert hurt is not whole and hurt.key[3] == ("arm_r", "leg_l") and mesh.pose() is hurt
    assert mesh.clear_box() is not None
    mesh.broken = ()
    assert mesh.pose().key == whole.key

    def cost(broken):
        start = time.perf_counter()
        for f in frames(barb):
            hero_pose(barb, f, broken=broken)
        return 1000.0 * (time.perf_counter() - start) / len(barb.skin_mats)

    none, four = min(cost(()) for _ in range(3)), min(cost(LIMBS) for _ in range(3))
    print(f"one pose: {none:.3f} ms with no limb broken, {four:.3f} ms with four (once per frame he shows; the "
          f"branch's patch cost 1.16 ms more per drawn frame)")
    assert four - none < 1.0
