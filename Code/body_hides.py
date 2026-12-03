"""The body skin a worn piece hides: `hides.npz` in the piece's pack (tools/boss_sprite_pipeline/explode2/piece_hides.py).

The body is drawn without the triangles its worn pieces cover, so skin cannot show through the armour in any clip
(the list is made once, at rest). A list holds the body pack's name and its mesh's sha1 (rest positions and
triangles, not the clips): made for another body mesh, it hides nothing (a warning). Numpy only: piece_hides.py
imports it from the Blender venv.
"""
from __future__ import annotations

import hashlib
import logging
import os

import numpy as np

FILE = "hides.npz"


def mesh_sha1(rest_pos, indices):
    """The body mesh's identity for a hide list: its rest positions and triangles as stored (clips excluded, so a
    clip change keeps the lists)."""
    h = hashlib.sha1()
    h.update(np.ascontiguousarray(rest_pos).tobytes())
    h.update(np.ascontiguousarray(indices).tobytes())
    return h.hexdigest()


def body_sha1(body_pack):
    sha = getattr(body_pack, "_mesh_sha1", None)
    if sha is None:
        sha = body_pack._mesh_sha1 = mesh_sha1(body_pack.rest_pos, body_pack.indices)
    return sha


def load_hides(piece_pack, body_pack):
    """Body triangle indices this piece hides; empty without a list, or for a list made for another body mesh."""
    path = os.path.join(piece_pack.root, FILE)
    if not os.path.isfile(path):
        return np.zeros(0, np.int64)
    d = np.load(path)
    if str(d["body"]) != body_pack.name or str(d["mesh_sha1"]) != body_sha1(body_pack):
        logging.getLogger(__name__).warning("%s: made for body %s (mesh %s), not %s: hides nothing",
                                            path, d["body"], str(d["mesh_sha1"])[:8], body_pack.name)
        return np.zeros(0, np.int64)
    return d["tris"].astype(np.int64)


def visible_indices(body_pack, hidden):
    """The body's triangles without `hidden` (triangle indices), flat, as the draw takes them."""
    tris = np.asarray(body_pack.indices).reshape(-1, 3)
    keep = np.ones(len(tris), bool)
    keep[np.asarray(hidden, np.int64)] = False
    return np.ascontiguousarray(tris[keep])
