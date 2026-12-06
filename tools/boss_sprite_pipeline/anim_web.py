"""Animation suite: the Kimodo clip library, mapping a clip onto a character, the map settings, rig versions.

    python -m tools.boss_sprite_pipeline.anim_web [--port 8768] [--no-browser]

Listens on 127.0.0.1 only. Data root: ANIM_DATA_ROOT, else OUTFIT_DATA_ROOT, else the Boss worktree
(rigging/blocks/paths.py). Characters are generated/bosses/characters/<id>/character.json (decisions) with rig
versions under rig/v<N>/; bakes write characters/<id>/bakes/<clip>/run.json. The clip index stays
generated/bosses/anim_library/index.json. See PLAN_rig_library.md.
"""
from __future__ import annotations

import json
import os
import shutil
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from tools.boss_sprite_pipeline.rigging import sources
from tools.boss_sprite_pipeline.rigging.bake import all as BA
from tools.boss_sprite_pipeline.rigging.bake import one
from tools.boss_sprite_pipeline.rigging.bake import capture, preview
from tools.boss_sprite_pipeline.rigging.bake import paint_crossing as PC
from tools.boss_sprite_pipeline.rigging.bake import tags as TAGS
from tools.boss_sprite_pipeline.rigging.bake.compare import new_names
from tools.boss_sprite_pipeline.rigging.blocks import commands, paths
from tools.boss_sprite_pipeline.rigging.map import character as C
from tools.boss_sprite_pipeline.rigging.map.match import match
from tools.boss_sprite_pipeline.rigging.sources import bvh as BVH
from tools.boss_sprite_pipeline.rigging.rig import steps as RIG_STEPS
from tools.boss_sprite_pipeline.rigging.rig import version as V
from tools.boss_sprite_pipeline.rigging.rig.run_step import run_step
from tools.boss_sprite_pipeline.rigging.blocks.settings import SettingError, schema

PIPE = Path(__file__).resolve().parent
REPO = PIPE.parents[1]
WEB = PIPE / "web" / "anim.html"
REVIEW_WEB = PIPE / "web" / "review.html"
NAME = __import__("re").compile(r"^[A-Za-z0-9_\-]+$")
LOG_KEEP = 400
CHECKS = ("pose", "bend", "reach", "gap", "crossing", "mirror", "jolt", "slide", "loop")


def data_root() -> Path:
    return paths.data_root()


def generated() -> Path:
    return paths.generated()


def library() -> Path:
    return generated() / "bosses" / "anim_library"


def allowed_roots() -> list[Path]:
    return [
        (generated() / "bosses").resolve(),
        (generated() / "characters").resolve(),
        (generated() / "pod_sync").resolve(),
        (REPO / "Graphics" / "Meshes").resolve(),
    ]


def inside(path: Path) -> bool:
    try:
        p = path.resolve()
    except OSError:
        return False
    return any(p == r or r in p.parents for r in allowed_roots())


def resolve_rel(rel: str) -> Path:
    rel = rel.replace("\\", "/").lstrip("/")
    if not rel or rel.startswith("..") or "/../" in f"/{rel}/":
        raise ValueError("bad path")
    path = (generated() / rel).resolve()
    if not inside(path):
        raise ValueError("outside the data folders")
    return path


def bpy_python() -> Path:
    return paths.bpy_python()


def read_json(path: Path, default):
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1), encoding="utf-8")


def ensure_library() -> None:
    lib = library()
    lib.mkdir(parents=True, exist_ok=True)
    index = lib / "index.json"
    if index.is_file():
        return
    folder = generated() / "bosses" / "kimodo_new_blender"
    rows = []
    if folder.is_dir():
        for bvh in sorted(folder.glob("*.bvh")):
            rel = bvh.relative_to(generated()).as_posix()
            rows.append({"id": bvh.stem, "bvh": rel, "source": "soma", "prompt": None, "model": None,
                         "duration": None, "maps": {}})
    write_json(index, rows)


def load_index() -> list:
    return read_json(library() / "index.json", [])


_SOURCE = {"at": None, "found": {}}


def clips_state() -> list:
    """The index rows, each with `source_problems` (rigging/bake/all.py) when its own motion is impossible."""
    rows = load_index()
    index = library() / "index.json"
    at = index.stat().st_mtime if index.is_file() else None
    todo = []
    for c in (rows if at != _SOURCE["at"] else []):
        try:
            todo.append((c["id"], resolve_rel(c["bvh"]), clip_source(c)))
        except (ValueError, KeyError):
            continue
    if at != _SOURCE["at"]:
        _SOURCE.update(at=at, found=BA.check_all(todo, library() / "source_check.json"))
    found = _SOURCE["found"]
    for c in rows:
        if found.get(c["id"]):
            c["source_problems"] = found[c["id"]]
    return rows


def save_index(rows: list) -> None:
    write_json(library() / "index.json", rows)


def find_clip(clip_id: str) -> dict:
    for row in load_index():
        if row["id"] == clip_id:
            return row
    raise KeyError(clip_id)


def find_character(cid: str) -> dict:
    if not NAME.match(cid) or not C.exists(cid):
        raise KeyError(cid)
    return C.Character.load(cid)


def clip_source(clip: dict) -> str:
    return clip.get("source") or "soma"


bake_dir = BA.bake_dir


def template_uses(template) -> list:
    """What the panel lists and may switch off: every block and step, in order."""
    out = []

    def add(uses, inside):
        for u in uses:
            block = hasattr(u, "uses")
            out.append({"name": u.name, "step": None if block else u.step, "in": inside, "times": u.times if block else 1})
            if block:
                add(u.uses, u.name)

    add(template.uses, None)
    return out


def characters_state() -> list:
    """Each character: its decisions, the resolved settings for a soma clip, its rig versions."""
    out = []
    for cid in C.all_ids():
        try:
            char = C.Character.load(cid)
            char.validate()
        except (SettingError, ValueError) as exc:
            out.append({"id": cid, "settings_error": str(exc), "template": None, "rig": None, "map": {}, "versions": [], "roles": []})
            continue
        row = {"id": cid, "template": char.template, "rig": char.rig, "map": char.map, "follow": char.follow, "off": char.off,
               "view": paths.rel(paths.character_dir(cid) / "view" / f"v{char.rig}"), "note": char.note,
               "settings": char.resolve("soma"), "schema": schema(char.declared()), "uses": template_uses(char.steps())}
        vers = []
        for n in V.versions(cid):
            rec = V.load(cid, n)
            vers.append({"version": n, "step": rec["step"], "kind": rec["kind"], "input": rec["input"],
                         "accepted": rec["accepted"], "bone_hash": rec["bone_hash"], "when": rec["when"],
                         "note": rec.get("note", ""), "checks": rec.get("checks", {}),
                         "roles": sorted(rec["roles"])})
        row["versions"] = vers
        cur = next((v for v in vers if v["version"] == char.rig), None)
        row["bone_hash"] = cur["bone_hash"] if cur else None
        row["roles_hash"] = V.load(cid, char.rig)["roles_hash"] if cur else None
        row["roles"] = cur["roles"] if cur else []
        out.append(row)
    return out


def rig_steps() -> list:
    return [{"name": m.name, "doc": m.doc, "kind": m.kind, "lane": m.lane, "settings": schema(m.settings),
             "checks": {k: [list(r) for r in v] for k, v in m.checks.items()}} for m in RIG_STEPS.STEPS.values()]


class Jobs:
    def __init__(self):
        self.lock = threading.Lock()
        self.lanes = {"local": None, "pod": None}
        self.done: list[dict] = []
        self.n = 0

    def snapshot(self) -> dict:
        with self.lock:
            run = []
            for j in self.lanes.values():
                if j:
                    run.append({"label": j["label"], "lane": j["lane"], "lines": j["lines"][-60:]})
            return {"running": run, "done": [{"label": j["label"], "lane": j["lane"], "rc": j["rc"],
                                               "stopped": j["rc"] == 2,
                                               "lines": j["lines"][-40:]} for j in self.done[-20:]][::-1]}

    def start(self, lane: str, label: str, work) -> None:
        with self.lock:
            if self.lanes[lane]:
                raise RuntimeError(f"the {lane} lane is busy: {self.lanes[lane]['label']}")
            self.n += 1
            job = {"label": label, "lane": lane, "lines": [], "rc": None, "cancel": False, "proc": None}
            self.lanes[lane] = job

        def run():
            rc = 1
            commands.current.job = job
            try:
                work(job["lines"])
                rc = 0
            except commands.Stopped:
                job["lines"].append("STOPPED by the stop button")
                rc = 2
            except Exception as exc:
                job["lines"].append(str(exc))
                job["lines"].append(traceback.format_exc()[-1500:])
            with self.lock:
                job["rc"] = rc
                self.done.append(job)
                del self.done[:-20]
                self.lanes[lane] = None

        threading.Thread(target=run, daemon=True).start()

    def stop(self, lane: str | None = None) -> list[str]:
        with self.lock:
            jobs = [j for name, j in self.lanes.items() if j and (lane is None or name == lane)]
        for j in jobs:
            commands.kill(j)
        return [j["label"] for j in jobs]


JOBS = Jobs()


def _log(lines, text: str) -> None:
    for line in text.splitlines():
        lines.append(line)
        del lines[:-LOG_KEEP]


def _run(cmd, lines, env=None, cwd=None) -> str:
    """Streams into the job log; the stop button kills it (rigging/blocks/commands.py)."""
    return commands.run(cmd, lines, env=env, cwd=cwd, keep=LOG_KEEP)


def run_map(clip_id: str, character_id: str, lines: list) -> dict:
    """Bake one clip onto the character's current rig version. Returns the index entry."""
    clip = find_clip(clip_id)
    char = find_character(character_id)
    n = int(char.rig)
    rec = V.load(character_id, n)
    bvh = resolve_rel(clip["bvh"])
    if not bvh.is_file():
        raise FileNotFoundError(bvh)
    stage = library() / "stage" / character_id
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    shutil.copy(bvh, stage / f"{clip_id}.bvh")
    out = bake_dir(character_id, clip_id)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    py = str(bpy_python())
    cmd = one.command(py, "--character", character_id, "--version", n, "--source", clip_source(clip), stage, out)
    _run(cmd, lines, env={"ANIM_DATA_ROOT": str(data_root())}, cwd=str(REPO))
    checks = ["pose check: " + line.split("POSE_CHECK", 1)[1].strip() for line in lines if "POSE_CHECK" in line]
    view = paths.character_dir(character_id) / "view" / f"v{n}"
    view.mkdir(parents=True, exist_ok=True)
    _run(BA.split_command(py, out / "animated.blend", view), lines, cwd=str(REPO))
    glb = view / "clips" / f"{clip_id}.glb"
    if not glb.is_file():
        raise FileNotFoundError(f"no {glb.name} in {view / 'clips'}")
    lines.extend(checks)      # last, so the page's job log ends on it
    return {"glb": paths.rel(glb), "rig": n, "bone_hash": rec["bone_hash"], "roles_hash": rec["roles_hash"],
            "bake": paths.rel(out / "run.json")}


def run_map_many(clip_ids: list, character_id: str, lines: list) -> dict:
    """Bake many clips (rigging/bake/all.py) and index them."""
    find_character(character_id)
    clips = [find_clip(c) for c in clip_ids]
    return BA.run_map_many([(c["id"], resolve_rel(c["bvh"]), clip_source(c)) for c in clips], character_id,
                           library() / "stage" / f"{character_id}_batch",
                           lambda clip, entry: record_map(clip, character_id, entry), lines)


def run_map_pod(clip_ids: list, character_id: str, host: str, port: str, parallel: int, lines: list) -> dict:
    """map-all on a pod (rigging/bake/pod.py): many Blender processes in parallel there, results recorded here."""
    from tools.boss_sprite_pipeline.gpu_box.pod import MAIN_KEY, Pod
    from tools.boss_sprite_pipeline.rigging.bake import pod as PB
    char = find_character(character_id)
    n = int(char.rig)
    rec = V.load(character_id, n)
    clips = [find_clip(c) for c in clip_ids]
    sources_used = {clip_source(c) for c in clips}
    if len(sources_used) != 1:
        raise ValueError(f"one source per pod run, got {sorted(sources_used)}")
    view = paths.character_dir(character_id) / "view" / f"v{n}"
    need_base = not (view / "base.glb").is_file()
    work = library() / "pod_bake" / character_id
    if work.exists():
        shutil.rmtree(work)
    result = PB.run(Pod(host, port, MAIN_KEY), character_id, n, rec, [resolve_rel(c["bvh"]) for c in clips],
                    sources_used.pop(), parallel, need_base, work, lines)
    if need_base and (result / "part_0" / "view" / "base.glb").is_file():
        view.mkdir(parents=True, exist_ok=True)
        shutil.copy(result / "part_0" / "view" / "base.glb", view / "base.glb")
    out_all, fails = {}, []
    for part in sorted(result.glob("part_*")):
        run = read_json(part / "run.json", {})
        BA.record_batch(character_id, n, rec, run, part / "view" / "clips", list(run.get("clips", {})),
                        lambda clip, entry: record_map(clip, character_id, entry), lines, fails, out_all)
    for f in fails:
        lines.append("pose check FAIL " + f)
    lines.append(f"MAP_ALL_DONE {len(out_all)} of {len(clip_ids)} baked on the pod, pose check FAIL on {len(fails)}")
    lines.append("pod work done: stop the pod if nothing else is queued")
    return out_all


PREVIEW_LOCK = threading.Lock()


def preview_capture(cid: str, clip_id: str) -> Path:
    """The clip and the character's current rig, read in Blender once and kept (rigging/bake/capture.py)."""
    char, clip = find_character(cid), find_clip(clip_id)
    out = preview.cache(cid, int(char.rig), clip_id)
    with PREVIEW_LOCK:
        if not out.is_file():
            out.parent.mkdir(parents=True, exist_ok=True)
            part = out.with_name(out.stem + ".part.npz")
            lines = []
            cmd = [str(bpy_python()), "-m", capture.MODULE, "--character", cid, "--version", str(char.rig),
                   "--source", clip_source(clip), str(resolve_rel(clip["bvh"])), str(part)]
            try:
                _run(cmd, lines, env={"ANIM_DATA_ROOT": str(data_root())}, cwd=str(REPO))
            except RuntimeError as exc:
                raise RuntimeError("preview capture failed: " + " | ".join(lines[-6:])) from exc
            part.replace(out)
    return out


def record_map(clip_id: str, character_id: str, entry) -> None:
    rows = load_index()
    for row in rows:
        if row["id"] == clip_id:
            row.setdefault("maps", {})[character_id] = entry
            break
    save_index(rows)


def bake_report(clip_id: str, cid: str) -> dict:
    """The last bake of this clip on this character: pose check, proportions, rig version, staleness."""
    char = find_character(cid)
    run = read_json(bake_dir(cid, clip_id) / "run.json", None)
    if run is None:
        return {"baked": False}
    clip = new_names(next(iter(run.get("clips", {}).values()), {}))
    cur = V.load(cid, int(char.rig))
    rig = run.get("rig") or {}
    return {"baked": True, "rig": rig.get("version"), "current_rig": char.rig,
            "stale": rig.get("bone_hash") != cur["bone_hash"] or rig.get("roles_hash") != cur["roles_hash"],
            "older_rig": rig.get("version") != char.rig,
            **{k: clip.get(k) for k in CHECKS}, "proportions": clip.get("proportions"), "lengths": clip.get("lengths"),
            "settings": run.get("settings"), "template": run.get("template"), "off": run.get("off"), "bind_flags": run.get("bind_flags"), "when": run.get("when"),
            "bones": [p[2] for p in ((run.get("pairs") or {}).get("paired") or [])],
            "points": run.get("points"),
            "snapshots": snapshot_report(cid, clip_id)}


# Review page (/review): the takes of one move side by side, picked with one key. Sets: anim_library/review_sets.json
# (name, title, character, snapshot, bvh_dir, base, cells); labels go to tags.json (rigging/bake/tags.py), notes and
# pose picks to anim_library/review_notes.json.
TAKE = __import__("re").compile(r"^(.*)_(\d+)$")


# The weapon in his hand on the review page: the game's own files, read from the game repo's main branch every time
# main moves (Graphics/Meshes/weapons/<w>: the rigid shape in grip space; Graphics/Meshes/<body>/grips/<w>.json: the
# socket and closed fingers). The page places it as Code/mesh_pose.py hero_pose does: hand x socket x size.
GAME_REPO = Path(os.environ.get("GAME_REPO", r"C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Private"))
_GAME = {}


def game_file(rel: str) -> bytes:
    import subprocess
    sha = subprocess.run(["git", "-C", str(GAME_REPO), "rev-parse", "main"], capture_output=True, text=True,
                         check=True).stdout.strip()
    if (sha, rel) not in _GAME:
        _GAME[(sha, rel)] = subprocess.run(["git", "-C", str(GAME_REPO), "show", f"main:{rel}"], capture_output=True,
                                           check=True).stdout
    return _GAME[(sha, rel)]


def weapon_data(name: str, body: str) -> dict:
    import base64
    import io
    import numpy as np
    z = np.load(io.BytesIO(game_file(f"Graphics/Meshes/weapons/{name}/shape.npz")))
    b64 = lambda a, t: base64.b64encode(np.ascontiguousarray(a, dtype=t).tobytes()).decode()
    return {"grip": json.loads(game_file(f"Graphics/Meshes/{body}/grips/{name}.json")),
            "roles": json.loads(game_file(f"Graphics/Meshes/{body}/roles.json")),
            "pack": json.loads(game_file(f"Graphics/Meshes/weapons/{name}/pack.json")),
            "pos": b64(z["pos"], "<f4"), "nrm": b64(z["nrm"], "<f4"), "uv": b64(z["uv"], "<f4"),
            "idx": b64(z["indices"], "<u4")}


def review_sets() -> list[dict]:
    p = library() / "review_sets.json"
    return json.loads(p.read_text(encoding="utf-8"))["sets"] if p.is_file() else []


def review_notes() -> dict:
    p = library() / "review_notes.json"
    notes = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    return {"notes": {}, "poses": [], "redo": {}, "kept": [], **notes}


def review_set(name: str) -> dict:
    rs = next((r for r in review_sets() if r["name"] == name), None)
    if rs is None:
        raise KeyError(f"no review set {name}")
    prompts = {}
    for c in rs.get("cells", []):
        for cell in json.loads(resolve_rel(c).read_text(encoding="utf-8")):
            prompts[cell["name"]] = cell["prompt"]
            prompts.setdefault(cell["name"].removesuffix("_pin"), cell["prompt"])
    snap = snapshot_dir(rs["character"]) / rs["snapshot"]
    bvh_root = resolve_rel(rs["bvh_dir"])        # <clip>.bvh there, or one folder down (a pod run's runs/<cell>/)
    nested = {f.stem: f for f in bvh_root.glob("*/*.bvh")}
    groups = {}
    for d in sorted(x for x in snap.iterdir() if x.is_dir()):
        m = TAKE.match(d.name)
        g = m.group(1) if m else d.name
        groups.setdefault(g, []).append({
            "clip": d.name,
            "bvh": (bvh_root / f"{d.name}.bvh" if (bvh_root / f"{d.name}.bvh").is_file() else nested.get(d.name, bvh_root / f"{d.name}.bvh")).relative_to(generated()).as_posix(),
            "glb": (d / f"{d.name}.glb").relative_to(generated()).as_posix(),
            "labels": TAGS.get(d.name, None, None)["source"],
            "mapped": TAGS.get(d.name, rs["character"], rs["snapshot"])["mapped"] or []})
    notes = review_notes()
    return {**{k: rs[k] for k in ("name", "title", "character", "snapshot", "base")}, "weapon": rs.get("weapon"),
            "groups": [{"group": g, "prompt": prompts.get(g, ""), "takes": t, "note": notes["notes"].get(f"{name}/{g}", ""),
                        "redo": notes["redo"].get(f"{name}/{g}")}
                       for g, t in groups.items()],
            "poses": [p for p in notes["poses"] if p.get("set") == name], "kept": notes["kept"]}


def review_save_note(name: str, group: str, text: str = "", pose: dict | None = None, redo: bool | None = None,
                     keep: dict | None = None) -> dict:
    """redo: no take of this move is good enough; it is to be generated again with a new prompt (text = why).
    keep {clip, [move], [remove]}: a take kept (move "" = kept as potential, else for that move's roster), text = note."""
    notes = review_notes()
    if keep is not None:
        notes["kept"] = [k for k in notes["kept"] if not (k["set"] == name and k["clip"] == keep["clip"] and k["move"] == keep["move"])]
        if not keep.get("remove"):
            notes["kept"].append({"move": keep["move"], "set": name, "group": group, "clip": keep["clip"], "note": text.strip()})
    elif redo is not None:
        key = f"{name}/{group}"
        if redo:
            notes["redo"][key] = text.strip()
        else:
            notes["redo"].pop(key, None)
    elif pose:
        notes["poses"] = [p for p in notes["poses"] if not (p.get("set") == name and p.get("pose") == pose.get("pose"))]
        notes["poses"].append({**pose, "set": name, "group": group})
    else:
        key = f"{name}/{group}"
        if text.strip():
            notes["notes"][key] = text.strip()
        else:
            notes["notes"].pop(key, None)
    (library() / "review_notes.json").write_text(json.dumps(notes, indent=1), encoding="utf-8")
    return notes


def snapshot_dir(cid: str) -> Path:
    return paths.character_dir(cid) / "snapshots"


def snapshot_report(cid: str, clip_id: str) -> list[dict]:
    """Earlier bakes of this clip kept for side by side (PLAN_rig_library.md 6.0-6.2):
    characters/<id>/snapshots/<name>/<clip>/ holds <clip>.glb (the split clip, same base.glb) and
    bake/run.json; snapshots/<name>/character.json is the character file when it was taken."""
    out = []
    root = snapshot_dir(cid)
    if not root.is_dir():
        return out
    for d in sorted(root.iterdir()):
        glb = d / clip_id / f"{clip_id}.glb"
        if not glb.is_file():
            continue
        run = read_json(d / clip_id / "bake" / "run.json", {}) or {}
        s = {k: v.get("value") for k, v in (run.get("settings") or {}).items() if isinstance(v, dict)}
        out.append({"name": d.name, "glb": paths.rel(glb), "when": run.get("when"),
                    "settings": {k: s.get(k) for k in ("mode", "ik_body", "bind_axis") if k in s}
                    | ({"template": run["template"]} if run.get("template") else {})})
    return out


def snapshot(cid: str, name: str, clip_ids: list[str]) -> list[str]:
    """Copy the current bakes of these clips aside as snapshot `name` (refuses an existing clip in it)."""
    if not NAME.match(name):
        raise ValueError("bad snapshot name")
    char = find_character(cid)
    d = snapshot_dir(cid) / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "character.json").write_text(json.dumps(char.to_json(), indent=1), encoding="utf-8")
    done = []
    for c in clip_ids:
        src_glb = paths.character_dir(cid) / "view" / f"v{char.rig}" / "clips" / f"{c}.glb"
        if (d / c).exists():
            raise FileExistsError(d / c)
        if not src_glb.is_file() or not bake_dir(cid, c).is_dir():
            raise FileNotFoundError(f"no bake of {c} on {cid}")
        shutil.copytree(bake_dir(cid, c), d / c / "bake")
        shutil.copy(src_glb, d / c / f"{c}.glb")
        done.append(c)
    return done


def match_report(clip_id: str, cid: str) -> dict:
    clip = find_clip(clip_id)
    char = find_character(cid)
    rec = V.load(cid, int(char.rig))
    sk = BVH.read(resolve_rel(clip["bvh"]).read_text(encoding="utf-8", errors="replace"))
    src = clip_source(clip)
    got = match(sources.label(sk.names, src), rec["roles"], [b["name"] for b in rec["bones"]],
                static=sources.get(src).STATIC)
    return {"paired": len(got["roles"]), "roles": got["roles"], "missing": got["missing"],
            "missing_required": got["missing_required"], "static": got["static"],
            "unmapped": got["unmapped"][:24], "rig": char.rig, "source": src}


def execute_prompt(cell_path: Path, dest_dir: Path, host: str, port: str) -> None:
    """Copy one cell to the Kimodo pod, run serve_one.py --once, copy the BVH back.

    Tests replace this. The model name is inside the cell; serve_one.py defaults to RP-v1.
    """
    from tools.boss_sprite_pipeline.gpu_box.pod import MAIN_KEY, Pod
    pod = Pod(host, port, MAIN_KEY)
    name = cell_path.stem
    remote_in = f"/workspace/anim_in/{name}.json"
    pod.ssh("mkdir -p /workspace/anim_in /workspace/kimodo /workspace/runs")
    pod.put(PIPE / "kimodo" / "serve_one.py", "/workspace/kimodo/serve_one.py")
    pod.put(cell_path, remote_in)
    pod.ssh(f"python /workspace/kimodo/serve_one.py --once {remote_in}")
    dest_dir.mkdir(parents=True, exist_ok=True)
    pod.get(f"/workspace/runs/{name}/", dest_dir)


def run_prompt(body: dict, lines: list, host: str, port: str) -> str:
    name = str(body.get("name") or "").strip()
    prompt = str(body.get("prompt") or "").strip()
    duration = str(body.get("duration") or "1.0 2.5 1.0").strip()
    if not NAME.match(name):
        raise ValueError("name must be letters, digits, underscore")
    if not prompt:
        raise ValueError("prompt is empty")
    cell = {"name": name, "prompt": prompt, "duration": duration, "seed": int(body.get("seed") or 12345),
            "samples": 1, "model": "Kimodo-SOMA-RP-v1"}
    cell_path = library() / "cells" / f"{name}.json"
    write_json(cell_path, cell)
    dest = library() / "pull" / name
    if dest.exists():
        shutil.rmtree(dest)
    _log(lines, f"cell {cell_path}")
    execute_prompt(cell_path, dest, host, port)
    found = list(dest.rglob("*.bvh"))
    if not found:
        raise FileNotFoundError("the pod returned no bvh")
    kept = library() / "bvh" / f"{name}.bvh"
    kept.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(found[0], kept)
    rel = kept.relative_to(generated()).as_posix()
    rows = [r for r in load_index() if r["id"] != name]
    rows.append({"id": name, "bvh": rel, "source": "soma", "prompt": prompt, "model": cell["model"],
                 "duration": duration, "maps": {}})
    rows.sort(key=lambda r: r["id"])
    save_index(rows)
    _log(lines, f"CELL_DONE {name}")
    return rel


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: Path, ctype: str):
        if not path.is_file() or not inside(path):
            self.send_error(404)
            return
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return {}

    def do_GET(self):
        url = urlparse(self.path)
        q = parse_qs(url.query)
        arg = lambda k: q.get(k, [""])[0]
        try:
            if url.path in ("/", "/index.html"):
                data = WEB.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
                return
            if url.path == "/review":
                data = REVIEW_WEB.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
                return
            if url.path == "/api/review":
                name = arg("set")
                if not name:
                    return self._json({"sets": [{"name": r["name"], "title": r.get("title", r["name"])} for r in review_sets()]})
                return self._json(review_set(name))
            if url.path == "/api/state":
                return self._json({"clips": clips_state(), "characters": characters_state(),
                                   "steps": rig_steps(), "jobs": JOBS.snapshot(),
                                   "root": str(data_root())})
            if url.path == "/api/match":
                return self._json(match_report(arg("clip"), arg("character")))
            if url.path == "/api/bake":
                return self._json(bake_report(arg("clip"), arg("character")))
            if url.path == "/bvh":
                if arg("path"):
                    return self._file(resolve_rel(arg("path")), "application/octet-stream")
                clip = find_clip(arg("id"))
                return self._file(resolve_rel(clip["bvh"]), "application/octet-stream")
            if url.path in ("/api/weapon", "/weapon_albedo"):
                name, body = arg("name"), arg("body") or "barb"
                if not (name and NAME.match(name) and NAME.match(body)):
                    return self._json({"error": "bad weapon or body"}, 400)
                try:
                    if url.path == "/api/weapon":
                        return self._json(weapon_data(name, body))
                    data = game_file(f"Graphics/Meshes/weapons/{name}/albedo.png")
                except Exception as e:
                    return self._json({"error": f"{name}: {e}"}, 404)
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if url.path == "/glb":
                return self._file(resolve_rel(arg("path")), "model/gltf-binary")
            if url.path == "/api/tags":
                # review labels of one clip: its stick, and (character + version: live or a snapshot) that mapping
                clip, cid, ver = arg("clip"), arg("character") or None, arg("version") or None
                for x in (clip, cid, ver):
                    if x is not None and not NAME.match(x):
                        return self._json({"error": "bad clip, character or version"}, 400)
                return self._json(TAGS.get(clip, cid, ver))
            if url.path == "/api/moves":
                cid = arg("character")
                return self._json({"moves": TAGS.moves(), "status": list(TAGS.STATUS),
                                   "summary": TAGS.summary(cid) if cid and NAME.match(cid) else {}})
            if url.path == "/api/cross":
                # one mapping's penetration paint: the live bake, or ?snapshot=<name>; only when it was made from the
                # files there now (a rebake or another snapshot must not show an old result)
                cid, clip = arg("character"), arg("clip")
                snap = arg("snapshot") or None
                if snap is not None and not NAME.match(snap):
                    return self._json({"error": "bad snapshot"}, 400)
                find_character(cid)
                find_clip(clip)
                _base, _clip, path = PC.files(cid, clip, snap)
                if not path.is_file():
                    return self._json({"error": "no paint yet", "path": str(path)}, 404)
                data = json.loads(path.read_text(encoding="utf-8"))
                if not PC.is_current(data, cid, clip, snap):
                    return self._json({"error": "stale paint: the clip or the base changed since; build paint again",
                                       "stale": True, "path": str(path)}, 409)
                return self._json(data)
        except (KeyError, ValueError, FileNotFoundError, OSError) as exc:
            return self._json({"error": str(exc)}, 404)
        self.send_error(404)

    def do_POST(self):
        url = urlparse(self.path)
        body = self._body()
        try:
            if url.path == "/api/map":
                clip, cid = str(body.get("clip", "")), str(body.get("character", ""))
                if not NAME.match(clip) or not NAME.match(cid):
                    return self._json({"error": "bad clip or character"}, 400)
                find_clip(clip)
                find_character(cid)

                def work(lines, clip=clip, cid=cid):
                    entry = run_map(clip, cid, lines)
                    record_map(clip, cid, entry)
                    lines.append("MAP_DONE " + entry["glb"])

                JOBS.start("local", f"map {clip} → {cid}", work)
                return self._json({"started": True})

            if url.path == "/api/review_note":
                name, group = str(body.get("set") or ""), str(body.get("group") or "")
                if not NAME.match(name) or not NAME.match(group):
                    return self._json({"error": "bad set or group"}, 400)
                pose = body.get("pose")
                if pose is not None and not (isinstance(pose, dict) and NAME.match(str(pose.get("pose", "")))
                                             and NAME.match(str(pose.get("clip", ""))) and isinstance(pose.get("frame"), int)):
                    return self._json({"error": "pose needs pose, clip, frame"}, 400)
                redo = body.get("redo")
                if redo is not None and not isinstance(redo, bool):
                    return self._json({"error": "redo is true or false"}, 400)
                keep = body.get("keep")
                if keep is not None:
                    if not (isinstance(keep, dict) and NAME.match(str(keep.get("clip", "")))):
                        return self._json({"error": "keep needs clip"}, 400)
                    keep = {"clip": keep["clip"], "move": " ".join(str(keep.get("move") or "").split())[:80], "remove": bool(keep.get("remove"))}
                return self._json(review_save_note(name, group, str(body.get("text") or ""), pose, redo, keep))
            if url.path == "/api/tags":
                clip = str(body.get("clip") or "")
                cid, ver = body.get("character") or None, body.get("version") or None
                for x in (clip, cid, ver):
                    if x is not None and not NAME.match(str(x)):
                        return self._json({"error": "bad clip, character or version"}, 400)
                if (cid is None) != (ver is None):
                    return self._json({"error": "a mapping's labels need both character and version"}, 400)
                try:
                    return self._json(TAGS.set_labels(clip, [str(x) for x in body.get("labels") or []], cid, ver))
                except ValueError as exc:
                    return self._json({"error": str(exc)}, 400)
            if url.path == "/api/moves":
                try:
                    return self._json({"moves": TAGS.add_move(str(body.get("move") or ""))})
                except ValueError as exc:
                    return self._json({"error": str(exc)}, 400)
            if url.path == "/api/preview":
                clip, cid = str(body.get("clip", "")), str(body.get("character", ""))
                if not NAME.match(clip) or not NAME.match(cid):
                    return self._json({"error": "bad clip or character"}, 400)
                bones = preview.frame(cid, preview_capture(cid, clip), body.get("patch") or {}, int(body.get("frame") or 0))
                return self._json({"bones": bones})

            if url.path == "/api/paint_crossing":
                clip, cid = str(body.get("clip", "")), str(body.get("character", ""))
                snap = str(body.get("snapshot") or "")                    # "" = the live bake
                if not NAME.match(clip) or not NAME.match(cid) or (snap and not NAME.match(snap)):
                    return self._json({"error": "bad clip, character or snapshot"}, 400)
                find_clip(clip)
                find_character(cid)
                if not PC.files(cid, clip, snap or None)[1].is_file():
                    return self._json({"error": f"no clip glb for {snap or 'the live bake'}"}, 404)

                def work(lines, clip=clip, cid=cid, snap=snap):
                    py = str(bpy_python())
                    runner = paths.PIPE / "rigging" / "blender" / "runner.py"
                    out = library() / "stage" / f"paint_{cid}_{clip}_{snap or 'live'}.json"
                    out.parent.mkdir(parents=True, exist_ok=True)
                    _run([py, str(runner), "paint_crossing", cid, clip, snap or "-", str(out)], lines,
                         env={"ANIM_DATA_ROOT": str(data_root()), "ANIM_BPY": py}, cwd=str(REPO))
                    lines.append("PAINT_DONE " + str(out))

                JOBS.start("local", f"paint {clip} ({snap or 'live'}) → {cid}", work)
                return self._json({"started": True})
            if url.path == "/api/map_all_pod":
                cid = str(body.get("character") or "")
                find_character(cid)
                ids = [str(c) for c in (body.get("clips") or [])]
                host, port = str(body.get("host") or ""), str(body.get("port") or "")
                if not host or not port:
                    return self._json({"error": "set the pod host and port first"}, 400)
                if not ids or not all(NAME.match(c) for c in ids):
                    return self._json({"error": "no clips, or a bad clip name"}, 400)
                for c in ids:
                    find_clip(c)
                par = int(body.get("parallel") or 0)

                def work(lines, ids=ids, cid=cid, host=host, port=port, par=par):
                    run_map_pod(ids, cid, host, port, par, lines)

                JOBS.start("pod", f"map {len(ids)} clips → {cid} on pod", work)
                return self._json({"started": True, "clips": len(ids)})
            if url.path == "/api/stop":
                return self._json({"stopped": JOBS.stop(body.get("lane"))})
            if url.path == "/api/map_all":
                cid = str(body.get("character") or "")
                find_character(cid)
                ids = [str(c) for c in (body.get("clips") or [])]
                if not ids or not all(NAME.match(c) for c in ids):
                    return self._json({"error": "no clips, or a bad clip name"}, 400)
                for c in ids:
                    find_clip(c)

                def work(lines, ids=ids, cid=cid):
                    run_map_many(ids, cid, lines)

                JOBS.start("local", f"map {len(ids)} clips → {cid}", work)
                return self._json({"started": True, "clips": len(ids)})
            if url.path == "/api/character":
                cid = str(body.get("character") or "")
                find_character(cid)
                char = C.Character.load(cid).set_map(body.get("patch") or {})
                clip = body.get("clip")
                if clip:
                    if not NAME.match(str(clip)):
                        return self._json({"error": "bad clip"}, 400)

                    def work(lines, clip=clip, cid=cid):
                        entry = run_map(clip, cid, lines)
                        record_map(clip, cid, entry)
                        lines.append("MAP_DONE " + entry["glb"])

                    JOBS.start("local", f"rebake {clip} → {cid}", work)
                return self._json({"map": char.map, "rebake": bool(clip)})
            if url.path == "/api/rig/run":
                cid, name = str(body.get("character") or ""), str(body.get("step") or "")
                char = find_character(cid)
                step = RIG_STEPS.get(name)
                inp = int(body.get("input") or char.rig)
                V.load(cid, inp)

                def work(lines, cid=cid, name=name, inp=inp, settings=body.get("settings") or {}):
                    run_step(cid, name, settings, inp, lines)

                JOBS.start(step.lane, f"rig {name} on {cid} v{inp}", work)
                return self._json({"started": True})
            if url.path == "/api/rig/use":
                cid = str(body.get("character") or "")
                find_character(cid)
                char = C.Character.load(cid).set_rig(int(body.get("version")))
                return self._json({"rig": char.rig})
            if url.path == "/api/prompt":
                host = str(body.get("host") or "")
                port = str(body.get("port") or "")
                if not host or not port:
                    return self._json({"error": "set the pod host and port first"}, 400)

                def work(lines, body=body, host=host, port=port):
                    run_prompt(body, lines, host, port)

                JOBS.start("pod", f"prompt {body.get('name')}", work)
                return self._json({"started": True})
        except RuntimeError as exc:
            return self._json({"error": str(exc)}, 400)
        except (KeyError, ValueError) as exc:
            return self._json({"error": str(exc)}, 400)
        self.send_error(404)


def make_server(port: int) -> ThreadingHTTPServer:
    ensure_library()
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Animation suite on 127.0.0.1")
    ap.add_argument("--port", type=int, default=8768)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args(argv)
    srv = make_server(args.port)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"anim suite  {url}   data {data_root()}", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
