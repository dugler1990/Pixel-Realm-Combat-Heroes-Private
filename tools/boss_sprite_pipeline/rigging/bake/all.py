"""Every clip: bake many onto a character, and the check of each clip's own motion, remembered by file."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from .. import sources
from ..blocks import commands, paths
from ..blocks.settings import Setting, defaults
from ..body.types import HUMAN
from ..map.character import Character
from ..map.checks import crossing
from ..rig import version as V
from ..sources import bvh
from . import one
from .compare import new_names

SETTINGS = [Setting("chunk", "int", "clips per Blender run: a stop keeps every finished chunk", default=20, min=1)]

VERSION = 1


def source_problems(text: str, source: str = "soma") -> list:
    """A BVH's own crossings (map/checks/crossing.own); empty = possible."""
    clip = bvh.read(text)
    pos = bvh.positions(clip)
    points = {p: pos[j] for j, p in sources.label(clip.names, source).items()}
    points.update({end: pos[j] for end, j in getattr(sources.get(source), "ENDS", {}).items() if j in pos})
    return crossing.own(points, HUMAN)


def check_all(clips: list, cache: Path) -> dict:
    """{clip id: problems} of [(clip id, bvh path, source)], remembered in the cache json by file size,
    time, limits and this file's VERSION; only new or changed files are read. A missing or unreadable BVH is left out."""
    try:
        old = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    new, out = {}, {}
    limits = [crossing.LIMITS[k].value for k in ("own_top", "own_trunk")]
    for cid, path, source in clips:
        try:
            st = Path(path).stat()
            key = [VERSION, *limits, st.st_size, int(st.st_mtime)]
            hit = old.get(cid)
            new[cid] = hit if hit and hit["key"] == key else {"key": key, "problems": source_problems(Path(path).read_text(), source)}
        except (OSError, ValueError, KeyError, IndexError):
            continue
        out[cid] = new[cid]["problems"]
    if new != old:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(new), encoding="utf-8")
    return out


def bake_dir(cid: str, clip_id: str) -> Path:
    return paths.character_dir(cid) / "bakes" / clip_id


def split_command(py, blend: Path, view: Path) -> list:
    """The command that splits a bake for the page: the mesh only when the view has none yet."""
    runner = Path(__file__).resolve().parents[1] / "blender" / "runner.py"
    return [str(py), str(runner), "export_split", str(blend), "1" if (view / "base.glb").is_file() else "0", str(view)]


def run_map_many(clips: list, cid: str, stage: Path, record, lines: list) -> dict:
    """Bake many clips, a chunk per Blender run and export. clips: [(id, bvh path, source)]. record(clip id, entry) after each. Writes
    each clip's own run.json. Returns {clip id: entry}. animated.glb (68 MB) is skipped: the page plays the split clips."""
    n = int(Character.load(cid).rig)
    rec = V.load(cid, n)
    by_source: dict = {}
    for c in clips:
        by_source.setdefault(c[2], []).append(c)
    size = defaults(SETTINGS)["chunk"]
    chunks = [(src, group[i:i + size]) for src, group in by_source.items() for i in range(0, len(group), size)]
    out_all, fails = {}, []
    py = paths.bpy_python()
    view = paths.character_dir(cid) / "view" / f"v{n}"
    view.mkdir(parents=True, exist_ok=True)
    env = {"ANIM_DATA_ROOT": str(paths.data_root()), "SKIP_GLB": "1"}
    for k, (src, group) in enumerate(chunks, 1):
        commands.check()
        lines.append(f"chunk {k}/{len(chunks)}")
        if stage.exists():
            shutil.rmtree(stage)
        stage.mkdir(parents=True)
        for clip_id, path, _ in group:
            shutil.copy(path, stage / f"{clip_id}.bvh")
        out = bake_dir(cid, "_batch")
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        lines.append(f"baking {len(group)} clips onto {cid} v{n} ({src})")
        commands.run(one.command(py, "--character", cid, "--version", n, "--source", src, stage, out), lines, env=env, cwd=str(paths.REPO))
        commands.run(split_command(py, out / "animated.blend", view), lines, cwd=str(paths.REPO))
        run = json.loads((out / "run.json").read_text(encoding="utf-8"))
        record_batch(cid, n, rec, run, view / "clips", [c[0] for c in group], record, lines, fails, out_all)
        shutil.rmtree(out, ignore_errors=True)
    lines.extend("pose check FAIL " + f for f in fails)
    lines.append(f"MAP_ALL_DONE {len(out_all)} of {len(clips)} baked, pose check FAIL on {len(fails)}")
    return out_all


def record_batch(cid: str, n: int, rec: dict, run: dict, clips_dir: Path, ids: list, record, lines: list, fails: list,
                 out_all: dict) -> None:
    """One batch run.json -> each clip's own run.json + entry. Clip glbs found elsewhere (a pod's result) are copied into
    view/v<N>/clips. The rig block names this character's version."""
    view_clips = paths.character_dir(cid) / "view" / f"v{n}" / "clips"
    view_clips.mkdir(parents=True, exist_ok=True)
    rig = {"character": cid, "version": n, "bone_hash": rec["bone_hash"], "roles_hash": rec["roles_hash"]}
    got = run.get("rig") or {}
    if got.get("bone_hash") and got["bone_hash"] != rec["bone_hash"]:
        lines.append(f"WARNING bake rig hash {got['bone_hash']} is not v{n}'s {rec['bone_hash']}")
    for clip_id in ids:
        src = Path(clips_dir) / f"{clip_id}.glb"
        if clip_id not in run.get("clips", {}) or not src.is_file():
            lines.append(f"MISSING {clip_id}")
            continue
        glb = view_clips / f"{clip_id}.glb"
        if src.resolve() != glb.resolve():
            shutil.copy(src, glb)
        own = bake_dir(cid, clip_id) / "run.json"
        own.parent.mkdir(parents=True, exist_ok=True)
        own.write_text(json.dumps(dict(run, rig=rig, clips={clip_id: run["clips"][clip_id]}), indent=1), encoding="utf-8")
        entry = {"glb": paths.rel(glb), "rig": n, "bone_hash": rec["bone_hash"], "roles_hash": rec["roles_hash"], "bake": paths.rel(own)}
        record(clip_id, entry)
        out_all[clip_id] = entry
        pc = new_names(run["clips"][clip_id]).get("pose") or {}
        if pc.get("fail"):
            fails.append(f"{clip_id}: {pc['worst']['bone']} {pc['worst']['deg']}")
