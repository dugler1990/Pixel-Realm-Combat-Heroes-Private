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
from mesh_pose import attach_slot, hero_pose, pose_box  # noqa: E402
from player_mesh import PlayerMesh  # noqa: E402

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


# --- the pose places it (4.2) ------------------------------------------------------------------------------

@pytest.mark.parametrize("weapon", WEAPONS)
def test_the_pose_has_one_slot_for_the_weapon_the_hand_x_the_socket(barb, weapon):
    name = f"weapons/{weapon}"
    grip = grips.grip_for(barb, name)
    hand = socket_of(grip)
    bone = barb.bone_names.index(hand["hand"])
    slots = len(barb.bone_names)
    assert attach_slot(barb) == slots
    for frame in range(len(barb.skin_mats)):
        bare, pose = hero_pose(barb, frame), hero_pose(barb, frame, grip)
        assert bare.attach == {} and bare.mats.shape == (slots, 4, 4)
        assert pose.attach == {name: slots} and pose.mats.shape == (slots + 1, 4, 4) and pose.mats.dtype == np.float32
        assert pose.key == ("barb", frame, name, ())
        placed = (np.asarray(pose.mats[bone], dtype=np.float64) @ hand["socket"]).astype(np.float32)
        assert np.array_equal(pose.mats[slots], placed)
        fingers = [barb.bone_names.index(b) for b in hand["fingers"]]
        rest = [b for b in range(slots) if b not in fingers]
        assert np.array_equal(pose.mats[rest], bare.mats[rest])              # only his fingers close


def test_a_broken_sword_arm_keeps_the_sword_in_its_hand(barb):
    grip = grips.grip_for(barb, "weapons/sword")
    hand = socket_of(grip)
    bone, slot = barb.bone_names.index(hand["hand"]), attach_slot(barb)
    shoulder = barb.skeleton.bind[barb.roles.first["arm_r"], :3, 3]
    for frame in range(len(barb.skin_mats)):
        whole, hung = hero_pose(barb, frame, grip), hero_pose(barb, frame, grip, ("arm_r",))
        assert hung.key == ("barb", frame, "weapons/sword", ("arm_r",))
        placed = (np.asarray(hung.mats[bone], dtype=np.float64) @ hand["socket"]).astype(np.float32)
        assert np.array_equal(hung.mats[slot], placed)
        # the grip point hangs under his shoulder, within a hand of the line
        top = hung.mats[barb.roles.first["arm_r"], :3, :3] @ shoulder + hung.mats[barb.roles.first["arm_r"], :3, 3]
        point = hung.mats[slot, :3, 3]
        assert np.linalg.norm((point - top)[:2]) < 0.12 * barb.skeleton.height and point[2] < top[2]
        assert whole.attach == hung.attach


def test_a_grips_size_scales_the_weapon_about_the_grip_point(barb):
    grip = grips.grip_for(barb, "weapons/sword")
    pack = MeshBossPack.get("weapons/sword")
    slot = attach_slot(barb)
    one, two = hero_pose(barb, 60, grip), hero_pose(barb, 60, dict(grip, size=2.0))
    assert np.array_equal(two.mats[:slot], one.mats[:slot]) and np.array_equal(two.mats[slot, :3, 3], one.mats[slot, :3, 3])
    assert np.allclose(two.mats[slot, :3, :3], 2.0 * one.mats[slot, :3, :3])
    lo1, hi1 = pose_box([pack], barb.skeleton, one)
    lo2, hi2 = pose_box([pack], barb.skeleton, two)
    assert np.all(hi2 - lo2 > 1.9 * (hi1 - lo1))


@pytest.mark.parametrize("weapon", WEAPONS)
def test_the_depth_clear_box_holds_every_vertex_of_the_weapon_in_his_pose(barb, weapon):
    name = f"weapons/{weapon}"
    grip, pack = grips.grip_for(barb, name), MeshBossPack.get(name)
    shape = np.asarray(pack.rest_pos, dtype=np.float64)
    inside = np.inf
    for frame in range(0, len(barb.skin_mats), 3):
        for broken in ((), ("arm_r",)):
            pose = hero_pose(barb, frame, grip, broken)
            lo, hi = pose_box([pack], barb.skeleton, pose)
            m = np.asarray(pose.mats[pose.attach[name]], dtype=np.float64)
            posed = shape @ m[:3, :3].T + m[:3, 3]
            inside = min(inside, float((posed - lo).min()), float((hi - posed).min()))
    assert inside >= -1e-6
    assert pose_box([pack], barb.skeleton, hero_pose(barb, 0))[0][0] == np.inf        # not held: no box


def test_the_hero_holds_a_rigid_weapon_with_his_grip_and_not_without_one(barb, monkeypatch, caplog):
    mesh = PlayerMesh("barb", 56)
    mesh.set_pieces(["barb_fullplate/gauntlet_r", "weapons/sword"])
    assert list(mesh.pieces) == ["barb_fullplate/gauntlet_r", "weapons/sword"]
    assert mesh.grip()["id"] == "weapons/sword" and mesh.weapon_arm() == "arm_r"
    pose = mesh.pose()
    assert pose.key[2] == "weapons/sword" and pose.attach == {"weapons/sword": attach_slot(barb)}
    assert mesh.pose() is pose
    lo, hi = mesh.clear_box()
    bare = PlayerMesh("barb", 56)
    assert np.all(lo <= bare.clear_box()[0]) and np.all(hi >= bare.clear_box()[1]) and np.any(hi - lo > np.subtract(*bare.clear_box()[::-1]))
    mesh.set_pieces([])
    assert mesh.grip() is None and mesh.weapon_arm() is None and mesh.pose().attach == {}

    monkeypatch.setattr(grips, "grip_for", lambda body, weapon: None)       # a body with no grip file for it
    other = PlayerMesh("barb", 56)
    with caplog.at_level("WARNING"):
        other.set_pieces(["weapons/club"])
    assert other.pieces == {} and "has no grip for it" in caplog.text


def test_weapon_hit_points_are_the_shape_placed_by_the_slot_on_every_frame(barb):
    """The cloud Player.swing_shape reads: body + plate + the weapon, one pose. The weapon's points are its
    shape's vertices placed by the pose's slot, about the body's pivot."""
    import mesh_points
    plate = sorted("barb_fullplate/" + p.parent.name for p in (MESHES / "barb_fullplate").glob("*/skin.npz"))
    worn = [(n, MeshBossPack.get(n)) for n in plate]
    worst = 0.0
    for weapon in WEAPONS:
        name = f"weapons/{weapon}"
        pack, grip = MeshBossPack.get(name), grips.grip_for(barb, name)
        cloud = mesh_points.worn_cloud(barb, worn + [(name, pack)])
        part = mesh_points.piece_cloud(pack, barb)
        mine = cloud.source == len(worn) + 1
        assert mine.sum() == part.count > 20 and cloud.names[-1] == name
        assert (cloud.owner[mine] == attach_slot(barb)).all() and (cloud.joints[mine][:, 0] == attach_slot(barb)).all()
        shape = np.asarray(pack.rest_pos, dtype=np.float64)[part.vertex]
        for frame in range(len(barb.skin_mats)):
            pose = hero_pose(barb, frame, grip)
            m = np.asarray(pose.mats[pose.attach[name]], dtype=np.float64)
            by_hand = shape @ m[:3, :3].T + m[:3, 3] - np.asarray(barb.pivot, dtype=np.float64)
            worst = max(worst, float(np.abs(cloud.posed(pose)[mine] - by_hand).max()))
    print(f"\nweapon hit points, {len(WEAPONS)} weapons x {len(barb.skin_mats)} frames: worst {worst:.2e}")
    assert worst < 1e-6


def test_the_draw_gives_the_weapon_its_slot_and_everything_shares_the_one_pose_row(barb, monkeypatch):
    """Body, a plate piece and the weapon: three draws from one row holding his pose, bones then the weapon's
    slot; the weapon's draw says which slot, the others say 0. The same in the footprint (print) pass."""
    import render_backend
    from test_mesh_pose import _stub_gl
    backend, calls = _stub_gl(monkeypatch)
    mesh = PlayerMesh("barb", 56)
    mesh.set_pieces(["barb_fullplate/gauntlet_r", "weapons/sword"])
    slot = attach_slot(barb)

    def slots_drawn():
        """Per draw, the slot uniform set before it."""
        out, last = [], None
        for n, a in calls:
            if n == "glUniform1i" and a[0] == "u_slot":
                last = a[1]
            elif n == "glDrawElements":
                out.append(last)
        return out

    assert mesh.draw(backend, (320, 400))
    assert slots_drawn() == [0, 0, slot]
    rows = [(a[3], a[4]) for n, a in calls if n == "glTexImage2D" and a[2] == render_backend.GL_RGBA32F]
    assert rows == [((slot + 1) * 4, 1)]
    fills = [a for n, a in calls if n == "glTexSubImage2D"]
    assert len(fills) == 1
    sent = np.asarray(fills[0][-1]).reshape(slot + 1, 4, 4)
    assert np.array_equal(np.transpose(sent, (0, 2, 1)), mesh.pose().mats)

    del calls[:]
    backend._printing = {"w": 64, "h": 64}
    backend._print_press = (1.0, 1.0, 1.0)
    assert mesh.draw(backend, (10, 10))
    assert slots_drawn() == [0, 0, slot]
    assert not [n for n, _ in calls if n in ("glTexImage2D", "glTexSubImage2D")]      # the same row, already filled


# --- against the packs skinned to his hand (removed with them in 4.3) ----------------------------------------

def test_the_pose_and_the_hit_points_with_the_new_weapon_are_todays_on_every_frame(barb):
    """Today: the weapon is a skinned pack on bone_16 and the pose has his bones only. Bones equal; a weapon
    point is the same vertex placed the same (the two clouds pick their own points, so by vertex)."""
    import mesh_points
    if not (MESHES / OLD).is_dir():
        pytest.skip(f"{OLD} is gone")
    slots = len(barb.bone_names)
    worst_bone = worst_point = 0.0
    for weapon in WEAPONS:
        old, new = MeshBossPack.get(f"{OLD}/{weapon}"), MeshBossPack.get(f"weapons/{weapon}")
        grip = grips.grip_for(barb, new.name)
        part = mesh_points.piece_cloud(new, barb)
        was = np.asarray(old.rest_pos, dtype=np.float64)[part.vertex]
        hand = old.bone_names.index(socket_of(grip)["hand"])
        for frame in range(len(barb.skin_mats)):
            before, pose = hero_pose(barb, frame, old.grip), hero_pose(barb, frame, grip)
            assert before.mats.shape == (slots, 4, 4)
            worst_bone = max(worst_bone, float(np.abs(pose.mats[:slots] - before.mats).max()))
            m = np.asarray(before.mats[hand], dtype=np.float64)
            today = was @ m[:3, :3].T + m[:3, 3] - np.asarray(barb.pivot, dtype=np.float64)
            worst_point = max(worst_point, float(np.abs(part.posed(pose) - today).max()))
    print(f"\n{len(WEAPONS)} weapons x {len(barb.skin_mats)} frames: bones {worst_bone:.2e}, weapon hit points {worst_point:.2e}")
    assert worst_bone == 0.0 and worst_point < 1e-6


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
