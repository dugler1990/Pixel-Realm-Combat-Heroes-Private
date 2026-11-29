"""What the original map's colours became in the accepted cells, and how far a cell is from that.

Every cell has its original: its piece of the composed map on its own canvas, before any padding
(``dense_template.png``). An accepted cell is that original redrawn, at the same spots. Pairs of
the two, averaged over ``SIGMA`` px so redrawn detail does not count, teach "this original colour
becomes this colour on the map". Read only: nothing here writes into the run except
``set_excluded`` (``colour_reference.json``).
"""

from __future__ import annotations

import io
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import cv2
import numpy as np
from PIL import Image

from .models import LevelState
from .package_builder import level_paths
from .state_store import atomic_write_json, read_json

SCALE = 8          # everything here is worked out at 1/8 size
SIGMA = 32         # px of the full picture averaged over
BIN = 8            # Lab units (OpenCV's 0-255 scale) per colour group
MIN_BIN = 8        # 1/8-size px a cell needs in a group for it to count
NEIGHBOURS = 8
NEAR, REACH = 12.0, 40.0   # distance to a known original colour: fully known, not known
MIN_CELLS = 3      # accepted cells needed before a cell can be called unusual
SWATCHES = 8
MARKS_FILE = "colour_reference.json"
_GROUPS = 32 * 32 * 32


def painted_low(rgb: np.ndarray, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Lab at 1/8 size, averaged over ``SIGMA`` px of ``mask`` only, and where there is any."""
    height, width = mask.shape
    size = (max(1, width // SCALE), max(1, height // SCALE))
    weight = mask.astype(np.float32)
    lab = cv2.cvtColor(np.ascontiguousarray(rgb), cv2.COLOR_RGB2LAB).astype(np.float32)
    small = cv2.resize(lab * weight[..., None], size, interpolation=cv2.INTER_AREA)
    small_weight = cv2.resize(weight, size, interpolation=cv2.INTER_AREA)
    total = cv2.GaussianBlur(small_weight, (0, 0), SIGMA / SCALE)
    out = cv2.GaussianBlur(small, (0, 0), SIGMA / SCALE) / np.maximum(total, 1e-4)[..., None]
    return out, small_weight > 0.5


def _groups(lab: np.ndarray) -> np.ndarray:
    q = np.clip(lab, 0, 255).astype(np.int32) // BIN
    return q[:, 0] * 1024 + q[:, 1] * 32 + q[:, 2]


@dataclass
class CellPairs:
    """One accepted cell: original and accepted Lab at the same spots, and per colour group."""

    original: np.ndarray  # N x 3
    accepted: np.ndarray  # N x 3
    count: np.ndarray
    colour: np.ndarray    # groups x 3, mean original
    shift: np.ndarray     # groups x 3, mean (accepted - original)

    @classmethod
    def of(cls, original: np.ndarray, accepted: np.ndarray) -> "CellPairs":
        keys = _groups(original)
        count = np.bincount(keys, minlength=_GROUPS)
        safe = np.maximum(count, 1)

        def mean(values: np.ndarray) -> np.ndarray:
            return np.stack([np.bincount(keys, weights=values[:, k], minlength=_GROUPS) / safe
                             for k in range(3)], axis=1)

        return cls(original, accepted, count, mean(original), mean(accepted - original))


class Table:
    """Original colour -> colour on the map. Each cell counts the same in each colour group."""

    def __init__(self, cells: Iterable[CellPairs], min_bin: int | None = None) -> None:
        cells = list(cells)
        min_bin = MIN_BIN if min_bin is None else min_bin
        votes = np.zeros(_GROUPS)
        colour, shift = np.zeros((_GROUPS, 3)), np.zeros((_GROUPS, 3))
        for cell in cells:
            has = (cell.count >= min_bin).astype(float)
            votes += has
            colour += cell.colour * has[:, None]
            shift += cell.shift * has[:, None]
        known = votes > 0
        self.cells = len(cells)
        self.colour = colour[known] / votes[known][:, None]
        self.shift = shift[known] / votes[known][:, None]
        self.empty = not known.any()

    def expected(self, original: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """For each original Lab (N x 3): what it should be on the map, and the distance to the
        nearest original colour the table knows."""
        if self.empty:
            return original.copy(), np.full(len(original), np.inf, dtype=np.float32)
        from scipy.spatial import cKDTree

        k = min(NEIGHBOURS, len(self.colour))
        distance, index = cKDTree(self.colour).query(original, k=k)
        distance, index = distance.reshape(-1, k), index.reshape(-1, k)
        weight = 1.0 / (distance ** 2 + 16.0)
        shift = (self.shift[index] * weight[..., None]).sum(axis=1) / weight.sum(axis=1)[:, None]
        return (original + shift).astype(np.float32), distance[:, 0].astype(np.float32)


def known(distance: np.ndarray) -> np.ndarray:
    """0 to 1: how well the table knows an original colour this far from its nearest one."""
    ramp = np.clip((REACH - distance) / (REACH - NEAR), 0.0, 1.0)
    return (ramp * ramp * (3.0 - 2.0 * ramp)).astype(np.float32)


def _size_of(vectors: np.ndarray) -> np.ndarray:
    """Length of Lab differences in true Lab units (OpenCV's L is 0-255, not 0-100)."""
    return np.linalg.norm(vectors * np.asarray([100 / 255, 1, 1]), axis=-1)


def in_words(vector: np.ndarray) -> str:
    """A mean Lab shift in plain words: "darker 6, bluer 3"."""
    l, a, b = float(vector[0]) * 100 / 255, float(vector[1]), float(vector[2])
    parts = [(abs(l), "lighter" if l > 0 else "darker"), (abs(a), "redder" if a > 0 else "greener"),
             (abs(b), "yellower" if b > 0 else "bluer")]
    said = [f"{word} {size:.0f}" for size, word in parts if size >= 1]
    return ", ".join(said) or "no overall shift"


def _hex(lab: np.ndarray) -> str:
    pixel = np.clip(np.rint(lab), 0, 255).astype(np.uint8).reshape(1, 1, 3)
    r, g, b = cv2.cvtColor(pixel, cv2.COLOR_LAB2RGB)[0, 0]
    return f"#{r:02x}{g:02x}{b:02x}"


def _main_colours(lab: np.ndarray) -> list[np.ndarray]:
    """Pixel indices of each main colour, biggest first."""
    points = lab.astype(np.float32)
    if len(points) < SWATCHES * 4:
        return [np.arange(len(points))] if len(points) else []
    cv2.setRNGSeed(0)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.1)
    _, labels, _ = cv2.kmeans(points, SWATCHES, None, criteria, 2, cv2.KMEANS_PP_CENTERS)
    groups = [np.where(labels[:, 0] == k)[0] for k in range(SWATCHES)]
    return sorted((g for g in groups if len(g)), key=len, reverse=True)


_CELL_CACHE: dict[tuple, tuple] = {}
_CACHE_LOCK = threading.Lock()


def _mtime(path: Path) -> int:
    return path.stat().st_mtime_ns if path.is_file() else 0


def _load_cell(root: Path, level_id: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Original low, accepted low, own-area mask low. Kept per file time for the process."""
    from .colour_align import _painted

    paths = level_paths(root, level_id)
    accepted_path = paths["root"] / "accepted" / "image.png"
    key = (str(accepted_path), _mtime(accepted_path), _mtime(paths["dense_template"]))
    if key not in _CELL_CACHE:
        with Image.open(accepted_path) as a, Image.open(paths["dense_template"]) as o, \
                Image.open(paths["core_mask"]) as c:
            accepted, original = np.asarray(a.convert("RGB")), np.asarray(o.convert("RGB"))
            core = np.asarray(c.convert("L")) > 0
        both = _painted(accepted) & _painted(original)
        low_o, _ = painted_low(original, both)
        low_a, _ = painted_low(accepted, both)
        _, own = painted_low(original, both & core)
        _CELL_CACHE[key] = (low_o, low_a, own)
    return _CELL_CACHE[key]


class ColourReference:
    """Per run: the accepted cells as a colour reference. State is read fresh each time."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self._pairs: dict[tuple, CellPairs] = {}
        self._limit: tuple = (None, None)

    # -- which cells teach ------------------------------------------------------------------

    def accepted(self) -> list[str]:
        states = read_json(self.root / "run.json").get("levels", {})
        return [lid for lid in sorted(states)
                if states[lid].get("state") == LevelState.ACCEPTED.value
                and (level_paths(self.root, lid)["root"] / "accepted" / "image.png").is_file()]

    def excluded(self) -> set[str]:
        path = self.root / MARKS_FILE
        return set(read_json(path).get("excluded", [])) if path.is_file() else set()

    def set_excluded(self, level_id: str, on: bool) -> set[str]:
        marks = self.excluded()
        marks.add(level_id) if on else marks.discard(level_id)
        atomic_write_json(self.root / MARKS_FILE, {"excluded": sorted(marks)})
        return marks

    def teachers(self, but: str | None = None) -> list[str]:
        out = self.excluded() | {but}
        return [lid for lid in self.accepted() if lid not in out]

    # -- tables -----------------------------------------------------------------------------

    def _cells(self, ids: list[str]) -> list[CellPairs]:
        with _CACHE_LOCK:
            with ThreadPoolExecutor(4) as pool:
                loaded = list(pool.map(lambda lid: _load_cell(self.root, lid), ids))
            out = []
            for lid, (original, accepted, own) in zip(ids, loaded):
                key = (lid, id(original))
                if key not in self._pairs:
                    self._pairs[key] = CellPairs.of(original[own], accepted[own])
                out.append(self._pairs[key])
            return out

    def table(self, but: str | None = None) -> Table:
        """From every teaching cell except ``but`` (a cell never teaches itself)."""
        return Table(self._cells(self.teachers(but)))

    def fix_table(self, level_id: str, source: str) -> Table:
        """For matching a whole cell by hand: one accepted cell, or all that teach ("")."""
        if not source:
            return self.table(but=level_id)
        if source == level_id or source not in self.accepted():
            raise ValueError(f"cell {source} is not another accepted cell, so there is nothing to match to")
        return Table(self._cells([source]))

    def area_table(self, level_id: str, polygon: list[list[float]]) -> Table:
        """From one area of one accepted cell (canvas px), for the lasso."""
        if level_id not in self.accepted():
            raise ValueError(f"cell {level_id} is not accepted, so it has no colours to align to")
        with _CACHE_LOCK:
            original, accepted, _ = _load_cell(self.root, level_id)
        mask = np.zeros(original.shape[:2], np.uint8)
        points = np.rint(np.asarray(polygon, dtype=np.float32) / SCALE).astype(np.int32)
        cv2.fillPoly(mask, [points], 1)
        inside = (mask > 0) & (accepted.sum(axis=2) > 0) & (original.sum(axis=2) > 0)
        if not inside.any():
            raise ValueError(f"the area picked in cell {level_id} has no land in it")
        return Table([CellPairs.of(original[inside], accepted[inside])], min_bin=1)

    # -- how far a cell is ------------------------------------------------------------------

    def usual_limit(self) -> float | None:
        """90th percentile of the accepted cells' own distance from the map, each scored against
        the others (about 4000 spots a cell). None under ``MIN_CELLS``. Kept until a cell changes."""
        ids = self.teachers()
        if len(ids) < MIN_CELLS:
            return None
        cells = self._cells(ids)
        key = tuple(id(cell) for cell in cells)
        if self._limit[0] != key:
            scores = []
            for k, cell in enumerate(cells):
                if not len(cell.original):
                    continue
                step = max(1, len(cell.original) // 4000)
                expected, _ = Table(cells[:k] + cells[k + 1 :]).expected(cell.original[::step])
                scores.append(float(_size_of(cell.accepted[::step] - expected).mean()))
            self._limit = (key, float(np.percentile(scores, 90)) if scores else None)
        return self._limit[1]

    def score(self, level_id: str, picture: Image.Image) -> dict[str, Any]:
        """How far ``picture`` (on the cell's canvas) is from its original and from the map, and
        its main colours. ``_heat`` is the per-place distance, for :meth:`heat_png`."""
        from .colour_align import _painted

        paths = level_paths(self.root, level_id)
        rgb = np.asarray(picture.convert("RGB"))
        with Image.open(paths["dense_template"]) as o, Image.open(paths["core_mask"]) as c:
            original, core = np.asarray(o.convert("RGB")), np.asarray(c.convert("L")) > 0
        if rgb.shape != original.shape:
            raise ValueError("the picture is not the size of the cell's canvas")
        both = _painted(rgb) & _painted(original)
        low_o, _ = painted_low(original, both)
        low_n, _ = painted_low(rgb, both)
        _, own = painted_low(rgb, both & core)
        if not own.any():
            raise ValueError("nothing painted in this cell")
        o, n = low_o[own], low_n[own]
        table = self.table(but=level_id)
        expected, distance = table.expected(o)
        trust = known(distance)
        limit = self.usual_limit()
        covered = trust > 0.5
        out: dict[str, Any] = {
            "cells": table.cells,
            "from_original": round(float(_size_of(n - o).mean()), 1),
            "from_original_words": in_words((n - o).mean(axis=0)),
            "known_share": round(float(covered.mean()), 3),
            "from_map": None, "from_map_words": "", "limit": None, "unusual": False,
        }
        if table.cells >= MIN_CELLS and covered.any():
            off = n[covered] - expected[covered]
            out["from_map"] = round(float(_size_of(off).mean()), 1)
            out["from_map_words"] = in_words(off.mean(axis=0))
            if limit is not None:
                out["limit"] = round(limit, 1)
                out["unusual"] = bool(out["from_map"] > limit)
        rows = []
        for group in _main_colours(o):
            usual = float(trust[group].mean()) > 0.5 and table.cells > 0
            here, normal = n[group].mean(axis=0), expected[group].mean(axis=0)
            rows.append({"share": round(len(group) / len(o), 3), "original": _hex(o[group].mean(axis=0)),
                         "usual": _hex(normal) if usual else None,
                         "here": _hex(here),
                         # As Lab, for the fix a suggestion makes (here -> usual).
                         "here_lab": [round(float(v), 2) for v in here],
                         "usual_lab": [round(float(v), 2) for v in normal] if usual else None})
        out["swatches"] = rows
        use_map = out["from_map"] is not None
        place = np.zeros(own.shape, np.float32)
        place[own] = _size_of(n - np.where(covered[:, None], expected, o)) if use_map else _size_of(n - o)
        out["_heat"] = (place, own, rgb.shape[:2])
        return out


REGION_MODES = ("leave", "padding", "cell")


def check_regions(regions: Any) -> list[dict[str, Any]]:
    """Lasso areas as the page sends them: polygon (canvas px), mode, strength, and for "cell" the
    other cell and the area picked in it."""
    def polygon(points: Any) -> list[list[float]]:
        out = [[float(x), float(y)] for x, y in points or []]
        if len(out) < 3:
            raise ValueError("an area needs at least 3 points")
        return out

    checked = []
    for region in regions or []:
        mode = region.get("mode")
        if mode not in REGION_MODES:
            raise ValueError(f"an area's choice must be one of {REGION_MODES}, got {mode!r}")
        item = {"polygon": polygon(region.get("polygon")), "mode": mode,
                "strength": min(1.0, max(0.0, float(region.get("strength", 1.0))))}
        if mode == "cell":
            item["cell"] = str(region.get("cell") or "").zfill(2)
            item["cell_polygon"] = polygon(region.get("cell_polygon"))
        checked.append(item)
    return checked


def with_tables(reference: ColourReference, regions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The areas ready for ``align_safe``: a "cell" one with the table learned from its area."""
    return [dict(r, table=reference.area_table(r["cell"], r["cell_polygon"])) if r["mode"] == "cell" else r
            for r in regions]


def heat_png(heat: tuple) -> bytes:
    """Distance per place as a see-through picture: nothing up to 3, full red from 20."""
    place, own, (height, width) = heat
    strength = np.clip((place - 3.0) / 17.0, 0.0, 1.0)
    rgba = np.zeros(place.shape + (4,), np.uint8)
    rgba[..., 0] = 255
    rgba[..., 1] = (190 * (1 - strength)).astype(np.uint8)
    rgba[..., 3] = (200 * strength * own).astype(np.uint8)
    buffer = io.BytesIO()
    Image.fromarray(cv2.resize(rgba, (width, height), interpolation=cv2.INTER_LINEAR)).save(
        buffer, format="PNG", compress_level=1)
    return buffer.getvalue()
