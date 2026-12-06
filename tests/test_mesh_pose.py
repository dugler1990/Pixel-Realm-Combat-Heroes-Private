"""mesh_pose.py: the hero's one pose per tick (docs/ARCHITECTURE_mesh_pose.md R4), and what reads it (the draw,
the hit points, the capsules), checked number against number with the maths the game used before the pose: each
pack's own stored frame, and for a held weapon a copy of every pack with the fingers closed on every frame
(written out here as `closed`). A held weapon is a rigid pack: the pose has one more slot for it, after his
bones (tests/test_attachments.py checks that slot). No GL."""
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
from mesh_pose import attach_slot, hero_pose  # noqa: E402
from player_mesh import PlayerMesh  # noqa: E402

WEAPONS = sorted("weapons/" + p.stem
                 for p in (REPO_ROOT / "Graphics" / "Meshes" / "barb" / "grips").glob("*.json"))
SAME = 1e-6          # the pose path against the old maths: the same numbers


def grip_of(name):
    """The barb's grip for the weapon pack `name` (grips.py)."""
    return grips.grip_for(MeshBossPack.get("barb"), name)


def bones(pose):
    """A pose's bone slots: without the slot of what he holds."""
    return pose.mats[:attach_slot(MeshBossPack.get("barb"))]


def held(pack, grip, body_mats):
    """A held weapon's matrices written out: [frames, slots + 1, 4, 4], its slot = the hand's matrix x the socket."""
    body = MeshBossPack.get("barb")
    carrying = next(h for h in grip["hands"] if h["socket"] is not None)
    hand = np.asarray(body_mats[:, body.bone_names.index(carrying["hand"])], dtype=np.float64)
    out = np.zeros((len(body_mats), attach_slot(body) + 1, 4, 4), dtype=np.float32)
    out[:, attach_slot(body)] = (hand @ carrying["socket"]).astype(np.float32)
    return out


def closed(pack, grip):
    """The old grip copy, written out: every stored frame of `pack` with each finger bone's matrix set to the
    hand's times the grip's closed matrix. [frames, bone slots, 4, 4] float32."""
    mats = np.array(pack.skin_mats, dtype=np.float32, copy=True)
    index = {n: i for i, n in enumerate(pack.bone_names)}
    for h in grip["hands"]:
        if h["hand"] not in index:
            continue
        hand = mats[:, index[h["hand"]]]
        for bone, fist in h["fingers"].items():
            if bone in index:
                mats[:, index[bone]] = hand @ np.asarray(fist, dtype=np.float32)
    return mats


def test_without_a_weapon_the_pose_is_the_packs_frame():
    body = MeshBossPack.get("barb")
    stored = np.asarray(body.skin_mats, dtype=np.float32)
    for frame in range(len(stored)):
        pose = hero_pose(body, frame)
        assert np.array_equal(pose.mats, stored[frame])
        assert pose.key == ("barb", frame, None, ())


def test_with_each_weapon_the_pose_is_the_closed_copys_frame():
    if not WEAPONS:
        pytest.skip("no barb weapon with a grip installed")
    body = MeshBossPack.get("barb")
    worst = 0.0
    for name in WEAPONS:
        grip = grip_of(name)
        today = closed(body, grip)
        assert not np.array_equal(today, np.asarray(body.skin_mats, dtype=np.float32)), name   # the grip closes a hand
        for frame in range(len(today)):
            pose = hero_pose(body, frame, grip)
            worst = max(worst, float(np.abs(bones(pose) - today[frame]).max()))
            assert pose.key == ("barb", frame, name, ())
    print(f"pose against closed copies, {len(WEAPONS)} weapons x {len(today)} frames: max difference {worst:.2e}")
    assert worst <= SAME


def test_the_pose_is_a_copy_of_the_packs_frame():
    if not WEAPONS:
        pytest.skip("no barb weapon with a grip installed")
    body = MeshBossPack.get("barb")
    grip = grip_of(WEAPONS[0])
    before = np.array(body.skin_mats[3], dtype=np.float32)
    pose = hero_pose(body, 3, grip)
    pose.mats[:] = 0.0
    assert np.array_equal(np.asarray(body.skin_mats[3], dtype=np.float32), before)


def test_the_mesh_players_pose_is_the_closed_copys_frame_and_is_kept_per_frame():
    if not WEAPONS:
        pytest.skip("no barb weapon with a grip installed")
    mesh = PlayerMesh("barb", 56)
    body = mesh.skin.pack
    bare = mesh.pose()
    assert np.array_equal(bare.mats, np.asarray(body.skin_mats[mesh.skin.frame_index], dtype=np.float32))
    assert mesh.pose() is bare                                     # the same tick: made once
    mesh.set_pieces([WEAPONS[0]])
    assert mesh.skin.pack is body                                  # no copy of the body for the weapon
    assert mesh.pieces[WEAPONS[0]].pack is MeshBossPack.get(WEAPONS[0])
    held = mesh.pose()
    assert held is not bare and held.key[2] == WEAPONS[0]
    copy = closed(body, grip_of(WEAPONS[0]))
    for clip in body.ranges:
        mesh.skin.set_action(clip)
        for step in (0, 1, 5):
            mesh.skin.frame = float(step)
            assert np.abs(bones(mesh.pose()) - copy[mesh.skin.frame_index]).max() <= SAME
    mesh.set_pieces([])
    assert mesh.pose().key[2] is None


def test_a_piece_without_the_bodys_stamp_is_not_worn(tmp_path, monkeypatch, caplog):
    """A piece is posed with the body's bones: one that is not proven to be on them (pack.json "skeleton") is
    left off, with one warning."""
    import json
    import shutil
    src = REPO_ROOT / "Graphics" / "Meshes" / "barb_loincloth" / "loincloth"
    if not (src / "skin.npz").is_file():
        pytest.skip("barb_loincloth not installed")
    for name, stamp in (("unstamped", None), ("other_rig", "000000000000")):
        shutil.copytree(src, tmp_path / name)
        meta = json.loads((tmp_path / name / "pack.json").read_text(encoding="utf-8"))
        meta.pop("skeleton")
        if stamp:
            meta["skeleton"] = stamp
        (tmp_path / name / "pack.json").write_text(json.dumps(meta), encoding="utf-8")
    names = [str(tmp_path / "unstamped"), str(tmp_path / "other_rig"), "barb_loincloth/loincloth"]   # a full path is a pack name
    mesh = PlayerMesh("barb", 56)
    try:
        with caplog.at_level("WARNING"):
            mesh.set_pieces(names)
            mesh.set_pieces(names)
    finally:
        for name in names[:2]:
            MeshBossPack._cache.pop(name, None)
    assert list(mesh.pieces) == ["barb_loincloth/loincloth"]
    assert sum("unstamped" in r.getMessage() for r in caplog.records) == 1
    assert sum("other_rig" in r.getMessage() for r in caplog.records) == 1


def _stub_gl(monkeypatch):
    """A GPUBackend whose GL calls are recorded, not made: (backend, calls)."""
    import itertools
    import render_backend
    if pygame.display.get_surface() is None:          # another test file closed the window; textures load through it
        pygame.display.set_mode((64, 64))
    calls, ids = [], itertools.count(1)

    def stub(name):
        def call(*args, **kwargs):
            calls.append((name, args))
            if name.startswith("glGen"):
                return next(ids)
            return args[1] if name == "glGetUniformLocation" else None     # a uniform's "location" is its name
        return call

    for name in dir(render_backend):
        if name.startswith("gl") and callable(getattr(render_backend, name)):
            monkeypatch.setattr(render_backend, name, stub(name))
    monkeypatch.setattr(render_backend, "compileProgram", lambda *a, **k: 1)
    monkeypatch.setattr(render_backend, "compileShader", lambda *a, **k: 1)
    backend = render_backend.GPUBackend.__new__(render_backend.GPUBackend)
    backend._width, backend._height = 640, 480
    backend._printing = backend._print_shader = backend._mesh_skin_shader = None
    backend._flush_batch = lambda: None
    backend.shutdown = lambda: None
    return backend, calls


def test_a_dressed_armed_hero_draws_from_one_pose_row_and_uploads_no_stored_frames(monkeypatch):
    """Bone textures made for a barb in full plate holding a weapon: one row holding his pose, filled once per
    pose. No pack's stored frames go to the GPU (a boss, drawn by frame, still uploads its own)."""
    import render_backend
    plate = sorted("barb_fullplate/" + p.parent.name
                   for p in (REPO_ROOT / "Graphics" / "Meshes" / "barb_fullplate").glob("*/skin.npz"))
    if not WEAPONS or not plate:
        pytest.skip("barb_fullplate and a barb weapon are not installed")
    backend, calls = _stub_gl(monkeypatch)
    mesh = PlayerMesh("barb", 56)
    mesh.set_pieces(plate + [WEAPONS[0]])
    assert len(mesh.pieces) == len(plate) + 1

    def bone_textures():
        return [(a[3], a[4]) for n, a in calls if n == "glTexImage2D" and a[2] == render_backend.GL_RGBA32F]

    def fills():
        return [a for n, a in calls if n == "glTexSubImage2D"]

    bone_slots = len(mesh.skin.pack.bone_names)
    slots = bone_slots + 1                                              # his bones, then the weapon's slot
    assert mesh.draw(backend, (320, 400)) and mesh.draw(backend, (320, 400))
    draws = sum(n == "glDrawElements" for n, _ in calls)
    assert draws == 2 * (len(plate) + 2)                                # body + pieces + weapon, twice
    assert bone_textures() == [(slots * 4, 1)]                          # the pose row, nothing else
    assert len(fills()) == 1                                            # one pose: one upload for all of it
    sent = np.asarray(fills()[0][-1]).reshape(slots, 4, 4)
    assert np.array_equal(np.transpose(sent, (0, 2, 1)), mesh.pose().mats)   # columns of his pose's matrices
    assert {a[1] for n, a in calls if n == "glUniform1i" and a[0] == "u_frame"} == {0}     # row 0, never a frame

    mesh.skin.set_action("move")
    mesh.skin.frame = 5.0
    assert mesh.draw(backend, (320, 400))
    assert len(fills()) == 2 and bone_textures() == [(slots * 4, 1)]    # a new pose: the row filled again

    body = mesh.skin.pack
    assert backend.draw_mesh_boss(body, 7, (320, 400), 0.0, 100.0, 45.0, (0, 0, 1), 0.3)   # by frame, as a boss
    assert bone_textures() == [(slots * 4, 1), (bone_slots * 4, len(body.skin_mats))]
    assert [a[1] for n, a in calls if n == "glUniform1i"][-4:] == [7, 0, 0, 1]     # frame 7, slot 0, two texture units


# --- what reads the pose: hit points and capsules (step 2.4) -----------------------------------------------

def _stored(pack):
    """(rest_pos, joints, weights) as the pack's file holds them; a rigid pack hangs off the weapon's slot."""
    if pack.rigid:
        z = np.load(os.path.join(pack.root, "shape.npz"))
        joints = np.zeros((len(z["pos"]), 4), dtype=np.int64)
        joints[:, 0] = attach_slot(MeshBossPack.get("barb"))
        weights = np.zeros((len(z["pos"]), 4))
        weights[:, 0] = 1.0
        return np.asarray(z["pos"], dtype=np.float64), joints, weights
    z = np.load(os.path.join(pack.root, "skin.npz"))
    return (np.asarray(z["rest_pos"], dtype=np.float64), np.asarray(z["joints"]).astype(np.int64),
            np.asarray(z["weights"], dtype=np.float64))


def _old_part(cloud_part, pack, keep):
    """A cloud part's points as the pack stores them: (rest [n, 4], joints [n, 4], weights [n, 4]) float64."""
    rest, joints, weights = _stored(pack)
    vertex = cloud_part.vertex[keep]
    return np.hstack([rest[vertex], np.ones((len(vertex), 1))]), joints[vertex], weights[vertex]


def _old_points(part, mats, pivot):
    """Linear blend skinning of one pack's points with its own matrices, written out (float64)."""
    rest, joints, weights = part
    m = np.asarray(mats, dtype=np.float64)
    posed = sum(weights[:, k:k + 1] * np.einsum("vij,vj->vi", m[joints[:, k]], rest)[:, :3] for k in range(4))
    return posed - np.asarray(pivot, dtype=np.float64)


def test_hit_points_of_body_plate_and_sword_are_the_old_per_pack_maths_on_every_frame():
    """Before the pose each pack was posed with its own stored copy of the motion (the body's and the armour's
    with the fingers closed), stacked; the weapon is its shape placed by the hand's matrix x the socket, written
    out in `held`. Now all of them read the hero's one pose."""
    import mesh_points
    plate = sorted("barb_fullplate/" + p.parent.name
                   for p in (REPO_ROOT / "Graphics" / "Meshes" / "barb_fullplate").glob("*/skin.npz"))
    if not WEAPONS or not plate:
        pytest.skip("barb_fullplate and a barb weapon are not installed")
    body = MeshBossPack.get("barb")
    weapon = MeshBossPack.get(WEAPONS[0])
    worn = [(n, MeshBossPack.get(n)) for n in plate] + [(WEAPONS[0], weapon)]
    packs = [body] + [pack for _, pack in worn]
    cloud = mesh_points.worn_cloud(body, worn)
    clouds = [mesh_points.cloud(body)] + [mesh_points.piece_cloud(pack, body) for _, pack in worn]
    keeps = [mesh_points._shown_points(clouds[0], body, packs[1:])] + [slice(None)] * len(worn)
    parts = [_old_part(c, pack, keep) for c, pack, keep in zip(clouds, packs, keeps)]
    grip = grip_of(WEAPONS[0])
    fist = closed(body, grip)
    old_mats = [closed(pack, grip) for pack in packs[:-1]] + [held(weapon, grip, fist)]
    # the old maths exists where every piece stores its own copy of the motion: the pack's first clips. Clips
    # added to the body later (add_clip_frames.py) are in no piece, and are posed by the body's pose alone.
    frames = min(len(pack.skin_mats) for pack in packs[:-1])
    assert frames >= 285
    worst = 0.0
    for frame in range(frames):
        old = np.concatenate([_old_points(part, mats[frame], body.pivot) for part, mats in zip(parts, old_mats)])
        new = cloud.posed(hero_pose(body, frame, grip))
        assert new.shape == old.shape
        worst = max(worst, float(np.abs(new - old).max()))
    print(f"hit points, body + {len(plate)} plate pieces + weapon, {cloud.count} points x {frames} frames: "
          f"max difference {worst:.2e} of a body {body.height_units:.3f} tall")
    assert worst <= SAME


def test_capsule_ends_with_the_pose_are_the_closed_copys_on_every_frame():
    from mesh_boss import _pose_capsule_ends, build_body_mask
    if not WEAPONS:
        pytest.skip("no barb weapon with a grip installed")
    body = MeshBossPack.get("barb")
    grip = grip_of(WEAPONS[0])
    old = closed(body, grip)
    worst = 0.0
    for frame in range(len(old)):
        pose = hero_pose(body, frame, grip)
        worst = max(worst, float(np.abs(_pose_capsule_ends(body, pose.mats) - _pose_capsule_ends(body, old[frame])).max()))
    print(f"capsule ends, {len(body.capsules)} capsules x {len(old)} frames: max difference {worst:.2e}")
    assert worst <= SAME
    bare, held = hero_pose(body, 60), hero_pose(body, 60, grip)
    by_frame = build_body_mask(body, 60, 90.0, 100.0)
    assert build_body_mask(body, 60, 90.0, 100.0, pose=bare)[1:] == by_frame[1:]          # a boss's path, a hero's
    assert build_body_mask(body, 60, 90.0, 100.0, pose=held) is build_body_mask(body, 60, 90.0, 100.0, pose=held)


def test_a_held_weapon_is_in_the_swing_cloud_and_every_part_reads_the_one_pose(monkeypatch):
    """What Player.swing_shape and hit_outline are made from: the cloud with the weapon reaches further than the
    one without (the blade), and both are posed with the same pose object, nothing else."""
    import mesh_points
    if not WEAPONS:
        pytest.skip("no barb weapon with a grip installed")
    mesh = PlayerMesh("barb", 56)
    mesh.set_pieces([WEAPONS[0]])
    pose = mesh.pose()
    asked = []
    real = mesh_points.PointCloud.posed
    monkeypatch.setattr(mesh_points.PointCloud, "posed", lambda self, p: (asked.append(p), real(self, p))[1])
    body = mesh.skin.pack
    scale = 100.0 / body.height_units
    hurt = mesh_points.worn_cloud(body, [])
    swing = mesh_points.worn_cloud(body, [(WEAPONS[0], mesh.pieces[WEAPONS[0]].pack)])
    with_blade = swing.outline(pose, mesh.yaw_deg(), scale).mask.count()
    without = hurt.outline(pose, mesh.yaw_deg(), scale).mask.count()
    assert with_blade > without
    assert asked and all(p is pose for p in asked)


# --- where he stands: the skeleton's origin (step 2.5, R8) -------------------------------------------------

def test_a_pack_with_a_skeleton_stands_on_its_origin_and_the_root_is_over_it():
    """The pack stores the middle of everything its clips reach as its pivot: the barb stood and turned beside
    his spot. With a skeleton the pack's pivot is the skeleton's origin, the floor under the root bone at rest."""
    body = MeshBossPack.get("barb")
    sk = body.skeleton
    assert np.allclose(body.pivot, sk.origin, atol=1e-6)
    assert not np.allclose(body.stored_pivot, body.pivot, atol=1e-3)
    root = (np.asarray(body.skin_mats, dtype=np.float64)[:, sk.root] @ sk.bind[sk.root])[:, :3, 3]
    for clip in ("idle", "move", "run", "jump"):
        first = root[body.ranges[clip][0]]
        now = np.linalg.norm(first[:2] - body.pivot[:2]) / sk.height
        before = np.linalg.norm(first[:2] - body.stored_pivot[:2]) / sk.height
        print(f"{clip}: root off his spot on the first frame, share of his height: {100 * now:.2f} % (stored pivot {100 * before:.1f} %)")
        assert now < 0.005 and before > 0.10
    demon = MeshBossPack.get("demon")                               # no skeleton file: placed as stored
    assert demon.skeleton is None and np.array_equal(demon.pivot, demon.stored_pivot)


def test_the_draw_the_hit_points_and_the_capsules_are_placed_by_the_same_point(monkeypatch):
    import mesh_points
    from mesh_boss import projected_capsules, model_to_ground, ground_to_screen, _pose_capsule_ends
    plate = sorted("barb_fullplate/" + p.parent.name
                   for p in (REPO_ROOT / "Graphics" / "Meshes" / "barb_fullplate").glob("*/skin.npz"))
    if not WEAPONS or not plate:
        pytest.skip("barb_fullplate and a barb weapon are not installed")
    backend, calls = _stub_gl(monkeypatch)
    mesh = PlayerMesh("barb", 56)
    mesh.set_pieces(plate + [WEAPONS[0]])
    body = mesh.skin.pack
    want = tuple(float(v) for v in body.pivot)
    assert mesh.draw(backend, (320, 400))
    drawn_about = [a[1:] for n, a in calls if n == "glUniform3f" and a[0] == "u_pivot"]
    assert len(drawn_about) == len(plate) + 2 and set(drawn_about) == {want}          # body, pieces, weapon
    cloud = mesh_points.worn_cloud(body, [(n, piece.pack) for n, piece in mesh.pieces.items()])
    assert np.allclose(cloud.pivot, want) and np.allclose(mesh_points.cloud(body).pivot, want)
    pose = mesh.pose()
    xy = projected_capsules(body, 0, 30, 50.0, pose=pose)[0]
    by_hand = ground_to_screen(model_to_ground(_pose_capsule_ends(body, pose.mats), body.pivot, 30, 50.0), 45.0)
    assert np.allclose(xy, by_hand)


def test_the_depth_clear_box_holds_every_vertex_of_what_he_wears_in_his_pose():
    """mesh_pose.pose_box: from the posed bones, not from the pack's stored box, so it holds for any pose."""
    from mesh_pose import pose_box
    plate = sorted("barb_fullplate/" + p.parent.name
                   for p in (REPO_ROOT / "Graphics" / "Meshes" / "barb_fullplate").glob("*/skin.npz"))
    if not WEAPONS or not plate:
        pytest.skip("barb_fullplate and a barb weapon are not installed")
    body = MeshBossPack.get("barb")
    sk = body.skeleton

    def part(pack):
        rest, joints, weights = _stored(pack)
        return np.hstack([rest, np.ones((len(rest), 1))]), joints, weights

    def room(pack, vertices, pose):
        """How far inside its own pack's box the nearest vertex is (the box of several packs holds each one's)."""
        lo, hi = pose_box([pack], sk, pose)
        posed = _old_points(vertices, pose.mats, np.zeros(3))
        return min(float((posed - lo).min()), float((hi - posed).min()))

    worn = [(pack, part(pack)) for pack in [body] + [MeshBossPack.get(n) for n in plate]]
    in_hand = [(pack, part(pack)) for pack in (MeshBossPack.get(n) for n in WEAPONS)]
    first = grip_of(WEAPONS[0])
    frames = [(lo + hi) // 2 for lo, hi in body.ranges.values()]              # the middle of each clip
    inside = min(room(pack, vertices, hero_pose(body, frame, first))                 # body and plate, a hand closed
                 for frame in frames for pack, vertices in worn)
    inside = min([inside] + [room(pack, vertices, hero_pose(body, frame, grip_of(pack.name)))   # each weapon in its own grip
                             for frame in frames for pack, vertices in in_hand])
    lo, hi = pose_box([p for p, _ in worn] + [in_hand[0][0]], sk, hero_pose(body, 60, first))
    each = [pose_box([p], sk, hero_pose(body, 60, first)) for p, _ in worn + in_hand[:1]]
    assert np.allclose(lo, np.min([e[0] for e in each], axis=0)) and np.allclose(hi, np.max([e[1] for e in each], axis=0))
    print(f"pose box, body + {len(plate)} plate pieces + each of {len(WEAPONS)} weapons, {len(frames)} frames: "
          f"the vertex nearest a wall is {inside:.4f} inside (body {sk.height:.3f} tall)")
    assert inside >= 0.0
    mesh = PlayerMesh("barb", 56)
    mesh.set_pieces(plate + [WEAPONS[0]])
    box = mesh.clear_box()
    assert mesh.clear_box() is box                                  # kept for the pose
    bare = PlayerMesh("barb", 56).clear_box()
    assert (box[1] - box[0]).prod() > (bare[1] - bare[0]).prod()   # the weapon and plate reach further
