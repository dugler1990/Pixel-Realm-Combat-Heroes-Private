"""Move library pod sessions in two commands (PROCESS_move_library.md Method).

    python kimodo/move_pod.py go "<RunPod ssh line>" <letter>      # e.g. f: cells_session_f*.json, r_session_f.sh
    python kimodo/move_pod.py post <letter> [--pod "<RunPod ssh line>"]

go   the pod's direct address (gpu_box/pod.py), then up: the Kimodo tools, cells_session_<x>*.json, r_session_<x>.sh,
     anim_library/poses, every cell's "ref" take (refs/<ref>.npz, found in pod_sync/*/runs/); the HF token from the
     clipboard (checked to start hf_, never printed); then detached: install_kimodo.sh (skipped if the venv is there)
     and r_session_<x>.sh, and the kinref setup beside it. Waits for SESSION_<X>_DONE (or a Traceback / the run's
     end), packs runs/ and pulls it to pod_sync/<date>_move_session_<x>/runs. Prints the pod time.
post snap the pinned takes N 6 on their own poses (pose_snap.py; cell "start_pose"/"end_pose", or pins "ends" both
     ends, or a kick's guard), copy the rest, to anim_library/snap_tests/<date>_<x>/all; kinref onto the barb
     (rigging.bake.kinref --pod, anim-suite worktree) as snapshot kinref_session_<x>; add review set session_<x>.
     Needs the pod for kinref: --pod "<line>". Then say "stop the pod".
"""
from __future__ import annotations

import datetime
import glob
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "gpu_box"))
from pod import MAIN_KEY, Pod, address  # noqa: E402

GEN = Path(r"C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss\generated")
LIB = GEN / "bosses" / "anim_library"
SUITE = Path(r"C:\Users\Douglas\Pixel-Realm-anim-suite")
PY = Path(r"C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Private\Code\sprite_venv\Scripts\python.exe")
TOOLS = ["driver.py", "install_kimodo.sh", "make_armed_pass2.py", "build_pose_pins.py", "build_guard_pins.py",
         "build_path_pins.py", "build_move_pins.py"]
T = "/workspace/kimodo_tools"


def cells_of(x: str) -> list[Path]:
    return sorted(HERE.glob(f"cells_session_{x}*.json"))


def connect(line: str) -> Pod:
    host, port = address(line, MAIN_KEY)
    print(f"POD {host} {port}", flush=True)
    return Pod(host, port, MAIN_KEY)


def go(line: str, x: str) -> None:
    t0 = time.time()
    run = HERE / f"r_session_{x}.sh"
    cells = cells_of(x)
    if not run.is_file() or not cells:
        sys.exit(f"no r_session_{x}.sh or cells_session_{x}*.json")
    refs = {c["ref"] for f in cells for c in json.load(open(f)) if c.get("ref")}
    found = {}
    for r in refs:
        hits = sorted(glob.glob(str(GEN / "pod_sync" / "*" / "runs" / "*" / f"{r}.npz")))
        if not hits:
            sys.exit(f"ref {r}.npz not found under pod_sync/*/runs/")
        found[r] = Path(hits[-1])
    tok = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-Clipboard -Raw).Trim()"],
                         capture_output=True, text=True).stdout.strip()
    if not tok.startswith("hf_"):
        sys.exit("the clipboard holds no HF token (copy it, then run again)")
    pod = connect(line)
    pod.ssh(f"mkdir -p {T}/refs /workspace/hf /workspace/runs /workspace/logs /workspace/kr/logs")
    for f in [*(HERE / t for t in TOOLS), *cells, run]:
        pod.put(f, f"{T}/")
    for d in sorted(p for p in (LIB / "poses").iterdir() if p.is_dir() and not p.name.startswith("_")):
        pod.ssh(f"mkdir -p {T}/poses/{d.name}")
        for f in d.glob("*.json"):
            pod.put(f, f"{T}/poses/{d.name}/")
    for r, p in found.items():
        pod.put(p, f"{T}/refs/")
    pod.ssh("cat > /workspace/hf/token; chmod 600 /workspace/hf/token", stdin=tok.encode())
    print("TOKEN_OK", flush=True)
    chain = (f"cd {T} && (test -x /workspace/kimodo-venv/bin/python || bash install_kimodo.sh > /workspace/logs/install.log 2>&1)"
             f" && bash r_session_{x}.sh")
    pod.run_detached(chain, f"/workspace/logs/session_{x}.log")
    setup = (SUITE / "tools/boss_sprite_pipeline/rigging/pod/kinref/setup.sh").read_bytes().replace(b"\r", b"")
    pod.ssh("cat > /workspace/kr/setup.sh && (test -f /workspace/kr/.ready || setsid nohup bash -c "
            "'bash /workspace/kr/setup.sh > /workspace/kr/logs/setup.log 2>&1 && touch /workspace/kr/.ready' "
            "> /dev/null 2>&1 < /dev/null &)", stdin=setup)
    print(f"STARTED session {x}: {sum(len(json.load(open(f))) for f in cells)} cells, {len(found)} refs, "
          f"{time.time() - t0:.0f} s to start", flush=True)
    wait(pod, f"/workspace/logs/session_{x}.log", f"SESSION_{x.upper()}_DONE")
    day = datetime.date.today().strftime("%Y%m%d")
    out = GEN / "pod_sync" / f"{day}_move_session_{x}"
    pod.ssh("cp /workspace/logs/*.log /workspace/runs/ 2>/dev/null; cd /workspace && tar czf runs.tgz runs")
    pod.get("/workspace/runs.tgz", out)
    subprocess.run(["tar", "xzf", "runs.tgz"], cwd=out, check=True)
    (out / "runs.tgz").unlink()
    n = len(list(out.glob("runs/*/*.bvh")))
    print(f"PULLED {n} BVH -> {out}  ({(time.time() - t0) / 60:.1f} min on the pod)", flush=True)


def wait(pod: Pod, log: str, ok: str) -> None:
    """Poll the log; print only its progress lines (the model load writes ~150 KB of bars)."""
    keep = "PINS|OK |DRIVER_DONE|FAIL|Traceback|Error|RUN_EXIT|SESSION_"
    seen = 0
    while True:
        lines = pod.ssh(f"grep -aE {shlex.quote(keep)} {log} 2>/dev/null || true", check=False).splitlines()
        for l in lines[seen:]:
            print("  | " + l[:200], flush=True)
        seen = len(lines)
        text = chr(10).join(lines)
        if ok in text:
            return
        if "Traceback" in text or "RUN_EXIT" in text:
            sys.exit(f"FAILED: see {log} on the pod")
        time.sleep(30)


def ends_map(x: str, runs: Path) -> dict[str, tuple[str, str]]:
    """cell folder -> (start pose, end pose) for every pinned cell."""
    ends = {}
    for f in [*cells_of(x), *runs.glob(f"cells_session_{x}*.json")]:
        for c in json.load(open(f)):
            if c.get("start_pose") and c.get("end_pose"):
                ends[c["name"] + "_pin"] = (c["start_pose"], c["end_pose"])
            if "pins" in c:
                ends[c["name"]] = (c["pins"]["ends"], c["pins"]["ends"])
            if "pin_height" in c:
                ends[c["name"]] = ("muaythai/guard", "muaythai/guard")
    return ends


def post(x: str, line: str | None) -> None:
    day = datetime.date.today().strftime("%Y%m%d")
    src = sorted(GEN.glob(f"pod_sync/*_move_session_{x}/runs"))
    if not src:
        sys.exit(f"no pod_sync/*_move_session_{x}/runs")
    runs = src[-1]
    snap = LIB / "snap_tests" / f"{day}_{x}"
    (snap / "all").mkdir(parents=True, exist_ok=True)
    ends = ends_map(x, runs)
    n = 0
    for f in sorted(runs.glob("*/*.bvh")):
        cell, o = f.parent.name, snap / "all" / f.name
        if cell in ends:
            a, b = ends[cell]
            subprocess.run([str(PY), str(HERE / "pose_snap.py"), str(f), str(LIB / "poses" / f"{a}.json"),
                            str(LIB / "poses" / f"{b}.json"), str(o), "--snap-frames", "6"], check=True,
                           capture_output=True)
            n += 1
        else:
            o.write_bytes(f.read_bytes())
    print(f"SNAPPED {n}, copied {len(list((snap / 'all').glob('*.bvh'))) - n} -> {snap / 'all'}", flush=True)
    if not line:
        sys.exit("kinref needs the pod: --pod \"<RunPod ssh line>\"")
    env = {**os.environ, "ANIM_DATA_ROOT": str(GEN.parent)}
    subprocess.run([str(PY), "-m", "tools.boss_sprite_pipeline.rigging.bake.kinref", "--character", "barb", "--pod", line,
                    "--snapshot", f"kinref_session_{x}", str(snap / "all"), str(snap / "kinref")], cwd=SUITE, env=env,
                   check=True)
    sets_p = LIB / "review_sets.json"
    sets = json.loads(sets_p.read_text(encoding="utf-8"))
    rel = lambda p: p.relative_to(GEN).as_posix()
    sets["sets"] = [s for s in sets["sets"] if s["name"] != f"session_{x}"]
    sets["sets"].insert(0, {"name": f"session_{x}", "title": f"Session {x.upper()}", "character": "barb",
                            "snapshot": f"kinref_session_{x}", "bvh_dir": rel(snap / "all"),
                            "base": rel(snap / "kinref" / "view" / "base.glb"),
                            "cells": [rel(p) for p in sorted(runs.glob("cells_session_*.json"))]})
    sets_p.write_text(json.dumps(sets, indent=1), encoding="utf-8")
    print(f"REVIEW set session_{x} added. stop the pod", flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["go"] and len(a) == 3:
        go(a[1], a[2].lower())
    elif a[:1] == ["post"] and len(a) >= 2:
        post(a[1].lower(), a[a.index("--pod") + 1] if "--pod" in a else None)
    else:
        sys.exit(__doc__)
