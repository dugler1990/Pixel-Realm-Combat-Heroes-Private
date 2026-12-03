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
from ..map.checks import bend, crossing, jolt, loop, slide
from ..rig import version as V
from ..sources import bvh
from . import one
from .compare import new_names

SETTINGS = [Setting("chunk", "int", "clips per Blender run: a stop keeps every finished chunk", default=20, min=1)]

VERSION = 3          # source crossing method=tubes|mesh + bend/jolt/slide/loop on the clip alone

def _mesh_via_bpy(text: str, source: str, settings: dict) -> list:
    """Page runs under sprite_venv; mesh needs Boss .venv-bpy. One clip per process."""
    import os
    import subprocess
    import tempfile
    py = paths.bpy_python()
    env = os.environ.copy()
    env["ANIM_DATA_ROOT"] = str(paths.data_root())
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    with tempfile.TemporaryDirectory() as td:
        bvh_path = Path(td) / "clip.bvh"
        out_path = Path(td) / "out.json"
        bvh_path.write_text(text, encoding="utf-8")
        code = (
            "import json,sys\n"
            "from tools.boss_sprite_pipeline.rigging.blocks.settings import defaults\n"
            "from tools.boss_sprite_pipeline.rigging.map.checks import crossing\n"
            "from tools.boss_sprite_pipeline.rigging.body.types import HUMAN\n"
            "s=defaults(crossing.SETTINGS); s.update(json.loads(sys.argv[2])); s[\"method\"]=\"mesh\"\n"
            "text=open(sys.argv[1],encoding=\"utf-8\").read()\n"
            "probs=[p for p in crossing.own({}, HUMAN, s, text=text) "
            "if p.get(\"frames\") or str(p.get(\"what\",\"\")).startswith(\"missing\")]\n"
            "json.dump(probs, open(sys.argv[3],\"w\"))\n"
        )
        cmd = [str(py), "-c", code, str(bvh_path), json.dumps({k: settings[k] for k in ("margin", "mesh_cm", "frames")}), str(out_path)]
        subprocess.check_call(cmd, cwd=str(paths.REPO), env=env)
        return json.loads(out_path.read_text(encoding="utf-8"))



def source_points(text: str, source: str = "soma") -> tuple[dict, list, float | None]:
    """(points {part: (n,3)}, frame numbers 1..n, dt seconds or None)."""
    clip = bvh.read(text)
    pos = bvh.positions(clip)
    points = {p: pos[j] for j, p in sources.label(clip.names, source).items()}
    points.update({end: pos[j] for end, j in getattr(sources.get(source), "ENDS", {}).items() if j in pos})
    n = next(iter(points.values())).shape[0] if points else 0
    frames = list(range(1, n + 1))
    return points, frames, clip.frame_time


def source_problems(text: str, source: str = "soma", settings: dict | None = None) -> list:
    """The clip's own motion before mapping: crossing (tubes or mesh) + bend past limits.
    jolt/slide/loop run when dt is known (no absolute limits yet → they do not mark).
    Empty = possible. Mark only (does not block map-all). method=mesh needs bpy."""
    s = settings or defaults(crossing.SETTINGS)
    points, frames, dt = source_points(text, source)
    if not points:
        return [{"what": "no joints", "frames": [], "span": "-"}]
    if s["method"] == "mesh":
        try:
            import bpy  # noqa: F401
            out = [p for p in crossing.own(points, HUMAN, s, text=text)
                   if p.get("frames") or str(p.get("what", "")).startswith("missing")]
        except ImportError:
            out = _mesh_via_bpy(text, source, s)
    else:
        out = [p for p in crossing.own(points, HUMAN, s, text=text)
               if p.get("frames") or str(p.get("what", "")).startswith("missing")]

    # bend/jolt/slide/loop run on the source; they do not mark yet (stick often past the human
    # joint table; no absolute jolt/slide/loop limits declared for source-alone)
    bend.measure(points, frames, HUMAN)
    if dt:
        jolt.measure(points, frames, dt)
        slide.measure(points, frames, dt, HUMAN)
        loop.measure(points, HUMAN)
    return out


def check_all(clips: list, cache: Path) -> dict:
    """{clip id: problems} of [(clip id, bvh path, source)], remembered in the cache json by file size,
    time, limits and this file's VERSION; only new or changed files are read. A missing or unreadable BVH is left out.
    mesh method: a clip whose file changed since its check keeps its old result, listed first with a STALE line (the
    page only reads the cache; rebuild with bake/seed_source_mesh)."""
    try:
        old = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    new, out, stale = {}, {}, set()
    cross_s = defaults(crossing.SETTINGS)
    for cid, path, source in clips:
        try:
            st = Path(path).stat()
            key = [VERSION, cross_s["method"], cross_s["margin"], cross_s["mesh_cm"], cross_s["frames"],
                   st.st_size, int(st.st_mtime)]
            hit = old.get(cid)
            if hit and hit["key"] == key:
                new[cid] = hit
            elif cross_s["method"] == "mesh":
                # mesh is slow (bpy); page uses cache only. Rebuild: soma_body / seed script.
                if hit and hit["key"][:5] == key[:5]:
                    new[cid] = hit  # same settings, the file changed: old result kept, marked stale below
                    stale.add(cid)
                else:
                    continue
            else:
                new[cid] = {"key": key, "problems": source_problems(Path(path).read_text(), source, cross_s)}
        except (OSError, ValueError, KeyError, IndexError):
            continue
        out[cid] = new[cid]["problems"]
        if cid in stale:
            out[cid] = [{"what": "STALE: the clip file changed after this check; rebuild (bake/seed_source_mesh)",
                         "frames": [], "span": "-", "stale": True}] + out[cid]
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
