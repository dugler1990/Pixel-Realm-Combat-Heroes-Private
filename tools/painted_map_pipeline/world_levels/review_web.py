"""The level review page: review_run's loop in the browser, plus dragging the padding into line.

Every action runs the same orchestrate commands as the console loop (review_run), with the
same arguments, so the two agree. Use one of them at a time on a run: both write run.json and
job.json. Commands run in a background thread of this process, one at a time; while one runs
the page only asks for progress. Listens on 127.0.0.1 only. Re-place and accept run inside
this process (``_call_here``), so a pipeline code change needs the page restarted; generate
runs as its own process.

Each level is pinned to one attempt. Re-place, the images and accept all use that attempt's
own files, never merely the newest job on disk.
"""

from __future__ import annotations

import base64
import contextlib
import io
import json
import re
import threading
import time
import traceback
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

from PIL import Image

from .assemble import assemble_world
from .checks import format_report, run_checks
from .pod_upscale import (
    PodError,
    SystemRemote,
    connect_session,
    host_of,
    prepare_pod,
    run_hypir,
    target_for,
)
from .register_level import ensure_name, find_existing, taken_slots
from .job_builder import canvas_asset
from .review_run import (
    CommandFailed,
    _call,
    _candidate,
    _entry,
    _payload,
    attempt_of,
    parse_retry,
    reingest_args,
)
from .padding_sources import PaddingSources
from .state_store import atomic_write_json, read_json

Image.MAX_IMAGE_PIXELS = None

WEB_DIR = Path(__file__).resolve().parent / "web"
STATIC = {
    "review.html": "text/html; charset=utf-8",
    "leaflet/leaflet.js": "text/javascript; charset=utf-8",
    "leaflet/leaflet.css": "text/css; charset=utf-8",
}
# Where `python -m tools...` resolves from.
REPO = Path(__file__).resolve().parents[3]
IMAGE_KINDS = ("raw", "padding", "result", "overlay")
FIT_IMAGES = ("outline", "holes", "piece")  # drawn from the masks, not files: no version of their own
COLOUR_IMAGES = ("colour_preview", "colour_heat")  # worked out, not files (colour_align, colour_reference)
REGIONS_FILE = "colour_regions.json"
FIXES_FILE = "colour_edits.json"
# The blend (PLAN_seam_blend.md): work files beside the attempt until Use / Discard; settings per run.
BLEND_DIR = "blend"
BLEND_FILES = ("colour.png", "blended.png", "made.json")
BLEND_SETTINGS = "blend_settings.json"
SOURCE_IMAGES = ("padding_map", "original", "original_lines", "area")  # per cell, not per attempt
# LevelSelection.grid_rows / grid_columns. A card exists only inside this grid.
MENU_ROWS, MENU_COLS = 3, 4
_SLUG = re.compile(r"^[A-Za-z0-9_]+$")


def _parse_offset(text: str | None) -> tuple[int, int]:
    """``"dx,dy"`` (missing: 0, 0)."""
    if not text:
        return (0, 0)
    parts = [int(v) for v in str(text).split(",")]
    if len(parts) != 2:
        raise ValueError("the offset is dx,dy")
    return parts[0], parts[1]


def save_small(world: Image.Image, dest: Path, scale: int = 8) -> None:
    """The stitched map at 1/8, for the studio's Build tab."""
    world.resize((max(1, world.width // scale), max(1, world.height // scale)), Image.LANCZOS).save(dest)


class _PodSession:
    """The Connect line for this page process. Not written to disk."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.remote: Any = None
        self.host = ""
        self.phase = "idle"
        self.detail = "Paste the RunPod SSH line and press Connect."

    def mark(self, phase: str, detail: str) -> None:
        with self._lock:
            self.phase = phase
            self.detail = detail

    def ready(self, host: str, remote: Any, detail: str) -> None:
        with self._lock:
            self.remote = remote
            self.host = host
            self.phase = "ready"
            self.detail = detail

    def clear(self) -> None:
        with self._lock:
            self.remote = None
            self.host = ""
            self.phase = "idle"
            self.detail = "Disconnected. The pod is still running until you stop it in RunPod."

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {"phase": self.phase, "detail": self.detail, "host": self.host,
                    "connected": self.remote is not None}


class RunProgress:
    """What the background command is doing; read by the page without waiting for it."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data: dict[str, Any] = {"running": False}

    def start(self, level_id: str, label: str) -> None:
        with self._lock:
            self._data = {"running": True, "level": level_id, "label": label,
                          "error": None, "message": None, "started": time.time()}

    def update(self, **values: Any) -> None:
        with self._lock:
            self._data.update(values)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return json.loads(json.dumps(self._data))

    @property
    def running(self) -> bool:
        with self._lock:
            return bool(self._data.get("running"))


def _call_here(*args: str, fatal: bool = False, cwd: str | Path | None = None,
               main: Callable[[list[str]], None] | None = None) -> dict:
    """Run an orchestrate subcommand inside this process; same answer as ``_call``.

    A fresh Python per press has to load numpy / scipy / cv2 again, which took up to 80 s when
    Windows had them off disk (2026-11-14, level 06). Here they are loaded once. The price:
    a code change to the pipeline needs the page restarted. A refusal (any exception, or a
    non-zero exit) becomes CommandFailed with its message, as ``_call`` does with fatal=False.
    """
    if main is None:
        from .orchestrate import main
    printed = io.StringIO()
    try:
        with contextlib.redirect_stdout(printed):
            main(list(args))
    except SystemExit as stop:
        if stop.code not in (None, 0):
            raise CommandFailed(stop.code if isinstance(stop.code, str) else f"{args[0]} failed")
    except Exception as exc:
        traceback.print_exc()
        raise CommandFailed(f"{type(exc).__name__}: {exc}") from exc
    return _payload(printed.getvalue())


def _publish_playable(png: Path, slug: str, title: str, slot: tuple[int, int] | None,
                      repo: Path = REPO) -> dict:
    """Build the playable TMX from the stitched image and put it on ``repo``'s selection grid.

    Same path as ``orchestrate assemble --level-dir``. Tile size 150, so the ground draws at
    the size it was stitched. A level that already has a slot keeps it when ``slot`` is None.
    """
    from argparse import Namespace

    from .orchestrate import _build_and_register

    args = Namespace(
        tile_size=150,
        width_tiles=None,
        height_tiles=None,
        level_dir=str(repo / "levels" / "Frostreach" / slug),
        template_dir=str(repo / "levels" / "Frostreach" / "ice_wall_gate"),
        no_register=False,
        level_number=None,
        slot=None if slot is None else f"{slot[0]},{slot[1]}",
    )
    with Image.open(png) as opened:
        size = opened.size
    result = _build_and_register(args, None, Path(png), size, repo=repo)
    if ensure_name(repo, int(result["level_number"]), title):
        result.setdefault("changed", []).append(str(Path("Code") / "level_layouts.py"))
    result["card_name"] = title
    return result


def _warm_up() -> None:
    """Load the pipeline in the background at start, so the first press does not wait for it."""
    try:
        from . import orchestrate  # noqa: F401
    except Exception:
        traceback.print_exc()


def _version(path: Path | None) -> int | None:
    return path.stat().st_mtime_ns if path is not None and path.is_file() else None


class ReviewPage:
    """The run, the settings per level, and the one background command, behind one lock."""

    def __init__(
        self,
        root: str | Path,
        levels: list[str],
        *,
        feather: int = 0,
        prompt_file: str | None = None,
        call: Callable[..., dict] | None = None,
        generate_call: Callable[..., dict] | None = None,
        checks: Callable[..., dict] = run_checks,
        assemble: Callable[..., tuple] | None = None,
        publish: Callable[..., dict] | None = None,
        slots: Callable[[Path], set] | None = None,
        existing: Callable[..., Any] | None = None,
        remote_factory: Callable[..., Any] | None = None,
        repo: str | Path | None = None,
        progress: RunProgress | None = None,
    ) -> None:
        self.root = Path(root).resolve()
        # The game repo Add to menu writes into: the studio's --repo; alone, the repo of this code.
        self.repo = Path(repo).resolve() if repo else REPO
        self.levels = list(levels)
        self.default_feather = int(feather)
        self.prompt_file = prompt_file
        # Re-place and accept run in this process (fast). Generate keeps its own process: it
        # runs for minutes against the API and must not hold this one's stdout. A ``call``
        # passed in (tests) is used for everything unless ``generate_call`` is given too.
        self.call = call or _call_here
        self.generate_call = generate_call or call or _call
        self.checks_fn = checks
        # The whole run, not the level on screen. Image only: no TMX, no game tables.
        self.assemble_fn = assemble or assemble_world
        self.publish_fn = publish or (lambda png, slug, title, slot:
                                      _publish_playable(png, slug, title, slot, self.repo))
        self.slots_fn = slots or taken_slots
        self.existing_fn = existing or find_existing
        # Builds the SSH remote for a parsed Connect line. Tests pass a fake.
        self.remote_factory = remote_factory or SystemRemote
        self.pod = _PodSession()
        self.lock = threading.Lock()
        # One status for the server when the studio hands its own in; alone, the page's own.
        self.run = progress or RunProgress()
        self.settings: dict[str, dict[str, Any]] = {}
        self.reports: dict[tuple[str, int], str] = {}
        self._padding_cache: dict[tuple[str, int, int], bytes] = {}
        self._lines_cache: dict[str, Any] = {}
        self._area_cache: dict[str, Any] = {}
        self._piece_cache: dict[str, Any] = {}
        self._original_cache: dict[str, Any] = {}
        self._fit_cache: dict[str, Any] = {}
        self._sources: PaddingSources | None = None
        self._reference: Any = None
        self._colour_lock = threading.Lock()
        self._colour_cache: dict[str, tuple[Any, Any]] = {}  # what -> (key, value), newest only

    # -- files ----------------------------------------------------------------------------

    def _level(self, level_id: str) -> str:
        if level_id not in self.levels:
            raise KeyError(level_id)
        return level_id

    def _level_dir(self, level_id: str) -> Path:
        return self.root / "levels" / level_id

    def attempts(self, level_id: str) -> list[int]:
        """Attempts with a generation to place, oldest first."""
        found = (attempt_of(p) for p in (self._level_dir(level_id) / "jobs").glob("attempt_*/generated.png"))
        return sorted(n for n in found if n is not None)

    def _job_dir(self, level_id: str, attempt: int) -> Path:
        return self._level_dir(level_id) / "jobs" / f"attempt_{attempt:03d}"

    def _attempt_dir(self, level_id: str, attempt: int) -> Path:
        return self._level_dir(level_id) / "attempts" / f"attempt_{attempt:03d}"

    def _job(self, level_id: str, attempt: int) -> dict[str, Any]:
        path = self._job_dir(level_id, attempt) / "job.json"
        return read_json(path) if path.is_file() else {}

    def _image_path(self, level_id: str, attempt: int, kind: str) -> Path | None:
        if kind == "raw":
            return self._job_dir(level_id, attempt) / "generated.png"
        if kind == "padding":
            return canvas_asset(self._job_dir(level_id, attempt), "locked_pixels")
        if kind == "result":
            placed = self._job(level_id, attempt).get("placement_path")
            if placed and Path(placed).is_file():
                return Path(placed)
            return self._attempt_dir(level_id, attempt) / "current.png"
        if kind == "overlay":
            return self._attempt_dir(level_id, attempt) / "footprint_overlay.png"
        raise KeyError(kind)

    def padding_png(self, level_id: str, attempt: int) -> bytes:
        """The padding as a PNG, transparent outside the locked mask. Cached per file time."""
        job_dir = self._job_dir(level_id, attempt)
        pixels, mask = canvas_asset(job_dir, "locked_pixels"), canvas_asset(job_dir, "locked_mask")
        key = (str(job_dir), _version(pixels) or 0, _version(mask) or 0)
        if key not in self._padding_cache:
            with Image.open(pixels) as colour, Image.open(mask) as alpha:
                picture = colour.convert("RGBA")
                picture.putalpha(alpha.convert("L"))
            buffer = io.BytesIO()
            picture.save(buffer, format="PNG", compress_level=1)
            self._padding_cache = {key: buffer.getvalue()}  # one level open at a time
        return self._padding_cache[key]

    # -- the whole area (PLAN_review_whole_area.md) -------------------------------------------

    def _source_map(self) -> tuple[Path, Path] | None:
        """The picture this run's levels were cut from and the plan that cuts it, when both are
        on this machine."""
        path = self.root / "config.resolved.json"
        config = read_json(path) if path.is_file() else {}
        world, plan = (Path(str(config.get(key) or "")) for key in ("world_map", "level_plan"))
        return (world, plan) if world.is_file() and plan.is_file() else None

    def area(self, level_id: str) -> dict[str, Any] | None:
        """Where the source map sits in this level's canvas pixels, with every level's outline in
        the same pixels. None when the map, the plan or the level's transform is missing."""
        source = self._source_map()
        manifest = self._level_dir(level_id) / "manifest.json"
        if source is None or not manifest.is_file():
            return None
        world, plan = source
        key = (level_id, _version(world), _version(plan), _version(manifest))
        if self._area_cache.get("key") != key:
            from .coordinates import ScaledSpace
            from .plan_loader import load_level_plan

            transform = read_json(manifest).get("transform") or {}
            if not {"scale", "scaled_crop_origin", "canvas_offset"} <= set(transform):
                return None
            scaled = ScaledSpace(transform["scale"])
            dx, dy = (int(transform["canvas_offset"][n]) - int(transform["scaled_crop_origin"][n])
                      for n in (0, 1))
            with Image.open(world) as opened:
                size = opened.size
            levels = [{"id": other, "points": [[scaled.coordinate(x) + dx, scaled.coordinate(y) + dy]
                                               for x, y in spec.core_polygon]}
                      for other, spec in load_level_plan(plan, size).items()]
            self._area_cache = {"key": key, "area": {
                "x": dx, "y": dy, "width": scaled.coordinate(size[0]), "height": scaled.coordinate(size[1]),
                "v": _version(world), "levels": levels}}
        return self._area_cache["area"]

    def shape(self, level_id: str) -> dict[str, Any] | None:
        """The level's own outline and its padding line (the generation polygon), in canvas
        pixels. None when the level's transform is missing."""
        manifest = self._level_dir(level_id) / "manifest.json"
        data = read_json(manifest) if manifest.is_file() else {}
        transform = data.get("transform") or {}
        if not {"scale", "scaled_crop_origin", "canvas_offset"} <= set(transform):
            return None
        from .coordinates import ScaledSpace

        scaled = ScaledSpace(transform["scale"])
        dx, dy = (int(transform["canvas_offset"][n]) - int(transform["scaled_crop_origin"][n])
                  for n in (0, 1))

        def points(key: str) -> list[list[int]]:
            return [[scaled.coordinate(x) + dx, scaled.coordinate(y) + dy] for x, y in data.get(key) or ()]

        return {"level": points("core_polygon_world"), "padding": points("generation_polygon_world")}

    def original_png(self, level_id: str) -> bytes:
        """The original cut to the level and its padding (``masks/generation.png``). The rest of
        ``dense_template.png`` is neighbouring map that fills the frame for the model; it is not
        the level, and shown behind the generation it reads as a different shape (07/01: 2.2x the
        level). Cached per file time."""
        level_dir = self._level_dir(level_id)
        path, shape = level_dir / "dense_template.png", level_dir / "masks" / "generation.png"
        key = (str(path), _version(path), _version(shape))
        if self._original_cache.get("key") != key:
            with Image.open(path) as opened:
                picture = opened.convert("RGBA")
            if shape.is_file():
                with Image.open(shape) as opened:
                    inside = opened.convert("L")
                if inside.size == picture.size:
                    picture.putalpha(Image.composite(picture.getchannel("A"), Image.new("L", picture.size, 0),
                                                     inside.point(lambda v: 255 if v else 0)))
            buffer = io.BytesIO()
            picture.save(buffer, format="PNG", compress_level=1)
            self._original_cache = {"key": key, "png": buffer.getvalue()}
        return self._original_cache["png"]

    def piece_png(self, level_id: str, attempt: int) -> bytes:
        """The placed image, transparent outside the level's shape. Cached per file time."""
        placed = self._image_path(level_id, attempt, "result")
        shape = canvas_asset(self._job_dir(level_id, attempt), "generation_mask")
        if not placed.is_file():
            raise KeyError(f"no result image for level {level_id} attempt {attempt}")
        key = (str(placed), _version(placed), _version(shape))
        if self._piece_cache.get("key") != key:
            with Image.open(placed) as colour, Image.open(shape) as alpha:
                picture = colour.convert("RGBA")
                picture.putalpha(alpha.convert("L"))
            buffer = io.BytesIO()
            picture.save(buffer, format="PNG", compress_level=1)
            self._piece_cache = {"key": key, "png": buffer.getvalue()}
        return self._piece_cache["png"]

    # -- shape fit (the Align view's outline, holes and best offset) ------------------------

    def _fit(self, level_id: str, attempt: int):
        """The attempt's ShapeFit, kept for the attempt on screen (rebuilt if its files change)."""
        from .shape_fit import ShapeFit

        job_dir = self._job_dir(level_id, attempt)
        raw = self._image_path(level_id, attempt, "raw")
        shape = canvas_asset(job_dir, "generation_mask")
        cell = canvas_asset(job_dir, "pending_mask")
        key = (str(job_dir), _version(raw), _version(shape), _version(cell))
        if self._fit_cache.get("key") != key:
            import numpy as np

            with Image.open(raw) as r, Image.open(shape) as s, Image.open(cell) as c:
                fit = ShapeFit(np.asarray(r.convert("RGB")), np.asarray(s.convert("L")) > 0,
                               np.asarray(c.convert("L")) > 0)
            self._fit_cache = {"key": key, "fit": fit, "outline": None}
        return self._fit_cache

    def fit(self, level_id: str, attempt: int, offset: str | None, best: bool) -> dict[str, Any]:
        """Holes a cut leaves at ``offset`` (and, with ``best``, the offset with the fewest)."""
        level_id = self._level(level_id)
        renderer = self._job(level_id, attempt).get("renderer", "warp")
        if renderer != "warp":
            raise ValueError(f"a padding offset needs the warp renderer; this attempt used {renderer}")
        fit = self._fit(level_id, attempt)["fit"]
        out = {"current": fit.score(_parse_offset(offset))}
        if best:
            out["best"] = fit.best()
        return out

    def _png(self, rgba) -> bytes:
        buffer = io.BytesIO()
        Image.fromarray(rgba, "RGBA").save(buffer, format="PNG", compress_level=1)
        return buffer.getvalue()

    def outline_png(self, level_id: str, attempt: int) -> bytes:
        """The level's shape (what the cut keeps) as a yellow line, transparent elsewhere."""
        import cv2
        import numpy as np

        cache = self._fit(level_id, attempt)
        if cache["outline"] is None:
            shape = cache["fit"].shape.astype(np.uint8)
            edge = cv2.morphologyEx(shape, cv2.MORPH_GRADIENT, np.ones((5, 5), np.uint8)) > 0
            rgba = np.zeros(shape.shape + (4,), dtype=np.uint8)
            rgba[edge] = (255, 220, 0, 255)
            cache["outline"] = self._png(rgba)
        return cache["outline"]

    def holes_png(self, level_id: str, attempt: int, offset: str | None) -> bytes:
        """The holes a cut leaves at ``offset``, in pink, drawn 2 px thicker so they show
        when zoomed out."""
        import cv2
        import numpy as np

        holes = self._fit(level_id, attempt)["fit"].holes(_parse_offset(offset))
        thick = cv2.dilate(holes.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        rgba = np.zeros(holes.shape + (4,), dtype=np.uint8)
        rgba[thick] = (255, 60, 255, 255)
        return self._png(rgba)

    # -- padding sources and postpone (PLAN_review_padding.md) --------------------------------

    def _padding(self) -> PaddingSources:
        if self._sources is None:
            self._sources = PaddingSources(self.root)
        return self._sources

    def padding_sources(self, level_id: str, attempt: Any = None) -> dict[str, Any]:
        """Each cell whose strip overlaps this one: side, colour, px, used / ready / not done."""
        level_id = self._level(level_id)
        used: set[str] = set()
        if attempt not in (None, ""):
            used = {str(item.get("neighbor_id")) for item in
                    self._job(level_id, int(attempt)).get("neighbor_sources", [])}
        out = self._padding().sources(level_id, used)
        out["later"] = level_id in self._padding().later()
        return out

    def postpone(self, level_id: str, body: dict[str, Any]) -> dict[str, Any]:
        level_id = self._level(level_id)
        marks = self._padding().set_later(level_id, bool(body.get("later", True)))
        return {"level": level_id, "later": sorted(marks)}

    def best_next(self) -> dict[str, Any]:
        return self._padding().best_next(self.levels)

    # -- colours (PLAN_colour_control.md) -----------------------------------------------------

    def _colours(self):
        from .colour_reference import ColourReference

        if self._reference is None:
            self._reference = ColourReference(self.root)
        return self._reference

    def _once(self, what: str, key: Any, work: Callable[[], Any]) -> Any:
        """Work out once and keep the newest: the picture and its numbers are asked for together."""
        with self._colour_lock:
            kept = self._colour_cache.get(what)
            if kept is None or kept[0] != key:
                self._colour_cache[what] = kept = (key, work())
            return kept[1]

    def _regions_path(self, level_id: str, attempt: int) -> Path:
        return self._attempt_dir(level_id, attempt) / REGIONS_FILE

    def regions(self, level_id: str, attempt: int) -> list[dict[str, Any]]:
        path = self._regions_path(level_id, attempt)
        return read_json(path).get("regions", []) if path.is_file() else []

    def save_regions(self, level_id: str, body: dict[str, Any]) -> dict[str, Any]:
        from .colour_reference import check_regions

        level_id = self._level(level_id)
        attempt = int(body["attempt"])
        if attempt not in self.attempts(level_id):
            raise KeyError(f"level {level_id} has no attempt {attempt}")
        regions = check_regions(body.get("regions"))
        path = self._regions_path(level_id, attempt)
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(path, {"regions": regions})
        return {"regions": regions}

    # -- colours fixed by hand (colour_edits.py) ----------------------------------------------

    def _fixes_path(self, level_id: str, attempt: int) -> Path:
        return self._attempt_dir(level_id, attempt) / FIXES_FILE

    def fixes(self, level_id: str, attempt: int) -> list[dict[str, Any]]:
        path = self._fixes_path(level_id, attempt)
        return read_json(path).get("fixes", []) if path.is_file() else []

    @staticmethod
    def _shown(fixes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """With the colours as the page draws them."""
        from .colour_edits import hex_of

        return [dict(fix, hex=hex_of(fix["colour"]), target_hex=hex_of(fix["target"])) for fix in fixes]

    def save_fixes(self, level_id: str, body: dict[str, Any]) -> dict[str, Any]:
        """Kept beside the attempt; the picture changes when it is placed again."""
        from .colour_edits import check_fixes, finished

        attempt = int(body["attempt"])
        if attempt not in self.attempts(level_id):
            raise KeyError(f"level {level_id} has no attempt {attempt}")
        fixes = finished(check_fixes(body.get("fixes")))
        path = self._fixes_path(level_id, attempt)
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(path, {"fixes": fixes})
        return {"fixes": self._shown(fixes)}

    def _fixer(self, level_id: str, body: dict[str, Any]):
        """What a Re-place with the page's settings would give before any fix, kept for the last
        settings asked for: the first picture after a change waits for the align."""
        import numpy as np
        from .colour_edits import Fixer
        from .result_ingest import placement_preview

        settings = self._placement(level_id, body)
        attempt = settings["attempt"]
        raw = self._image_path(level_id, attempt, "raw")
        if not raw.is_file():
            raise KeyError(f"no generation for level {level_id} attempt {attempt}")
        regions = self.regions(level_id, attempt)
        key = (level_id, json.dumps(settings), json.dumps(regions), _version(raw),
               _version(canvas_asset(self._job_dir(level_id, attempt), "locked_pixels")),
               tuple(self._colours().teachers()))

        def work():
            drawn, aligned, pasted, rest, new = placement_preview(
                self.root, level_id, raw, attempt=attempt, feather=settings["feather"],
                fit_to_mask=settings["warp"], cut_to_mask=settings["cut"],
                align_colours=settings["align"], colour_method=settings["colour_method"],
                colour_strength=settings["colour_strength"], colour_reach=settings["colour_reach"],
                colour_learn=settings["colour_learn"],
                colour_regions=self._regions_path(level_id, attempt) if regions else None,
                padding="all" if settings["padding"] else "none",
                padding_offset=tuple(settings["offset"]))
            with Image.open(self._level_dir(level_id) / "dense_template.png") as opened:
                original = np.asarray(opened.convert("RGB"))
            return Fixer(drawn, aligned, new, original=original,
                         table=lambda source: self._colours().fix_table(level_id, source)), pasted, rest

        return self._once("fixer", key, work)

    def _fixed(self, level_id: str, body: dict[str, Any], fixes: list[dict[str, Any]]):
        """The picture with these fixes, padding pasted (as a Re-place would give it)."""
        import numpy as np

        fixer, pasted, rest = self._fixer(level_id, body)
        out = fixer.apply(fixes)
        shown = np.where((rest >= 1)[..., None], out, pasted)
        fading = (rest > 0) & (rest < 1)
        moved = out[fading].astype(np.float32) - fixer.aligned[fading]
        shown[fading] = np.clip(np.rint(pasted[fading] + moved * rest[fading][:, None]), 0, 255).astype(np.uint8)
        return fixer, shown

    def fix_preview(self, level_id: str, body: dict[str, Any]) -> dict[str, Any]:
        """The live picture. ``show``: the fix whose share of the new cell to give, with outlines
        round its selection ("from") and round where its target colour is ("to").
        ``before``: send the picture without fixes too."""
        import cv2
        import numpy as np
        from .colour_edits import check_fixes

        def jpeg(rgb) -> str:
            _, data = cv2.imencode(".jpg", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [
                cv2.IMWRITE_JPEG_QUALITY, 95,
                cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444])
            return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")

        fixes = check_fixes(body.get("fixes"))
        fixer, shown = self._fixed(level_id, body, fixes)
        out: dict[str, Any] = {"picture": jpeg(shown)}
        if body.get("before"):
            out["before"] = jpeg(self._fixer(level_id, body)[1])
        show = body.get("show")
        if show is not None and 0 <= int(show) < len(fixes):
            fix = fixes[int(show)]
            weight = fixer.select(fix)
            out["share"] = round(fixer.share(weight), 4)
            png = lambda rgba: "data:image/png;base64," + base64.b64encode(self._png(rgba)).decode("ascii")  # noqa: E731
            _, before, rest = self._fixer(level_id, body)
            if not fix["whole"]:
                # Only where the fix lands: the padding is pasted over the rest.
                out["outline_from"] = png(fixer.outline(weight * fixer._down((rest > 0).astype(np.float32))))
            if fix["target"]:
                # On the picture before any fix, padding included.
                out["outline_to"] = png(fixer.outline(fixer.like(before, fix["target"], fix["alike"])))
        return out

    def fix_pick(self, level_id: str, body: dict[str, Any]) -> dict[str, Any]:
        """The colour at a click. ``source``: "drawn" (to select by), "shown" (the picture with the
        fixes sent) or an accepted cell's id (to match)."""
        import numpy as np
        from .colour_edits import check_fixes, colour_around, hex_of

        source, point = str(body.get("source") or "drawn"), body["point"]
        if source == "drawn":
            colour = self._fixer(level_id, body)[0].colour_at(point)
        elif source == "shown":
            colour = colour_around(self._fixed(level_id, body, check_fixes(body.get("fixes")))[1], point)
        else:
            with Image.open(self.accepted_image(self._level(source))) as opened:
                colour = colour_around(np.asarray(opened.convert("RGB")), point)
        return {"colour": colour, "hex": hex_of(colour)}

    def use_as_reference(self, level_id: str, body: dict[str, Any]) -> dict[str, Any]:
        level_id = self._level(level_id)
        excluded = self._colours().set_excluded(level_id, not bool(body.get("use", True)))
        return {"level": level_id, "excluded": sorted(excluded)}

    def _picture(self, level_id: str, attempt: int, which: str, offset: str | None) -> tuple[Image.Image, Any]:
        """The raw picture moved by the offset, or the placed one; and what identifies it."""
        from .result_ingest import _shift_black

        if which not in ("raw", "result"):
            raise ValueError("which picture: raw or result")
        path = self._image_path(level_id, attempt, which)
        if path is None or not path.is_file():
            raise KeyError(f"no {which} picture for level {level_id} attempt {attempt}")
        dx, dy = _parse_offset(offset) if which == "raw" else (0, 0)
        with Image.open(path) as opened:
            picture = opened.convert("RGBA")
        if which == "raw":
            picture = _shift_black(picture, -dx, -dy)
        return picture, (str(path), _version(path), dx, dy)

    def _score(self, level_id: str, attempt: int, which: str, offset: str | None) -> dict[str, Any]:
        path = self._image_path(level_id, attempt, which) if which in ("raw", "result") else None
        reference = self._colours()
        key = (level_id, attempt, which, offset if which == "raw" else None, _version(path),
               tuple(reference.teachers()))
        return self._once("score", key, lambda: reference.score(
            level_id, self._picture(level_id, attempt, which, offset)[0]))

    def colours(self, level_id: str, attempt: int, which: str, offset: str | None) -> dict[str, Any]:
        """How far the cell's colours are from its original and from the map; its main colours."""
        score = self._score(level_id, attempt, which, offset)
        out = {k: v for k, v in score.items() if not k.startswith("_")}
        reference = self._colours()
        accepted = reference.accepted()
        out.update({"level": level_id, "which": which, "accepted": accepted,
                    "is_accepted": level_id in accepted,
                    "teaches": level_id in reference.teachers()})
        return out

    def _preview(self, level_id: str, attempt: int, offset: str | None, reach: float, learn: str):
        from .colour_align import safe_preview
        from .colour_reference import with_tables

        reference, job_dir = self._colours(), self._job_dir(level_id, attempt)
        regions = self.regions(level_id, attempt)
        key = (level_id, attempt, offset, reach, learn, json.dumps(regions), tuple(reference.teachers()),
               _version(self._image_path(level_id, attempt, "raw")))

        def work():
            assets = {name: Image.open(canvas_asset(job_dir, name))
                      for name in ("locked_pixels", "locked_mask", "pending_mask")}
            original = table = None
            if learn != "padding":
                table = reference.table(but=level_id)
            if learn != "padding" or any(r["mode"] == "cell" for r in regions):
                original = Image.open(self._level_dir(level_id) / "dense_template.png")
            return safe_preview(
                self._picture(level_id, attempt, "raw", offset)[0], assets["locked_pixels"],
                assets["locked_mask"], assets["pending_mask"], reach=reach, learn=learn,
                original=original, table=table, regions=with_tables(reference, regions))

        return self._once("preview", key, work)

    def colour_shares(self, level_id: str, attempt: int, offset: str | None, reach: float, learn: str) -> dict[str, Any]:
        return self._preview(level_id, attempt, offset, reach, learn)[3]

    def colour_preview_png(self, level_id: str, attempt: int, offset: str | None, reach: float, learn: str) -> bytes:
        """Blue = aligned to the padding, green = to the map or another cell, orange = left alone."""
        import numpy as np

        padding, from_map, drawn, _ = self._preview(level_id, attempt, offset, reach, learn)
        left = np.clip(1.0 - padding - from_map, 0.0, 1.0)
        rgba = np.zeros(drawn.shape + (4,), dtype=np.uint8)
        for weight, colour in ((padding, (40, 120, 255)), (from_map, (40, 220, 90)), (left, (255, 140, 0))):
            rgba[..., :3] += (weight[..., None] * np.asarray(colour, np.float32)).astype(np.uint8)
        rgba[..., 3] = drawn * 120
        return self._png(rgba)

    def colour_heat_png(self, level_id: str, attempt: int, which: str, offset: str | None) -> bytes:
        from .colour_reference import heat_png

        return heat_png(self._score(level_id, attempt, which, offset)["_heat"])

    def accepted_image(self, level_id: str) -> Path:
        path = self._level_dir(level_id) / "accepted" / "image.png"
        if not path.is_file():
            raise KeyError(f"cell {level_id} is not accepted")
        return path

    def original_lines_png(self, level_id: str) -> bytes:
        """The original's outlines (cliffs, rivers, roads) as thin lines on a see-through canvas,
        to check that the generation's land sits where the original's does. Kept per file time."""
        import cv2
        import numpy as np

        path = self._level_dir(level_id) / "dense_template.png"
        key = ("lines", str(path), _version(path))
        if self._lines_cache.get("key") != key:
            with Image.open(path) as opened:
                grey = cv2.GaussianBlur(np.asarray(opened.convert("L")), (0, 0), 2)
            middle = float(np.median(grey[grey > 0])) if (grey > 0).any() else 128.0
            edges = cv2.Canny(grey, 0.66 * middle, 1.33 * middle)
            edges = cv2.dilate(edges, np.ones((2, 2), np.uint8)) > 0
            rgba = np.zeros(edges.shape + (4,), np.uint8)
            rgba[edges] = (0, 255, 255, 230)
            self._lines_cache = {"key": key, "png": self._png(rgba)}
        return self._lines_cache["png"]

    def image(self, level_id: str, kind: str, attempt: int, offset: str | None = None) -> Path | bytes:
        if kind == "padding_map":
            return self._padding().map_png(level_id)
        if kind == "original":
            return self.original_png(level_id)
        if kind == "original_lines":
            return self.original_lines_png(level_id)
        if kind == "area":
            source = self._source_map()
            if source is None:
                raise KeyError("this run's source map is not on this machine")
            return source[0]
        if kind == "piece":
            return self.piece_png(level_id, attempt)
        if kind == "padding":
            return self.padding_png(level_id, attempt)
        if kind == "outline":
            return self.outline_png(level_id, attempt)
        if kind == "holes":
            return self.holes_png(level_id, attempt, offset)
        path = self._image_path(level_id, attempt, kind)
        if path is None or not path.is_file():
            raise KeyError(f"no {kind} image for level {level_id} attempt {attempt}")
        return path

    # -- what the page shows ----------------------------------------------------------------

    def level_list(self) -> dict[str, Any]:
        states = read_json(self.root / "run.json").get("levels", {})
        later = self._padding().later()
        return {
            "cell_model": self.cell_model(),
            "levels": [
                {"id": lid, "state": states.get(lid, {}).get("state", "unknown"),
                 "attempts": len(self.attempts(lid)), "later": lid in later}
                for lid in self.levels
            ]
        }

    def _settings(self, level_id: str, attempt: int) -> dict[str, Any]:
        """The toggles for the attempt on screen: as last placed here, else as its job records."""
        saved = self.settings.get(level_id)
        if saved and saved["attempt"] == attempt:
            return saved
        job = self._job(level_id, attempt)
        placed = "placement_path" in job
        settings = {
            "attempt": attempt,
            "feather": int(job.get("placement_feather", 0)) if placed else self.default_feather,
            "warp": bool(job.get("placement_fit_to_mask", False)),
            "cut": bool(job.get("placement_cut_to_mask", False)),
            "align": bool(job.get("placement_align_colours", False)),
            "padding": job.get("placement_padding", "all") != "none",
            "offset": [int(v) for v in job.get("placement_padding_offset", [0, 0])],
            # Only an explicitly recorded method carries over. A placement aligned before the
            # methods existed was the swap, but carrying that over made the next Align colours
            # silently repeat the old method.
            "colour_method": (job.get("placement_colour_alignment") or {}).get("method", "match"),
            **self._safe_settings(job),
        }
        self.settings[level_id] = settings
        return settings

    @staticmethod
    def _safe_settings(job: dict[str, Any]) -> dict[str, Any]:
        """Safe align's settings, as the attempt was last placed with it, else the defaults."""
        done = job.get("placement_colour_alignment") or {}
        done = done if done.get("method") == "safe" else {}
        return {"colour_strength": float(done.get("strength", 1.0)),
                "colour_reach": float(done.get("reach", 32.0)),
                "colour_learn": done.get("learn")}

    def level_info(self, level_id: str, attempt: Any = None) -> dict[str, Any]:
        level_id = self._level(level_id)
        state = read_json(self.root / "run.json").get("levels", {}).get(level_id, {}).get("state")
        attempts = self.attempts(level_id)
        info: dict[str, Any] = {"id": level_id, "state": state, "attempts": attempts,
                                "attempt": None, "report": None}
        if not attempts:
            return info
        if attempt not in (None, ""):
            attempt = int(attempt)
            if attempt not in attempts:
                raise KeyError(f"level {level_id} has no attempt {attempt}")
        else:
            saved = self.settings.get(level_id)
            attempt = saved["attempt"] if saved and saved["attempt"] in attempts else attempts[-1]
        job = self._job(level_id, attempt)
        width, height = (int(v) for v in job.get("canvas_size", (0, 0)))
        raw = self._image_path(level_id, attempt, "raw")
        if raw.is_file():
            with Image.open(raw) as opened:
                raw_size = list(opened.size)
        else:
            raw_size = [width, height]
        # A frame attempt was generated on a window of the canvas: that window is where its raw
        # picture sits. Drawn at the canvas corner, it was off from everything else (07/01: 391 px).
        frame = job.get("frame") or {}
        raw_origin = [int(v) for v in frame.get("origin", (0, 0))]
        mask = canvas_asset(self._job_dir(level_id, attempt), "locked_mask")
        has_padding = False
        if mask.is_file():
            with Image.open(mask) as opened:
                has_padding = opened.convert("L").getbbox() is not None
        info.update({
            "attempt": attempt,
            "renderer": job.get("renderer", "warp"),
            "job_state": job.get("state"),
            "width": width,
            "height": height,
            "raw_size": raw_size,
            "raw_origin": raw_origin,
            "has_padding": has_padding,
            "settings": self._settings(level_id, attempt),
            "colour_alignment": job.get("placement_colour_alignment"),
            "placement": Path(job["placement_path"]).name if job.get("placement_path") else None,
            "images": {kind: _version(self._image_path(level_id, attempt, kind))
                       for kind in IMAGE_KINDS},
            "report": self.reports.get((level_id, attempt)),
            "regions": self.regions(level_id, attempt),
            "fixes": self._shown(self.fixes(level_id, attempt)),
            "fixes_placed": self._shown(job.get("placement_colour_fixes") or []),
            "blend": self.blend_files(level_id, attempt),
            "area": self.area(level_id),
            "shape": self.shape(level_id),
            # In the picture's address, so a browser never shows a copy kept from before the cut.
            "original_v": f"{_version(self._level_dir(level_id) / 'dense_template.png') or 0}-cut",
            "cost_usd": self._generation_result(level_id, attempt).get("cost_usd"),
        })
        return info

    def _generation_result(self, level_id: str, attempt: int) -> dict[str, Any]:
        path = self._job_dir(level_id, attempt) / "generation_result.json"
        return read_json(path) if path.is_file() else {}

    def cell_model(self) -> str:
        """The run's image model, from its config (``aurora-upscaler-creative`` sends no prompt)."""
        path = self.root / "config.json"
        return str((read_json(path).get("generation") or {}).get("model") or "") if path.is_file() else ""

    def _check_map_size(self, world: Any) -> None:
        """A studio cell run must build exactly the map size set at Scale (``studio.json``)."""
        path = self.root / "studio.json"
        want = read_json(path).get("map_px") if path.is_file() else None
        if want and list(world.size) != [int(want[0]), int(want[1])]:
            raise ValueError(f"the stitched map is {world.size[0]}x{world.size[1]}, "
                             f"the level is {int(want[0])}x{int(want[1])} (studio.json map_px)")

    # -- commands, each run in the background -------------------------------------------------

    def _start(self, level_id: str, label: str, work: Callable[[], str]) -> dict[str, Any]:
        if self.run.running:
            raise ValueError("A command is already running.")
        self.run.start(level_id, label)
        threading.Thread(target=self._work, args=(work,), daemon=True).start()
        return self.run.snapshot()

    def _work(self, work: Callable[[], str]) -> None:
        with self.lock:
            try:
                self.run.update(message=work())
            except CommandFailed as refused:
                self.run.update(error=f"REFUSED: {refused}")
            except PodError as refused:
                self.run.update(error=str(refused))
            except Exception as exc:
                traceback.print_exc()
                self.run.update(error=f"{type(exc).__name__}: {exc}")
            finally:
                self.run.update(running=False)

    def _placement(self, level_id: str, body: dict[str, Any]) -> dict[str, Any]:
        """The page's placement settings, checked."""
        attempt = int(body["attempt"])
        if attempt not in self.attempts(level_id):
            raise KeyError(f"level {level_id} has no attempt {attempt}")
        offset = [int(v) for v in body.get("offset") or (0, 0)]
        if len(offset) != 2:
            raise ValueError("the offset is [dx, dy]")
        renderer = self._job(level_id, attempt).get("renderer", "warp")
        if any(offset) and renderer != "warp":
            raise ValueError(f"a padding offset needs the warp renderer; this attempt used {renderer}")
        settings = {
            "attempt": attempt,
            "feather": max(0, int(body.get("feather", 0))),
            "warp": bool(body.get("warp")),
            "cut": bool(body.get("cut")),
            "align": bool(body.get("align")),
            "padding": bool(body.get("padding", True)),
            "offset": offset,
            "colour_method": body.get("colour_method", "match"),
            "colour_strength": min(1.0, max(0.0, float(body.get("colour_strength", 1.0)))),
            "colour_reach": max(1.0, float(body.get("colour_reach", 32.0))),
            "colour_learn": body.get("colour_learn") or "padding",
        }
        from .colour_align import COLOUR_METHODS, LEARN_FROM

        if settings["colour_method"] not in COLOUR_METHODS:
            raise ValueError(f"the colour method is one of {', '.join(COLOUR_METHODS)}")
        if settings["colour_learn"] not in LEARN_FROM:
            raise ValueError(f"learn from is one of {', '.join(LEARN_FROM)}")
        return settings

    def place(self, level_id: str, body: dict[str, Any]) -> dict[str, Any]:
        """Re-place the pinned attempt's generation with these settings. No API call."""
        level_id = self._level(level_id)
        settings = self._placement(level_id, body)
        attempt, offset = settings["attempt"], settings["offset"]
        fixes = self._fixes_path(level_id, attempt) if self.fixes(level_id, attempt) else None
        regions = self._regions_path(level_id, attempt) if self.regions(level_id, attempt) else None
        args = reingest_args(
            self.root, level_id,
            image=self._image_path(level_id, attempt, "raw"), attempt=attempt,
            feather=settings["feather"], fit=settings["warp"], cut=settings["cut"],
            align=settings["align"], padding=settings["padding"], offset=tuple(offset),
            colour_method=settings["colour_method"], colour_strength=settings["colour_strength"],
            colour_reach=settings["colour_reach"], colour_learn=settings["colour_learn"],
            colour_regions=regions, colour_edits=fixes,
        )

        def work() -> str:
            payload = self.call(*args, fatal=False, cwd=REPO)
            # Only a placement that happened changes what the page says is applied; a refusal
            # leaves the toggles as they were, as the console does.
            self.settings[level_id] = settings
            self.reports.pop((level_id, attempt), None)
            name = Path(payload.get("placement_path") or "").name
            return f"re-placed attempt {attempt}: {name}"

        return self._start(level_id, f"Re-placing level {level_id} attempt {attempt} (no API call)", work)

    def checks(self, level_id: str, body: dict[str, Any]) -> dict[str, Any]:
        level_id = self._level(level_id)
        attempt = int(body["attempt"])

        def work() -> str:
            report = self.checks_fn(self.root, level_id, attempt)
            self.reports[(level_id, attempt)] = format_report(report)
            return f"checks run on attempt {attempt}"

        return self._start(level_id, f"Running the checks on level {level_id}", work)

    def generate(self, level_id: str, body: dict[str, Any]) -> dict[str, Any]:
        """A new generation: costs an API call. With retry, the criticism goes with it."""
        level_id = self._level(level_id)
        args = ["run", str(self.root), "--levels", level_id]
        if self.prompt_file:
            args += ["--prompt-file", self.prompt_file]
        if body.get("retry"):
            if body.get("r1"):
                reason, attached, note = parse_retry(
                    ("r1 " + str(body.get("reason") or "")).strip(), self.root, level_id)
            else:
                reason = str(body.get("reason") or "")
                image = str(body.get("image") or "").strip()
                attached = Path(image) if image else None
                note = str(body.get("note") or "")
                if attached is not None and not attached.is_file():
                    raise ValueError(f"no such image: {attached}")
            args += ["--retry-reason", reason]
            if attached is not None:
                args += ["--retry-image", str(attached), "--retry-note", note]

        def work() -> str:
            payload = self.generate_call(*args, fatal=False, cwd=REPO)
            entry = _entry(payload, level_id)
            if entry.get("skipped"):
                raise ValueError(f"level {level_id} is already {entry['skipped']}, nothing generated")
            image = _candidate(self.root, level_id, entry)
            if image is None:
                reason = entry.get("error") or entry.get("state") or "no image was produced"
                raise ValueError(f"GENERATION FAILED: {reason}")
            attempt = attempt_of(image) or entry.get("attempt")
            self.settings.pop(level_id, None)
            if attempt is not None:
                self._settings(level_id, int(attempt))
            return f"generated attempt {attempt}"

        label = f"Generating level {level_id} (API call, can take minutes)"
        return self._start(level_id, label, work)

    def accept(self, level_id: str, body: dict[str, Any]) -> dict[str, Any]:
        level_id = self._level(level_id)
        attempt = int(body["attempt"])
        args = ["accept", str(self.root), "--level", level_id, "--attempt", str(attempt)]

        def work() -> str:
            self.call(*args, fatal=False, cwd=REPO)
            return f"accepted level {level_id} attempt {attempt}"

        return self._start(level_id, f"Accepting level {level_id}", work)

    def assemble_map(self) -> dict[str, Any]:
        """Stitch every accepted level in the run into one PNG. No API call, no TMX."""
        return self._start("map", *self.build_map_job())

    def build_map_job(self) -> tuple[str, Callable[[], str]]:
        """Build map as (label, work): this page runs it, and so does the studio's Build tab."""
        out = self.root / "assembled_world.png"

        def work() -> str:
            world, info = self.assemble_fn(self.root, fallback=True)
            self._check_map_size(world)
            out.parent.mkdir(parents=True, exist_ok=True)
            world.save(out)
            save_small(world, self.root / "assembled_small.png")
            placed = info.get("levels_placed", 0)
            total = info.get("levels_total", placed)
            text = f"stitched {placed}/{total} accepted levels to {out}"
            missing = info.get("missing") or []
            if missing:
                text += f"; not accepted, filled from the source map: {', '.join(missing)}"
            return text

        return "Stitching the accepted levels into one map (no API call)", work

    def _default_slug(self) -> str:
        name = self.root.name
        return name if name.endswith("_play") else f"{name}_play"

    def _default_title(self) -> str:
        stem = re.sub(r"_play$", "", self.root.name)
        stem = re.sub(r"_7x6$", "", stem)
        return " ".join(part.capitalize() for part in stem.split("_") if part)

    def menu_info(self, slug: str | None = None) -> dict[str, Any]:
        """Open cells on the 3 by 4 selection grid, and this folder's card if it has one."""
        slug = slug or self._default_slug()
        if not _SLUG.fullmatch(slug):
            raise ValueError("the folder name is letters, digits and underscores")
        taken = self.slots_fn(self.repo)
        found = self.existing_fn(self.repo, slug)
        current = None
        if found and found[1]:
            current = {"number": found[0], "slot": [found[1][0], found[1][1]]}
        return {
            "slug": slug,
            "name": self._default_title(),
            "open": [[r, c] for r in range(MENU_ROWS) for c in range(MENU_COLS) if (r, c) not in taken],
            "current": current,
            "rows": MENU_ROWS,
            "columns": MENU_COLS,
            "repo": self.repo.name,
        }

    def add_to_menu(self, body: dict[str, Any]) -> dict[str, Any]:
        """Stitch if needed, build the playable map, and put it on the chosen open slot."""
        return self._start("map", *self.menu_add_job(body))

    def menu_add_job(self, body: dict[str, Any]) -> tuple[str, Callable[[], str]]:
        """Add to menu as (label, work), checked before anything runs: this page runs it, and so does
        the studio's Build tab."""
        slug = str(body.get("slug") or self._default_slug())
        info = self.menu_info(slug)
        title = str(body.get("name") or info["name"]).strip()
        if not title or '"' in title or "\n" in title:
            raise ValueError("the card name needs text and no quotes")
        current = info["current"]
        slot: tuple[int, int] | None
        if current:
            slot = None
        else:
            raw = body.get("slot")
            if not isinstance(raw, (list, tuple)) or len(raw) != 2:
                raise ValueError("pick an open slot")
            slot = (int(raw[0]), int(raw[1]))
            if [slot[0], slot[1]] not in info["open"]:
                raise ValueError("that slot is not open")

        def work() -> str:
            png = self.root / "assembled_world.png"
            stitched = ""
            if not png.is_file():
                world, assembled = self.assemble_fn(self.root, fallback=True)
                self._check_map_size(world)
                png.parent.mkdir(parents=True, exist_ok=True)
                world.save(png)
                save_small(world, self.root / "assembled_small.png")
                missing = assembled.get("missing") or []
                stitched = (
                    f" Stitched {assembled.get('levels_placed', 0)}/"
                    f"{assembled.get('levels_total', 0)} first."
                )
                if missing:
                    stitched += f" Not accepted, filled from the source map: {', '.join(missing)}."
            result = self.publish_fn(png, slug, title, slot)
            row, col = result["slot"]
            where = f"row {int(row) + 1}, column {int(col) + 1}"
            verb = "updated" if current else "added"
            return (
                f"{verb} level {result['level_number']} ({title}) at {where} "
                f"in {self.repo.name}.{stitched}"
            )

        label = f"Updating {slug} on the level menu" if current else f"Adding {slug} to the level menu"
        return label, work


    def _upscale_source(self, level_id: str) -> Path | None:
        """Accepted art when the level has it, else the latest generation. None if neither."""
        accepted = self._level_dir(level_id) / "accepted" / "image.png"
        if accepted.is_file():
            return accepted
        attempts = self.attempts(level_id)
        if not attempts:
            return None
        raw = self._image_path(level_id, attempts[-1], "raw")
        return raw if raw is not None and raw.is_file() else None

    def _upscale_files(self, level_id: str) -> dict[str, int | None]:
        folder = self._level_dir(level_id) / "upscale"
        source = self._upscale_source(level_id)
        return {
            "source": _version(source),
            "hypir": _version(folder / "hypir.png"),
            "native": _version(folder / "hypir_native.png"),
        }

    def upscale_status(self, level_id: str | None) -> dict[str, Any]:
        """Read without the page lock: install holds that lock for a long time."""
        status = self.pod.snapshot()
        run = self.run.snapshot()
        status["running"] = bool(run.get("running"))
        status["label"] = run.get("label")
        if level_id and level_id in self.levels:
            status["level"] = level_id
            status["files"] = self._upscale_files(level_id)
        return status

    def upscale_image(self, level_id: str, which: str) -> Path:
        level_id = self._level(level_id)
        if which == "source":
            path = self._upscale_source(level_id)
        elif which == "hypir":
            path = self._level_dir(level_id) / "upscale" / "hypir.png"
        elif which == "native":
            path = self._level_dir(level_id) / "upscale" / "hypir_native.png"
        else:
            raise ValueError("the upscale image is source, hypir, or native")
        if path is None or not path.is_file():
            raise KeyError(f"no {which} image for level {level_id}")
        return path

    def connect_pod(self, body: dict[str, Any]) -> dict[str, Any]:
        """``install`` (default): HYPIR too, for the Upscale tab. The Blend tab connects only; each
        step installs what it needs on its first run. One connection for both tabs."""
        target = target_for(str(body.get("ssh") or ""))
        host = host_of(target)
        install = bool(body.get("install", True))
        self.pod.mark("installing" if install else "connecting", f"Connecting to {host}")
        hypir = (lambda remote: prepare_pod(remote, label=lambda text: self.run.update(label=text))) if install else None
        return self._start("upscale", f"Connecting to {host}",
                           lambda: connect_session(self.pod, target, self.remote_factory, install=hypir))

    def disconnect_pod(self) -> dict[str, Any]:
        if self.run.running:
            raise ValueError("A command is already running.")
        self.pod.clear()
        return self.pod.snapshot()

    def run_upscale(self, body: dict[str, Any]) -> dict[str, Any]:
        level_id = self._level(str(body.get("level") or ""))
        remote = self.pod.snapshot()
        if not remote["connected"]:
            raise ValueError("Connect to the pod first.")
        source = self._upscale_source(level_id)
        if source is None:
            raise ValueError(f"level {level_id} has no image to send")

        def work() -> str:
            dest = self._level_dir(level_id) / "upscale"
            # Connected from the Blend tab: HYPIR may not be there yet (a no-op when it is).
            prepare_pod(self.pod.remote, label=lambda text: self.run.update(label=text))
            run_hypir(self.pod.remote, source, dest, label=lambda text: self.run.update(label=text))
            return f"HYPIR wrote levels/{level_id}/upscale/hypir.png from {source.parent.name}/{source.name}."

        return self._start(level_id, f"Running HYPIR on level {level_id}", work)

    # -- the blend: colour step here, seam pass on the pod (PLAN_seam_blend.md) ----------------

    def blend_settings(self) -> dict[str, Any]:
        from . import edge_colour, seam_blend

        path = self.root / BLEND_SETTINGS
        saved = read_json(path) if path.is_file() else {}
        return {"defaults": {"colour": dict(edge_colour.DEFAULTS), "seam": dict(seam_blend.DEFAULTS)},
                "settings": {"colour": edge_colour.check(saved.get("colour")),
                             "seam": seam_blend.check(saved.get("seam"))},
                "sizes": list(seam_blend.SIZES)}

    def save_blend_settings(self, body: dict[str, Any]) -> dict[str, Any]:
        from . import edge_colour, seam_blend

        settings = {"colour": edge_colour.check(body.get("colour")), "seam": seam_blend.check(body.get("seam"))}
        atomic_write_json(self.root / BLEND_SETTINGS, settings)
        return self.blend_settings()

    def _blend_dir(self, level_id: str, attempt: int) -> Path:
        return self._attempt_dir(level_id, attempt) / BLEND_DIR

    def _blend_picture(self, level_id: str, body: dict[str, Any], colour: dict[str, Any]):
        """What a Re-place with the page's settings and the saved fixes gives, with the colour step:
        the picture (padding pasted), the padding, the map's land, the colour step's numbers."""
        import numpy as np
        from .colour_edits import check_fixes, finished
        from .edge_colour import edge_colour

        attempt = int(body["attempt"])
        fixer, pasted, rest = self._fixer(level_id, body)
        fixes = finished(check_fixes(self.fixes(level_id, attempt)))
        drawing = fixer.apply(fixes) if fixes else fixer.aligned
        padmask = rest <= 0
        if not padmask.any():
            raise ValueError("this placement has no padding to blend into (Padding is off, or no neighbour is accepted)")
        with Image.open(canvas_asset(self._job_dir(level_id, attempt), "locked_pixels")) as opened:
            padding = np.asarray(opened.convert("RGB"))
        with Image.open(self._level_dir(level_id) / "dense_template.png") as opened:
            land = np.asarray(opened.convert("RGB")).sum(axis=2) > 0
        coloured, info = edge_colour(drawing, padding, padmask, land, colour)
        shown = np.where((rest >= 1)[..., None], coloured, pasted)
        fading = (rest > 0) & (rest < 1)
        moved = coloured[fading].astype(np.float32) - fixer.aligned[fading]
        shown[fading] = np.clip(np.rint(pasted[fading] + moved * rest[fading][:, None]), 0, 255).astype(np.uint8)
        return shown, padmask, land, info

    def _blend_start(self, level_id: str, body: dict[str, Any], seam: bool) -> dict[str, Any]:
        import numpy as np
        from . import edge_colour, seam_blend

        level_id = self._level(level_id)
        placement = self._placement(level_id, body)
        attempt = placement["attempt"]
        colour = edge_colour.check(body.get("colour"))
        seam_s = seam_blend.check(body.get("seam"))
        if seam and not self.pod.snapshot()["connected"]:
            raise ValueError("Connect to the pod first.")
        folder = self._blend_dir(level_id, attempt)
        label = lambda text: self.run.update(label=text)  # noqa: E731

        def work() -> str:
            label("Colour step (on this computer, a few seconds)")
            shown, padmask, land, info = self._blend_picture(level_id, body, colour)
            folder.mkdir(parents=True, exist_ok=True)
            for name in BLEND_FILES:
                (folder / name).unlink(missing_ok=True)
            Image.fromarray(shown).save(folder / "colour.png")
            made = {"placement": placement, "colour": colour, "colour_info": info,
                    "fixes": self.fixes(level_id, attempt), "seam": None}
            if seam:
                weight = seam_blend.band_weight(padmask, land, seam_s["band"])
                seam_blend.run(self.pod.remote, shown, padmask, weight, seam_s, folder / "blended.png", label)
                made["seam"] = {**seam_s, "model": seam_blend.MODEL}
            atomic_write_json(folder / "made.json", made)
            return (f"blended level {level_id} attempt {attempt}: Use it or Discard" if seam
                    else f"colour step on level {level_id} attempt {attempt}: Use it, or run the seam pass")

        what = "Blending" if seam else "Colour step on"
        return self._start(level_id, f"{what} level {level_id} attempt {attempt}", work)

    def blend_colour(self, level_id: str, body: dict[str, Any]) -> dict[str, Any]:
        return self._blend_start(level_id, body, seam=False)

    def blend_run(self, level_id: str, body: dict[str, Any]) -> dict[str, Any]:
        return self._blend_start(level_id, body, seam=True)

    def blend_files(self, level_id: str, attempt: int) -> dict[str, Any]:
        folder = self._blend_dir(level_id, attempt)
        made = folder / "made.json"
        return {"colour": _version(folder / "colour.png"), "blended": _version(folder / "blended.png"),
                "made": read_json(made) if made.is_file() else None,
                "placed": self._job(level_id, attempt).get("placement_blend")}

    def blend_image(self, level_id: str, attempt: int, which: str) -> Path:
        if which not in ("colour", "blended"):
            raise ValueError("the blend image is colour or blended")
        path = self._blend_dir(self._level(level_id), attempt) / f"{which}.png"
        if not path.is_file():
            raise KeyError(f"no {which} picture for level {level_id} attempt {attempt}")
        return path

    def blend_use(self, level_id: str, body: dict[str, Any]) -> dict[str, Any]:
        """The blended (or colour-step) picture as the attempt's newest placement; the work files go."""
        from .result_ingest import record_blend

        level_id = self._level(level_id)
        attempt = int(body["attempt"])
        which = str(body.get("which") or "blended")
        path = self.blend_image(level_id, attempt, which)
        made = read_json(self._blend_dir(level_id, attempt) / "made.json")
        if which == "colour":
            made["seam"] = None
        with Image.open(path) as opened:
            picture = opened.convert("RGB")
        with Image.open(self._image_path(level_id, attempt, "result")) as placed:
            picture = Image.merge("RGBA", (*picture.split(), placed.convert("RGBA").getchannel("A")))
        done = record_blend(self.root, level_id, attempt, picture, made)
        self.reports.pop((level_id, attempt), None)
        self.blend_discard(level_id, {"attempt": attempt})
        return done

    def blend_discard(self, level_id: str, body: dict[str, Any]) -> dict[str, Any]:
        folder = self._blend_dir(self._level(level_id), int(body["attempt"]))
        for name in BLEND_FILES:
            (folder / name).unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            folder.rmdir()
        return {"discarded": True}


def dispatch(
    page: ReviewPage, method: str, parts: list[str], query: dict[str, list[str]], body: dict
) -> dict[str, Any] | Path | bytes:
    if method == "GET" and parts == ["levels"]:
        return page.level_list()
    if method == "POST" and parts == ["assemble"]:
        return page.assemble_map()
    if method == "GET" and parts == ["best_next"]:
        return page.best_next()
    if parts[:1] == ["upscale"]:
        action = parts[1] if len(parts) > 1 else ""
        if method == "GET" and action == "image":
            return page.upscale_image((query.get("level") or [""])[0], (query.get("which") or [""])[0])
        if method == "POST" and action == "connect":
            return page.connect_pod(body)
        if method == "POST" and action == "disconnect":
            return page.disconnect_pod()
        if method == "POST" and action == "run":
            return page.run_upscale(body)
    if parts[:1] == ["blend"] and parts[1:] == ["settings"]:
        return page.blend_settings() if method == "GET" else page.save_blend_settings(body)
    if method == "POST" and parts == ["pod", "connect"]:
        return page.connect_pod({**body, "install": False})
    if parts == ["menu"]:
        slug = (query.get("slug") or [None])[0]
        if method == "GET":
            return page.menu_info(slug or None)
        if method == "POST":
            return page.add_to_menu(body)
    if len(parts) >= 2 and parts[0] == "level":
        level_id = page._level(parts[1])
        action = parts[2] if len(parts) > 2 else ""
        attempt = (query.get("attempt") or [None])[0]
        if method == "GET":
            if action == "":
                return page.level_info(level_id, attempt)
            if action == "padding_sources":
                return page.padding_sources(level_id, attempt)
            if action == "image" and len(parts) == 4 and parts[3] == "accepted":
                return page.accepted_image(level_id)
            if action in ("colours", "colour_shares") or (action == "image" and parts[3:] and parts[3] in COLOUR_IMAGES):
                if attempt in (None, ""):
                    raise ValueError("colours need ?attempt=")
                one = lambda name, default=None: (query.get(name) or [default])[0]  # noqa: E731
                where = (level_id, int(attempt))
                which, offset = one("which", "raw"), one("offset")
                reach, learn = float(one("reach", 32.0)), one("learn", "padding")
                if action == "colours":
                    return page.colours(*where, which, offset)
                if action == "colour_shares":
                    return page.colour_shares(*where, offset, reach, learn)
                if parts[3] == "colour_heat":
                    return page.colour_heat_png(*where, which, offset)
                return page.colour_preview_png(*where, offset, reach, learn)
            if action == "image" and len(parts) == 4 and parts[3] in ("blend_colour", "blend_blended"):
                if attempt in (None, ""):
                    raise ValueError("an image needs ?attempt=")
                return page.blend_image(level_id, int(attempt), parts[3][len("blend_"):])
            if action == "image" and len(parts) == 4 and parts[3] in SOURCE_IMAGES:
                return page.image(level_id, parts[3], 0)
            if action == "image" and len(parts) == 4 and parts[3] in IMAGE_KINDS + FIT_IMAGES:
                if attempt in (None, ""):
                    raise ValueError("an image needs ?attempt=")
                return page.image(level_id, parts[3], int(attempt),
                                  (query.get("offset") or [None])[0])
            if action == "fit":
                if attempt in (None, ""):
                    raise ValueError("the fit needs ?attempt=")
                return page.fit(level_id, int(attempt), (query.get("offset") or [None])[0],
                                (query.get("best") or [""])[0] == "1")
        if method == "POST":
            if action == "place":
                return page.place(level_id, body)
            if action == "checks":
                return page.checks(level_id, body)
            if action == "generate":
                return page.generate(level_id, body)
            if action == "accept":
                return page.accept(level_id, body)
            if action == "postpone":
                return page.postpone(level_id, body)
            if action == "colour_regions":
                return page.save_regions(level_id, body)
            if action == "colour_fixes":
                return page.save_fixes(level_id, body)
            if action == "fix_preview":
                return page.fix_preview(level_id, body)
            if action == "fix_pick":
                return page.fix_pick(level_id, body)
            if action == "reference":
                return page.use_as_reference(level_id, body)
            if action == "blend_colour":
                return page.blend_colour(level_id, body)
            if action == "blend":
                return page.blend_run(level_id, body)
            if action == "blend_use":
                return page.blend_use(level_id, body)
            if action == "blend_discard":
                return page.blend_discard(level_id, body)
    raise KeyError("/".join(parts))


def make_handler(page: ReviewPage) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send(self, status: int, body: bytes, content_type: str, cache: bool = False) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            # Images are asked for with ?v=<file time>, so a cached copy is never stale; the
            # raw generation is ~8 MB and is shown again on every view switch.
            self.send_header("Cache-Control", "max-age=86400" if cache else "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data: Any, status: int = HTTPStatus.OK) -> None:
            self._send(status, json.dumps(data).encode("utf-8"), "application/json")

        def _handle(self, method: str) -> None:
            url = urlparse(self.path)
            parts = [part for part in url.path.split("/") if part]
            name = "/".join(parts or ["review.html"])
            if method == "GET" and name in STATIC:
                self._send(HTTPStatus.OK, (WEB_DIR / name).read_bytes(), STATIC[name])
                return
            if parts[:1] != ["api"]:
                self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)
                return
            if parts[1:] == ["progress"]:
                self._json(page.run.snapshot())
                return
            # Install holds the page lock, so this is read the same way as progress.
            if method == "GET" and parts[1:] == ["upscale", "status"]:
                level = (parse_qs(url.query).get("level") or [None])[0]
                self._json(page.upscale_status(level))
                return
            if page.run.running:
                self._json({"error": "A command is running."}, HTTPStatus.CONFLICT)
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length) or b"{}") if method == "POST" else {}
                with page.lock:
                    result = dispatch(page, method, parts[1:], parse_qs(url.query), body)
            except (ValueError, TypeError) as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return
            except KeyError as exc:
                self._json({"error": f"not found: {exc}"}, HTTPStatus.NOT_FOUND)
                return
            except Exception as exc:  # shown in the page and printed here
                traceback.print_exc()
                self._json({"error": f"{type(exc).__name__}: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)
                return
            if isinstance(result, Path):
                self._send(HTTPStatus.OK, result.read_bytes(), "image/png", cache=True)
            elif isinstance(result, bytes):
                self._send(HTTPStatus.OK, result, "image/png", cache=True)
            else:
                self._json(result)

        def do_GET(self) -> None:
            self._handle("GET")

        def do_POST(self) -> None:
            self._handle("POST")

    return Handler


class _OwnPortServer(ThreadingHTTPServer):
    # The default lets a second server bind a port already in use on Windows; the browser's
    # requests are then split between the two.
    allow_reuse_address = False


def serve(page: ReviewPage, port: int, open_browser: bool = True) -> None:
    try:
        server = _OwnPortServer(("127.0.0.1", port), make_handler(page))
    except OSError:
        raise SystemExit(f"Port {port} is already in use by another program: start with --port and another number.")
    url = f"http://127.0.0.1:{port}/"
    threading.Thread(target=_warm_up, daemon=True).start()
    print(f"Level review page: {url}   (Ctrl+C here to stop)")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
