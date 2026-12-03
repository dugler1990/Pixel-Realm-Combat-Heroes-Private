"""The blend's colour step (PLAN_seam_blend.md): what it may touch, and which way it moves."""

from __future__ import annotations

import cv2
import numpy as np

from tools.painted_map_pipeline.world_levels.edge_colour import edge_colour

SIZE = 320


def _scene():
    """A grey cell with grain; its padding (left strip) 40 lighter; a black corner off the land."""
    rng = np.random.default_rng(1)
    drawing = np.clip(110 + rng.integers(-8, 9, (SIZE, SIZE, 3)), 1, 255).astype(np.uint8)
    padding = np.clip(drawing.astype(int) + 40, 0, 255).astype(np.uint8)
    padmask = np.zeros((SIZE, SIZE), bool)
    padmask[:, :60] = True
    land = np.ones((SIZE, SIZE), bool)
    land[:40, 200:] = False                       # off the map: the model's near-black is left there
    drawing[~land] = 2
    return drawing, padding, padmask, land


def _lightness(rgb):
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)[..., 0].astype(float)


def test_padding_and_off_land_pixels_are_never_changed():
    drawing, padding, padmask, land = _scene()
    out, info = edge_colour(drawing, padding, padmask, land)
    assert (out[padmask] == drawing[padmask]).all()
    assert (out[~land] == drawing[~land]).all()
    assert info["cell_px"] == int((land & ~padmask).sum())


def test_the_cell_moves_toward_the_padding_most_at_the_seam():
    drawing, padding, padmask, land = _scene()
    out, _ = edge_colour(drawing, padding, padmask, land, {"lightness": 1.0})
    gain = out.astype(int).sum(axis=2) - drawing.astype(int).sum(axis=2)
    near, far = gain[100:300, 64:90].mean(), gain[100:300, 280:310].mean()
    assert near > 80                              # about the padding's 3 x 40, at the seam
    assert far > 40                               # free edges: the whole cell follows


def test_held_edges_keep_the_far_side_and_lightness_share_zero_keeps_lightness():
    drawing, padding, padmask, land = _scene()
    free, _ = edge_colour(drawing, padding, padmask, land, {"lightness": 1.0})
    held, _ = edge_colour(drawing, padding, padmask, land, {"lightness": 1.0, "free_edges": False})
    far = np.s_[100:300, 290:318]
    assert held[far].astype(int).sum() < free[far].astype(int).sum()
    none, _ = edge_colour(drawing, padding, padmask, land, {"lightness": 0.0})
    cell = land & ~padmask
    assert np.abs(_lightness(none)[cell] - _lightness(drawing)[cell]).max() <= 1.5
