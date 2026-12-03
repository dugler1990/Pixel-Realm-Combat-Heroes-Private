"""Bake many clips on a pod: pack code + job, set up bpy once, bake there in parallel, pull results.

    -m tools.boss_sprite_pipeline.rigging.bake.pod <job_dir> <out_dir> <bpy_python> <parallel> <pair_id> <source> <need_base 0|1>

The command line is the pod's side (or a local test of it). <job_dir>: rig.glb, roles.json, character.json, body.json (the rig
version's), bvh/*.bvh. It splits the clips round-robin into <parallel> parts, each one bake (SKIP_GLB) and one export_split;
part 0 also writes base.glb when need_base is 1. Writes <out_dir>/part_<i>/run.json and view/clips/*.glb; prints POD_BAKE_DONE last.

The bake is CPU work (Blender's Python + numpy), not GPU: a CPU pod with many cores is the right box.
Measured here 2026-11-21: ~7 s per clip on this 4-core laptop (25 clips onto anun1).

Remote layout: /workspace/rb/{venv, repo, job, out, logs}. The venv (Python 3.11, bpy 4.5, numpy 1.26.4,
the same as the local .venv-bpy) survives between runs on the same pod.
"""
from __future__ import annotations

import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

from ..blocks import commands, paths
from ..blocks.settings import Setting, defaults
from ..map import character as C
from . import one

R = "/workspace/rb"
SETUP = f"""set -e
mkdir -p {R}/logs
if ! {R}/venv/bin/python -c "import bpy, numpy" 2>/dev/null; then
  (apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq libxrender1 libxi6 libxkbcommon0 \\
     libsm6 libgl1 libegl1 libxxf86vm1 libxfixes3 libxrandr2 >/dev/null) || echo "apt skipped"
  python3 -m pip install -q uv
  python3 -m uv venv --python 3.11 {R}/venv
  python3 -m uv pip install --python {R}/venv/bin/python "bpy==4.5.*" "numpy==1.26.4"
fi
{R}/venv/bin/python -c "import bpy; print('BPY_OK', bpy.app.version_string)"
"""
RUNNER = str(Path(__file__).resolve().parents[1] / "blender" / "runner.py")
MODULE = "tools.boss_sprite_pipeline.rigging.bake.pod"
CODE = ["tools/boss_sprite_pipeline/__init__.py"]
SETTINGS = [
    Setting("cores_per_bake", "int", "cores one Blender process gets", default=2, min=1),
    Setting("gb_per_bake", "int", "memory one Blender process gets", default=2, min=1, unit="GB"),
    Setting("gb_unknown", "int", "free memory when the pod does not say", default=8, min=1, unit="GB"),
    Setting("poll", "float", "seconds between looks at the pod's log", default=10.0, min=1e-9, unit="s"),
]
S = defaults(SETTINGS)


def pack_code() -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for rel in CODE:
            tar.add(paths.REPO / rel, arcname=rel)
        for f in (paths.PIPE / "rigging").rglob("*"):
            if f.suffix not in (".py", ".json"):
                continue
            tar.add(f, arcname=f.relative_to(paths.REPO).as_posix())
    return buf.getvalue()


def pack_job(rig_glb: str, roles: dict, char: dict, body: dict, bvhs: list[Path]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        tar.add(rig_glb, arcname="rig.glb")
        for name, obj in (("roles.json", roles), ("character.json", char), ("body.json", body)):
            data = json.dumps(obj).encode()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for b in bvhs:
            tar.add(b, arcname=f"bvh/{b.name}")
    return buf.getvalue()


class PodError(RuntimeError):
    pass


def _call(fn, *a, **k):
    """gpu_box.pod exits the process on an ssh failure; inside a page job that must be an exception."""
    try:
        return fn(*a, **k)
    except SystemExit as e:
        raise PodError(str(e)) from None


def _follow(pod, log: str, ok: str, bad: tuple, lines: list, kill: str = "") -> str:
    seen = 0
    while True:
        if commands.stopped():
            if kill:
                _call(pod.ssh, kill, check=False)
            commands.check()
        text = _call(pod.ssh, f"cat {log} 2>/dev/null || true", check=False)
        new = text.splitlines()[seen:]
        seen += len(new)
        for line in new:
            lines.append("pod | " + line)
        del lines[:-commands.KEEP]
        if ok in text:
            return text
        hit = [b for b in bad if b in text] + (["the run ended"] if "RUN_EXIT" in text else [])
        if hit:
            raise PodError(f"{log}: {hit}")
        time.sleep(S["poll"])


def _put_bytes(pod, data: bytes, remote: str, tmp: Path) -> None:
    tmp.write_bytes(data)
    _call(pod.put, tmp, remote)


def run(pod, cid: str, n: int, rec: dict, bvhs: list[Path], source: str, parallel: int, need_base: bool,
        work: Path, lines: list) -> Path:
    """Returns the local folder holding part_<i>/run.json and part_<i>/view/clips/*.glb (+ part_0/view/base.glb)."""
    work.mkdir(parents=True, exist_ok=True)
    lines.append(f"pod {pod.host}:{pod.port}: setting up bpy (first time on a pod: several minutes)")
    _call(pod.ssh, f"mkdir -p {R}/logs")
    _call(pod.ssh, f"cat > {R}/setup.sh", stdin=SETUP.encode())
    _call(pod.run_detached, f"bash {R}/setup.sh", f"{R}/logs/setup.log")
    _follow(pod, f"{R}/logs/setup.log", "BPY_OK", (), lines)
    lines.append(f"uploading code and {len(bvhs)} clips + rig")
    _put_bytes(pod, pack_code(), f"{R}/code.tgz", work / "code.tgz")
    char = C.Character.load(cid).to_json()
    _put_bytes(pod, pack_job(rec["glb_path"], rec["roles"], char, rec["body"], bvhs), f"{R}/job.tgz", work / "job.tgz")
    _call(pod.ssh, f"rm -rf {R}/repo {R}/job {R}/out && mkdir -p {R}/repo {R}/job {R}/out && "
                   f"tar xzf {R}/code.tgz -C {R}/repo && tar xzf {R}/job.tgz -C {R}/job")
    if parallel <= 0:
        info = _call(pod.ssh, "nproc; free -g | awk '/Mem:/{print $7}'", check=False).split()
        cores, mem = int(info[0]), int(info[1]) if len(info) > 1 else S["gb_unknown"]
        parallel = max(1, min(cores // S["cores_per_bake"], mem // S["gb_per_bake"], len(bvhs)))
    lines.append(f"baking {len(bvhs)} clips in {parallel} parallel Blender processes")
    cmd = f"cd {R}/repo && " + " ".join(shlex.quote(x) for x in (f"{R}/venv/bin/python", "-m", MODULE, f"{R}/job", f"{R}/out", f"{R}/venv/bin/python",
                                             str(parallel), cid, source, "1" if need_base else "0"))
    _call(pod.run_detached, cmd, f"{R}/logs/bake.log")
    _follow(pod, f"{R}/logs/bake.log", "POD_BAKE_DONE", ("POD_BAKE_FAILED",), lines,
            kill="pkill -f bake.one; pkill -f export_split; pkill -f bake.pod")
    _call(pod.ssh, f"cd {R}/out && tar czf {R}/result.tgz part_*/run.json part_*/view")
    _call(pod.get, f"{R}/result.tgz", work)
    with tarfile.open(work / "result.tgz") as tar:
        tar.extractall(work / "result", filter="data")
    return work / "result"


def main(argv):
    job, out, py, parallel, pair_id, source, need_base = argv
    parallel, need_base = max(1, int(parallel)), need_base == "1"
    bvhs = sorted(f for f in os.listdir(os.path.join(job, "bvh")) if f.endswith(".bvh"))
    parts = [bvhs[i::parallel] for i in range(parallel)]
    parts = [p for p in parts if p]
    print(f"POD_BAKE {len(bvhs)} clips in {len(parts)} parallel parts", flush=True)
    procs = []
    t0 = time.time()
    for i, files in enumerate(parts):
        d = os.path.join(out, f"part_{i}")
        stage = os.path.join(d, "bvh")
        os.makedirs(stage, exist_ok=True)
        for f in files:
            shutil.copy(os.path.join(job, "bvh", f), stage)
        bake = one.command(py, "--rig", os.path.join(job, "rig.glb"), "--roles", os.path.join(job, "roles.json"),
                           "--char", os.path.join(job, "character.json"), "--body", os.path.join(job, "body.json"),
                           "--source", source, "--pair-id", pair_id, stage, d)
        split = [py, RUNNER, "export_split", os.path.join(d, "animated.blend"), "0" if i == 0 and need_base else "1",
                 os.path.join(d, "view")]
        log = open(os.path.join(d, "log.txt"), "w")
        env = dict(os.environ, SKIP_GLB="1")
        cmd = " && ".join(subprocess.list2cmdline(c) if os.name == "nt" else " ".join(_q(x) for x in c)
                          for c in (bake, split))
        procs.append((i, len(files), subprocess.Popen(cmd, shell=True, stdout=log, stderr=subprocess.STDOUT, env=env,
                                                        cwd=str(paths.REPO)),
                      log))
    bad = 0
    for i, n, p, log in procs:
        rc = p.wait()
        log.close()
        tail = open(os.path.join(out, f"part_{i}", "log.txt"), errors="replace").read().splitlines()
        checks = [l for l in tail if "POSE_CHECK" in l]
        print(f"part {i}: {n} clips rc {rc} ({len(checks)} pose checks)", flush=True)
        if rc != 0:
            bad += 1
            print("\n".join(tail[-15:]), flush=True)
    print(f"POD_BAKE_TIME {time.time() - t0:.0f} s", flush=True)
    print("POD_BAKE_DONE" if not bad else f"POD_BAKE_FAILED {bad} parts", flush=True)


def _q(s):
    return shlex.quote(str(s))


if __name__ == "__main__":
    main(sys.argv[1:])
