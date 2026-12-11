"""skeleton.py and the barb's skeleton.json (docs/ARCHITECTURE_mesh_pose.md R1, R2): parents and rest pose shipped
to the game, checked against the pack's stored frames. No GL."""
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
TOOLS = REPO_ROOT / "tools" / "boss_sprite_pipeline"
for p in (CODE_DIR, TOOLS, REPO_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
os.chdir(CODE_DIR)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((64, 64))

from mesh_boss import MeshBossPack  # noqa: E402
from skeleton import IDENTITY, Skeleton  # noqa: E402


@pytest.fixture(scope="module")
def barb():
    pack = MeshBossPack.get("barb")
    if pack.skeleton is None:
        pytest.skip("barb has no skeleton.json (tools/boss_sprite_pipeline/export_skeleton.py)")
    return pack


def test_the_pack_loads_its_skeleton_and_the_bones_are_the_packs(barb):
    sk = barb.skeleton
    assert sk.matches(barb.bone_names)
    assert barb.bone_names == sk.names + [IDENTITY]
    assert not sk.matches(barb.bone_names[::-1])
    assert all(p < 0 or sk.order.index(int(p)) < sk.order.index(b) for b, p in enumerate(sk.parent))


def test_every_frame_survives_the_trip_to_parent_relative_and_back(barb):
    sk = barb.skeleton
    stored = np.asarray(barb.skin_mats, dtype=np.float64)[:, :sk.count]
    back = sk.from_local(sk.to_local(barb.skin_mats))
    assert np.abs(back - stored).max() < 2e-7


def test_a_frame_is_the_roots_place_and_one_turn_per_bone(barb):
    """Every bone below a root keeps its rest place relative to its parent on every frame, and only turns."""
    sk = barb.skeleton
    local = sk.to_local(barb.skin_mats)
    below = sk.parent >= 0
    place = local[:, below][..., :3, 3]                              # [frames, bones below a root, 3]
    moved = np.linalg.norm(place - sk.rest_local[below][:, :3, 3], axis=-1).max()
    assert moved < 1e-5 * sk.height
    turn = local[..., :3, :3]
    assert np.abs(np.linalg.det(turn) - 1.0).max() < 1e-4
    assert np.abs(turn @ np.swapaxes(turn, -1, -2) - np.eye(3)).max() < 1e-4


def test_origin_is_the_floor_under_the_root_at_rest(barb):
    sk = barb.skeleton
    rest = np.asarray(barb.rest_pos, dtype=np.float64)
    assert sk.origin[2] == pytest.approx(rest[:, 2].min())
    assert sk.height == pytest.approx(np.ptp(rest[:, 2]))
    assert sk.parent[sk.root] < 0
    assert np.allclose(sk.origin[:2], sk.bind[sk.root, :2, 3])
    centre = (rest.min(0) + rest.max(0))[:2] / 2
    assert np.linalg.norm(sk.origin[:2] - centre) < 0.03 * sk.height   # the root stands in the middle of him


def test_the_stamp_is_the_rigs_bone_hash():
    """Needs the character's rig (the Boss data folder, OUTFIT_DATA_ROOT)."""
    import characters
    from rigging.rig import glb
    root = os.environ.get("OUTFIT_DATA_ROOT")
    rig = Path(root) / characters.load("barb")["rig_game"] if root else None
    if rig is None or not rig.is_file():
        pytest.skip("the barb's rig is not here (set OUTFIT_DATA_ROOT to the Boss folder)")
    sk = Skeleton.beside(str(REPO_ROOT / "Graphics" / "Meshes" / "barb"))
    assert sk.stamp == glb.bone_hash(glb.skeleton(rig))


def test_a_skeleton_file_for_other_bones_is_refused(barb, tmp_path):
    import json
    import mesh_boss
    data = json.loads((Path(barb.root) / "skeleton.json").read_text(encoding="utf-8"))
    data["bones"][1]["name"] = "some_other_bone"
    (tmp_path / "skeleton.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="not this pack's bones"):
        mesh_boss.MeshBossPack._load_skeleton(barb, str(tmp_path))


def test_every_barb_piece_and_weapon_carries_the_bodys_stamp(barb):
    """stamp_packs.py marks a pack only after its stored motion is proven the body's."""
    import json
    stamp = barb.skeleton.stamp
    meshes = REPO_ROOT / "Graphics" / "Meshes"
    worn = sorted((meshes / "barb_fullplate").glob("*/pack.json"))
    worn += [meshes / "barb_loincloth" / "pack.json", meshes / "barb_armour" / "pack.json"]
    worn = [p for p in worn if p.is_file()]
    assert worn
    assert [p.parent.name for p in worn if json.loads(p.read_text(encoding="utf-8")).get("skeleton") != stamp] == []
    # a weapon belongs to no skeleton; his grip for it does (grips.py refuses another stamp)
    grips = sorted((meshes / "barb" / "grips").glob("*.json"))
    assert grips and [p.name for p in grips if json.loads(p.read_text(encoding="utf-8")).get("stamp") != stamp] == []
    assert not [p for p in (meshes / "weapons").glob("*/pack.json")
                if "skeleton" in json.loads(p.read_text(encoding="utf-8"))]


def test_a_pack_on_other_bones_or_other_motion_is_not_stamped(barb):
    from tools.boss_sprite_pipeline.stamp_packs import same_skeleton
    import json
    six = {c: barb.ranges[c] for c in ("attack", "cast", "idle", "jump", "move", "run")}
    last = max(hi for _, hi in six.values())
    body = {"bone_names": np.array(barb.bone_names), "skin_mats": np.asarray(barb.skin_mats)[:last + 1],
            "ranges": json.dumps(six)}
    assert same_skeleton(body, dict(body)) == (True, "")
    assert same_skeleton(body, dict(body, ranges="{}"))[1] == "no clips"
    # the body may hold clips a piece does not: the piece's own clips are what is compared
    more = np.concatenate([body["skin_mats"], body["skin_mats"][:5] + np.float32(1.0)])
    bigger = dict(body, skin_mats=more, ranges=json.dumps({**six, "extra": [last + 1, last + 5]}))
    assert same_skeleton(bigger, dict(body)) == (True, "")
    assert same_skeleton(body, bigger)[1] == "clip extra is not the body's"
    other = dict(body, bone_names=np.array(barb.bone_names[::-1]))
    assert same_skeleton(body, other)[1] == "other bones"
    moved = dict(body, skin_mats=body["skin_mats"] + np.float32(1e-3))
    assert same_skeleton(body, moved)[0] is False
    shorter = dict(body, skin_mats=body["skin_mats"][:-1])
    assert same_skeleton(body, shorter)[0] is False
