"""tools/boss_sprite_pipeline/weapon_attach.py: a weapon skinned to a hand + its grip run -> the rigid shape in
grip space and the holder's grip file. A made-up weapon on the real barb's files; numpy only."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.boss_sprite_pipeline import weapon_attach as wa  # noqa: E402

BARB = REPO_ROOT / "Graphics" / "Meshes" / "barb"
HAND, FINGER = "bone_16", "bone_17"


def turn_about(axis, deg):
    axis = np.asarray(axis, dtype=np.float64) / np.linalg.norm(axis)
    k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    a = np.radians(deg)
    return np.eye(3) + np.sin(a) * k + (1 - np.cos(a)) * (k @ k)


def a_run(size=0.45):
    """A grip run's grip.json: the model placed in the hand, turned, at `size`."""
    placed = np.eye(4)
    placed[:3, :3] = turn_about((1.0, 2.0, 0.5), 70.0) * size
    placed[:3, 3] = (-0.31, 0.02, 0.11)
    return {"matrix_world_rest": placed.tolist(), "grip_point_model": [0.01, -0.02, -0.38], "hand_bone": HAND,
            "handle_radius": 0.007}


def a_skinned_pack(root, run, bone=HAND, weight=1.0):
    """A pack as export_mesh_runtime.py --skin writes it: a stick along the model's +Z, skinned to `bone`."""
    names = json.loads((BARB / "skeleton.json").read_text(encoding="utf-8"))["bones"]
    names = [b["name"] for b in names] + ["__identity__"]
    model = np.array([[0.0, 0.0, z] for z in np.linspace(-0.5, 0.5, 11)] + [[0.03, 0.0, 0.0], [0.0, 0.03, 0.0]])
    placed = np.array(run["matrix_world_rest"])
    rest = model @ placed[:3, :3].T + placed[:3, 3]
    normals = np.tile(placed[:3, :3] @ (1.0, 0.0, 0.0), (len(model), 1))
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    joints = np.zeros((len(model), 4), np.uint16)
    joints[:, 0], joints[:, 1] = names.index(bone), names.index(FINGER)
    weights = np.zeros((len(model), 4), np.float16)
    weights[:, 0], weights[:, 1] = weight, 1.0 - weight
    root.mkdir(parents=True)
    np.savez(root / "skin.npz", rest_pos=rest.astype(np.float32), rest_nrm=np.round(normals * 127).astype(np.int8),
             uv=np.zeros((len(model), 2), np.float16), indices=np.array([[0, 1, 11], [1, 2, 12]], np.uint32),
             joints=joints, weights=weights, bone_names=np.array(names))
    (root / "pack.json").write_text(json.dumps({"format": "skin", "albedo": "albedo.png"}), encoding="utf-8")
    (root / "albedo.png").write_bytes(b"png")
    (root / "body.json").write_text(json.dumps({"version": 1, "capsules": [
        {"bone": names.index(bone), "a": rest[0].tolist(), "b": rest[10].tolist(), "radius": 0.01}]}), encoding="utf-8")
    return model, rest


def test_the_shape_is_the_model_about_its_grip_point_and_the_socket_puts_it_back(tmp_path):
    run = a_run()
    model, rest = a_skinned_pack(tmp_path / "skinned" / "stick", run)
    socket = wa.socket_of(run)
    meta = wa.write_shape(tmp_path / "skinned" / "stick", socket, HAND, tmp_path / "weapons" / "stick", "test", 0.007)
    z = np.load(tmp_path / "weapons" / "stick" / "shape.npz")
    assert sorted(z.files) == ["indices", "nrm", "pos", "uv"] and z["pos"].dtype == np.float32
    # grip space: the model's own axes at the run's size, the grip point at the origin
    assert np.abs(z["pos"] - (model - run["grip_point_model"]) * 0.45).max() < 1e-6
    assert np.abs(z["pos"] @ socket[:3, :3].T + socket[:3, 3] - rest).max() < 1e-6
    assert np.abs(np.asarray(z["nrm"], dtype=np.float64) / 127.0 - (1.0, 0.0, 0.0)).max() < 0.02
    assert meta["format"] == "rigid" and meta["length"] == pytest.approx(0.45, abs=1e-6) and meta["handle_radius"] == 0.007
    assert json.loads((tmp_path / "weapons" / "stick" / "pack.json").read_text(encoding="utf-8")) == meta
    body = json.loads((tmp_path / "weapons" / "stick" / "body.json").read_text(encoding="utf-8"))
    assert body["shape_sha1"] == wa.sha1(tmp_path / "weapons" / "stick" / "shape.npz")
    (cap,) = body["capsules"]
    assert cap["bone"] == 0 and np.abs(np.array(cap["a"]) - z["pos"][0]).max() < 1e-6
    assert (tmp_path / "weapons" / "stick" / "albedo.png").read_bytes() == b"png"


def test_a_weapon_that_bends_or_hangs_off_another_bone_is_refused(tmp_path):
    run = a_run()
    a_skinned_pack(tmp_path / "bends", run, weight=0.8)
    with pytest.raises(SystemExit, match="not a rigid weapon"):
        wa.write_shape(tmp_path / "bends", wa.socket_of(run), HAND, tmp_path / "out", "test")
    a_skinned_pack(tmp_path / "other", run, bone="bone_9")
    with pytest.raises(SystemExit, match="not a rigid weapon"):
        wa.write_shape(tmp_path / "other", wa.socket_of(run), HAND, tmp_path / "out", "test")
    uneven = a_run()
    uneven["matrix_world_rest"][0][0] *= 1.5
    with pytest.raises(SystemExit, match="unevenly|not a turn"):
        wa.socket_of(uneven)


def test_the_grip_file_names_the_hand_by_role_and_carries_the_stamp(tmp_path):
    run = a_run()
    closed = np.eye(4).tolist()
    hand_grip = {"hands": [{"hand": HAND, "fingers": {FINGER: closed}, "bend_deg": {FINGER: 50}}], "made_by": "a run"}
    path = wa.write_grip(run, hand_grip, BARB, "weapons/stick", "test", out=tmp_path / "grips" / "stick.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    stamp = json.loads((BARB / "skeleton.json").read_text(encoding="utf-8"))["stamp"]
    assert (data["version"], data["stamp"], data["weapon"], data["size"]) == (1, stamp, "weapons/stick", 1.0)
    (hand,) = data["hands"]
    assert hand["role"] == "arm_r" and "hand" not in hand and hand["fingers"] == {FINGER: closed}
    assert np.allclose(hand["socket"], wa.socket_of(run))
    with pytest.raises(SystemExit, match="is not a hand"):
        wa.write_grip(run, {"hands": [dict(hand_grip["hands"][0], hand="bone_3")]}, BARB, "weapons/stick", "t",
                      out=tmp_path / "x.json")
    with pytest.raises(SystemExit, match="no hands list"):
        wa.write_grip(run, hand_grip["hands"][0], BARB, "weapons/stick", "t", out=tmp_path / "x.json")
    with pytest.raises(SystemExit, match="is not one of the closed hands"):
        wa.write_grip(dict(run, hand_bone="bone_9"), hand_grip, BARB, "weapons/stick", "t", out=tmp_path / "x.json")


def test_the_game_reads_what_the_tool_writes(tmp_path):
    """The written grip through Code/grips.py, on the barb: accepted, the socket and the fingers as written."""
    import os
    code = REPO_ROOT / "Code"
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    if str(code) not in sys.path:
        sys.path.insert(0, str(code))
    os.chdir(code)
    import pygame
    pygame.init()
    if pygame.display.get_surface() is None:
        pygame.display.set_mode((64, 64))
    import grips
    from mesh_boss import MeshBossPack
    run = a_run()
    hand_grip = {"hands": [{"hand": HAND, "fingers": {FINGER: np.eye(4).tolist()}}]}
    path = wa.write_grip(run, hand_grip, BARB, "weapons/stick", "test", out=tmp_path / "stick.json")
    grip = grips.read(json.loads(path.read_text(encoding="utf-8")), MeshBossPack.get("barb"), "weapons/stick")
    assert grip["id"] == "weapons/stick" and grip["hands"][0]["hand"] == HAND
    assert np.allclose(grip["hands"][0]["socket"], wa.socket_of(run))
