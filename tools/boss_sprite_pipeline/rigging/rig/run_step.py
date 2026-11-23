"""Run one rig step: input version + settings -> a new, not yet accepted, version with its checks.

Reserves v<N> first (rig/version.py), runs the step, evaluates each check's rules, writes the record.
A failed step removes its folder, so a half-made version never shows. Blender work is always a fresh
subprocess of the Boss .venv-bpy python.
"""
from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from ..blocks import commands, paths
from ..blocks.check import evaluate
from ..blocks.settings import resolve
from ..body.types import HUMAN, TYPES
from . import glb as G
from . import steps as S
from . import version as V

class Ctx:
    def __init__(self, cid, n, folder, input_rec, settings, lines):
        self.cid, self.n, self.dir = cid, n, Path(folder)
        self.input = input_rec
        self.input_glb = input_rec["glb_path"]
        self.input_roles = dict(input_rec["roles"])
        self.settings = settings
        self.lines = lines
        self.pipe = paths.PIPE
        self.measured = {}

    def log(self, text):
        for line in str(text).splitlines():
            self.lines.append(line)
        del self.lines[:-commands.KEEP]

    def blender(self, args, expect=None):
        out = commands.run([str(paths.bpy_python())] + [str(a) for a in args], self.lines,
                       env={"ANIM_DATA_ROOT": str(paths.data_root())}, cwd=str(self.pipe))
        if expect and expect not in out:
            raise RuntimeError(f"{Path(args[0]).name}: no {expect} in its output")
        return out

    def measure(self, check, glb):
        out = self.dir / f"check_{check}.json"
        self.blender([str(self.pipe / "rigging" / "blender" / "runner.py"), "check", check, str(glb), str(out)],
                     expect="RUNNER_OK")
        return json.loads(out.read_text(encoding="utf-8"))

    def check(self, name, numbers):
        self.measured[name] = numbers

    def body(self, glb, roles, kind):
        """The part sizes of a rig file (blender/skin.py)."""
        parts, out = self.dir / "parts.json", self.dir / "measured.json"
        parts.write_text(json.dumps(roles), encoding="utf-8")
        self.blender([str(self.pipe / "rigging" / "blender" / "runner.py"), "body", str(glb), str(parts), kind, str(out)],
                     expect="RUNNER_OK")
        return json.loads(out.read_text(encoding="utf-8"))

    def shape(self, glb, least_weight):
        """A rig's bones and their skin weight, for find_parts."""
        out = self.dir / "shape.json"
        self.blender([str(self.pipe / "rigging" / "blender" / "runner.py"), "shape", str(glb), str(least_weight), str(out)],
                     expect="RUNNER_OK")
        return json.loads(out.read_text(encoding="utf-8"))

    def op(self, name, params, glb=None):
        """A Blender edit from blender/edit_rig.py on the input (or `glb`), into this version's rig.glb."""
        p = self.dir / f"op_{name}.json"
        p.write_text(json.dumps(params), encoding="utf-8")
        out = self.dir / "rig.glb"
        self.blender([str(self.pipe / "rigging" / "blender" / "runner.py"), "op", name, str(glb or self.input_glb),
                      str(p), str(out)], expect="RUNNER_OK")
        return out, json.loads(Path(str(out) + ".json").read_text(encoding="utf-8"))


def run_step(cid: str, step_name: str, settings: dict, input_n: int, lines: list) -> dict:
    step = S.get(step_name)
    resolved = resolve(step.settings, [("step", settings or {})])
    vals = {k: v["value"] for k, v in resolved.items()}
    inp = V.load(cid, input_n)
    n, folder = V.begin(cid)
    ctx = Ctx(cid, n, folder, inp, vals, lines)
    ctx.log(f"{step_name}: v{input_n} -> v{n}")
    try:
        result = step.run(ctx)
        checks = evaluate(step.checks, ctx.measured)
        glb = result["glb"]
        kind = step.kind
        if kind == "auto":
            new_hash = G.bone_hash(G.skeleton(glb if glb else inp["glb_path"]))
            kind = "weights" if new_hash == inp["bone_hash"] else "bone_set"
        rec = V.finish(cid, n, step=step_name, kind=kind, settings=resolved, input_n=input_n,
                       roles=result["roles"], glb=glb, glb_ref=None if glb else inp["glb"], checks=checks,
                       note=vals.get("reason", ""))
        V.save_body(cid, n, ctx.body(V.load(cid, n)["glb_path"], result["roles"],
                                     (inp["body"] or {}).get("kind", HUMAN.name)))
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    ok, bad = V.gates_pass(rec)
    ctx.log(f"RIG_STEP_DONE v{n} {step_name} {kind} gates {'pass' if ok else 'FAIL ' + ', '.join(bad)}")
    return rec


def measure_body(cid: str, n: int, kind: str, lines: list) -> Path:
    """Write the body.json a version made before 2026-11-23 lacks."""
    if kind not in TYPES:
        raise ValueError(f"body type {kind!r}, have {sorted(TYPES)}")
    rec = V.load(cid, n)
    with tempfile.TemporaryDirectory() as tmp:
        ctx = Ctx(cid, n, tmp, rec, {}, lines)
        return V.save_body(cid, n, ctx.body(rec["glb_path"], rec["roles"], kind))
