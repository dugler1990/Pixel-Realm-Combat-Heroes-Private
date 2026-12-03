"""Body skin hidden under worn armour (body_hides.py, PLAN_armour_hide.md): lists, the draw's triangles, hits."""
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
CODE_DIR = Path(__file__).resolve().parents[1] / "Code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((64, 64))

import body_hides  # noqa: E402
import mesh_points  # noqa: E402
from player_mesh import PlayerMesh  # noqa: E402

PLATE = ["barb_fullplate/chest", "barb_fullplate/boot_l"]


def _fake(tmp_path, body_name="barb"):
    body = SimpleNamespace(name=body_name, rest_pos=np.zeros((4, 3), np.float16),
                           indices=np.array([[0, 1, 2], [1, 2, 3]], np.uint32))
    piece = SimpleNamespace(root=str(tmp_path))
    return body, piece


def test_a_list_holds_for_its_body_mesh_only(tmp_path):
    body, piece = _fake(tmp_path)
    sha = body_hides.mesh_sha1(body.rest_pos, body.indices)
    np.savez(tmp_path / body_hides.FILE, body="barb", mesh_sha1=sha, tris=np.array([1], np.int32))
    assert body_hides.load_hides(piece, body).tolist() == [1]
    assert body_hides.visible_indices(body, [1]).tolist() == [[0, 1, 2]]
    other, _ = _fake(tmp_path)
    other.indices = np.array([[0, 1, 3], [1, 2, 3]], np.uint32)          # another mesh: hides nothing
    assert len(body_hides.load_hides(piece, other)) == 0


def test_the_body_is_drawn_without_what_the_worn_pieces_hide():
    mesh = PlayerMesh("barb", 64)
    body = mesh.skin.pack
    mesh.set_pieces(PLATE)
    hidden = set()
    for name in PLATE:
        hidden |= set(body_hides.load_hides(mesh.pieces[name].pack, body).tolist())
    assert hidden
    worn, tris = mesh.body_hide
    assert worn == tuple(sorted(PLATE)) and len(tris) == len(body.indices) - len(hidden)
    mesh.set_pieces([])
    assert mesh.body_hide is None


def test_hits_do_not_land_on_hidden_skin():
    mesh = PlayerMesh("barb", 64)
    mesh.set_pieces(PLATE)
    body = mesh.skin.pack
    worn = mesh_points.worn_cloud(body, [(n, mesh.pieces[n].pack) for n in PLATE])
    bare = mesh_points.cloud(body)
    assert (worn.source == 0).sum() < bare.count
