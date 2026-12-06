"""Clips onto a character through Kinematic Refinement (sources/kinref; NOTES_retarget_options.md option 8): one command.
Runs in the repo's folder under sprite_venv; Blender work runs in .venv-bpy processes.

    python -m tools.boss_sprite_pipeline.rigging.bake.kinref --character <id> [--stage kin|geo] [--pod "<RunPod ssh line>"]
                     [--snapshot <name>] [--off <use,use>] [--set <setting>=<value>] <bvh_dir> <out_dir>

1. Target files for its rig version (blender/kinref_target, through the runner) when the version has none.
2. Inputs in <out_dir>/in: the clips on the Kimodo skin (sources/kinref.source_skin; check per clip), their BVHs, the
   target's, pairs.txt; geo also both meshes (the target sized to the source's height: its model works at human size).
3. --pod: pod/kinref/ to the pod, setup.sh (once per pod), the stage on every pair, results pulled to
   <out_dir>/results/<clip>.bvh. No --pod: <out_dir>/results must hold them already (a rebake).
4. bake/one.py --template human_kinref --from <out_dir>/results -> <out_dir>/animated.blend, run.json.
5. --snapshot: each clip to characters/<id>/snapshots/<name>/<clip>/ (<clip>.glb, bake/run.json), for the page's
   "compare with" (an existing clip there is refused).
Measured 2026-12-03 on an A40: 66 clips, kin 28 s, geo 209 s (model only).
"""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import numpy as np

from ..blocks import paths
from ..blocks.settings import Setting, defaults
from ..map import character as C
from ..rig import version as V
from ..sources import kinref
from . import one
from .pod import _call, _follow

SETTINGS = [Setting("stage", "choice", "kin: skeleton only; geo: also keeps limbs out of the body (lowers kicks more)",
                    default="kin", choices=("kin", "geo"))]
S = defaults(SETTINGS)
TEMPLATE = "human_kinref"
RUNNER = Path(__file__).resolve().parents[1] / "blender" / "runner.py"
POD_FILES = Path(__file__).resolve().parents[1] / "pod" / "kinref"
W = "/workspace/kinref"                                   # setup.sh installs here
K = "/workspace/kr"                                       # this run: in/, out/, logs/
PY = f"{W}/kinematic-refinement/.venv/bin/python"
SOURCE_MESH, TARGET_MESH = "source_mesh.npz", "target_geo.npz"


def log(*a):
    print("[kinref]", *a, flush=True)


def ensure_target(cid: str, n: int) -> Path:
    d = V.vdir(cid, n) / kinref.FOLDER
    if not (d / kinref.TARGET).is_file():
        log("target files for", cid, f"v{n}")
        subprocess.run([str(paths.bpy_python()), str(RUNNER), "kinref_target", cid, str(d.parent / "kinref_target.json")],
                       check=True, cwd=str(paths.REPO))
        (d.parent / "kinref_target.json").replace(d / "made.json")
    return d


def inputs(bvhs: list[Path], target: Path, stage: str, out: Path) -> list[str]:
    """Write the pod's inputs to `out`; returns the clip ids."""
    out.mkdir(parents=True, exist_ok=True)
    clips = {b.stem: b.read_text(encoding="utf-8", errors="replace") for b in bvhs}
    z, checks = kinref.source_skin(clips)
    for c, chk in checks.items():
        log("SOURCE", c, chk)
    t = dict(np.load(target / kinref.TARGET))
    dt = float(z[f"frame_time__{bvhs[0].stem}"])
    if stage == "geo":
        t = kinref.scaled(t, z)
        np.savez(out / SOURCE_MESH, **{k: v for k, v in z.items() if "__" not in k})
        np.savez(out / TARGET_MESH, **t)
    (out / "target.bvh").write_text(kinref.write_bvh(t, frame_time=dt), encoding="utf-8", newline="\n")
    meshes = f",{K}/in/m_source.npz,{K}/in/m_target.npz" if stage == "geo" else ""
    lines = []
    for c in clips:
        (out / f"src_{c}.bvh").write_text(kinref.write_bvh(z, c), encoding="utf-8", newline="\n")
        lines.append(f"{K}/in/src_{c}.bvh,{K}/in/target.bvh,{c}{meshes}")
    (out / "pairs.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return list(clips)


def on_pod(pod, stage: str, inp: Path, results: Path, first: str, lines: list) -> None:
    """Install (once per pod), upload, run the stage, pull the results."""
    _call(pod.ssh, f"mkdir -p {K}/logs")
    _call(pod.ssh, f"cat > {K}/setup.sh", stdin=(POD_FILES / "setup.sh").read_bytes().replace(b"\r\n", b"\n"))
    _call(pod.run_detached, f"bash {K}/setup.sh", f"{K}/logs/setup.log")
    _follow(pod, f"{K}/logs/setup.log", "KINREF_READY", (), lines)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for f in inp.iterdir():
            tar.add(f, arcname=f.name)
        for f in POD_FILES.glob("*.py"):
            tar.add(f, arcname=f.name)
    (inp.parent / "in.tgz").write_bytes(buf.getvalue())
    _call(pod.ssh, f"rm -rf {K}/in {K}/out && mkdir -p {K}/in {K}/out")
    _call(pod.put, inp.parent / "in.tgz", f"{K}/in.tgz")
    _call(pod.ssh, f"tar xzf {K}/in.tgz -C {K}/in && rm {K}/in.tgz")
    src = f"cd {W}/kinematic-refinement/src && cp {K}/in/*.py . && "
    if stage == "geo":
        run = (src + f"{PY} kinref_mesh.py {K}/in/{SOURCE_MESH} {K}/in/src_{first}.bvh {K}/in/m_source.npz && "
               f"{PY} kinref_mesh.py {K}/in/{TARGET_MESH} {K}/in/target.bvh {K}/in/m_target.npz && "
               f"KINREF_PAIRS=@{K}/in/pairs.txt xvfb-run -a {PY} run_kinref_geo.py {K}/out")
    else:
        run = src + f"KINREF_PAIRS=@{K}/in/pairs.txt xvfb-run -a {PY} run_kinref.py {K}/out kin"
    _call(pod.run_detached, run, f"{K}/logs/run.log")
    text = _follow(pod, f"{K}/logs/run.log", "\nDONE ", (), lines, kill="pkill -f run_kinref")  # the line, not
    # their model load's "... last_model.pt  DONE"
    failed = [x for x in text.splitlines() if x.startswith("FAILED")]
    if failed:
        log(len(failed), "clips failed on the pod:", *failed)
    _call(pod.ssh, f"cd {K}/out && tar czf {K}/out.tgz .")
    _call(pod.get, f"{K}/out.tgz", inp.parent)
    with tarfile.open(inp.parent / "out.tgz") as tar:
        tar.extractall(results, filter="data")


def snapshot(cid: str, name: str, out: Path, ids: list[str]) -> None:
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    d = paths.character_dir(cid) / "snapshots" / name
    have = [c for c in ids if (d / c).exists()]
    if have:
        raise FileExistsError(f"snapshot {name} already has {have}")
    subprocess.run([str(paths.bpy_python()), str(RUNNER), "export_split", str(out / "animated.blend"), "1", str(out / "view")],
                   check=True, cwd=str(paths.REPO))
    d.mkdir(parents=True, exist_ok=True)
    (d / "character.json").write_text(json.dumps(C.Character.load(cid).to_json(), indent=1), encoding="utf-8")
    for c in ids:
        if c not in run["clips"]:
            continue
        (d / c / "bake").mkdir(parents=True)
        shutil.copy(out / "view" / "clips" / f"{c}.glb", d / c / f"{c}.glb")
        (d / c / "bake" / "run.json").write_text(json.dumps({**run, "clips": {c: run["clips"][c]}}, indent=1),
                                                 encoding="utf-8")
    log("SNAPSHOT", d, len(ids), "clips")


def _opt(argv, flag, default=None):
    if flag in argv:
        i = argv.index(flag)
        v = argv[i + 1]
        del argv[i:i + 2]
        return v
    return default


def main(argv):
    argv = list(argv)
    cid, line, name, off, value = (_opt(argv, k) for k in ("--character", "--pod", "--snapshot", "--off", "--set"))
    stage = _opt(argv, "--stage", S["stage"])
    if not cid or len(argv) != 2 or stage not in ("kin", "geo"):
        raise SystemExit(__doc__)
    bvh_dir, out = Path(argv[0]).resolve(), Path(argv[1]).resolve()
    bvhs = sorted(bvh_dir.glob("*.bvh"))
    if not bvhs:
        raise SystemExit(f"no .bvh in {bvh_dir}")
    n = int(C.Character.load(cid).rig)
    target = ensure_target(cid, n)
    results = out / "results"
    if line:
        from tools.boss_sprite_pipeline.gpu_box.pod import MAIN_KEY, Pod, address
        ids = inputs(bvhs, target, stage, out / "in")
        lines = []
        on_pod(Pod(*address(line, MAIN_KEY), MAIN_KEY), stage, out / "in", results, ids[0], lines)
        log(*lines[-3:])
    elif not results.is_dir():
        raise SystemExit(f"no {results}: give --pod")
    ids = [b.stem for b in bvhs]
    log("baking", len(ids), "clips onto", cid, "from", results)
    extra = (["--off", off] if off else []) + (["--set", value] if value else [])
    subprocess.run(one.command(paths.bpy_python(), "--character", cid, "--template", TEMPLATE, "--from", results, *extra,
                               bvh_dir, out), check=True, cwd=str(paths.REPO), env=dict(os.environ, SKIP_GLB="1"))
    if name:
        snapshot(cid, name, out, ids)
    log("DONE", out)


if __name__ == "__main__":
    main(sys.argv[1:])
