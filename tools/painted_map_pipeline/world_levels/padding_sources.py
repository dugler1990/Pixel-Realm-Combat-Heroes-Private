"""Which cells give a cell its padding, where, and whether they have yet.

Read-only, geometry only: the same ``shared_strip`` that ``package_refresher`` builds the padding
from, for every other cell, accepted or not. Corner neighbours count (the refresher takes every
accepted cell that overlaps, not only the edge connections). Used by the review page's padding
panel. Nothing here writes into the run except ``set_later`` (``review_marks.json``).
"""

from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from .masks import overlap_on_canvas, shared_strip
from .models import LevelState
from .package_refresher import _load_context
from .state_store import atomic_write_json, read_json

# One colour per neighbour within a cell (_assign_sides): not the same side on every cell. y is down.
DIRECTIONS = ("E", "NE", "N", "NW", "W", "SW", "S", "SE")
COLOURS = {
    "N": (255, 70, 70), "NE": (255, 160, 0), "E": (255, 235, 0), "SE": (60, 220, 60),
    "S": (0, 200, 255), "SW": (70, 110, 255), "W": (180, 90, 255), "NW": (255, 80, 200),
}
MARKS_FILE = "review_marks.json"


def _centre(points, scaled) -> tuple[float, float]:
    xy = [scaled.point(p) for p in points]
    return sum(x for x, _ in xy) / len(xy), sum(y for _, y in xy) / len(xy)


def direction(dx: float, dy: float) -> str:
    """Compass direction of (dx, dy) with y down: E, NE, N, ..."""
    angle = math.degrees(math.atan2(-dy, dx)) % 360
    return DIRECTIONS[int(round(angle / 45)) % 8]


def _assign_sides(found: list[dict[str, Any]]) -> None:
    """A side (and so a colour) per neighbour, each different. Land centres are uneven, so two
    neighbours can point the same way (a cell and its corner neighbour); the closest pair of
    neighbour and free side is taken first, so each gets the nearest side still free."""
    free = set(DIRECTIONS)
    pairs = sorted(
        (min(abs(item["angle"] - 45 * k) % 360, 360 - abs(item["angle"] - 45 * k) % 360), n, DIRECTIONS[k])
        for n, item in enumerate(found) for k in range(8)
    )
    done: set[int] = set()
    for _, n, side in pairs:
        if n in done or side not in free:
            continue
        found[n]["side"] = side
        free.discard(side)
        done.add(n)
    for n, item in enumerate(found):  # more than 8 neighbours: share colours rather than fail
        if n not in done:
            item["side"] = direction(math.cos(math.radians(item["angle"])), -math.sin(math.radians(item["angle"])))


def _hex(colour: tuple[int, int, int]) -> str:
    return "#%02x%02x%02x" % colour


class PaddingSources:
    """Per run: the strips between cells (geometry, never changes) and their state (read fresh)."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self._strips: dict[str, list[dict[str, Any]]] = {}
        self._context = None

    def _load(self):
        if self._context is None:
            self._context = _load_context(self.root)
        return self._context

    def strips(self, level_id: str) -> list[dict[str, Any]]:
        """Every other cell with a strip on ``level_id``: id, side, mask on its canvas, px."""
        if level_id not in self._strips:
            _, _, levels, scaled, _, transforms = self._load()
            if level_id not in levels:
                raise KeyError(level_id)
            target = levels[level_id]
            here = _centre(target.core_polygon, scaled)
            found = []
            for other_id in sorted(levels):
                if other_id == level_id:
                    continue
                strip = shared_strip(target, levels[other_id], scaled)
                if strip is None:
                    continue
                mask = np.asarray(overlap_on_canvas(strip, transforms[level_id])) > 0
                if not mask.any():
                    continue
                there = _centre(levels[other_id].core_polygon, scaled)
                found.append({
                    "id": other_id,
                    "angle": math.degrees(math.atan2(-(there[1] - here[1]), there[0] - here[0])) % 360,
                    "mask": mask,
                    "pixels": int(mask.sum()),
                })
            _assign_sides(found)
            self._strips[level_id] = found
        return self._strips[level_id]

    def sources(self, level_id: str, used: set[str]) -> dict[str, Any]:
        """The padding panel: each source with its colour and status. ``used`` = the ids in the
        shown attempt's padding (its job's ``neighbor_sources``)."""
        states = read_json(self.root / "run.json").get("levels", {})
        rows = []
        for item in self.strips(level_id):
            accepted = states.get(item["id"], {}).get("state") == LevelState.ACCEPTED.value
            status = "used" if item["id"] in used else ("ready" if accepted else "not done")
            rows.append({
                "id": item["id"], "side": item["side"], "colour": _hex(COLOURS[item["side"]]),
                "pixels": item["pixels"], "status": status,
            })
        return {
            "level": level_id,
            "sources": rows,
            "accepted": sum(1 for r in rows if r["status"] != "not done"),
            "used": sum(1 for r in rows if r["status"] == "used"),
        }

    def map_png(self, level_id: str) -> bytes:
        """Canvas-size PNG: each strip in its side's colour, half see-through, edge solid."""
        import cv2

        rows = self.strips(level_id)
        if not rows:
            shape = (1, 1)
        else:
            shape = rows[0]["mask"].shape
        rgba = np.zeros(shape + (4,), dtype=np.uint8)
        for item in rows:
            mask = item["mask"]
            colour = COLOURS[item["side"]]
            rgba[mask, :3] = colour
            rgba[mask, 3] = 110
            edge = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_GRADIENT,
                                    np.ones((7, 7), np.uint8)) > 0
            rgba[edge, :3] = colour
            rgba[edge, 3] = 255
        buffer = io.BytesIO()
        Image.fromarray(rgba).save(buffer, format="PNG", compress_level=1)
        return buffer.getvalue()

    # -- postpone ---------------------------------------------------------------------------

    def later(self) -> set[str]:
        path = self.root / MARKS_FILE
        return set(read_json(path).get("later", [])) if path.is_file() else set()

    def set_later(self, level_id: str, on: bool) -> set[str]:
        marks = self.later()
        if on:
            marks.add(level_id)
        else:
            marks.discard(level_id)
        atomic_write_json(self.root / MARKS_FILE, {"later": sorted(marks)})
        return marks

    def best_next(self, level_ids: list[str]) -> dict[str, Any]:
        """The cell not accepted yet with the most accepted neighbours (ties: lowest id)."""
        states = read_json(self.root / "run.json").get("levels", {})

        def accepted(lid: str) -> bool:
            return states.get(lid, {}).get("state") == LevelState.ACCEPTED.value

        best = None
        for lid in level_ids:
            if accepted(lid):
                continue
            count = sum(1 for item in self.strips(lid) if accepted(item["id"]))
            if best is None or count > best[1]:
                best = (lid, count)
        if best is None:
            return {"id": None, "accepted_neighbours": 0}
        return {"id": best[0], "accepted_neighbours": best[1]}
