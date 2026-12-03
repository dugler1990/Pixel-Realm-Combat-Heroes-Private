"""Colour step of the blend (PLAN_seam_blend.md): the new cell takes the padding's colours at the seam,
and the correction fades smoothly inward. Shapes and detail are untouched; the padding and everything
outside the map's land are never changed.

The correction is (padding - drawing) on the padding strip, smoothed, then spread over the new cell
as smoothly as possible (Laplace, solved at 1/``SCALE`` size): equal to it at the seam; at the cell's
other edges either free (the whole cell follows) or held at 0 (the drawn colours kept). It is applied
in Lab, lightness and colour each at their own share.
"""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl

SCALE = 8
DEFAULTS: dict[str, Any] = {"lightness": 0.5, "colour": 1.0, "free_edges": True, "smooth": 16}
SMOOTH_RANGE = (4, 64)


def check(settings: dict[str, Any] | None) -> dict[str, Any]:
    s = dict(DEFAULTS, **(settings or {}))
    out = {
        "lightness": float(np.clip(float(s["lightness"]), 0.0, 1.0)),
        "colour": float(np.clip(float(s["colour"]), 0.0, 1.0)),
        "free_edges": bool(s["free_edges"]),
        "smooth": int(np.clip(int(s["smooth"]), *SMOOTH_RANGE)),
    }
    return out


def _painted(rgb: np.ndarray) -> np.ndarray:
    return rgb.reshape(rgb.shape[0], rgb.shape[1], -1)[..., :3].sum(axis=2) > 0


def correction(drawing: np.ndarray, padding: np.ndarray, padding_mask: np.ndarray, land: np.ndarray, *,
               free_edges: bool = True, smooth: int = 16) -> tuple[np.ndarray, np.ndarray]:
    """Full-size RGB correction (float) and the new cell it applies to."""
    height, width = padding_mask.shape
    centre = land & ~padding_mask & _painted(drawing)
    strip = (padding_mask & land).astype(np.float32)
    zero = np.zeros((height, width, 3), np.float32)
    if not centre.any() or not strip.any():
        return zero, centre
    size = (max(1, width // SCALE), max(1, height // SCALE))
    down = lambda a: cv2.resize(a, size, interpolation=cv2.INTER_AREA)  # noqa: E731
    blur = lambda a: cv2.GaussianBlur(a, (0, 0), float(smooth))  # noqa: E731
    gap = (padding[..., :3].astype(np.float32) - drawing[..., :3].astype(np.float32)) * strip[..., None]
    diff = blur(gap) / np.maximum(blur(strip), 1e-4)[..., None]
    small_strip = down(strip)
    inside = down(centre.astype(np.float32)) > 0.5
    # Any padding in a small cell counts: a cell that is part seam is the seam, not "no padding".
    edge = (small_strip > 0.05) & ~inside
    target = down(diff * strip[..., None]) / np.maximum(small_strip, 1e-4)[..., None]
    h, w = inside.shape
    index = -np.ones((h, w), np.int64)
    index[inside] = np.arange(int(inside.sum()))
    ys, xs = np.nonzero(inside)
    count = len(ys)
    diag = np.full(count, 1e-4)          # an island with no padding stays as drawn
    rhs = np.zeros((count, 3))
    rows, cols = [], []
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        ny, nx = ys + dy, xs + dx
        within = (ny >= 0) & (ny < h) & (nx >= 0) & (nx < w)
        cy, cx = np.clip(ny, 0, h - 1), np.clip(nx, 0, w - 1)
        is_cell = within & inside[cy, cx]
        is_pad = within & ~is_cell & edge[cy, cx]
        rows.append(np.nonzero(is_cell)[0])
        cols.append(index[cy[is_cell], cx[is_cell]])
        rhs[is_pad] += target[cy[is_pad], cx[is_pad]]
        diag += is_cell + is_pad
        if not free_edges:
            diag += ~is_cell & ~is_pad    # held at 0: the drawn colours
    r = np.concatenate(rows + [np.arange(count)])
    c = np.concatenate(cols + [np.arange(count)])
    v = np.concatenate([-np.ones(sum(len(x) for x in rows)), diag])
    solve = spl.factorized(sp.csc_matrix((v, (r, c)), shape=(count, count)))
    small = np.zeros((h, w, 3), np.float32)
    for channel in range(3):
        small[inside, channel] = solve(rhs[:, channel])
    full = cv2.resize(small, (width, height), interpolation=cv2.INTER_CUBIC)
    return full * centre[..., None], centre


def edge_colour(drawing: np.ndarray, padding: np.ndarray, padding_mask: np.ndarray, land: np.ndarray,
                settings: dict[str, Any] | None = None) -> tuple[np.ndarray, dict[str, Any]]:
    """``drawing`` (RGB, the model's picture after align and fixes) with the new cell's colours moved
    to the padding's. ``padding``: the padding pixels (RGB); ``padding_mask``: where they are pasted;
    ``land``: the map's land on this canvas. Pixels outside the new cell come back unchanged."""
    s = check(settings)
    rgb = np.ascontiguousarray(drawing[..., :3]).astype(np.uint8)
    corr, centre = correction(rgb, padding, padding_mask, land, free_edges=s["free_edges"], smooth=s["smooth"])
    info = {**s, "cell_px": int(centre.sum())}
    if not centre.any():
        return rgb.copy(), {**info, "mean_change": [0.0, 0.0, 0.0]}
    moved = np.clip(np.rint(rgb.astype(np.float32) + corr), 0, 255).astype(np.uint8)
    before = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    after = cv2.cvtColor(moved, cv2.COLOR_RGB2LAB).astype(np.float32)
    mixed = before + (after - before) * np.array([s["lightness"], s["colour"], s["colour"]], np.float32)
    out = rgb.copy()
    out[centre] = cv2.cvtColor(np.clip(np.rint(mixed), 0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB)[centre]
    info["mean_change"] = [round(float(v), 2) for v in (out[centre].astype(np.float32) - rgb[centre]).mean(axis=0)]
    return out, info
