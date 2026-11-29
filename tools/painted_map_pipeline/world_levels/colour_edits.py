"""Fix a colour by hand (PLAN_colour_control.md, stage 3): these pixels take their colours from
those pixels, nothing else is touched.

A fix selects pixels by a clicked colour, a lasso, or both, and then either leaves them as the
model drew them or moves their average colour to a clicked one. Fixes are applied in order on top
of the colour align (whatever the method, or none) and before the padding is pasted. Nothing here
needs padding or accepted cells.

Selecting is always on the colours the model drew, so a colour that align changed is still found.
It is worked out at 1/``SCALE`` size on the lightly smoothed picture, in the live picture and when
placing alike. Colours are kept as OpenCV Lab (L 0-255); distances are in true Lab units.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import cv2
import numpy as np
from PIL import Image

from .colour_align import AREA_FEATHER, OWN_SIGMA, _lab, _map_shift, _painted
from .colour_reference import _hex, _size_of

SCALE = 4
ALIKE = 15.0              # Lab distance from the clicked colour that still counts fully
ALIKE_RANGE = (0.0, 50.0)
ALIKE_FADE = 10.0         # and fades out over this much more
CLICK = 32                # px across the circle averaged around a click on the right colour
BAND, BANDS_AT_ONCE = 256, 6  # rows worked on together: speed only
OUTLINE, OUTLINE_COLOUR = 2, (255, 0, 255, 255)  # px, magenta: where a colour is, on the page
DOES = ("leave", "match", "cell")  # "cell" = the whole cell, colour by colour, from the accepted cells


def _colour(value: Any) -> list[float]:
    out = [float(v) for v in value]
    if len(out) != 3:
        raise ValueError("a colour is three Lab numbers")
    return [round(v, 2) for v in out]


def check_fixes(fixes: Any) -> list[dict[str, Any]]:
    """Fixes as the page sends them. "do" may be missing while one is still being made: it then
    changes nothing (``finished`` drops it)."""
    checked = []
    for fix in fixes or []:
        polygon = [[float(x), float(y)] for x, y in fix.get("polygon") or []] or None
        if polygon is not None and len(polygon) < 3:
            raise ValueError("a lasso needs at least 3 points")
        colour = _colour(fix["colour"]) if fix.get("colour") else None
        whole = bool(fix.get("whole"))
        if whole:
            polygon = colour = None
        elif polygon is None and colour is None:
            raise ValueError("a fix needs a clicked colour, a lasso or the whole cell")
        do, target = fix.get("do") or None, fix.get("target") or None
        if do is not None and do not in DOES:
            raise ValueError(f"a fix does one of {DOES}, got {do!r}")
        if do == "match" and not target:
            raise ValueError("match needs the colour to match")
        if do is not None and whole != (do == "cell"):
            raise ValueError("the whole cell is matched to accepted cells; a selection is left or matched")
        checked.append({
            "whole": whole, "polygon": polygon, "colour": colour,
            "alike": float(np.clip(float(fix.get("alike", ALIKE)), *ALIKE_RANGE)),
            "do": do, "target": _colour(target) if target else None,
            # The cell the target was clicked in ("" = this one); whole cell: the one to match ("" = all).
            "from": str(fix.get("from") or ""),
            "strength": float(np.clip(float(fix.get("strength", 1.0)), 0.0, 1.0)),
            "on": bool(fix.get("on", True)),
        })
    return checked


def finished(fixes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [fix for fix in fixes if fix["do"]]


def hex_of(colour) -> str | None:
    return None if colour is None else _hex(np.asarray(colour, np.float32))


def colour_around(rgb: np.ndarray, point) -> list[float]:
    """Average Lab of the painted pixels in the ``CLICK`` px circle around a click."""
    height, width = rgb.shape[:2]
    x, y, r = float(point[0]), float(point[1]), CLICK // 2
    x0, x1 = max(0, int(x) - r), min(width, int(x) + r + 1)
    y0, y1 = max(0, int(y) - r), min(height, int(y) + r + 1)
    if x0 >= x1 or y0 >= y1:
        raise ValueError("that click is outside the picture")
    ys, xs = np.mgrid[y0:y1, x0:x1]
    part = rgb[y0:y1, x0:x1]
    inside = ((xs - x) ** 2 + (ys - y) ** 2 <= r * r) & (part.sum(axis=2) > 0)
    if not inside.any():
        raise ValueError("there is no land at that click")
    return _colour(_lab(part)[inside].mean(axis=0))


class Fixer:
    """One cell's picture ready for fixes. ``drawn``: as the model drew it; ``aligned``: after the
    colour align (or the same picture); ``new``: the new cell (what the padding does not cover),
    which a selection's average is taken over. For "cell" fixes: ``original`` (the cell's piece of
    the composed map) and ``table`` (an accepted cell's id, "" = all -> ``colour_reference.Table``)."""

    def __init__(self, drawn: np.ndarray, aligned: np.ndarray, new: np.ndarray | None = None, *,
                 original: np.ndarray | None = None, table=None) -> None:
        self.drawn, self.aligned, self.original, self.table = drawn, aligned, original, table
        self.write = _painted(drawn)
        self.shape = self.write.shape
        height, width = self.shape
        self._size = (max(1, -(-width // SCALE)), max(1, -(-height // SCALE)))
        self._has = self._down(self.write.astype(np.float32))
        self._new = self._has if new is None else self._down((self.write & new).astype(np.float32))
        if self._new.max() <= 0:
            self._new = self._has
        self._low = self._small(drawn)

    def _down(self, values: np.ndarray) -> np.ndarray:
        return cv2.resize(values, self._size, interpolation=cv2.INTER_AREA)

    def _small(self, rgb: np.ndarray) -> np.ndarray:
        """1/``SCALE`` size Lab, smoothed over ``OWN_SIGMA`` px of painted picture."""
        blur = lambda x: cv2.GaussianBlur(x, (0, 0), OWN_SIGMA / SCALE)  # noqa: E731
        low = blur(self._down(rgb.astype(np.float32) * self.write[..., None]))
        low = low / np.maximum(blur(self._has), 1e-4)[..., None]
        return _lab(np.clip(np.rint(low), 0, 255).astype(np.uint8))

    def colour_at(self, point) -> list[float]:
        """The drawn colour at a click, as selecting sees it."""
        x, y = int(float(point[0]) // SCALE), int(float(point[1]) // SCALE)
        width, height = self._size
        if not (0 <= x < width and 0 <= y < height):
            raise ValueError("that click is outside the picture")
        if self._has[y, x] <= 0:
            raise ValueError("the model drew nothing at that click")
        return _colour(self._low[y, x])

    def select(self, fix: dict[str, Any]) -> np.ndarray:
        """How much each spot (1/``SCALE`` size) is in the selection, 0 to 1."""
        weight = (self._has > 0).astype(np.float32)
        if fix["polygon"] is not None:
            mask = np.zeros(weight.shape, np.uint8)
            points = np.rint(np.asarray(fix["polygon"], np.float32) / SCALE).astype(np.int32)
            cv2.fillPoly(mask, [points], 1)
            weight *= np.clip(cv2.distanceTransform(mask, cv2.DIST_L2, 5) * SCALE / AREA_FEATHER, 0.0, 1.0)
        if fix["colour"] is not None:
            away = _size_of(self._low - np.asarray(fix["colour"], np.float32))
            weight *= np.clip((fix["alike"] + ALIKE_FADE - away) / ALIKE_FADE, 0.0, 1.0).astype(np.float32)
        return weight

    def like(self, rgb: np.ndarray, colour, alike: float) -> np.ndarray:
        """How like ``colour`` each spot (1/``SCALE`` size) of any picture on this canvas is, 0 to 1."""
        has = self._down(_painted(rgb).astype(np.float32))
        blur = lambda x: cv2.GaussianBlur(x, (0, 0), OWN_SIGMA / SCALE)  # noqa: E731
        low = blur(self._down(rgb.astype(np.float32))) / np.maximum(blur(has), 1e-4)[..., None]
        away = _size_of(_lab(np.clip(np.rint(low), 0, 255).astype(np.uint8)) - np.asarray(colour, np.float32))
        return np.clip((alike + ALIKE_FADE - away) / ALIKE_FADE, 0.0, 1.0).astype(np.float32) * (has > 0.5)

    def outline(self, weight: np.ndarray) -> np.ndarray:
        """Full-size RGBA: an ``OUTLINE`` px line just inside where ``weight`` is over half."""
        height, width = self.shape
        inside = (cv2.resize(weight, (width, height), interpolation=cv2.INTER_LINEAR) > 0.5).astype(np.uint8)
        line = inside & (1 - cv2.erode(inside, np.ones((2 * OUTLINE + 1,) * 2, np.uint8)))
        rgba = np.zeros((height, width, 4), np.uint8)
        rgba[line > 0] = OUTLINE_COLOUR
        return rgba

    def share(self, weight: np.ndarray) -> float:
        """Of the new cell, how much is selected."""
        return float((weight * self._new).sum() / max(float(self._new.sum()), 1e-6))

    def average(self, rgb: np.ndarray, weight: np.ndarray) -> np.ndarray | None:
        count = weight * self._new
        if count.sum() < 1e-3:
            count = weight * self._has
        if count.sum() < 1e-3:
            return None
        return (self._small(rgb) * count[..., None]).sum(axis=(0, 1)) / count.sum()

    def apply(self, fixes: list[dict[str, Any]]) -> np.ndarray:
        """The aligned picture with the fixes, in order. Unselected pixels are exactly as they were."""
        out = self.aligned.copy()
        height, width = self.shape
        for fix in fixes:
            if not fix["do"] or not fix["on"] or fix["strength"] <= 0:
                continue
            low = self.select(fix)
            rows, cols = np.where(low.max(axis=1) > 0)[0], np.where(low.max(axis=0) > 0)[0]
            if not len(rows):
                continue
            # Only the box around the selection, one spot wider for the enlarging.
            y0, y1 = max(0, (rows[0] - 1) * SCALE), min(height, (rows[-1] + 2) * SCALE)
            x0, x1 = max(0, (cols[0] - 1) * SCALE), min(width, (cols[-1] + 2) * SCALE)
            full = cv2.resize(low, (width, height), interpolation=cv2.INTER_LINEAR)[y0:y1, x0:x1]
            shift = None
            if fix["do"] == "match":
                average = self.average(out, low)
                if average is None:
                    continue
                shift = (np.asarray(fix["target"], np.float32) - average).astype(np.float32)
            elif fix["do"] == "cell":
                # Colours the table does not know get no shift.
                table = self.table(fix["from"])
                if table.empty:
                    raise ValueError("no accepted cell to match the whole cell to yet")
                shift = _map_shift(out, self.original, self.write, table)[0][y0:y1, x0:x1]
            weight = full * self.write[y0:y1, x0:x1] * np.float32(fix["strength"])
            box, drawn = out[y0:y1, x0:x1], self.drawn[y0:y1, x0:x1]

            def band(top: int) -> None:
                part = slice(top, top + BAND)
                box[part] = _moved(box[part], drawn[part], weight[part],
                                   shift[part] if fix["do"] == "cell" else shift)

            with ThreadPoolExecutor(BANDS_AT_ONCE) as pool:
                list(pool.map(band, range(0, y1 - y0, BAND)))
        return out


def _moved(now: np.ndarray, drawn: np.ndarray, weight: np.ndarray, shift) -> np.ndarray:
    """``now`` moved by ``weight`` toward the drawing (no shift) or by a Lab shift."""
    before = now.astype(np.float32)
    if shift is None:
        move = drawn - before
    else:
        lab = cv2.cvtColor(now, cv2.COLOR_RGB2LAB)
        to_rgb = lambda x: cv2.cvtColor(x, cv2.COLOR_LAB2RGB).astype(np.float32)  # noqa: E731
        # As a difference, so Lab's rounding does not move what the shift leaves alone.
        move = to_rgb(np.clip(np.rint(lab + shift), 0, 255).astype(np.uint8)) - to_rgb(lab)
    return np.clip(np.rint(before + weight[..., None] * move), 0, 255).astype(np.uint8)


def apply_fixes(drawn: Image.Image, aligned: Image.Image, new: Image.Image | None,
                fixes: list[dict[str, Any]], *, original: Image.Image | None = None, table=None) -> Image.Image:
    """``aligned`` with the fixes; its alpha is kept."""
    rgba = np.asarray(aligned.convert("RGBA")).copy()
    fixer = Fixer(np.asarray(drawn.convert("RGB")), rgba[..., :3].copy(),
                  None if new is None else np.asarray(new.convert("L")) > 0,
                  original=None if original is None else np.asarray(original.convert("RGB")), table=table)
    rgba[..., :3] = fixer.apply(fixes)
    return Image.fromarray(rgba)
