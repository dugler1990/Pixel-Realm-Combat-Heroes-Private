"""The entity pipeline in the browser.

    python -m tools.entity_pipeline.web [--port 8769] [--no-browser]

Every button runs one CLI command. The page reads the session folder; it never writes session.json.
Listens on 127.0.0.1 only (8765 SAM, 8766 levels, 8767 outfits, 8768 anim, 8769 entity).
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import os
import re
import sys
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from tools.entity_pipeline.cli import SCENE_PROMPT, SHEET_PROMPT  # noqa: E402
from tools.entity_pipeline.frames import ACTIONS  # noqa: E402
from tools.entity_pipeline.stats import check_field  # noqa: E402
from tools.entity_pipeline.session import STARTS, WORK_ROOT  # noqa: E402
from tools.entity_pipeline.wire import roster_counts  # noqa: E402
from tools.review_web import (  # noqa: E402
    NAME,
    Handler,
    Jobs,
    check_key,
    inside,
    read_clipboard,
    save_upload,
)

WEB = Path(__file__).resolve().parent / "web" / "index.html"
WORK = (_ROOT / WORK_ROOT).resolve()
MONSTERS = (_ROOT / "Graphics" / "Monsters").resolve()
MEDIA_ROOTS = [WORK, MONSTERS]
MAP_ROOTS = [WORK, (_ROOT / "levels").resolve()]
KEYS = {"openai": ("OPENAI_API_KEY", "sk-"), "leonardo": ("LEONARDO_API_KEY", "")}
_IMAGE = {".png", ".jpg", ".jpeg"}


def status(output: Path, inputs: list[Path]) -> str:
    """missing: no output. stale: an input is missing or newer than the output. done: otherwise.
    A redraw writes a new file (newer); a rename (stats) keeps the time, so it stays done."""
    if not output.exists():
        return "missing"
    made = output.stat().st_mtime
    if any(not p.exists() or p.stat().st_mtime > made for p in inputs):
        return "stale"
    return "done"


def _fold(parts: list[str]) -> str:
    """All done → done. All missing (or no warriors) → missing. Any stale → stale. Else partial."""
    if not parts or all(part == "missing" for part in parts):
        return "missing"
    if all(part == "done" for part in parts):
        return "done"
    if any(part == "stale" for part in parts):
        return "stale"
    return "partial"


def _read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _text(path: Path) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8")


def _existing(path: Path) -> str | None:
    return str(path) if path.is_file() else None


def _cells(w: Path) -> list[str]:
    folder = w / "cells"
    if not folder.is_dir():
        return []
    return sorted(path.stem for path in folder.glob("*.png"))


def _map_input(data: dict) -> Path:
    raw = data.get("map_image")
    if not raw:
        return Path("__missing_map__")
    path = Path(str(raw))
    return path if path.is_absolute() else _ROOT / path


def _frame_inputs(w: Path, name: str) -> list[Path]:
    inputs = [w / "anim" / name / f"{action}.mp4" for action in ACTIONS]
    inputs.append(w / "layout.json")
    stats_path = w / "stats.json"
    if stats_path.exists():
        inputs.append(stats_path)
    return inputs


def _brawl_inputs(w: Path, names: list[str]) -> list[Path]:
    inputs = [MONSTERS / name / "_contact.png" for name in names]
    stats_path = w / "stats.json"
    if stats_path.exists():
        inputs.append(stats_path)
    return inputs


def _costs(data: dict) -> tuple[float, int]:
    cost, unknown = 0.0, 0
    for call in data.get("calls") or []:
        if not isinstance(call, dict):
            continue
        value = call.get("cost_usd")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            if value is None:
                unknown += 1
            continue
        cost += float(value)
    return cost, unknown


def _clip_cost(data: dict) -> float | None:
    """What the last paid clip cost, for the page's estimate. None before any clip."""
    for call in reversed(data.get("calls") or []):
        if not isinstance(call, dict) or not str(call.get("step", "")).startswith("anim:"):
            continue
        value = call.get("cost_usd")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
    return None


def _start(data: dict) -> dict:
    start = data.get("start")
    return start if isinstance(start, dict) else {}


def _start_file(w: Path) -> Path:
    found = sorted(w.glob("start.*"))
    return found[0] if found else w / "start.png"


def starts_dir() -> Path:
    return WORK / STARTS


def list_starts() -> list[dict]:
    """The start images, newest first."""
    folder = starts_dir()
    if not folder.is_dir():
        return []
    found = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in _IMAGE]
    found.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return [{"name": p.name, "path": str(p)} for p in found]


def save_start(name: str, data_url: str) -> Path:
    """Copy a chosen file into _starts. Keeps its name; a clash gets _2, _3."""
    from PIL import Image

    stem, dot, ext = (name or "").rpartition(".")
    ext = ext.lower()
    if not dot or ext not in ("png", "jpg", "jpeg"):
        raise ValueError("png or jpg only")
    stem = re.sub(r"[^A-Za-z0-9_\-]", "_", stem).strip("_") or "start"
    raw = base64.b64decode(str(data_url).split(",", 1)[-1])
    try:
        with Image.open(io.BytesIO(raw)) as image:
            image.verify()
    except Exception as exc:
        raise ValueError(f"not an image: {exc}")
    folder = starts_dir()
    folder.mkdir(parents=True, exist_ok=True)
    dst, n = folder / f"{stem}.{ext}", 2
    while dst.exists():
        dst, n = folder / f"{stem}_{n}.{ext}", n + 1
    dst.write_bytes(raw)
    return dst


BUILT_IN = "built-in"
PROMPT_STEPS = {"scene": SCENE_PROMPT, "sheet": SHEET_PROMPT}


def _prompts_file() -> Path:
    return WORK / "_prompts" / "presets.json"


def load_prompts() -> dict:
    """Per step: the presets (built-in first, never changed) and which one is the default."""
    data, out = _read_json(_prompts_file()), {}
    for step, text in PROMPT_STEPS.items():
        mine = data.get(step) if isinstance(data.get(step), dict) else {}
        saved = mine.get("presets") if isinstance(mine.get("presets"), dict) else {}
        presets = {BUILT_IN: text, **{k: v for k, v in saved.items() if isinstance(v, str) and k != BUILT_IN}}
        out[step] = {"default": mine.get("default") if mine.get("default") in presets else BUILT_IN,
                     "presets": presets}
    return out


def _prompt_text(raw) -> str:
    text = str(raw or "").strip()
    if not text or len(text) > 4000:
        raise ValueError("a prompt is 1 to 4000 characters")
    return text


def save_prompt(body: dict) -> None:
    """Save `text` as preset `name`, and/or make `name` the default."""
    step, name = body.get("step"), str(body.get("name") or "").strip()
    if step not in PROMPT_STEPS or not name or len(name) > 60:
        raise ValueError("a preset needs a step (scene or sheet) and a name")
    data = _read_json(_prompts_file())
    mine = data.setdefault(step, {})
    presets = mine.setdefault("presets", {})
    if "text" in body:
        if name == BUILT_IN:
            raise ValueError("built-in stays as it is; save under another name")
        presets[name] = _prompt_text(body["text"])
    if body.get("default"):
        if name != BUILT_IN and name not in presets:
            raise ValueError(f"no preset {name!r}")
        mine["default"] = name
    _prompts_file().parent.mkdir(parents=True, exist_ok=True)
    _prompts_file().write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _prompt_arg(session: str, step: str, body: dict) -> list[str]:
    """A prompt from the page goes to the CLI as a file under _prompts/pending/."""
    if body.get("prompt") is None:
        return []
    path = WORK / "_prompts" / "pending" / f"{session}_{step}.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_prompt_text(body["prompt"]), encoding="utf-8")
    return ["--prompt-file", str(path)]


def step_status(w: Path) -> dict:
    data = _read_json(w / "session.json")
    from_sheet = _start(data).get("kind") == "sheet"
    names = _cells(w)
    anim, frames = [], []
    for name in names:
        cell = w / "cells" / f"{name}.png"
        for action in ACTIONS:
            anim.append(status(w / "anim" / name / f"{action}.mp4", [cell]))
        frames.append(status(MONSTERS / name / "_contact.png", _frame_inputs(w, name)))
    return {
        "scene": "skipped" if from_sheet else status(w / "scene.png", [_map_input(data)]),
        "sheet": status(w / "sheet.png", [_start_file(w) if from_sheet else w / "scene.png"]),
        "cut": status(w / "layout.json", [w / "sheet.png"]),
        "stats": status(w / "stats.json", [w / "layout.json", w / "cells"]),
        "anim": _fold(anim),
        "frames": _fold(frames),
        "brawl": status(w / "brawl.json", _brawl_inputs(w, names)),
    }


def sessions() -> list[dict]:
    if not WORK.is_dir():
        return []
    found = []
    for folder in sorted(path for path in WORK.iterdir() if path.is_dir() and not path.name.startswith("_")
                         and path.name != "old"):
        data = _read_json(folder / "session.json")
        cost, unknown = _costs(data)
        found.append({
            "name": folder.name,
            "steps": step_status(folder),
            "cost_usd": cost,
            "calls_unknown": unknown,
        })
    return found


def session_detail(name: str) -> dict:
    w = WORK / name
    data = _read_json(w / "session.json")
    raw_scores = _read_json(w / "stats.json").get("scores")
    scores = raw_scores if isinstance(raw_scores, dict) else {}
    clean = {key: row for key, row in scores.items() if isinstance(row, dict)}
    counts = roster_counts(clean) if clean else {}
    warriors = []
    flags = _read_json(w / "layout.json").get("flags") or {}
    for n in _cells(w):
        cell = w / "cells" / f"{n}.png"
        anim = {}
        for action in ACTIONS:
            clip = w / "anim" / n / f"{action}.mp4"
            anim[action] = {
                "status": status(clip, [cell]),
                "path": str(clip) if clip.is_file() else None,
            }
        contact = MONSTERS / n / "_contact.png"
        warriors.append({
            "name": n,
            "cell": str(cell),
            "anim": anim,
            "frames": {
                "status": status(contact, _frame_inputs(w, n)),
                "contact": str(contact) if contact.is_file() else None,
            },
            "score": clean.get(n),
            "copies": counts.get(n),
            "flags": flags.get(n) or [],
        })
    return {
        "name": name,
        "map_image": data.get("map_image"),
        "start": _start(data),
        "prompts": data.get("prompts") if isinstance(data.get("prompts"), dict) else {},
        "clip_cost": _clip_cost(data),
        "steps": step_status(w),
        "scene": _existing(w / "scene.png"),
        "sheet": _existing(w / "sheet.png"),
        "contact": _existing(w / "contact.png"),
        "brawl": _existing(w / "brawl.json"),
        "scene_prompt": _text(w / "scene_prompt.txt"),
        "sheet_prompt": _text(w / "sheet_prompt.txt"),
        "warriors": warriors,
    }


def _why(body: dict) -> str | None:
    if "why" not in body or body["why"] is None:
        return None
    text = str(body["why"]).strip()
    if len(text) > 500:
        raise ValueError("why is too long")
    if not text:
        raise ValueError("why is empty")
    return text


def _map_file(session: str, body: dict) -> Path:
    raw = body.get("map")
    folder = WORK / session
    if not raw:
        if not folder.is_dir():
            raise ValueError("a new session needs a map")
        raw = _read_json(folder / "session.json").get("map_image")
    if not raw:
        raise ValueError("map image required")
    path = Path(str(raw))
    path = path.resolve() if path.is_absolute() else (_ROOT / path).resolve()
    if path.suffix.lower() not in _IMAGE or not path.is_file() or not inside(path, MAP_ROOTS):
        raise ValueError("map must be a png or jpeg under the map folders")
    return path


def _attach(folder: Path, body: dict) -> str | None:
    if not body.get("attach"):
        return None
    path = Path(str(body["attach"])).resolve()
    if not path.is_file() or not inside(path, [(folder / "uploads").resolve()]):
        raise ValueError("attach must be a file in the session uploads")
    return str(path)


def _cell(folder: Path, name) -> str:
    if not isinstance(name, str) or not NAME.match(name) or not (folder / "cells" / f"{name}.png").is_file():
        raise ValueError("not a cell of this session")
    return name


def _number(body: dict, key: str, default, kind: str):
    value = body.get(key, default)
    if kind == "each":
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError("each must be an integer >= 1")
        return value
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ValueError("hold must be a number > 0")
    return value


def build_argv(body: dict) -> tuple[str, list[str], set[str]]:
    """The CLI args for one button. Flags are added only when the body has them."""
    step = body.get("step")
    if step == "remove" and body.get("what") == "start":
        start = starts_dir() / str(body.get("name") or "")
        if not body.get("name") or not start.is_file() or start.parent.resolve() != starts_dir().resolve():
            raise ValueError("no such start image")
        return "starts", ["remove", "--what", "start", "--name", start.name], {"starts"}
    session = body.get("session") or ""
    if not isinstance(session, str) or not NAME.match(session) or session.startswith("_"):
        raise ValueError("bad session")
    folder = WORK / session
    locks = {f"session:{session}"}
    force = bool(body.get("force"))
    why = _why(body) if step in ("scene", "sheet", "anim") else None

    if step == "remove":
        what = body.get("what")
        if what not in ("cell", "clip", "frames", "session"):
            raise ValueError("bad remove")
        if not folder.is_dir():
            raise ValueError("no such session")
        args = ["remove", "--what", what, "--session", session]
        if what != "session":
            args += ["--name", _cell(folder, body.get("name"))]
        if what == "clip":
            if body.get("action") not in ACTIONS:
                raise ValueError("bad action")
            args += ["--action", body["action"]]
    elif step == "new":
        kind = body.get("kind")
        if kind not in ("map", "sheet"):
            raise ValueError("kind must be map or sheet")
        start = starts_dir() / str(body.get("start") or "")
        if not body.get("start") or not start.is_file() or start.parent.resolve() != starts_dir().resolve():
            raise ValueError("pick a start image")
        if folder.is_dir() and any(folder.iterdir()):
            raise ValueError(f"{session} already exists; pick another name")
        args = ["new", "--session", session, "--image", str(start.resolve()), "--kind", kind, "--yes"]
        if kind == "map":
            args += _prompt_arg(session, "scene", body)
    elif step == "scene":
        args = ["scene", "--session", session, "--image", str(_map_file(session, body)), "--yes"]
        args += _prompt_arg(session, "scene", body)
    elif step == "sheet":
        args = ["sheet", "--session", session, "--yes", *_prompt_arg(session, "sheet", body)]
    elif step == "cut":
        args = ["cut", "--session", session, "--yes"]
    elif step == "stats":
        args = ["stats", "--session", session]
    elif step == "stats-edit":
        args = ["stats-edit", "--session", session, "--name", _cell(folder, body.get("name"))]
        for field, value in (body.get("scores") or {}).items():
            check_field(field, value)
            args += [f"--{field}", str(value)]
    elif step == "anim":
        name = _cell(folder, body.get("name"))
        action = body.get("action")
        if why and not action:
            raise ValueError("--why redraws one clip: add --action idle, move or attack")
        if action and action not in ACTIONS:
            raise ValueError("bad action")
        args = ["anim", "--session", session, "--name", name, "--yes"]
        if action:
            args += ["--action", action]
    elif step == "anim-all":
        args = ["anim-all", "--session", session, "--yes"]
        clips = body.get("clips")
        if clips is not None:
            if not isinstance(clips, list) or not clips:
                raise ValueError("tick at least one clip")
            for pair in clips:
                if not isinstance(pair, list) or len(pair) != 2 or pair[1] not in ACTIONS:
                    raise ValueError("bad clip")
                args += ["--only", f"{_cell(folder, pair[0])}:{pair[1]}"]
    elif step == "frames":
        name = _cell(folder, body.get("name"))
        args = ["frames", "--session", session, "--name", name, "--yes"]
    elif step == "brawl":
        each = _number(body, "each", 1, "each")
        hold = _number(body, "hold", 60, "hold")
        args = ["brawl", "--session", session, "--each", str(each), "--hold", str(hold), "--yes"]
        locks.add("game")
    else:
        raise ValueError(f"unknown step {step!r}")

    if force and step in ("scene", "sheet", "stats", "anim", "anim-all"):
        args.append("--force")
    if why:
        args += ["--why", why]
    if step in ("scene", "sheet"):
        attach = _attach(folder, body)
        if attach:
            args += ["--attach", attach]
    return session, args, locks


def make_handler(jobs: Jobs):
    class EntityHandler(Handler):
        def do_GET(self):
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            try:
                if u.path in ("/", "/index.html"):
                    if not WEB.is_file():
                        return self.send(404, b"not found", "text/plain")
                    return self.send(200, WEB.read_bytes(), "text/html; charset=utf-8")
                if u.path == "/api/state":
                    keys = {k: bool(os.environ.get(env)) for k, (env, _prefix) in KEYS.items()}
                    return self.json({"sessions": sessions(), "jobs": jobs.snapshot(), "keys": keys,
                                      "starts": list_starts(), "prompts": load_prompts()})
                if u.path == "/api/session":
                    name = q.get("name", "")
                    if not NAME.match(name) or not (WORK / name).is_dir():
                        return self.json({"error": "no such session"}, 404)
                    return self.json(session_detail(name))
                if u.path == "/api/log":
                    name = q.get("name", "")
                    if not NAME.match(name):
                        return self.json({})
                    return self.json(jobs.last(name) or {})
                if u.path == "/media":
                    return self.send_file(Path(q.get("path", "")), MEDIA_ROOTS)
                return self.send(404, b"not found", "text/plain")
            except (Exception, SystemExit) as exc:
                return self.json({"error": f"{type(exc).__name__}: {exc}"}, 500)

        def do_POST(self):
            u = urlparse(self.path)
            try:
                b = self.body()
                if u.path == "/api/do":
                    key, args, locks = build_argv(b)
                    job = jobs.start(key, args, locks)
                    return self.json({"started": job["id"]})
                if u.path == "/api/key":
                    name = b.get("name")
                    if name not in KEYS:
                        raise ValueError("unknown key")
                    value = read_clipboard()
                    check_key(name, value, KEYS)
                    os.environ[KEYS[name][0]] = value
                    return self.json({"set": True})
                if u.path == "/api/prompt":
                    save_prompt(b)
                    return self.json({"saved": True})
                if u.path == "/api/start":
                    path = save_start(str(b.get("name") or ""), b["data"])
                    return self.json({"name": path.name, "path": str(path)})
                if u.path == "/api/upload":
                    session = b.get("session") or ""
                    if not isinstance(session, str) or not NAME.match(session) or not (WORK / session).is_dir():
                        raise ValueError("no such session")
                    path = save_upload(WORK / session / "uploads", b.get("name") or "attach.png", b["data"])
                    return self.json({"path": str(path)})
                return self.json({"error": "not found"}, 404)
            except (ValueError, KeyError, SystemExit) as exc:
                return self.json({"error": str(exc)}, 400)
            except Exception as exc:
                return self.json({"error": f"{type(exc).__name__}: {exc}"}, 500)

    return EntityHandler


def make_server(port: int, jobs: Jobs | None = None) -> ThreadingHTTPServer:
    if jobs is None:
        jobs = Jobs([sys.executable, "-m", "tools.entity_pipeline.cli"], _ROOT)
    return ThreadingHTTPServer(("127.0.0.1", port), make_handler(jobs))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=8769)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)
    server = make_server(a.port)
    url = f"http://127.0.0.1:{a.port}/"
    print(f"entity page: {url}  Ctrl+C stops it", flush=True)
    if not a.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
