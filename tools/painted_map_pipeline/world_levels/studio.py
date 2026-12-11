"""The level studio: world map to playable level, one tab per step.

    python -m tools.painted_map_pipeline.world_levels.studio_page [--port 8766]

World (pick a chunk of the world run, split it into levels) -> Compose (one level of that
split) -> Grid (that level's accepted compose) -> Cells -> Build. Folders:
``<world>/levels/<chunk>``, ``<world>/subs/<chunk>/levels/<level>``, then the scale folder
``<world>_<chunk>_<level>`` whose ``studio.json`` points back at the level. The cell review is
the existing review page, served at ``/review``. ``review_page`` is unchanged.

Buttons call the pipeline functions. One command at a time, shared with the review page,
so a compose cannot run during a re-place. Image paths resolve only under
``generated/world_levels/`` and the world-map PNGs directly in ``levels/Frostreach/``.
"""

from __future__ import annotations

import contextlib
import csv
import io
import json
import os
import re
import threading
import time
import traceback
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

from PIL import Image

from ...review_web import check_key, read_clipboard
from ..bootstrap_from_png import bootstrap_level
from ..openai_api import MAX_EDGE as OPENAI_MAX_EDGE, MAX_PIXELS as OPENAI_MAX_PIXELS
from ..leonardo_api import (
    DEFAULT_V1_BASE_URL,
    DEFAULT_V2_BASE_URL,
    TESTED_CREATIVITY,
    UPSCALE_CREATIVITY,
    UPSCALE_FACTORS,
    UPSCALE_MAX_PIXELS,
    UPSCALE_MODEL,
    LeonardoApiError,
    _request_json,
)
from .compose import accept_composition, check_composition, compose_level
from . import compose_prompts
from .state_store import read_json
from .config import load_config
from .make_grid_plan import DEFAULT_CROP_MARGIN, DEFAULT_OVERLAP_BUFFER, EDGE_MULTIPLE, round_up, write_plan
from .package_builder import prepare_run
from .pod_upscale import SystemRemote, connect_session, host_of, target_for
from .review_web import (
    STATIC,
    WEB_DIR,
    ReviewPage,
    RunProgress,
    _OwnPortServer,
    _PodSession,
    dispatch,
)
from .snap_landmass import snap_map
from . import flux_run

Image.MAX_IMAGE_PIXELS = None

REPO = Path(__file__).resolve().parents[3]
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,80}")
_LEVEL = re.compile(r"\d{2}")
_MODEL = "gpt-image-2"
_QUALITIES = {"low", "medium", "high"}
METHODS = ("cells", "flux")

# Game pixels per world-map pixel, one number for every level so the world's proportions hold.
# Sunspine's: it is split level 01 of world-map area 19 (compose prompt frostreach_19_01.txt),
# a 3648 px wide level canvas at 5 x 2.6804 = 13.4 level px per world-map px (272 world-map px),
# bootstrapped to 22473 px wide: 22473 / 272.2 = 82.6.
WORLD_SCALE = 82.6
GAME_TILE = 150  # the game's TILESIZE; the map size is rounded to whole game tiles
# One gpt-image-2 call: the limits a cell plus its overlap must fit (one copy, in openai_api).
MODEL_MAX_EDGE, MODEL_MAX_PIXELS = OPENAI_MAX_EDGE, OPENAI_MAX_PIXELS
PRESET_GRID = (7, 6)
# Cell models. "leonardo" is Leonardo's Pro Upscaler Creative (``UPSCALE_MODEL``): the canvas C is
# sent at C / (factor x k) and returned at C / k (detail 1/k), then enlarged to C when k > 1.
LEONARDO = "leonardo"
CELL_MODELS = (_MODEL, LEONARDO)
DETAIL_DIVISORS = (1, 2, 3, 4)
# Padding for Leonardo, in px of the image it is sent: the pad test's pad (256 px at x3, 2026-12-01).
LEONARDO_PADDING = 256


def cell_spec(model: str = _MODEL, factor: Any = None, detail: Any = 1, padding: Any = None,
              creativity: Any = TESTED_CREATIVITY) -> dict[str, Any]:
    """The cell model's settings and what follows from them: the overlap in map px and the
    multiple each canvas edge is rounded up to."""
    model = str(model or _MODEL)
    if model == _MODEL:
        return {"model": _MODEL, "overlap": DEFAULT_OVERLAP_BUFFER, "multiple": EDGE_MULTIPLE, "divisor": 1}
    if model != LEONARDO:
        raise ValueError(f"cell model must be one of {', '.join(CELL_MODELS)}")
    if factor in (None, "") or int(factor) not in UPSCALE_FACTORS:
        raise ValueError(f"Leonardo factor must be one of {', '.join(map(str, UPSCALE_FACTORS))}")
    if int(detail or 1) not in DETAIL_DIVISORS:
        raise ValueError("detail must be 1, 1/2, 1/3 or 1/4")
    creativity = str(creativity or TESTED_CREATIVITY).lower()
    if creativity not in UPSCALE_CREATIVITY:
        raise ValueError(f"creativity must be one of {', '.join(UPSCALE_CREATIVITY)}")
    padding = LEONARDO_PADDING if padding in (None, "") else int(padding)
    if padding < 0:
        raise ValueError("padding must be 0 or more")
    factor, divisor = int(factor), int(detail or 1)
    step = factor * divisor
    return {"model": LEONARDO, "factor": factor, "divisor": divisor, "creativity": creativity,
            "padding": padding, "overlap": padding * step, "multiple": EDGE_MULTIPLE * step}


# What "tested" means for the Leonardo cell model: the pad test's values (2026-12-01, LEO_PAD_TEST).
CELL_TESTED = {"factor": 3, "detail": 1, "padding": LEONARDO_PADDING, "creativity": TESTED_CREATIVITY}
CELL_KEYS = ("model", "factor", "detail", "creativity", "padding")


def cell_untested(spec: dict[str, Any]) -> list[str]:
    """The Leonardo cell settings that differ from the tested ones, as ``name value (tested value)``."""
    if spec["model"] != LEONARDO:
        return []
    now = {"factor": spec["factor"], "detail": spec["divisor"], "padding": spec["padding"],
           "creativity": spec["creativity"]}
    return [f"{k} {now[k]} (tested {v})" for k, v in CELL_TESTED.items() if now[k] != v]


def default_factor(map_w: int, source_w: int) -> int:
    """The largest Leonardo factor not above map px / source px, so what Leonardo is sent is about
    the composed picture's own resolution (07/02: 23250 / 3648 = 6.37 -> 6)."""
    allowed = [f for f in UPSCALE_FACTORS if f <= map_w / max(1, source_w)]
    return max(allowed) if allowed else min(UPSCALE_FACTORS)


def fits_model(width: int, height: int, model: str = _MODEL, divisor: int = 1) -> bool:
    if model == LEONARDO:
        return (width // divisor) * (height // divisor) <= UPSCALE_MAX_PIXELS
    return max(width, height) <= MODEL_MAX_EDGE and width * height <= MODEL_MAX_PIXELS


def cell_sizes(canvas: Any, spec: dict[str, Any]) -> dict[str, list[int]]:
    """Canvas, size sent and size returned for one cell."""
    w, h = int(canvas[0]), int(canvas[1])
    if spec["model"] != LEONARDO:
        return {"canvas": [w, h], "send_size": [w, h], "return_size": [w, h]}
    step, k = spec["factor"] * spec["divisor"], spec["divisor"]
    return {"canvas": [w, h], "send_size": [w // step, h // step], "return_size": [w // k, h // k]}


def _limit_text(spec: dict[str, Any]) -> str:
    if spec["model"] == LEONARDO:
        return f"Leonardo returns at most {UPSCALE_MAX_PIXELS:,} px"
    return f"one gpt-image-2 call takes at most {MODEL_MAX_EDGE} px a side and {MODEL_MAX_PIXELS:,} px"


def _cell_canvas(map_w: int, map_h: int, cols: int, rows: int,
                 overlap: int = DEFAULT_OVERLAP_BUFFER, multiple: int = EDGE_MULTIPLE) -> tuple[int, int]:
    """The largest cell plus its overlap on both sides, edges rounded up to the multiple: the
    estimate of what ``make_grid_plan`` makes the canvas for an inside cell (6x5 at 550 gives
    3344x2288). Same rounding helper as ``build_plan``."""
    grow = 2 * (overlap + DEFAULT_CROP_MARGIN)

    def edge(total: int, parts: int) -> int:
        return round_up(-(-total // parts) + grow, multiple)

    return edge(map_w, cols), edge(map_h, rows)


def auto_grid(map_w: int, map_h: int, spec: dict[str, Any] | None = None) -> dict[str, Any]:
    """The fewest cells whose canvas fits one model call; ties go to the fuller canvas."""
    spec = spec or cell_spec()
    best = None
    for cols in range(1, 41):
        for rows in range(1, 41):
            canvas = _cell_canvas(map_w, map_h, cols, rows, spec["overlap"], spec["multiple"])
            if not fits_model(*canvas, spec["model"], spec["divisor"]):
                continue
            key = (cols * rows, -(canvas[0] * canvas[1]))
            if best is None or key < best[0]:
                best = (key, cols, rows, canvas)
    if best is None:
        raise ValueError(f"no grid up to 40x40 fits a {map_w}x{map_h} map: {_limit_text(spec)}")
    _, cols, rows, canvas = best
    return {"cols": cols, "rows": rows, **cell_sizes(canvas, spec)}


_STYLE = (
    "Richly detailed top-down / slightly 2.5D painted pixel-art RPG ground, finished "
    "game-art quality. Preserve the layout exactly; do not invent or remove structures. "
    "Even lighting, no cast shadows, no text or labels."
)
_JOB_FILES = {
    "plan_overlay.png": ("plan_overlay.png",),
    "snap_overlay.png": ("scale", "snap_overlay.png"),
    "background.png": ("scale", "background.png"),
    "snapped.png": ("scale", "background_snapped.png"),
    "assembled_small.png": ("assembled_small.png",),
}


# Keys from the clipboard, all set in the top bar. The Hugging Face token (FLUX.1-dev is gated) is
# not put in the environment: it stays in memory (FluxRuns.token) for the pod install only.
KEYS = {"openai": ("OPENAI_API_KEY", "sk-"), "leonardo": ("LEONARDO_API_KEY", ""), "hf": ("", "hf_")}


class _LineLog(io.TextIOBase):
    """stdout of the running command, passed on line by line so the page sees it live."""

    def __init__(self, note: Callable[[str], None]) -> None:
        self.note, self.part = note, ""

    def write(self, text: str) -> int:
        self.part += text
        *lines, self.part = self.part.split("\n")
        for line in lines:
            self.note(line)
        return len(text)

    def flush(self) -> None:
        if self.part:
            self.note(self.part)
            self.part = ""


def _safe_name(value: Any) -> str:
    name = str(value or "").strip()
    if not _NAME.fullmatch(name):
        raise ValueError("name must be a folder name, without a path")
    return name


def _run_name(value: Any) -> str:
    """A run folder: ``<name>``, or a chunk's split ``<world>/subs/<chunk>``."""
    text = str(value or "").strip().replace("\\", "/")
    head, sep, chunk = text.partition("/subs/")
    _safe_name(head)
    if sep and not _LEVEL.fullmatch(chunk):
        raise ValueError("a split run is <world>/subs/<two-digit chunk>")
    return text


def _level_id(value: Any) -> str:
    text = str(value or "").strip()
    if not _LEVEL.fullmatch(text):
        raise ValueError("level id must be two digits, for example 07")
    return text


def _csv_names(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8", newline="") as handle:
        return {
            (row.get("id") or "").zfill(2): row.get("name") or row.get("id") or ""
            for row in csv.DictReader(handle)
            if row.get("id")
        }


class Studio:
    """The runs on disk, the one background command, and the review page once a run is open."""

    def __init__(self, repo: Path | None = None) -> None:
        self.repo = Path(repo or REPO).resolve()
        self.runs_root = self.repo / "generated" / "world_levels"
        self.job = RunProgress()
        self.lock = threading.Lock()
        self.review: ReviewPage | None = None
        self.log: list[str] = []
        # The whole-map Flux upscale; its pod connection is also the review page's.
        # One pod connection for the server (top bar): Flux, and the review pages' Upscale and Blend.
        self.pod = _PodSession()
        self.remote_factory = SystemRemote
        self.flux = flux_run.FluxRuns(self.runs_root, pod=self.pod,
                                      claim=lambda name: self.claim_method(name, "flux"))

    # -- files ----------------------------------------------------------------------------

    def _note(self, text: str) -> None:
        for line in str(text).splitlines():
            if line.strip():
                self.log.append(line.rstrip())
        del self.log[:-200]

    def _run_dir(self, name: str) -> Path:
        path = self.runs_root / _run_name(name)
        if not (path / "run.json").is_file() and not (path / "levels").is_dir():
            raise KeyError(name)
        return path

    def _job_dir(self, name: str) -> Path:
        return self.runs_root / _safe_name(name)

    def _level_dir(self, run: str, level: str) -> Path:
        path = self._run_dir(run) / "levels" / _level_id(level)
        if not path.is_dir():
            raise KeyError(f"{run}/{level}")
        return path

    def _names(self, run_dir: Path) -> dict[str, str]:
        config = {}
        for filename in ("config.json", "config.resolved.json"):
            path = run_dir / filename
            if path.is_file():
                try:
                    config = json.loads(path.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    config = {}
                break
        plan = config.get("level_plan")
        found = _csv_names(Path(plan)) if plan else {}
        if not found:
            found = _csv_names(run_dir / "plan.csv")
        if not found:
            found = _csv_names(self.repo / "levels" / "Frostreach" / "proposed_25_level_areas.csv")
        return found

    def _refuse_foreign(self, job: Path) -> None:
        """A generation run that this studio did not start is not a place to write a scale into."""
        levels = job / "levels"
        if (job / "studio.json").is_file() or not levels.is_dir():
            return
        for level in levels.iterdir():
            if (level / "accepted" / "image.png").is_file():
                raise ValueError(
                    f"{job.name} is an existing generation run; choose a new folder name"
                )

    def resolve_image(self, raw: str) -> Path:
        """A PNG under the world-level runs, or a world-map PNG in levels/Frostreach/."""
        text = str(raw or "").strip()
        if not text:
            raise ValueError("image path is empty")
        path = Path(text)
        path = path.resolve() if path.is_absolute() else (self.repo / path).resolve()
        if path.suffix.lower() != ".png" or not path.is_file():
            raise ValueError("image is outside the level studio")
        frost = (self.repo / "levels" / "Frostreach").resolve()
        runs = self.runs_root.resolve()
        if path.parent == frost or path == runs or runs in path.parents:
            return path
        raise ValueError("image is outside the level studio")

    def image_for(self, query: dict[str, list[str]]) -> Path:
        raw = (query.get("path") or [None])[0]
        if raw:
            return self.resolve_image(raw)
        kind = (query.get("kind") or [""])[0]
        if kind in _JOB_FILES:
            parts = _JOB_FILES[kind]
            path = self._job_dir((query.get("job") or [""])[0]).joinpath(*parts)
            return self.resolve_image(str(path))
        level_dir = self._level_dir(
            (query.get("run") or [""])[0], (query.get("level") or [""])[0]
        )
        attempt = (query.get("attempt") or [""])[0]
        if kind == "accepted":
            path = level_dir / "accepted" / "image.png"
        elif kind == "locator":
            path = level_dir / "locator.png"
        elif kind == "locked":
            path = level_dir / "composed" / "composed.png"
        elif kind in {"composed", "player", "shape"}:
            folder = level_dir / "composed" / f"attempt_{int(attempt):03d}"
            path = folder / {"player": "composed_with_player.png", "shape": "footprint_overlay.png"}.get(
                kind, "composed.png")
        else:
            raise ValueError("unknown image")
        return self.resolve_image(str(path))

    # -- what the page shows ----------------------------------------------------------------

    def status(self) -> dict[str, Any]:
        snap = self.job.snapshot()
        snap["openai_key"] = bool(os.environ.get("OPENAI_API_KEY"))
        snap["leonardo_key"] = bool(os.environ.get("LEONARDO_API_KEY"))
        snap["hf_key"] = bool(self.flux.token)
        if snap.get("running") and snap.get("started"):
            snap["elapsed"] = round(time.time() - snap["started"])
        snap["log"] = self.log[-120:]
        snap["runs"] = self.flux.runs()  # long runs followed beside the one command
        snap["pod"] = self.pod.snapshot()
        snap["review"] = str(self.review.root) if self.review else None
        return snap

    # -- world, chunk, split -----------------------------------------------------------------

    def _config(self, run_dir: Path) -> dict[str, Any]:
        for filename in ("config.json", "config.resolved.json"):
            path = run_dir / filename
            if path.is_file():
                try:
                    return json.loads(path.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    return {}
        return {}

    def _local(self, raw: Any) -> Path | None:
        """A path from a run's config, on this machine. Runs made on the Linux box name
        ``/home/.../Pixel-Realm-Combat-Heroes-public/...``; the part after the repo folder is
        looked up in this repo."""
        text = str(raw or "").strip()
        if not text:
            return None
        path = Path(text)
        if path.exists():
            return path
        found = re.search(r"Pixel-Realm-Combat-Heroes[^/\\]*[/\\](.+)$", text)
        if found:
            moved = self.repo / Path(found.group(1).replace("\\", "/"))
            if moved.exists():
                return moved
        return None

    def _world_dir(self, name: str) -> Path:
        path = self.runs_root / _safe_name(name)
        if not self._is_world(path):
            raise KeyError(name)
        return path

    def _is_world(self, run_dir: Path) -> bool:
        """A run prepared from a world map and its level plan (the 25 chunks). A cell run's
        plan is its own ``plan.csv``; a studio scale folder has ``studio.json``."""
        if not (run_dir / "run.json").is_file() or (run_dir / "studio.json").is_file():
            return False
        plan = str(self._config(run_dir).get("level_plan") or "").replace("\\", "/")
        return bool(plan) and not plan.endswith(f"/{run_dir.name}/plan.csv")

    def list_worlds(self) -> dict[str, Any]:
        worlds = []
        if self.runs_root.is_dir():
            for run_dir in sorted(path for path in self.runs_root.iterdir() if path.is_dir()):
                if not self._is_world(run_dir):
                    continue
                config = self._config(run_dir)
                world_map = self._local(config.get("world_map"))
                plan = self._local(config.get("level_plan"))
                worlds.append({
                    "name": run_dir.name,
                    "world_map": world_map.name if world_map else str(config.get("world_map") or ""),
                    "plan": plan.name if plan else str(config.get("level_plan") or ""),
                    "found": bool(world_map and plan),
                    "overlay": (run_dir / "plan_validation_overlay.png").is_file(),
                })
        return {"worlds": worlds}

    def _sub_levels(self, split_dir: Path) -> list[dict[str, Any]]:
        names = _csv_names(split_dir / "plan.csv")
        levels = []
        levels_dir = split_dir / "levels"
        if levels_dir.is_dir():
            for level_dir in sorted(path for path in levels_dir.iterdir() if path.is_dir()):
                if not _LEVEL.fullmatch(level_dir.name):
                    continue
                levels.append({
                    "id": level_dir.name,
                    "name": names.get(level_dir.name) or level_dir.name,
                    "accepted": (level_dir / "accepted" / "image.png").is_file(),
                    "composed": (level_dir / "composed" / "composed.png").is_file(),
                })
        return levels

    def cell_runs(self) -> dict[tuple[str, str], list[str]]:
        """Scale folders by the level they came from, read from their ``studio.json``."""
        found: dict[tuple[str, str], list[str]] = {}
        if not self.runs_root.is_dir():
            return found
        for run_dir in sorted(path for path in self.runs_root.iterdir() if path.is_dir()):
            path = run_dir / "studio.json"
            if not path.is_file():
                continue
            try:
                source = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            key = (str(source.get("source_run") or ""), str(source.get("source_level") or ""))
            found.setdefault(key, []).append(run_dir.name)
        return found

    def chunks(self, world: str) -> dict[str, Any]:
        """The world's chunks, each with its accepted art and its split, if any."""
        world_dir = self._world_dir(world)
        plan = self._local(self._config(world_dir).get("level_plan"))
        names = _csv_names(plan) if plan else {}
        cells = self.cell_runs()
        ids = sorted(set(names) | {
            path.name for path in (world_dir / "levels").glob("*") if _LEVEL.fullmatch(path.name)
        })
        chunks = []
        for chunk in ids:
            split_dir = world_dir / "subs" / chunk
            split_run = f"{world}/subs/{chunk}"
            levels = self._sub_levels(split_dir) if (split_dir / "split_manifest.json").is_file() else []
            for level in levels:
                level["cells"] = cells.get((split_run, level["id"]), [])
            chunks.append({
                "id": chunk,
                "name": names.get(chunk) or chunk,
                "accepted": (world_dir / "levels" / chunk / "accepted" / "image.png").is_file(),
                "split": (split_dir / "split_manifest.json").is_file(),
                "split_run": split_run,
                "division_overlay": (split_dir / "division_overlay.png").is_file(),
                "levels": levels,
            })
        return {"world": world, "chunks": chunks}

    def split(self, world: str, chunk: str, provider: str = "openai") -> dict[str, Any]:
        """Cut one chunk's accepted art into levels (``orchestrate split``), then prepare that
        split as its own run, so its levels can be generated and composed."""
        world_dir = self._world_dir(world)
        chunk = _level_id(chunk)
        provider = str(provider or "openai").lower()
        if provider not in {"openai", "grid"}:
            raise ValueError("split provider must be openai or grid")
        if not (world_dir / "levels" / chunk / "accepted" / "image.png").is_file():
            raise ValueError(f"chunk {chunk} has no accepted art; generate and accept it first")
        if (world_dir / "subs" / chunk / "split_manifest.json").is_file():
            raise ValueError(
                f"chunk {chunk} is already split; its levels are in {world}/subs/{chunk}"
            )
        config = dict(self._config(world_dir))
        for key in ("world_map", "level_plan", "review_overlay"):
            local = self._local(config.get(key))
            if local is None and key != "review_overlay":
                raise ValueError(f"{key} of {world} is not on this machine: {config.get(key)}")
            if local is not None:
                config[key] = str(local)
        config["output_root"] = str(world_dir)
        split_cfg = dict(config.get("split") or {})
        split_cfg["proposer"] = {**dict(split_cfg.get("proposer") or {}), "provider": provider}
        config["split"] = split_cfg
        config_path = world_dir / "studio_split_config.json"

        def work() -> str:
            from .splitter import split_run

            config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
            result = split_run(load_config(config_path), [chunk])["results"][0]
            prepare_run(load_config(result["child_config"]))
            return f"split {chunk}: {result['sub_level_count']} levels"

        return self.start(f"split {world} {chunk}", work)

    def cell_name(self, run: str, level: str) -> str:
        """The scale folder of one level: ``<world>_<chunk>_<level>``."""
        head, sep, chunk = _run_name(run).partition("/subs/")
        return f"{head}_{chunk}_{_level_id(level)}" if sep else f"{head}_{_level_id(level)}"

    # -- where the page was -------------------------------------------------------------------

    def state(self) -> dict[str, Any]:
        path = self.runs_root / "studio_state.json"
        if path.is_file():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return {}
        return {}

    def save_state(self, body: dict[str, Any]) -> dict[str, Any]:
        keep = {key: str(body.get(key) or "") for key in ("world", "chunk", "level", "step")}
        if body.get("cell"):
            keep["cell"] = _safe_name(str(body["cell"]))  # a cell folder other than the default
        if body.get("method") in ("cells", "flux"):
            keep["method"] = body["method"]  # the Grid tab's method
        self.runs_root.mkdir(parents=True, exist_ok=True)
        (self.runs_root / "studio_state.json").write_text(json.dumps(keep, indent=2) + "\n", encoding="utf-8")
        return keep

    def list_runs(self) -> dict[str, Any]:
        runs = []
        if not self.runs_root.is_dir():
            return {"runs": runs}
        for run_dir in sorted(path for path in self.runs_root.iterdir() if path.is_dir()):
            if not (run_dir / "run.json").is_file() and not (run_dir / "levels").is_dir():
                continue
            names = self._names(run_dir)
            levels = []
            levels_dir = run_dir / "levels"
            if levels_dir.is_dir():
                for level_dir in sorted(path for path in levels_dir.iterdir() if path.is_dir()):
                    if not (level_dir / "accepted" / "image.png").is_file():
                        continue
                    if not _LEVEL.fullmatch(level_dir.name):
                        continue
                    attempts = [
                        int(path.parent.name.split("_")[-1])
                        for path in level_dir.glob("composed/attempt_*/composed.png")
                    ]
                    levels.append({
                        "id": level_dir.name,
                        "name": names.get(level_dir.name) or level_dir.name,
                        "locator": (level_dir / "locator.png").is_file(),
                        "composed": (level_dir / "composed" / "composed.png").is_file(),
                        "attempts": sorted(attempts),
                    })
            if not levels and not (run_dir / "run.json").is_file():
                continue
            config_world = ""
            for filename in ("config.json", "config.resolved.json"):
                path = run_dir / filename
                if path.is_file():
                    try:
                        config_world = str(json.loads(path.read_text(encoding="utf-8")).get("world_map") or "")
                    except json.JSONDecodeError:
                        config_world = ""
                    break
            runs.append({
                "name": run_dir.name,
                "world_map": config_world,
                "prepared": (run_dir / "run.json").is_file(),
                "levels": levels,
            })
        return {"runs": runs}

    def compose_state(self, run: str, level: str) -> dict[str, Any]:
        level_dir = self._level_dir(run, level)
        attempts = []
        for path in sorted(level_dir.glob("composed/attempt_*/composed.png")):
            number = int(path.parent.name.split("_")[-1])
            prompt_file = path.parent / "prompt.txt"
            check_file = path.parent / "check.json"
            try:
                # Attempts made before the check existed get it on first view.
                check = (read_json(check_file) if check_file.is_file()
                         else check_composition(level_dir.parents[1], level_dir.name, number))
            except Exception as error:  # a broken attempt still lists
                check = {"error": str(error)}
            attempts.append({
                "attempt": number,
                "check": check,
                "player": (path.parent / "composed_with_player.png").is_file(),
                "prompt": prompt_file.read_text(encoding="utf-8") if prompt_file.is_file() else "",
            })
        box = level_dir / "composed" / "prompt_box.txt"
        locked = level_dir / "composed" / "composed.png"
        return {
            "run": run,
            "level": level,
            "source": "composed" if locked.is_file() else "accepted",
            "attempts": attempts,
            "accepted_attempt": self._accepted_attempt(level_dir) if locked.is_file() else None,
            "prompt": box.read_text(encoding="utf-8") if box.is_file() else "",
            # The prompt's layers (base, add-ons, the level's lines) and this level's last choice of them.
            "library": compose_prompts.library(),
            "layers": read_json(level_dir / "composed" / "prompt_layers.json", missing={}),
        }

    def _accepted_attempt(self, level_dir: Path) -> int | None:
        locked = level_dir / "composed" / "composed.png"
        if not locked.is_file():
            return None
        target = locked.read_bytes()
        for path in level_dir.glob("composed/attempt_*/composed.png"):
            if path.read_bytes() == target:
                return int(path.parent.name.split("_")[-1])
        return None

    def job_state(self, name: str) -> dict[str, Any]:
        job = self._job_dir(name)
        grid_path = job / "grid.json"
        studio_path = job / "studio.json"
        grid = read_json(grid_path) if grid_path.is_file() else None
        source = read_json(studio_path) if studio_path.is_file() else None
        return {
            "name": name,
            "scaled": (job / "scale" / "background.png").is_file(),
            "snapped": (job / "scale" / "background_snapped.png").is_file(),
            "planned": (job / "plan.csv").is_file(),
            "prepared": (job / "run.json").is_file(),
            "grid": grid,
            "source": source,
            "method": self.folder_method(name),
            "cells_settings": self.cells_settings(name),
            "suggest": ({m: self.suggest_folder(name, m) for m in METHODS} if source else None),
        }

    # -- commands -------------------------------------------------------------------------

    def busy(self) -> bool:
        return self.job.running or (self.review is not None and self.review.run.running)

    def set_key(self, which: str = "openai") -> dict[str, Any]:
        """A key from the clipboard, as on the entity page. Never echoed back. A Leonardo key has no
        prefix to check, so it is tried on a free ``GET /me`` (401 = not a key)."""
        which = str(which or "openai")
        if which not in KEYS:
            raise ValueError(f"no key named {which}")
        value = read_clipboard()
        check_key(which, value, KEYS)
        if which == LEONARDO:
            try:
                _request_json("GET", f"{DEFAULT_V1_BASE_URL}/me", value)
            except LeonardoApiError as exc:
                code = "401" if "(401)" in str(exc) else "error"
                raise ValueError(f"Leonardo did not accept the clipboard as a key ({code})") from None
        if which == "hf":
            self.flux.set_token(value)
            return {"hf_key": True}
        os.environ[KEYS[which][0]] = value
        return {f"{which}_key": True}

    def start(self, label: str, work: Callable[[], Any]) -> dict[str, Any]:
        with self.lock:
            if self.busy():
                raise ValueError("A command is running.")
            self.job.start("studio", label)
            self.job.update(started=time.time())
            self._note(f"--- {label}")

        def wrapped() -> None:
            stream = _LineLog(self._note)
            started = time.time()
            try:
                with contextlib.redirect_stdout(stream):
                    message = work()
                stream.flush()
                took = f"{time.time() - started:.0f} s"
                self._note(f"done in {took}: {message or 'done'}")
                self.job.update(running=False, message=str(message or "done"), error=None)
            except Exception as exc:
                stream.flush()
                self._note(traceback.format_exc())
                traceback.print_exc()
                self.job.update(running=False, error=f"{type(exc).__name__}: {exc}")

        threading.Thread(target=wrapped, daemon=True).start()
        return self.job.snapshot()

    def source_png(self, run: str, level: str) -> Path:
        """The accepted composition when there is one, otherwise the accepted region art."""
        level_dir = self._level_dir(run, level)
        locked = level_dir / "composed" / "composed.png"
        if locked.is_file():
            return locked
        accepted = level_dir / "accepted" / "image.png"
        if not accepted.is_file():
            raise ValueError(f"level {level} has no accepted image")
        return accepted

    def compose(
        self,
        run: str,
        level: str,
        prompt: str,
        *,
        quality: str = "medium",
        model: str = _MODEL,
        player_px: int | None = 8,
        retry: bool = False,
        reason: str = "",
        r1: bool = False,
        image: str = "",
        note: str = "",
        layers: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        # Layers given (the Compose tab): the prompt is built from them here, so what is sent is what was shown.
        if layers is not None:
            layers = {"addons": [str(key) for key in layers.get("addons") or []],
                      "level": str(layers.get("level") or "").strip()}
            prompt = compose_prompts.build(layers["addons"], layers["level"])
        prompt = str(prompt or "").strip()
        reason = str(reason or "").strip()
        image = str(image or "").strip().strip('"')
        if retry and not (reason or r1 or image):
            raise ValueError("a retry needs a reason, r1 or an image")
        if image and not Path(image).is_file():
            raise ValueError(f"no such image: {image}")
        if not prompt:
            raise ValueError("the prompt is empty")
        if not prompt.isascii():
            raise ValueError("the prompt must be plain ASCII")
        quality = str(quality or "medium").lower()
        if quality not in _QUALITIES:
            raise ValueError("quality must be low, medium or high")
        if str(model or _MODEL) != _MODEL:
            raise ValueError("the compose pass uses gpt-image-2")
        if player_px is not None:
            player_px = int(player_px)
            if not 1 <= player_px <= 64:
                raise ValueError("player height must be between 1 and 64")
        level_dir = self._level_dir(run, level)
        root = level_dir.parents[1]
        box = level_dir / "composed"
        box.mkdir(parents=True, exist_ok=True)
        (box / "prompt_box.txt").write_text(prompt + "\n", encoding="utf-8")
        if layers is not None:
            (box / "prompt_layers.json").write_text(json.dumps(layers, indent=2) + "\n", encoding="utf-8")
        prompt_path = box / "prompt_from_studio.txt"
        prompt_path.write_text(prompt + "\n", encoding="utf-8")
        sprite = self.repo / "image_assets" / "barbwalk" / "0.png"

        def work() -> str:
            result = compose_level(
                root,
                _level_id(level),
                prompt_path,
                player_px=player_px,
                player_sprite=sprite,
                generation={"model": _MODEL, "quality": quality},
                retry=retry,
                retry_reason=reason,
                r1=r1,
                retry_image=Path(image) if image else None,
                retry_note=str(note or ""),
            )
            check = result["check"]
            verdict = "pass" if check["passed"] else "FAIL"
            return (f"attempt {result['attempt']}: shape IoU {check['iou']} (min {check['minimum']}) "
                    f"{verdict}, missing {check['missing_px']} px, spilled {check['spilled_px']} px")

        return self.start(f"compose {run} {level}", work)

    def accept(self, run: str, level: str, attempt: int) -> dict[str, Any]:
        root = self._level_dir(run, level).parents[1]
        return accept_composition(root, _level_id(level), int(attempt))

    def _px_per_world_px(self, run: str) -> float:
        """Level pixels per world-map pixel for a run: its own enlargement, times its parent
        world run's for a split (``<world>/subs/<chunk>``)."""
        factor = 1.0
        run_dir = self._run_dir(run)
        while True:
            config = {}
            for filename in ("config.resolved.json", "config.json"):
                path = run_dir / filename
                if path.is_file():
                    config = read_json(path)
                    break
            value = (config.get("scale") or {}).get("pixels_per_world_pixel")
            if value is None:
                raise ValueError(f"{run_dir.name}: its config has no scale.pixels_per_world_pixel")
            factor *= float(value)
            if run_dir.parent.name != "subs":
                return factor
            run_dir = run_dir.parent.parent

    def scale_plan(
        self,
        run: str,
        level: str,
        world_scale: float = WORLD_SCALE,
        *,
        width_tiles: Any = None,
        model: str = _MODEL,
        factor: Any = None,
        detail: Any = 1,
        padding: Any = None,
        creativity: Any = TESTED_CREATIVITY,
    ) -> dict[str, Any]:
        """Map size for a level from the world scale (or its width in game tiles, which sets the
        world scale), and the fewest cells that fit the cell model."""
        with Image.open(self.source_png(run, level)) as img:
            width, height = img.size
        per = self._px_per_world_px(run)
        world_w, world_h = width / per, height / per
        if width_tiles not in (None, "", 0, "0"):
            tiles_w = int(width_tiles)
            if tiles_w < 1:
                raise ValueError("the level width must be at least 1 tile")
            world_scale = tiles_w * GAME_TILE / world_w
        else:
            world_scale = float(world_scale)
            tiles_w = max(1, round(world_w * world_scale / GAME_TILE))
        if not 1 <= world_scale <= 500:
            raise ValueError("world scale must be between 1 and 500")
        tiles_h = max(1, round(world_h * world_scale / GAME_TILE))
        map_w, map_h = tiles_w * GAME_TILE, tiles_h * GAME_TILE
        if max(map_w, map_h) > 60000:
            raise ValueError(f"{map_w}x{map_h} is larger than the maps this pipeline builds")
        best_factor = default_factor(map_w, width)
        if str(model or _MODEL) == LEONARDO and factor in (None, ""):
            factor = best_factor
        spec = cell_spec(model, factor, detail, padding, creativity)
        return {
            "source_px": [width, height],
            "level_px_per_world_px": round(per, 4),
            "world_px": [round(world_w, 1), round(world_h, 1)],
            "world_scale": world_scale,
            "tiles": [tiles_w, tiles_h],
            "map_px": [map_w, map_h],
            "cell_model": spec["model"],
            "cell": spec,
            "default_factor": best_factor,
            "grid": auto_grid(map_w, map_h, spec),
            "untested": cell_untested(spec),
        }

    def scale(
        self,
        run: str,
        level: str,
        name: str,
        *,
        world_scale: float = WORLD_SCALE,
        width_tiles: Any = None,
    ) -> dict[str, Any]:
        plan = self.scale_plan(run, level, world_scale, width_tiles=width_tiles)
        width_tiles, height_tiles = plan["tiles"]
        tile_size = GAME_TILE
        source = self.source_png(run, level)
        job = self._job_dir(name or self.cell_name(run, level))
        self._refuse_foreign(job)
        template = self.repo / "levels" / "Frostreach" / "ice_wall_gate"

        def work() -> str:
            manifest = bootstrap_level(
                source,
                job / "scale",
                width_tiles=width_tiles,
                height_tiles=height_tiles,
                tile_size=tile_size,
                template_dir=template,
            )
            (job / "studio.json").write_text(json.dumps({
                "source_run": run,
                "source_level": level,
                "source_png": str(source),
                "width_tiles": width_tiles,
                "height_tiles": height_tiles,
                "tile_size": tile_size,
                "world_scale": plan["world_scale"],
                "world_px": plan["world_px"],
                "map_px": plan["map_px"],
            }, indent=2) + "\n", encoding="utf-8")
            return manifest["background_png"]

        return self.start(f"scale {name}", work)

    def snap(self, name: str) -> dict[str, Any]:
        job = self._job_dir(name)
        background = job / "scale" / "background.png"
        if not background.is_file():
            raise ValueError("scale this level first")

        def work() -> str:
            result = snap_map(
                background,
                job / "scale" / "background_snapped.png",
                polygon_out=job / "scale" / "landmass_polygon.json",
                overlay=job / "scale" / "snap_overlay.png",
            )
            return result["out"]

        return self.start(f"snap {name}", work)

    def write_grid(
        self,
        name: str,
        cols: int,
        rows: int,
        *,
        region: str = "",
        name_prefix: str = "Level",
        overlap_buffer: int = DEFAULT_OVERLAP_BUFFER,
        crop_margin: int = DEFAULT_CROP_MARGIN,
        model: str = _MODEL,
        factor: Any = None,
        detail: Any = 1,
        creativity: Any = TESTED_CREATIVITY,
        padding: Any = None,
    ) -> dict[str, Any]:
        """Lay the grid over the snapped map. Does not snap and does not prepare. For Leonardo the
        overlap is the padding x factor x k and each canvas edge a multiple of 16 x factor x k."""
        self.check_method(name, "cells")
        spec = cell_spec(model, factor, detail, padding, creativity)
        if spec["model"] == LEONARDO:
            overlap_buffer = spec["overlap"]
        cols, rows = int(cols), int(rows)
        if not 1 <= cols <= 40 or not 1 <= rows <= 40:
            raise ValueError("cols and rows must be between 1 and 40")
        job = self._job_dir(name)
        snapped = job / "scale" / "background_snapped.png"
        polygon_path = job / "scale" / "landmass_polygon.json"
        if not snapped.is_file() or not polygon_path.is_file():
            raise ValueError("snap the scaled map first")
        polygon = json.loads(polygon_path.read_text(encoding="utf-8"))["polygon"]
        self.claim_method(name, "cells")
        info = write_plan(
            snapped,
            polygon,
            job / "plan.csv",
            cols=cols,
            rows=rows,
            overlay=job / "plan_overlay.png",
            region=str(region or ""),
            name_prefix=str(name_prefix or "Level"),
            overlap_buffer=int(overlap_buffer),
            crop_margin=int(crop_margin),
            edge_multiple=spec["multiple"],
        )
        info.update({"cols": cols, "rows": rows, "cell_model": spec["model"], "overlap_buffer": int(overlap_buffer)})
        if spec["model"] == LEONARDO:
            info.update({"upscale_factor": spec["factor"], "detail_divisor": spec["divisor"],
                         "creativity": spec["creativity"], "padding_sent_px": spec["padding"]})
        info.update(cell_sizes(info["canvas"], spec))
        canvas_w, canvas_h = info["canvas"]
        if fits_model(canvas_w, canvas_h, spec["model"], spec["divisor"]):
            (job / "grid.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
        else:
            # No grid.json: Prepare stays refused until a grid that fits is laid.
            (job / "grid.json").unlink(missing_ok=True)
            back_w, back_h = info["return_size"]
            raise ValueError(
                f"{cols}x{rows} gives cells of {canvas_w}x{canvas_h} with their overlap"
                + (f", returned at {back_w}x{back_h} = {back_w * back_h:,} px" if spec["model"] == LEONARDO else "")
                + f"; {_limit_text(spec)}. Use more cells.")
        return info

    def prepare(
        self,
        name: str,
        *,
        quality: str = "medium",
        style_prompt: str = _STYLE,
    ) -> dict[str, Any]:
        """Write the cell run's config for the cell model laid with the grid (``grid.json``)."""
        quality = str(quality or "medium").lower()
        if quality not in _QUALITIES:
            raise ValueError("quality must be low, medium or high")
        style_prompt = str(style_prompt or _STYLE).strip() or _STYLE
        if not style_prompt.isascii():
            raise ValueError("the style prompt must be plain ASCII")
        job = self._job_dir(name)
        self.check_method(name, "cells")
        grid_path = job / "grid.json"
        if not grid_path.is_file() or not (job / "plan.csv").is_file():
            raise ValueError("lay the grid first")
        grid = json.loads(grid_path.read_text(encoding="utf-8"))
        canvas = grid["canvas"]
        world = job / "scale" / "background_snapped.png"
        if not world.is_file():
            raise ValueError("snap the scaled map first")
        config: dict[str, Any] = {
            "world_map": str(world),
            "level_plan": str(job / "plan.csv"),
            "output_root": str(job),
            "canvas": {
                "mode": "explicit",
                "width": int(canvas[0]),
                "height": int(canvas[1]),
                "placement": "center",
                "margin": 0,
            },
            "scale": {"pixels_per_world_pixel": 1},
            "rendering": {
                "outside_color": [0, 0, 0, 255],
                "source_resampling": "lanczos",
            },
            "execution": {
                "approval_mode": "manual",
                "stop_on_failure": True,
                "retry_limit": 2,
                "rescale_below_iou": 0.9,  # as bitter_floe_7x6.warp.json
            },
            "generation": {
                "provider": "openai",
                "api_key_env": "OPENAI_API_KEY",
                "model": _MODEL,
                "quality": quality,
                "timeout_seconds": 900,
                "renderer": "warp",
                "mask_edits": True,
                "single_image": True,
            },
            "style_prompt": style_prompt,
        }
        if grid.get("cell_model", _MODEL) == LEONARDO:
            config["generation"] = {
                "provider": "leonardo",
                "api_version": "v2",
                "api_key_env": "LEONARDO_API_KEY",
                "base_url": DEFAULT_V2_BASE_URL,
                "upload_base_url": DEFAULT_V1_BASE_URL,
                "model": UPSCALE_MODEL,
                "upscale_factor": int(grid["upscale_factor"]),
                "detail_divisor": int(grid["detail_divisor"]),
                "creativity": str(grid["creativity"]),
                "renderer": "warp",
                "single_image": True,
                # True although no mask is sent (the client ignores it): it also tells the warp
                # renderer the outline is the polygon, not read back from the pixels. The upscaler
                # keeps every pixel in place, so that holds. Off, the renderer refuses a cell whose
                # polygon covers over 98% of its canvas (no black edge to read an outline from).
                "mask_edits": True,
                "poll_timeout_seconds": 1200,
            }
        overlay = job / "plan_overlay.png"
        if overlay.is_file():
            config["review_overlay"] = str(overlay)
        config_path = job / "config.json"

        def work() -> str:
            config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
            prepare_run(load_config(config_path))
            return str(job / "run.json")

        return self.start(f"prepare {name}", work)

    # -- the Cells method's settings, saved on change ------------------------------------------------

    def cells_settings(self, name: str) -> dict[str, Any]:
        return read_json(self._job_dir(name) / "cells_settings.json", missing={})

    def save_cells_settings(self, name: str, body: dict[str, Any]) -> dict[str, Any]:
        """The cell model and Leonardo's settings as picked, before Lay grid; Lay grid uses them."""
        self.check_method(name, "cells")
        saved = {k: body.get(k) for k in CELL_KEYS if body.get(k) not in (None, "")}
        model = str(saved.get("model") or _MODEL)
        if model == LEONARDO:
            # Checked like Lay grid would; an unpicked factor stays unpicked (default from the map).
            cell_spec(model, saved.get("factor") or min(UPSCALE_FACTORS), saved.get("detail") or 1,
                      saved.get("padding"), saved.get("creativity"))
        else:
            cell_spec(model)
        path = self._job_dir(name) / "cells_settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(saved, indent=2) + "\n", encoding="utf-8")
        return saved

    # -- one method per folder (PLAN_studio_tabs.md) --------------------------------------------------

    def folder_method(self, name: str) -> str:
        """``cells``, ``flux`` or "" (not chosen yet). Stored in studio.json by the first action of a
        method; a folder made before that is read from what it holds."""
        job = self._job_dir(name)
        stored = read_json(job / "studio.json", missing={}).get("method")
        if stored in METHODS:
            return stored
        if (job / "grid.json").is_file() or (job / "run.json").is_file():
            return "cells"
        if (job / "flux").is_dir() and any((job / "flux").iterdir()):
            return "flux"
        return ""

    def suggest_folder(self, name: str, method: str) -> str:
        """A folder for ``method`` beside ``name``: the level's default name + _cells / _flux, then
        _2, _3 ... while that name is taken by the other method."""
        studio = read_json(self._job_dir(name) / "studio.json", missing={})
        base = (self.cell_name(studio["source_run"], studio["source_level"])
                if studio.get("source_run") and studio.get("source_level") else re.sub(r"_(cells|flux)(_\d+)?$", "", name))
        candidate, n = f"{base}_{method}", 1
        while self.folder_method(candidate) not in ("", method):
            n += 1
            candidate = f"{base}_{method}_{n}"
        return candidate

    def check_method(self, name: str, method: str) -> None:
        """Refuse ``method``'s actions on a folder of the other method, naming a folder to use."""
        found = self.folder_method(name)
        if found and found != method:
            raise ValueError(f"{name} is a {found.capitalize()} folder: use {self.suggest_folder(name, method)}")

    def claim_method(self, name: str, method: str) -> None:
        """The first action of a method writes it into studio.json; never rewritten after."""
        self.check_method(name, method)
        path = self._job_dir(name) / "studio.json"
        studio = read_json(path, missing={})
        if not path.is_file():
            raise ValueError("scale this level first")
        if studio.get("method") != method:
            studio["method"] = method
            path.write_text(json.dumps(studio, indent=2) + "\n", encoding="utf-8")

    # -- Build tab: the finished map into the game, for both methods -------------------------------------

    def _page(self, name: str) -> ReviewPage:
        """The review page object of a folder, for Build map and Add to menu (cells or Flux)."""
        job = self._job_dir(name)
        if self.review is not None and self.review.root == job.resolve():
            return self.review
        run = read_json(job / "run.json", missing={})
        return ReviewPage(job, sorted(run.get("levels", {})), repo=self.repo, progress=self.job)

    def build_info(self, name: str, slug: str = "") -> dict[str, Any]:
        job = self._job_dir(name)
        method = self.folder_method(name)
        info: dict[str, Any] = {"name": name, "method": method}
        info.update(self._page(name).menu_info(slug or None))
        png = job / "assembled_world.png"
        info["assembled"] = None
        if png.is_file():
            with Image.open(png) as opened:
                info["assembled"] = {"size": list(opened.size), "small": (job / "assembled_small.png").is_file()}
        if method == "cells":
            levels = read_json(job / "run.json", missing={}).get("levels", {})
            info["cells"] = {"accepted": sum(1 for v in levels.values() if v.get("state") == "accepted"),
                             "total": len(levels)}
        if method == "flux":
            run = read_json(job / "flux" / "run.json", missing={})
            info["flux_run"] = {k: run.get(k) for k in ("state", "ended", "tiles")} if run else None
        return info

    def build_map(self, name: str) -> dict[str, Any]:
        if self.folder_method(name) != "cells":
            raise ValueError("Build map stitches accepted cells: this is not a Cells folder")
        return self.start(*self._page(name).build_map_job())

    def add_to_menu(self, name: str, body: dict[str, Any]) -> dict[str, Any]:
        if self.folder_method(name) == "flux" and not (self._job_dir(name) / "assembled_world.png").is_file():
            raise ValueError("the Flux run has not finished: no map yet")
        return self.start(*self._page(name).menu_add_job(body))

    def connect_pod(self, line: str) -> dict[str, Any]:
        target = target_for(line)
        host = host_of(target)
        self.pod.mark("connecting", f"Connecting to {host}")
        return self.start(f"pod connect {host}", lambda: connect_session(self.pod, target, self.remote_factory))

    def disconnect_pod(self) -> dict[str, Any]:
        if self.busy():
            raise ValueError("A command is running.")
        self.pod.clear()
        return self.pod.snapshot()

    def open_review(self, name: str) -> dict[str, Any]:
        """The review page on a cell run, or on a chunk's split to generate its levels."""
        job = self.runs_root / _run_name(name)
        run_path = job / "run.json"
        if not run_path.is_file():
            raise ValueError("prepare the run first")
        run = json.loads(run_path.read_text(encoding="utf-8"))
        levels = sorted(run["levels"])
        if not levels:
            raise ValueError("the run has no levels")
        self.review = ReviewPage(job, levels, repo=self.repo, progress=self.job)
        self.review.pod = self.pod  # one pod connection for the studio and the review page
        return {"root": str(job), "levels": levels, "url": "/review"}


def _query_value(query: dict[str, list[str]], key: str) -> str:
    return (query.get(key) or [""])[0]


def dispatch_studio(studio: Studio, method: str, parts: list[str], query: dict[str, list[str]], body: dict) -> Any:
    if method == "GET" and parts == ["status"]:
        return studio.status()
    if method == "GET" and parts == ["runs"]:
        return studio.list_runs()
    if method == "GET" and parts == ["worlds"]:
        return studio.list_worlds()
    if method == "GET" and parts == ["chunks"]:
        return studio.chunks(_query_value(query, "world"))
    if method == "GET" and parts == ["state"]:
        return studio.state()
    if method == "GET" and parts == ["cellname"]:
        return {"name": studio.cell_name(_query_value(query, "run"), _query_value(query, "level"))}
    if method == "POST" and parts == ["state"]:
        return studio.save_state(body)
    if method == "POST" and parts == ["key"]:
        return studio.set_key(str(body.get("which") or "openai"))
    if method == "GET" and parts == ["compose"]:
        return studio.compose_state(_query_value(query, "run"), _query_value(query, "level"))
    if method == "GET" and parts == ["scaleplan"]:
        return studio.scale_plan(_query_value(query, "run"), _query_value(query, "level"),
                                 float(_query_value(query, "world_scale") or WORLD_SCALE),
                                 width_tiles=_query_value(query, "width_tiles") or None,
                                 model=_query_value(query, "model") or _MODEL,
                                 factor=_query_value(query, "factor") or None,
                                 detail=_query_value(query, "detail") or 1,
                                 padding=_query_value(query, "padding") or None,
                                 creativity=_query_value(query, "creativity") or TESTED_CREATIVITY)
    if method == "GET" and parts == ["job"]:
        return studio.job_state(_query_value(query, "name"))
    if method == "GET" and parts == ["img"]:
        return studio.image_for(query)
    if method == "GET" and parts == ["menu"]:
        return studio.build_info(_safe_name(_query_value(query, "name")), _query_value(query, "slug"))
    if method == "GET" and parts == ["flux"]:
        return studio.flux.state(_safe_name(_query_value(query, "name")))
    if method == "GET" and parts == ["fluximg"]:
        return studio.resolve_image(str(flux_run.image_path(
            studio.runs_root, _safe_name(_query_value(query, "name")), _query_value(query, "file"))))
    if method == "POST" and parts[:1] == ["flux"]:
        return dispatch_flux(studio, parts[1:], body)
    if method == "POST" and parts == ["cells", "settings"]:
        return studio.save_cells_settings(_safe_name(body.get("name")), body)
    # Cells window, "whole level, one call": one Leonardo upscale of the whole level, no grid (flux_run.make_whole_level).
    if method == "GET" and parts == ["cells", "whole"]:
        return studio.flux.whole_state(_safe_name(_query_value(query, "name")))
    if method == "POST" and parts == ["cells", "whole"]:
        if studio.busy():
            raise Busy()
        name = _safe_name(body.get("name"))
        label = lambda text: (studio.job.update(label=text), studio._note(text))  # noqa: E731
        return studio.start(f"leonardo whole level {name}",
                            lambda: studio.flux.make_whole_level(name, str(body.get("creativity") or ""), label))
    if method == "POST" and parts == ["pod", "connect"]:
        if studio.busy():
            raise Busy()
        return studio.connect_pod(str(body.get("ssh") or ""))
    if method == "POST" and parts == ["pod", "disconnect"]:
        return studio.disconnect_pod()
    if method == "POST" and parts[:1] == ["menu"]:
        if studio.busy():
            raise Busy()
        name = _safe_name(body.get("name"))
        if parts[1:] == ["build"]:
            return studio.build_map(name)
        if parts[1:] == ["add"]:
            return studio.add_to_menu(name, {"slug": body.get("slug"), "name": body.get("card"),
                                             "slot": body.get("slot")})
        raise KeyError("/".join(parts))
    if method != "POST":
        raise KeyError("/".join(parts))
    if studio.busy():
        raise Busy()
    action = parts[0] if parts else ""
    if action == "split":
        return studio.split(
            str(body.get("world") or ""),
            str(body.get("chunk") or ""),
            provider=str(body.get("provider") or "openai"),
        )
    if action == "compose":
        player = body.get("player_px")
        return studio.compose(
            str(body.get("run") or ""),
            str(body.get("level") or ""),
            str(body.get("prompt") or ""),
            quality=str(body.get("quality") or "medium"),
            model=str(body.get("model") or _MODEL),
            player_px=None if player in (None, "", 0) else int(player),
            retry=bool(body.get("retry")),
            reason=str(body.get("reason") or ""),
            r1=bool(body.get("r1")),
            image=str(body.get("image") or ""),
            note=str(body.get("note") or ""),
            layers=body.get("layers") if isinstance(body.get("layers"), dict) else None,
        )
    if action == "accept":
        return studio.accept(str(body.get("run") or ""), str(body.get("level") or ""), int(body["attempt"]))
    if action == "scale":
        return studio.scale(
            str(body.get("run") or ""),
            str(body.get("level") or ""),
            str(body.get("name") or ""),
            world_scale=float(body.get("world_scale") or WORLD_SCALE),
            width_tiles=body.get("width_tiles") or None,
        )
    if action == "snap":
        return studio.snap(str(body.get("name") or ""))
    if action == "grid":
        name = str(body.get("name") or "")
        # What the page sent, else what was saved on change (cells_settings.json).
        body = {**studio.cells_settings(_safe_name(name)), **{k: v for k, v in body.items() if v not in (None, "")}}

        def work() -> str:
            info = studio.write_grid(
                name,
                int(body.get("cols") or PRESET_GRID[0]),
                int(body.get("rows") or PRESET_GRID[1]),
                region=str(body.get("region") or ""),
                name_prefix=str(body.get("name_prefix") or "Level"),
                overlap_buffer=int(body.get("overlap_buffer") or DEFAULT_OVERLAP_BUFFER),
                crop_margin=int(body.get("crop_margin") or DEFAULT_CROP_MARGIN),
                model=str(body.get("model") or _MODEL),
                factor=body.get("factor"),
                detail=body.get("detail") or 1,
                creativity=str(body.get("creativity") or TESTED_CREATIVITY),
                padding=body.get("padding"),
            )
            return f"{info['levels']} levels, canvas {info['canvas'][0]}x{info['canvas'][1]}"

        return studio.start(f"grid {name}", work)
    if action == "prepare":
        return studio.prepare(
            str(body.get("name") or ""),
            quality=str(body.get("quality") or "medium"),
            style_prompt=str(body.get("style_prompt") or _STYLE),
        )
    if action == "review":
        return studio.open_review(str(body.get("name") or ""))
    raise KeyError(action)


def dispatch_flux(studio: Studio, parts: list[str], body: dict) -> Any:
    """The Grid tab's Flux method. Settings and approve answer at once; pod work goes through the
    command slot; a test or full run is then followed in its own thread (FluxRuns)."""
    flux = studio.flux
    action = parts[0] if parts else ""
    if action not in ("settings", "approve", "leonardo", "test", "run", "stop", "follow"):
        raise KeyError(action)
    name = _safe_name(body.get("name"))
    studio.check_method(name, "flux")  # a Cells folder takes no Flux action
    if action == "settings":
        return flux.save_settings(name, body.get("input"), body.get("settings"))
    if action == "approve":
        return flux.approve(name, int(body.get("test") or 0))
    if studio.busy():
        raise Busy()
    label = lambda text: (studio.job.update(label=text), studio._note(text))  # noqa: E731
    if action == "leonardo":
        creativity = str(body.get("creativity") or "")
        return studio.start(f"leonardo upscale {name}", lambda: flux.make_leonardo_input(name, creativity, label))
    if action == "test":
        x, y, size = float(body["x"]), float(body["y"]), int(body.get("size") or 1)
        return studio.start(f"flux test {name}", lambda: flux.start_test(name, x, y, size, label))
    if action == "run":
        # Checked here so the page can ask; the launch itself checks again.
        differs = flux.differences(name)
        if differs and not body.get("confirm"):
            raise ValueError("CONFIRM: " + "; ".join(differs))
        return studio.start(f"flux run {name}", lambda: flux.start_run(name, True, label))
    if action == "stop":
        return studio.start(f"flux stop {name}", lambda: flux.stop(name))
    if action == "follow":
        return {"message": flux.follow(name)}
    raise KeyError(action)


class Busy(Exception):
    """A command is already running. The handler answers 409."""


def make_handler(studio: Studio) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send(self, status: int, body: bytes, content_type: str, cache: bool = False) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "max-age=86400" if cache else "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data: Any, status: int = HTTPStatus.OK) -> None:
            self._send(status, json.dumps(data).encode("utf-8"), "application/json")

        def _review_html(self) -> bytes:
            html = (WEB_DIR / "review.html").read_text(encoding="utf-8")
            html = html.replace(
                '<div id="top">',
                '<div id="top"><a href="/" style="color:#c9a227;margin-right:8px">Steps</a>',
                1,
            )
            # The pod is connected in the studio's top bar: this page's own Connect forms hide.
            html = html.replace(
                "</head>", "<style>.podform{display:none}.studionote{display:block !important}</style></head>", 1)
            return html.encode("utf-8")

        def _handle(self, method: str) -> None:
            url = urlparse(self.path)
            parts = [part for part in url.path.split("/") if part]
            if method == "GET" and not parts:
                page = WEB_DIR / "studio.html"
                self._send(HTTPStatus.OK, page.read_bytes(), "text/html; charset=utf-8")
                return
            if method == "GET" and parts == ["review"]:
                self._send(HTTPStatus.OK, self._review_html(), "text/html; charset=utf-8")
                return
            name = "/".join(parts)
            if method == "GET" and name in STATIC and name != "review.html":
                self._send(HTTPStatus.OK, (WEB_DIR / name).read_bytes(), STATIC[name])
                return
            if parts[:1] != ["api"]:
                self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)
                return
            query = parse_qs(url.query)
            if parts[1:2] == ["studio"]:
                self._studio(method, parts[2:], query)
                return
            self._review(method, parts[1:], query)

        def _studio(self, method: str, parts: list[str], query: dict[str, list[str]]) -> None:
            if method == "POST" and studio.busy() and parts not in (["status"], ["state"], ["key"]):
                self._json({"error": "A command is running."}, HTTPStatus.CONFLICT)
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length) or b"{}") if method == "POST" else {}
                result = dispatch_studio(studio, method, parts, query, body)
            except Busy:
                self._json({"error": "A command is running."}, HTTPStatus.CONFLICT)
                return
            except (ValueError, TypeError) as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return
            except KeyError as exc:
                self._json({"error": f"not found: {exc}"}, HTTPStatus.NOT_FOUND)
                return
            except Exception as exc:
                traceback.print_exc()
                self._json({"error": f"{type(exc).__name__}: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)
                return
            if isinstance(result, Path):
                self._send(HTTPStatus.OK, result.read_bytes(), "image/png", cache=True)
            else:
                self._json(result)

        def _review(self, method: str, parts: list[str], query: dict[str, list[str]]) -> None:
            page = studio.review
            if parts == ["progress"]:
                snap = page.run.snapshot() if page else {"running": False}
                snap["runs"] = studio.flux.runs()
                self._json(snap)
                return
            # Answered outside dispatch in review_web too; the page's startup needs it.
            if method == "GET" and parts == ["upscale", "status"] and page is not None:
                self._json(page.upscale_status((query.get("level") or [None])[0]))
                return
            if studio.busy():
                self._json({"error": "A command is running."}, HTTPStatus.CONFLICT)
                return
            if page is None:
                self._json({"error": "no review is open"}, HTTPStatus.NOT_FOUND)
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length) or b"{}") if method == "POST" else {}
                with page.lock:
                    result = dispatch(page, method, parts, query, body)
            except (ValueError, TypeError) as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return
            except KeyError as exc:
                self._json({"error": f"not found: {exc}"}, HTTPStatus.NOT_FOUND)
                return
            except Exception as exc:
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


def serve(studio: Studio, port: int, open_browser: bool = True) -> None:
    try:
        server = _OwnPortServer(("127.0.0.1", port), make_handler(studio))
    except OSError:
        raise SystemExit(
            f"Port {port} is already in use by another program: start with --port and another number."
        )
    url = f"http://127.0.0.1:{port}/"
    print(f"Level studio: {url}   (Ctrl+C here to stop)")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
