"""Ground surfaces: which material is where, and the settings (docs/footprints/PLAN_refactor_ground.md).

No GL here. Every number comes from config/footprints.json. Prints (footprints.py) and sinking
(sinking.py) both read the ground from this module; it imports neither.
"""
from __future__ import annotations

import json
import math
import os

import numpy as np
import pygame

from Settings import VIEW_ELEVATION_DEG

_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "footprints.json")
_config = None

# On when something set surfaces (a test scene now; a level's surface.json later). Read it as
# `surfaces.enabled` (scenes set it), never `from surfaces import enabled`.
enabled = False

# (rect, material), later entries win where they overlap.
_surfaces: list[tuple[pygame.Rect, str]] = []

# Painted masks (PLAN_deep_snow 1): (x0, y0 world px of cell (0, 0), cell px, uint8 material indices into
# material_order()). Under the rects: a rect wins where both say something.
_masks: list = []


def config() -> dict:
    global _config
    if _config is None:
        with open(_CONFIG_PATH, encoding="utf-8") as f:
            _config = json.load(f)
    return _config


def material_order():
    """Index 0 is no material; then the materials in footprints.json order (the backend's
    PRINT_MAX_MATERIALS - 1 at most)."""
    return [None] + list(config()["materials"])


def set_surface(rect, material):
    """World rect `rect` is `material` (a key of config()['materials'])."""
    if material not in config()["materials"]:
        raise KeyError(f"no material {material!r} in footprints.json")
    _surfaces.append((pygame.Rect(rect), material))


def set_surface_mask(rect, classes, names, cell_px):
    """World rect `rect` is covered by `classes` (rows, cols; 0 = nothing, k = names[k - 1]), one per
    `cell_px` px from the rect's top-left. Resampled onto the world grid at `mask_px` so the GPU map and
    material_at agree cell for cell."""
    order = material_order()
    for name in names:
        if name not in config()["materials"]:
            raise KeyError(f"no material {name!r} in footprints.json")
    lut = np.array([0] + [order.index(n) for n in names], dtype=np.uint8)
    rect = pygame.Rect(rect)
    grid = int(config()["mask_px"])
    x0, y0 = rect.left // grid * grid, rect.top // grid * grid
    xs = np.arange(x0, rect.right, grid) + grid / 2          # world cell centres
    ys = np.arange(y0, rect.bottom, grid) + grid / 2
    cx = np.clip(((xs - rect.left) // cell_px).astype(int), 0, classes.shape[1] - 1)
    cy = np.clip(((ys - rect.top) // cell_px).astype(int), 0, classes.shape[0] - 1)
    mat = lut[classes[np.ix_(cy, cx)]]
    outside = ((xs < rect.left) | (xs >= rect.right))[None, :] | ((ys < rect.top) | (ys >= rect.bottom))[:, None]
    mat[outside] = 0
    _masks.append((x0, y0, grid, mat))


def clear_surfaces():
    _surfaces.clear()
    _masks.clear()


def reset():
    """Off, no surfaces."""
    global enabled
    enabled = False
    clear_surfaces()


def material_at(x, y):
    """The material at world (x, y), or None where nothing was set."""
    for rect, material in reversed(_surfaces):
        if rect.collidepoint(x, y):
            return material
    for x0, y0, grid, mat in reversed(_masks):
        col, row = int((x - x0) // grid), int((y - y0) // grid)
        if 0 <= row < mat.shape[0] and 0 <= col < mat.shape[1] and mat[row, col]:
            return material_order()[mat[row, col]]
    return None


def takes_prints(material):
    return material is not None and config()["materials"][material].get("thickness_px", 0) > 0


def material_grid(origin, size, mask_px):
    """Material indices (material_order) of the `size` (cols, rows) cells of `mask_px` world px from world
    `origin` (a multiple of mask_px): a uint8 array (rows, cols), masks first, rects over them. The print
    module uploads it."""
    mox, moy = origin
    mw, mh = size
    arr = np.zeros((mh, mw), dtype=np.uint8)
    order = material_order()
    for x0, y0, grid, mat in _masks:
        if grid != mask_px:
            raise ValueError("a mask made at another mask_px")
        c0, r0 = (mox - x0) // mask_px, (moy - y0) // mask_px     # mask cell under arr[0, 0]
        a0, b0 = max(0, -c0), max(0, -r0)
        a1, b1 = min(mw, mat.shape[1] - c0), min(mh, mat.shape[0] - r0)
        if a1 > a0 and b1 > b0:
            part = mat[b0 + r0:b1 + r0, a0 + c0:a1 + c0]
            view = arr[b0:b1, a0:a1]
            np.copyto(view, part, where=part > 0)
    for rect, name in _surfaces:
        x0, y0 = max(0, (rect.left - mox) // mask_px), max(0, (rect.top - moy) // mask_px)
        x1, y1 = min(mw, -(-(rect.right - mox) // mask_px)), min(mh, -(-(rect.bottom - moy) // mask_px))
        if x1 > x0 and y1 > y0:
            arr[y0:y1, x0:x1] = order.index(name)
    return arr


def sin_elev():
    return math.sin(math.radians(VIEW_ELEVATION_DEG))
