"""The Grid tab's whole-map Flux upscale: one level folder at a time (PLAN_leo_cells.md, "Whole-map Flux
upscale on the pod"). Holds the pod connection (shared with the review page the studio opens), the
Hugging Face token (memory only), and follows the run on the pod in its own thread, so a run of hours
does not hold the studio's one-command slot.

Files, in ``<cell folder>/flux/``:
    settings.json          the input image (any picture of the level) and the settings
    input_leonardo.png     made by the Leonardo whole-level upscale, with leonardo.json (job id, cost, sizes)
    tests/test_NNN.*       test tiles: .png (result), _stretch.png (plain stretch), .json (what ran)
    approved.json          the input and settings of the approved test tile
    run.json               the run record; pod_log.txt beside it
    pieces/<job>/          tiles copied back during the run; preview.png from them
    flux_raw.png           the result as it came back (exactly map_px); flux_map.png cut to the shape
Then ``<cell folder>/assembled_world.png`` = flux_map.png, for Add to menu.
"""

from __future__ import annotations

import json
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Callable

from PIL import Image

from . import flux_upscale as fx
from .review_web import _PodSession
from .state_store import read_json

Image.MAX_IMAGE_PIXELS = None

IMAGE_TYPES = (".png", ".jpg", ".jpeg")
RUNS_LOG = "flux_runs.md"  # one line per full run, in generated/world_levels/


class FluxRuns:
    def __init__(self, runs_root: Path, *, pod: _PodSession | None = None,
                 leonardo: Callable[..., dict] | None = None, poll_seconds: float = 15.0,
                 claim: Callable[[str], None] | None = None) -> None:
        self.runs_root = Path(runs_root)
        # Marks the folder as a Flux folder (the studio's one method per folder); refuses a Cells folder.
        self.claim = claim or (lambda name: None)
        # The studio's one pod connection (top bar); connected there, not here.
        self.pod = pod or _PodSession()
        self.token: str | None = None
        self.lock = threading.Lock()
        self.poll_seconds = poll_seconds
        self.following: dict[str, threading.Thread] = {}
        self.live: dict[str, dict[str, Any]] = {}  # name -> what the follower last saw
        if leonardo is None:
            from ..leonardo_api import upscale_image as leonardo
        self.leonardo = leonardo

    # -- files ---------------------------------------------------------------------------

    def folder(self, name: str) -> Path:
        return self.runs_root / name / "flux"

    def _json(self, path: Path) -> dict[str, Any]:
        # One lock for every record read and write: the follower thread rewrites run.json while the
        # page reads it, and a half-written file is not JSON.
        with self.lock:
            return read_json(path, missing={})

    def _write(self, path: Path, data: dict[str, Any]) -> None:
        with self.lock:
            fx.record(path, data)

    def _studio(self, name: str) -> dict[str, Any]:
        studio = self._json(self.runs_root / name / "studio.json")
        if not studio.get("map_px"):
            raise ValueError("scale this level first: the map size comes from Scale")
        return studio

    def settings(self, name: str) -> dict[str, Any]:
        saved = self._json(self.folder(name) / "settings.json")
        return {"input": saved.get("input") or "", "settings": fx.check(saved.get("settings"))}

    def save_settings(self, name: str, input_image: str | None, settings: dict[str, Any] | None) -> dict[str, Any]:
        """``input_image``: the picture the pod stretches to the map size; empty = the composed picture."""
        text = str(input_image or "").strip().strip('"')
        if text:
            self._check_image(Path(text))
        data = {"input": text, "settings": fx.check(settings)}
        self._write(self.folder(name) / "settings.json", data)
        return data

    @staticmethod
    def _check_image(path: Path) -> None:
        if path.suffix.lower() not in IMAGE_TYPES or not path.is_file():
            raise ValueError(f"not a picture on this computer: {path}")

    def composed(self, name: str) -> Path:
        return Path(self._studio(name).get("source_png") or "")

    def input_path(self, name: str) -> Path:
        """The input image: the one picked, else the composed picture."""
        path = Path(self.settings(name)["input"] or self.composed(name))
        self._check_image(path)
        return path

    def inputs(self, name: str) -> list[dict[str, Any]]:
        """Pictures of this level to pick from, each with what it would mean: the composed, the Leonardo
        upscale when made, and the picture picked by path if it is another."""
        map_px = self._studio(name)["map_px"]
        s = self.settings(name)
        found = [("composed picture", self.composed(name)),
                 ("Leonardo whole-level upscale", self.folder(name) / "input_leonardo.png")]
        if s["input"] and Path(s["input"]) not in [p for _, p in found]:
            found.append(("picked by path", Path(s["input"])))
        chosen = self.input_path(name) if self._exists(s["input"] or self.composed(name)) else None
        out = []
        for label, path in found:
            if not path.is_file():
                continue
            with Image.open(path) as opened:
                size = opened.size
            out.append({"label": label, "path": str(path), "chosen": chosen is not None and path == chosen,
                        **fx.plan(map_px, size, s["settings"])})
        return out

    @staticmethod
    def _exists(path) -> bool:
        return bool(path) and Path(path).is_file()

    def _leonardo_record(self, name: str, source: Path) -> dict[str, Any] | None:
        """The Leonardo call that made ``source``, when it was the Leonardo whole-level upscale."""
        if source == self.folder(name) / "input_leonardo.png":
            return self._json(self.folder(name) / "leonardo.json") or None
        return None

    # -- what the page shows ------------------------------------------------------------------

    def state(self, name: str) -> dict[str, Any]:
        folder = self.folder(name)
        saved = self.settings(name)
        out: dict[str, Any] = {"input": saved["input"], "settings": saved["settings"], "tested": dict(fx.TESTED),
                               "leonardo_creativity": fx.TESTED_CREATIVITY, "pod": self.pod.snapshot(),
                               "token": bool(self.token), "plan": None, "inputs": [], "error": None}
        try:
            studio = self._studio(name)
            out["map_px"] = studio["map_px"]
            source = self.composed(name)
            if source.is_file():
                with Image.open(source) as opened:
                    out["composed_px"] = list(opened.size)
                factor, size = fx.leonardo_input(out["composed_px"])
                out["leonardo_plan"] = {"factor": factor, "input": list(size),
                                        "returned": [size[0] * factor, size[1] * factor]}
            out["inputs"] = self.inputs(name)
            chosen = self.input_path(name)
            out["input_path"] = str(chosen)
            with Image.open(chosen) as opened:
                out["plan"] = fx.plan(studio["map_px"], opened.size, saved["settings"])
        except ValueError as exc:
            out["error"] = str(exc)
        out["leonardo"] = self._json(folder / "leonardo.json") or None
        out["tests"] = [self._json(p) for p in sorted((folder / "tests").glob("test_*.json"))]
        out["approved"] = self._json(folder / "approved.json") or None
        out["run"] = self._json(folder / "run.json") or None
        out["live"] = self.live.get(name)
        out["following"] = name in self.following and self.following[name].is_alive()
        out["result"] = (folder / "flux_map.png").is_file()
        return out

    # -- the pod and the token ----------------------------------------------------------------

    def set_token(self, value: str) -> None:
        """The Hugging Face token (FLUX.1-dev is gated). Kept in memory only, never returned."""
        value = (value or "").strip()
        if not fx.HF_TOKEN.fullmatch(value):
            raise ValueError("the clipboard does not hold a Hugging Face token (hf_...)")
        self.token = value

    def _remote(self):
        remote = self.pod.snapshot()
        if not remote["connected"]:
            raise ValueError("connect the pod first (top bar)")
        return self.pod.remote

    # -- the Leonardo whole-level upscale: makes one more picture to pick as input ----------------------

    def make_leonardo_input(self, name: str, creativity: str = fx.TESTED_CREATIVITY, label=None) -> str:
        self.claim(name)
        rec = self._leonardo_whole(name, self.folder(name), "input_leonardo.png", creativity, label)
        return (f"Leonardo whole-level upscale {rec['returned'][0]}x{rec['returned'][1]}, ${rec['cost_usd']}: "
                f"pick it as the input image to use it")

    def whole_folder(self, name: str) -> Path:
        """The Cells window's whole-level Leonardo upscale (no grid): ``<cell folder>/leonardo_whole/``."""
        return self.runs_root / name / "leonardo_whole"

    def make_whole_level(self, name: str, creativity: str = fx.TESTED_CREATIVITY, label=None) -> str:
        """The Cells window's "whole level, one call": the same one Leonardo call as above, no grid, no padding,
        for any folder (no method claimed). Writes ``leonardo_whole/leonardo_whole.png``, ``leonardo.json`` and
        ``overview_10pct.png``. Refused when already made: each call is paid."""
        folder = self.whole_folder(name)
        if (folder / "leonardo_whole.png").is_file():
            raise ValueError(f"already made: {folder / 'leonardo_whole.png'} (delete it to pay for a new call)")
        rec = self._leonardo_whole(name, folder, "leonardo_whole.png", creativity, label)
        with Image.open(folder / "leonardo_whole.png") as opened:
            opened.convert("RGB").resize((opened.width // 10, opened.height // 10), Image.LANCZOS).save(
                folder / "overview_10pct.png")
        return (f"Leonardo whole level {rec['returned'][0]}x{rec['returned'][1]}, ${rec['cost_usd']}: "
                f"{folder / 'leonardo_whole.png'}")

    def _leonardo_whole(self, name: str, folder: Path, file: str, creativity: str, label) -> dict[str, Any]:
        """One Leonardo call on the whole composed picture, as big as one call allows (fx.leonardo_input);
        the result written to ``folder/file`` (exact size checked), the call to ``folder/leonardo.json``."""
        from ..leonardo_api import UPSCALE_CREATIVITY, LeonardoApiError, upscale_exact

        creativity = str(creativity or fx.TESTED_CREATIVITY).lower()
        if creativity not in UPSCALE_CREATIVITY:
            raise ValueError(f"creativity is one of {', '.join(UPSCALE_CREATIVITY)}")
        source = self.composed(name)
        with Image.open(source) as opened:
            composed = opened.convert("RGB")
        factor, size = fx.leonardo_input(composed.size)
        expected = (size[0] * factor, size[1] * factor)
        if label:
            label(f"Leonardo: {size[0]}x{size[1]} x{factor} -> {expected[0]}x{expected[1]} (a few minutes)")
        folder.mkdir(parents=True, exist_ok=True)
        try:
            result = upscale_exact(picture=composed, sent_size=size, factor=factor, creativity=creativity,
                                   dest=folder / file, upscale=self.leonardo,
                                   config={"base_url": "https://cloud.leonardo.ai/api/rest/v2",
                                           "upload_base_url": "https://cloud.leonardo.ai/api/rest/v1",
                                           "poll_timeout_seconds": 3000})
        except LeonardoApiError as exc:
            raise ValueError(str(exc)) from None
        rec = {"generation_id": result.get("generation_id"), "cost_usd": result.get("cost_usd"),
               "factor": factor, "sent": list(size), "returned": list(expected), "creativity": creativity,
               "source": str(source), "at": fx.now()}
        self._write(folder / "leonardo.json", rec)
        return rec

    def whole_state(self, name: str) -> dict[str, Any]:
        """For the Cells window: what the one call will send and return, and the call when made."""
        out: dict[str, Any] = {"made": self._json(self.whole_folder(name) / "leonardo.json") or None}
        if out["made"] and not (self.whole_folder(name) / "leonardo_whole.png").is_file():
            out["made"] = None
        try:
            with Image.open(self.composed(name)) as opened:
                factor, size = fx.leonardo_input(opened.size)
            out["plan"] = {"factor": factor, "sent": list(size), "returned": [size[0] * factor, size[1] * factor]}
        except (ValueError, OSError) as exc:
            out["error"] = str(exc)
        if out["made"]:
            out["path"] = str(self.whole_folder(name) / "leonardo_whole.png")
        return out

    # -- launching ------------------------------------------------------------------------------

    def _job(self, name: str) -> tuple[dict[str, Any], Path, str, str, dict[str, Any]]:
        studio = self._studio(name)
        saved = self.settings(name)
        source = self.input_path(name)
        digest = fx.sha256(source)
        job = fx.job_name(name, digest, studio["map_px"], saved["settings"])
        return studio, source, digest, job, saved

    def _ensure_ready(self, remote, label) -> dict[str, str]:
        fx.prepare(remote, self.token, label)
        return fx.pod_facts(remote)

    def start_test(self, name: str, x: float, y: float, size: int, label=None) -> str:
        self.claim(name)
        remote = self._remote()
        studio, source, digest, job, saved = self._job(name)
        only = fx.tiles_at(studio["map_px"], saved["settings"]["overlap"], int(x), int(y), int(size))
        tests = self.folder(name) / "tests"
        tests.mkdir(parents=True, exist_ok=True)
        number = len(list(tests.glob("test_*.json"))) + 1
        launch_name = f"test_{number:03d}"
        facts = self._ensure_ready(remote, label)
        log = fx.launch(remote, job=job, name=launch_name, input_path=source, map_px=studio["map_px"],
                        s=saved["settings"], only=only, label=label)
        record = {"test": number, "name": launch_name, "input": str(source),
                  "input_sha256": digest, "settings": saved["settings"], "tiles": only, "spot": [int(x), int(y)],
                  "job": job, "log": log, "state": "running", "started": fx.now(), **facts}
        self._write(tests / f"{launch_name}.json", record)
        self._follow(name, tests / f"{launch_name}.json")
        return f"test tile {number} started ({len(only)} tile{'s' if len(only) > 1 else ''})"

    def approve(self, name: str, number: int) -> dict[str, Any]:
        test = self._json(self.folder(name) / "tests" / f"test_{int(number):03d}.json")
        if test.get("state") != "done":
            raise ValueError(f"test tile {number} has no result to approve")
        approved = {"test": int(number), "input_sha256": test["input_sha256"], "input": test["input"],
                    "settings": test["settings"], "at": fx.now()}
        self._write(self.folder(name) / "approved.json", approved)
        return approved

    def differences(self, name: str) -> list[str]:
        """How the run would differ from the approved test tile; empty when it matches."""
        approved = self._json(self.folder(name) / "approved.json")
        if not approved:
            return ["no approved test tile"]
        _, _, digest, _, saved = self._job(name)
        found = []
        if approved.get("input_sha256") != digest:
            found.append("the input image is not the approved test tile's")
        for key, value in saved["settings"].items():
            if approved["settings"].get(key) != value:
                found.append(f"{key} {value} (approved {approved['settings'].get(key)})")
        return found

    def start_run(self, name: str, confirm: bool = False, label=None) -> str:
        differs = self.differences(name)
        if differs and not confirm:
            raise ValueError("CONFIRM: " + "; ".join(differs))
        self.claim(name)
        remote = self._remote()
        studio, source, digest, job, saved = self._job(name)
        with Image.open(source) as opened:
            plan = fx.plan(studio["map_px"], opened.size, saved["settings"])
        facts = self._ensure_ready(remote, label)
        log = fx.launch(remote, job=job, name="full", input_path=source, map_px=studio["map_px"],
                        s=saved["settings"], only=None, label=label)
        folder = self.folder(name)
        record = {"input": str(source), "input_sha256": digest,
                  "leonardo": self._leonardo_record(name, source), "settings": saved["settings"],
                  "untested": fx.untested(saved["settings"]), "approved_differences": differs,
                  "map_px": studio["map_px"], "tiles": plan["tiles"], "grid": [plan["cols"], plan["rows"]],
                  "job": job, "log": log, "state": "running", "started": fx.now(), "ended": None,
                  "seconds_per_tile": {}, "result_px": None, "cut": None, **facts}
        self._write(folder / "run.json", record)
        self._follow(name, folder / "run.json")
        return f"full run started: {plan['tiles']} tiles, about {plan['seconds'] / 3600:.1f} h"

    def stop(self, name: str) -> str:
        remote = self._remote()
        run = self._json(self.folder(name) / "run.json")
        fx.stop(remote, run.get("job", ""))
        for path in [self.folder(name) / "run.json", *sorted((self.folder(name) / "tests").glob("test_*.json"))]:
            data = self._json(path)
            if data.get("state") == "running":
                data.update(state="stopped", ended=fx.now())
                self._write(path, data)
        return "stopped"

    def follow(self, name: str) -> str:
        """Pick up a run started before this server (re)started."""
        run = self.folder(name) / "run.json"
        if self._json(run).get("state") != "running":
            raise ValueError("no run is going for this folder")
        self._remote()
        self._follow(name, run)
        return "following the run"

    def runs(self) -> list[str]:
        """One line per run being followed, for the header on every tab."""
        lines = []
        for name, thread in list(self.following.items()):
            live = self.live.get(name) or {}
            if not thread.is_alive() or not live:
                continue
            if live.get("error"):
                lines.append(f"Flux {name}: {live['error']}")
                continue
            done, total = live.get("done_tiles", 0), live.get("total")
            text = f"Flux {name} {live.get('kind', '')}: {done}/{total or '?'} tiles"
            if total:
                text += f", ~{(total - done) * live['seconds_per_tile'] / 3600:.1f} h left"
            lines.append(text)
        return lines

    # -- following a launch -----------------------------------------------------------------------

    def _follow(self, name: str, record_path: Path) -> None:
        thread = self.following.get(name)
        if thread is not None and thread.is_alive():
            return
        thread = threading.Thread(target=self._watch, args=(name, record_path), daemon=True)
        self.following[name] = thread
        thread.start()

    def _watch(self, name: str, record_path: Path) -> None:
        remote = self.pod.remote
        while True:
            data = self._json(record_path)
            if data.get("state") != "running":
                return
            try:
                seen = fx.poll(remote, data["log"])
            except Exception as exc:  # the pod or the line dropped: say so, try again
                self.live[name] = {"error": f"lost the pod: {exc}", "at": fx.now()}
                time.sleep(self.poll_seconds)
                continue
            secs = list(seen["seconds"].values())
            self.live[name] = {k: seen[k] for k in ("done_tiles", "total", "failed")} | {
                "at": fx.now(), "kind": f"test {data['test']}" if "test" in data else "full run",
                "seconds_per_tile": sum(secs) / len(secs) if secs else fx.SECONDS_PER_TILE}
            full = "only" not in data and "test" not in data
            if full:
                self._copy_pieces(name, remote, data, seen)
                data["seconds_per_tile"] = seen["seconds"]
                self._write(record_path, data)
            if seen["failed"]:
                data.update(state="failed", error=seen["failed"], ended=fx.now())
                self._finish_logs(record_path, remote, data)
                return
            if seen["finished"]:
                try:
                    self._collect(name, remote, record_path, data, full)
                except Exception as exc:
                    data.update(state="failed", error=str(exc), ended=fx.now())
                    self._finish_logs(record_path, remote, data)
                return
            time.sleep(self.poll_seconds)

    def _copy_pieces(self, name: str, remote, data: dict[str, Any], seen: dict[str, Any]) -> None:
        local = self.folder(name) / "pieces" / data["job"]
        for tag in seen["pieces"]:
            dest = local / f"{tag}.png"
            if not dest.is_file():
                fx.fetch_piece(remote, data["job"], tag, dest)
        pieces = {p.stem: p for p in local.glob("r*c*.png")}
        if pieces:
            fx.preview(pieces, data["map_px"], data["settings"]["overlap"], 8, self.folder(name) / "preview.png")

    def _finish_logs(self, record_path: Path, remote, data: dict[str, Any]) -> None:
        try:
            log = fx.poll(remote, data["log"])["log"]
            record_path.with_name(record_path.stem + "_pod_log.txt" if "test" in data else "pod_log.txt") \
                .write_text(log, encoding="utf-8")
        except Exception:
            pass
        self._write(record_path, data)

    def _collect(self, name: str, remote, record_path: Path, data: dict[str, Any], full: bool) -> None:
        folder = self.folder(name)
        studio = self._studio(name)
        map_px = studio["map_px"]
        if not full:
            stem = record_path.stem
            png = fx.fetch(remote, data["job"], f"area_{data['name']}.png", record_path.with_suffix(".png"))
            box_file = fx.fetch(remote, data["job"], f"area_{data['name']}.json", record_path.with_name(stem + "_box.json"))
            box = json.loads(box_file.read_text())["box"]
            fx.stretch_box(Path(data["input"]), map_px, box).save(record_path.with_name(stem + "_stretch.png"))
            with Image.open(png) as opened:
                data["result_px"] = list(opened.size)
            data.update(state="done", ended=fx.now(), box=box)
            self._finish_logs(record_path, remote, data)
            return
        raw = folder / "flux_raw.png"
        fx.fetch(remote, data["job"], "out.png", raw)
        with Image.open(raw) as opened:
            got = list(opened.size)
        data["result_px"] = got
        if got != [int(map_px[0]), int(map_px[1])]:
            raise ValueError(f"the result is {got[0]}x{got[1]}, the level is {map_px[0]}x{map_px[1]}")
        polygon = self._json(self.runs_root / name / "scale" / "landmass_polygon.json").get("polygon")
        if not polygon:
            raise ValueError("snap this level first: the cut needs the land's shape (landmass_polygon.json)")
        cut = fx.cut_to_shape(raw, polygon, map_px, folder / "flux_map.png")
        with Image.open(cut) as opened:
            opened.resize((opened.width // 8, opened.height // 8), Image.LANCZOS).save(folder / "flux_map_small.png")
        shutil.copyfile(cut, self.runs_root / name / "assembled_world.png")
        shutil.copyfile(folder / "flux_map_small.png", self.runs_root / name / "assembled_small.png")
        data.update(state="done", ended=fx.now(), cut="landmass_polygon")
        self._finish_logs(record_path, remote, data)
        self._log_line(name, data)

    def _log_line(self, name: str, data: dict[str, Any]) -> None:
        secs = list(data.get("seconds_per_tile", {}).values())
        mean = f"{sum(secs) / len(secs):.0f} s/tile" if secs else "s/tile unknown"
        s = data["settings"]
        line = (f"- {data['ended'][:10]} {name}: input {Path(data['input']).name}, {data['tiles']} tiles, {mean}, "
                f"strength {s['strength']} steps {s['steps']} overlap {s['overlap']} seed {s['seed']}"
                f"{' per tile' if s['seed_per_tile'] else ''}, {data.get('gpu', '')}, "
                f"result {data['result_px'][0]}x{data['result_px'][1]}, cut. Started {data['started']}, "
                f"ended {data['ended']}.\n")
        with (self.runs_root / RUNS_LOG).open("a", encoding="utf-8") as handle:
            handle.write(line)


_TEST_FILE = re.compile(r"tests/test_\d{3}(_stretch)?\.png")
IMAGE_FILES = {"preview.png", "flux_map_small.png"}


def image_path(runs_root: Path, name: str, file: str) -> Path:
    """Only the pictures the page shows, inside the folder's flux/."""
    if file not in IMAGE_FILES and not _TEST_FILE.fullmatch(file):
        raise ValueError("unknown flux image")
    return Path(runs_root) / name / "flux" / file
