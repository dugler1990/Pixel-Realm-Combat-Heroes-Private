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


def test_the_mesh_players_pose_is_the_gripped_copys_frame_and_is_kept_per_frame():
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
    copy = np.asarray(body.gripped(MeshBossPack.get(WEAPONS[0]).grip).skin_mats, dtype=np.float32)
    for clip in body.ranges:
        mesh.skin.set_action(clip)
        for step in (0, 1, 5):
            mesh.skin.frame = float(step)
            assert np.abs(mesh.pose().mats - copy[mesh.skin.frame_index]).max() <= SAME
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
    calls, ids = [], itertools.count(1)

    def stub(name):
        def call(*args, **kwargs):
            calls.append((name, args))
            if name.startswith("glGen"):
                return next(ids)
            return 1 if name == "glGetUniformLocation" else None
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

    slots = len(mesh.skin.pack.bone_names)
    assert mesh.draw(backend, (320, 400)) and mesh.draw(backend, (320, 400))
    draws = sum(n == "glDrawElements" for n, _ in calls)
    assert draws == 2 * (len(plate) + 2)                                # body + pieces + weapon, twice
    assert bone_textures() == [(slots * 4, 1)]                          # the pose row, nothing else
    assert len(fills()) == 1                                            # one pose: one upload for all of it
    sent = np.asarray(fills()[0][-1]).reshape(slots, 4, 4)
    assert np.array_equal(np.transpose(sent, (0, 2, 1)), mesh.pose().mats)   # columns of his pose's matrices
    frame_uniforms = [a[1] for n, a in calls if n == "glUniform1i"]
    assert set(frame_uniforms) <= {0, 1}                                # texture units and row 0, never a frame

    mesh.skin.set_action("move")
    mesh.skin.frame = 5.0
    assert mesh.draw(backend, (320, 400))
    assert len(fills()) == 2 and bone_textures() == [(slots * 4, 1)]    # a new pose: the row filled again

    body = mesh.skin.pack
    assert backend.draw_mesh_boss(body, 7, (320, 400), 0.0, 100.0, 45.0, (0, 0, 1), 0.3)   # by frame, as a boss
    assert bone_textures() == [(slots * 4, 1), (slots * 4, len(body.skin_mats))]
    assert [a[1] for n, a in calls if n == "glUniform1i"][-3:].count(7) == 1
