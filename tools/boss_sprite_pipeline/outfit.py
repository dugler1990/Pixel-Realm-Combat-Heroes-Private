"""The outfit pipeline's driver: one command per character + outfit (PROCESS_outfit.md).

    python -m tools.boss_sprite_pipeline.outfit <character> <outfit> [--status] [--backfill]
        [--from STEP] [--only STEP] [--to STEP] [--host IP --port PORT] [--models a,b] [--view V]
        [--retry R | --accept N | --pick M | --redo VIEW...]

Runs the outfit's steps in order from the first one not done, recording each in
<data>/generated/bosses/<character>/outfits/<outfit>/run.json (log per step: <run>/logs/<step>.log), and stops:
- at a gate: front / back / sides (view_gate draws; --accept N or --retry r|r1|rb|"r <why> @img"; sides: --view
  left|front_left|back_left), trellis (several models: --pick one, by eye), paint (look at the check image;
  --accept, or --redo views)
--models: which TRELLIS models to build (front_only, front_back, front_back_sides, eight_views; default
  DEFAULT_MODELS, or the outfit's "trellis_models"); they decide which drawings are asked for.
- before a pod step without --host / --port (or POD_HOST / POD_PORT); you start and stop the pod
- at the first step that fails.
Steps by the outfit's kind:
    body    front back sides trellis skeleton paint export
    armour  front back sides trellis skeleton paint views sam3 cut holopart merge worn slots sheet export
    cut     views sam3 cut holopart merge worn slots sheet export
--status   what is done, with outputs. --backfill: run.json from the outfit's "existing" outputs (made before the
           driver: v9). --only STEP: that step alone (rerun). --from STEP: from there on, rerunning what is done.
Data root: OUTFIT_DATA_ROOT (where generated/ is: the Boss folder), else this repo. Blender: OUTFIT_BPY, else
tools/boss_sprite_pipeline/.venv-bpy. Image keys and HF_TOKEN from the environment, never typed.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from tools.boss_sprite_pipeline import characters, outfit_fields

TOOLS = Path(__file__).resolve().parent
RIG_RUNNER = TOOLS / "rigging" / "blender" / "runner.py"
REPO = TOOLS.parents[1]
STEPS = {
    "body": ["front", "back", "sides", "trellis", "skeleton", "paint", "export", "install"],
    "armour": ["front", "back", "sides", "trellis", "skeleton", "paint", "views", "sam3", "cut", "holopart", "merge",
               "worn", "slots", "sheet", "export", "install"],
    "cut": ["views", "sam3", "cut", "holopart", "merge", "worn", "slots", "sheet", "export", "install"],
    # A new character (new_character.plan.md): what it makes is written into its character file.
    "character": ["concept", "front", "back", "sides", "trellis", "rig", "reweight", "roles", "paint", "game_rig",
                  "clips", "sprites", "export", "install"],
    # A weapon held by the outfit's character: drawn and built on its own, then put in his hand (grip).
    "weapon": ["concept", "front", "back", "sides", "trellis", "grip", "export", "install"],
}
# Steps of the character kind not built yet (new_character.plan.md, in order): they stop saying so.
NOT_BUILT = {"character": {"clips", "sprites", "export", "install"}}
SHARED_GREEDY = "generated/shared/greedy_dirs_f75.json"     # the cut's camera directions, one file for every character
BARB_GREEDY = "generated/bosses/barb/explode2/fullplate/greedy_dirs_f75.json"   # where it was made
POD_STEPS = {"trellis", "sam3", "holopart", "rig"}
# TRELLIS models and the drawings each needs. The default is a setting: an outfit's "trellis_models" or --models
# overrides it (2026-11-13, naked barb: front + back + sides and 8 views both better than front + back by eye).
MODEL_VIEWS = {
    "front_only": ["front"],
    "front_back": ["front", "back"],
    "front_back_sides": ["front", "back", "left", "right"],
    "eight_views": ["front", "back", "left", "right", "front_left", "front_right", "back_left", "back_right"],
}
DEFAULT_MODELS = ["eight_views"]
# Side views in drawing order: the left side first (the 3/4 views are sent it); the right-hand views are the
# left-hand ones mirrored unless the outfit says "mirror_right": false (drawn alone they came out short, as four
# small figures, or from the front: 2026-11-13).
SIDE_ORDER = ["left", "front_left", "back_left", "right", "front_right", "back_right"]
MIRROR_OF = {"right": "left", "front_right": "front_left", "back_right": "back_left"}
LOG = None                       # the running step's log file (<run>/logs/<step>.log)
COST = [0.0]                     # $ printed by the running step's commands (paint prints one per view)


class Stop(Exception):
    """A gate or a missing input: the run stops here, with what to do next."""


class Ctx:
    def __init__(self, character: str, outfit: str):
        self.character, self.outfit = character, outfit
        self.file = characters.OUTFITS / character / f"{outfit}.json"
        if outfit == characters.FILE[:-5] or not self.file.is_file():
            sys.exit(f"no outfit file {self.file}")
        # The character file under the outfit file: an outfit key overrides the character's (outfit_fields.py).
        self.o = {**characters.load(character), **json.loads(self.file.read_text(encoding="utf-8"))}
        bad = outfit_fields.problems(self.o)
        if bad:
            sys.exit(f"{character}/{outfit}: " + "; ".join(bad))
        self.root = Path(os.environ.get("OUTFIT_DATA_ROOT") or REPO)
        self.bpy = Path(os.environ.get("OUTFIT_BPY") or TOOLS / ".venv-bpy" / "Scripts" / "python.exe")
        self.work = self.root / "generated" / "bosses" / character / "outfits" / outfit
        self.run_json = self.work / "run.json"
        self.run = json.loads(self.run_json.read_text(encoding="utf-8")) if self.run_json.is_file() else {
            "character": character, "outfit": outfit, "steps": {}}

    def rel(self, p) -> str:
        """A path as the files keep it: relative to the data root when inside it."""
        p = Path(p)
        try:
            return p.resolve().relative_to(self.root.resolve()).as_posix()
        except ValueError:
            return str(p)

    def own(self, step: str, key: str, field: str) -> Path:
        """A new character's own file from its base run (step output), else the character file's field."""
        if self.o["kind"] == "character":
            return self.out(step, key)
        return self.data(self.o[field])

    def data(self, rel: str) -> Path:
        p = Path(rel)
        return p if p.is_absolute() else self.root / p

    def tool(self, rel: str) -> Path:
        """A repo file named in an outfit file (prompts, looks): this repo first, else the data root."""
        p = REPO / rel
        return p if p.exists() else self.data(rel)

    def save(self) -> None:
        self.work.mkdir(parents=True, exist_ok=True)
        self.run_json.write_text(json.dumps(self.run, indent=1), encoding="utf-8")

    def step(self, name: str) -> dict:
        return self.run["steps"].get(name, {})

    def record(self, name: str, **fields) -> None:
        s = self.run["steps"].setdefault(name, {})
        s.update(fields)
        s["time"] = time.strftime("%Y-%m-%d %H:%M:%S")
        self.save()

    def done(self, name: str) -> bool:
        return self.step(name).get("status") in ("done", "skipped")

    def out(self, step: str, key: str) -> Path:
        v = self.step(step).get("outputs", {}).get(key)
        if not v:
            raise Stop(f"step {step} has no output {key!r} yet (run it first)")
        return self.data(v)

    def painted(self) -> Path:
        if self.o["kind"] == "cut":
            return self.data(self.o["source_mesh"])
        return self.out("paint", "painted")

    def models(self) -> list[str]:
        """The TRELLIS models this run builds: --models (kept in run.json), else the outfit's, else the default."""
        return list(self.run.get("models") or self.o.get("trellis_models") or DEFAULT_MODELS)

    def given(self, view: str) -> Path | None:
        """Your own image for a view (the outfit's "images"), else None: used instead of drawing it."""
        rel = (self.o.get("images") or {}).get(view)
        if not rel and view == "front" and self.o["kind"] in ("character", "weapon") and self.done("concept"):
            rel = self.step("concept").get("outputs", {}).get("concept")   # a new character / weapon: its concept
        if not rel:
            return None
        p = self.data(rel)
        if not p.is_file():
            raise Stop(f"images.{view}: no file {p}")
        return p

    def views(self) -> list[str]:
        """The drawings the chosen models need."""
        need = {v for m in self.models() for v in MODEL_VIEWS[m]}
        return [v for v in ["front", "back"] + SIDE_ORDER if v in need]


def call(cmd: list, ok: str | None = None, cwd: Path = REPO, show: bool = True) -> str:
    """Run a step's command; stream its output; fail unless it exits 0 (and prints `ok`, if given)."""
    print("  $ " + " ".join(str(c) for c in cmd), flush=True)
    p = subprocess.Popen([str(c) for c in cmd], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace")
    lines = []
    if LOG:
        LOG.write("$ " + " ".join(str(c) for c in cmd) + "\n")
    for line in p.stdout:
        lines.append(line)
        if show:
            print("  | " + line.rstrip(), flush=True)
        if LOG:
            LOG.write(line)
            LOG.flush()
    p.wait()
    out = "".join(lines)
    COST[0] += sum(float(x) for x in re.findall(r"\$(\d+\.\d+)", out))
    if p.returncode or (ok and ok not in out):
        raise Stop(f"{Path(str(cmd[3] if str(cmd[1]) == '-m' else cmd[1])).name} failed (exit {p.returncode}{'' if not ok or ok in out else ', no ' + ok})")
    return out


def view_gate(ctx: Ctx, view: str, a) -> None:
    if view not in ctx.views():
        ctx.record(view, status="skipped", note=f"not needed by {ctx.models()}")
        return
    o, gate_dir = ctx.o, ctx.work / "gate"
    gate_json = gate_dir / f"gate_{view}.json"
    base = [sys.executable, "-m", "tools.boss_sprite_pipeline.view_gate", view, "--out", gate_dir,
            "--outfit", ctx.file]
    given = ctx.given(view)
    mirrored = view == "back" and not given and o.get("back_from_front")
    if mirrored:                                     # a symmetric item: its back is its front flipped (no drawing)
        from PIL import Image, ImageOps
        gate_dir.mkdir(parents=True, exist_ok=True)
        given = gate_dir / "back_from_front.png"
        ImageOps.mirror(Image.open(ctx.out("front", "draw"))).save(given)
    if view == "front":
        # The front check compares with the concept; a given front with no concept is its own (nothing to compare).
        base += ["--input", ctx.data(o["concept"]) if o.get("concept") else given]
    else:
        base += ["--front", ctx.out("front", "draw")]
    if o.get("view_config"):                         # the image model for front / back (default: view_gate's)
        base += ["--config", ctx.tool(o["view_config"])]
    gate = json.loads(gate_json.read_text(encoding="utf-8")) if gate_json.is_file() else {}
    if a.accept is not None:
        call(base + ["--accept", a.accept], ok="accepted attempt")
    elif a.use:                                      # an image you have as the next attempt (same checks)
        call(base + ["--use", ctx.data(a.use)], ok="PENDING")
    elif gate.get("status") != "accepted" and given and not a.retry:
        use_given(base, gate_json, gate, given, always=(view == "front" and not o.get("concept")) or bool(mirrored))
    elif gate.get("status") != "accepted":
        call(base + ["--no-ask"] + (["--retry", a.retry] if a.retry else []), ok="PENDING")
    gate = json.loads(gate_json.read_text(encoding="utf-8"))
    if gate.get("status") != "accepted":
        last = gate["attempts"][-1]
        ctx.record(view, status="gate", attempts=len(gate["attempts"]), sheet=gate.get("sheet"))
        raise Stop(f"{view} attempt {last['attempt']} drawn: look at {gate.get('sheet')}\n"
                   f"  accept:  outfit.py {ctx.character} {ctx.outfit} --only {view} --accept {last['attempt']}\n"
                   f"  redraw:  outfit.py {ctx.character} {ctx.outfit} --only {view} --retry r|r1|rb|\"r <why> @img\"")
    n = gate["accepted"]
    draw = next(t["draw"] for t in gate["attempts"] if t["attempt"] == n)
    ctx.record(view, status="done", accepted=n, outputs={"draw": draw, "cutout": str(gate_dir / f"{view}.png"),
                                                         "gate": str(gate_json)})


def s_concept(ctx: Ctx, a) -> None:
    """A new character's concept (concept_gate.py): candidates from its description, checked; you accept one. Your
    own front image (images.front) is the concept instead."""
    if (ctx.o.get("images") or {}).get("front"):
        ctx.record("concept", status="skipped", note="images.front is the concept")
        return
    out = ctx.work / "concept"
    base = [sys.executable, "-m", "tools.boss_sprite_pipeline.concept_gate", "--out", out, "--outfit", ctx.file]
    gate_json = out / "gate_concept.json"
    gate = json.loads(gate_json.read_text(encoding="utf-8")) if gate_json.is_file() else {}
    if a.accept is not None:
        call(base + ["--accept", a.accept], ok="accepted attempt")
    elif gate.get("status") != "accepted" and (a.retry or not gate.get("attempts")):
        call(base + (["--retry", a.retry] if a.retry else []), ok="PENDING")
    gate = json.loads(gate_json.read_text(encoding="utf-8"))
    if gate.get("status") != "accepted":
        ctx.record("concept", status="gate", attempts=len(gate["attempts"]), sheet=gate.get("sheet"))
        raise Stop(f"concept candidates: look at {gate.get('sheet')}\n"
                   f"  accept:  outfit.py {ctx.character} {ctx.outfit} --only concept --accept N\n"
                   f"  again:   outfit.py {ctx.character} {ctx.outfit} --only concept --retry \"r <why>\"")
    ctx.record("concept", status="done", accepted=gate["accepted"],
               outputs={"concept": gate["concept"], "sheet": gate.get("sheet"), "gate": str(gate_json)})


def s_rig(ctx: Ctx, a) -> None:
    """UniRig on the pod (pod.py unirig): the picked TRELLIS mesh gets a skeleton and skin weights."""
    mesh = ctx.out("trellis", "picked")
    minutes = pod(ctx, "unirig", a, extra=["--mesh", mesh])
    rigged = ctx.work / "rig" / "rigged.glb"
    if not rigged.is_file():
        raise Stop(f"UniRig gave no {rigged}")
    ctx.record("rig", status="done", pod_minutes=minutes, outputs={"rigged": str(rigged)})


def s_reweight(ctx: Ctx, a) -> None:
    """Bone-heat weights (rigging bind_skin, cube size 0.5, the barb's best: PROCESS_rigfix.md)."""
    out = ctx.work / "rig" / "reweighted.glb"
    call([ctx.bpy, RIG_RUNNER, "op", "bind_skin", ctx.out("rig", "rigged"), '{"cube_size": 0.5}', out], ok="RUNNER_OK")
    if not out.is_file():
        raise Stop(f"bind_skin wrote no {out}")
    ctx.record("reweight", status="done", outputs={"rigged": str(out)})


def s_roles(ctx: Ctx, a) -> None:
    """Which bone is which (rigging find_parts, from the skeleton's shape), then the body posed with them
    (explode2/pose_render.py): look at it, accept; wrong roles: edit roles.json and run the step again."""
    rigged, roles = ctx.out("reweight", "rigged"), ctx.work / "rig" / "roles.json"
    check = ctx.work / "rig" / "ROLES_CHECK.png"
    if a.accept is None or not roles.is_file():
        if not roles.is_file() or ctx.step("roles").get("status") != "gate":
            call([ctx.bpy, RIG_RUNNER, "old_roles", rigged, roles], ok="RUNNER_OK")
        call([ctx.bpy, TOOLS / "explode2" / "pose_render.py", rigged, roles, check])
        ctx.record("roles", status="gate", outputs={"roles": str(roles), "check": str(check)})
        raise Stop(f"bone roles: look at {check} (rest and the cut pose: arms raised, legs apart)\n"
                   f"  accept:  outfit.py {ctx.character} {ctx.outfit} --only roles --accept 1\n"
                   f"  wrong:   edit {roles}, then outfit.py {ctx.character} {ctx.outfit} --only roles")
    ctx.record("roles", status="done", outputs={"roles": str(roles), "check": str(check)})
    characters.update(ctx.character, roles=ctx.rel(roles))


def s_game_rig(ctx: Ctx, a) -> None:
    """The rig the game, the slots and the retarget use: the painted body with its neutral-bone vertices rehomed
    (rigging attach_loose_skin). Also gives the character the shared cut camera directions."""
    out = ctx.work / "rig" / "game_rig_nb.glb"
    call([ctx.bpy, RIG_RUNNER, "op", "attach_loose_skin", ctx.out("paint", "painted"), "{}", out], ok="RUNNER_OK")
    if not out.is_file():
        raise Stop(f"attach_loose_skin wrote no {out}")
    shared = ctx.data(SHARED_GREEDY)
    if not shared.is_file():
        shared.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ctx.data(BARB_GREEDY), shared)
    ctx.record("game_rig", status="done", outputs={"rig_game": str(out)})
    have = characters.load(ctx.character)
    characters.update(ctx.character, rig_game=ctx.rel(out),
                      **({} if "greedy_dirs" in have else {"greedy_dirs": SHARED_GREEDY}),
                      **({} if "views" in have else {"views": 32}))


def s_grip(ctx: Ctx, a) -> None:
    """A weapon in its holder's hand (explode2/weapon_grip.py), on his clips blend: the handle found from its shape,
    sized to him, held in a closed hand on the hand bone; the check sheet shows it at rest and with the arms raised.
    Writes grip/weapon.blend (the export's input) and grip/hand_grip.json (the closed hand). Change weapon_length /
    grip_offset / grip_handle / grip_hand in the outfit settings and run again; accept when it looks held."""
    o, out = ctx.o, ctx.work / "grip"
    check = out / "GRIP_CHECK.png"
    if a.accept is not None and check.is_file():
        ctx.record("grip", status="done", outputs={"grip": str(out / "grip.json"), "check": str(check)})
        return
    call([ctx.bpy, TOOLS / "explode2" / "weapon_grip.py", ctx.out("trellis", "picked"), ctx.data(o["clips_blend"]),
          ctx.data(o["roles"]), out, "--save-blend", out / "weapon.blend",
          "--length", o["weapon_length"], "--offset", o.get("grip_offset", 0.12),
          "--handle", o.get("grip_handle", "bottom"), "--hand", o.get("grip_hand", "r")], ok="GRIP_OK")
    ctx.record("grip", status="gate", outputs={"grip": str(out / "grip.json"), "check": str(check)})
    raise Stop(f"grip: look at {check}\n"
               f"  accept:  outfit.py {ctx.character} {ctx.outfit} --only grip --accept 1\n"
               f"  adjust:  weapon_length / grip_offset / grip_handle / grip_hand in the outfit file, then --only grip")


def not_built(ctx: Ctx, a) -> None:
    raise Stop("not built yet (.cursor/plans/new_character.plan.md)")


def use_given(cmd: list, gate_json: Path, gate: dict, given: Path, always: bool = False) -> None:
    """A view's own image (the outfit's "images"): checked like a drawing, accepted when the check passes (always:
    nothing to check it against). Once tried it is not tried again: a failed check waits at the gate (accept it
    anyway, use another image, or redraw)."""
    if any(t.get("supplied") == str(given.resolve()) for t in gate.get("attempts", [])):
        return
    call(cmd + ["--use", given], ok="PENDING")
    last = json.loads(gate_json.read_text(encoding="utf-8"))["attempts"][-1]
    if always or (last.get("scores") or {}).get("passed"):
        call(cmd + ["--accept", last["attempt"]], ok="accepted attempt")


def s_sides(ctx: Ctx, a) -> None:
    """The side and 3/4 views the chosen models need, one gate each (gate_side_<view>.json). A view is done once
    its cut-out gate/side_<view>.png exists (view_gate's accept writes it; a mirrored one is written here)."""
    o, gate_dir = ctx.o, ctx.work / "gate"
    need = [v for v in SIDE_ORDER if v in ctx.views()]
    if not need:
        ctx.record("sides", status="skipped", note=f"not needed by {ctx.models()}")
        return
    mirror = o.get("mirror_right", True)
    if a.view and a.view not in need:
        raise Stop(f"--view {a.view} is not needed by {ctx.models()}: {need}")
    base = [sys.executable, "-m", "tools.boss_sprite_pipeline.view_gate", "side", "--out", gate_dir, "--outfit",
            ctx.file, "--front", ctx.out("front", "draw"), "--back", ctx.out("back", "draw")]
    if o.get("side_config"):
        base += ["--config", ctx.tool(o["side_config"])]
    for v in need:
        cutout = gate_dir / f"side_{v}.png"
        if cutout.is_file():
            continue
        if v in MIRROR_OF and mirror and not ctx.given(v):     # a right-hand view of your own is not mirrored
            src = gate_dir / f"side_{MIRROR_OF[v]}.png"
            from PIL import Image, ImageOps
            ImageOps.mirror(Image.open(src)).save(cutout)
            print(f"  {v}: {MIRROR_OF[v]} mirrored -> {cutout}", flush=True)
            continue
        cmd = base + ["--side", v]
        if v != "left" and (gate_dir / "side_left.png").is_file():
            cmd += ["--side-ref", gate_dir / "side_left.png"]
        if v in MIRROR_OF:
            cmd += ["--other-side", gate_dir / f"side_{MIRROR_OF[v]}.png"]
        gate_json = gate_dir / f"gate_side_{v}.json"
        gate = json.loads(gate_json.read_text(encoding="utf-8")) if gate_json.is_file() else {}
        mine = a.view == v or (a.view is None and v == next(x for x in need if not (gate_dir / f"side_{x}.png").is_file()))
        if mine and a.accept is not None:
            call(cmd + ["--accept", a.accept], ok="accepted attempt")
            continue
        if mine and a.use:
            call(cmd + ["--use", ctx.data(a.use)], ok="PENDING")
            gate = json.loads(gate_json.read_text(encoding="utf-8"))
        elif ctx.given(v) and not (mine and a.retry):
            use_given(cmd, gate_json, gate, ctx.given(v))
            if (gate_dir / f"side_{v}.png").is_file():
                continue
            gate = json.loads(gate_json.read_text(encoding="utf-8"))
        if not gate.get("attempts") or (mine and a.retry):
            call(cmd + ["--no-ask"] + (["--retry", a.retry] if mine and a.retry else []), ok="PENDING")
            gate = json.loads(gate_json.read_text(encoding="utf-8"))
        last = gate["attempts"][-1]
        ctx.record("sides", status="gate", view=v, attempts=len(gate["attempts"]), sheet=gate.get("sheet"))
        raise Stop(f"{v} attempt {last['attempt']} drawn: look at {gate.get('sheet')}\n"
                   f"  accept:  outfit.py {ctx.character} {ctx.outfit} --only sides --view {v} --accept {last['attempt']}\n"
                   f"  redraw:  outfit.py {ctx.character} {ctx.outfit} --only sides --view {v} --retry r|\"r <why> @img\"")
    ctx.record("sides", status="done", view=None, outputs={v: str(gate_dir / f"side_{v}.png") for v in need})


def pod_args(ctx: Ctx, a) -> list:
    if os.environ.get("POD_JUPYTER"):          # pod without a public IP: gpu_box/pod.py JupyterPod
        return ["--host", "jupyter", "--port", "0", "--work", ctx.work]
    host, port = a.host or os.environ.get("POD_HOST"), a.port or os.environ.get("POD_PORT")
    if not host or not port:
        raise Stop("a pod step: start a pod, then rerun with --host <ip> --port <port> (or set POD_HOST / POD_PORT)")
    return ["--host", host, "--port", port, "--work", ctx.work]


def pod(ctx: Ctx, step: str, a, token: bool = False, extra: list = ()) -> float:
    t0 = time.time()
    base = [sys.executable, TOOLS / "gpu_box" / "pod.py", step]
    args = pod_args(ctx, a) + list(extra)
    if token:
        call(base + ["token"] + args, ok="TOKEN_OK")
    for action in ("push", "run", "pull"):
        call(base + [action] + args, ok="PULL_OK" if action == "pull" else None)
    return round((time.time() - t0) / 60, 1)


def trellis_sheet(ctx: Ctx, models: list[str]) -> Path:
    """Each model from the front, his left side and behind, one row per model: TRELLIS_SHEET.png."""
    from PIL import Image, ImageDraw
    out, tiles = ctx.work / "trellis", ctx.work / "trellis" / "sheet_tiles"
    call([ctx.bpy, TOOLS / "gpu_box" / "trellis_sheet.py", out, tiles, *models], ok="TILES_OK", show=False)
    w, h, top = 512, 768, 30
    sheet = Image.new("RGB", (w * 3, (h + top) * len(models)), "white")
    d = ImageDraw.Draw(sheet)
    for r, m in enumerate(models):
        d.text((8, r * (h + top) + 8), f"{m}   (front, his left side, back)", fill="black")
        for c, yaw in enumerate((0, 90, 180)):
            sheet.paste(Image.open(tiles / f"{m}_{yaw}.png").convert("RGB"), (c * w, r * (h + top) + top))
    path = out / "TRELLIS_SHEET.png"
    sheet.save(path)
    return path


def s_trellis(ctx: Ctx, a) -> None:
    out, models = ctx.work / "trellis", ctx.models()
    have = {m: out / f"{m}_from_front.glb" for m in MODEL_VIEWS}
    missing = [m for m in models if not have[m].is_file()]
    if missing:
        gate = ctx.work / "gate"
        if not (gate / "front.png").is_file():
            shutil.copy(ctx.out("front", "cutout"), gate / "front.png")
        minutes = pod(ctx, "trellis", a, token=True, extra=["--models", ",".join(missing)])
        ctx.record("trellis", pod_minutes=round(ctx.step("trellis").get("pod_minutes", 0) + minutes, 1))
        lost = [m for m in missing if not have[m].is_file()]
        if lost:
            raise Stop(f"TRELLIS gave no {lost}")
    made = {m: str(have[m]) for m in models}
    sheet = trellis_sheet(ctx, models)
    pick = a.pick or (models[0] if len(models) == 1 else None)
    if pick:
        if pick not in made:
            raise Stop(f"{pick} is not one of this run's models {models}")
        if ctx.step("trellis").get("last_picked") not in (None, pick):
            steps = STEPS[ctx.o["kind"]]
            for later in steps[steps.index("trellis") + 1:]:          # built on the other model: build again
                if ctx.step(later).get("status") in ("done", "gate"):
                    ctx.record(later, status="redo", note=f"TRELLIS pick changed to {pick}")
        ctx.record("trellis", status="done", picked=pick, last_picked=pick,
                   outputs={**made, "picked": made[pick], "sheet": str(sheet)})
        return
    ctx.record("trellis", status="gate", picked=None, outputs={**made, "sheet": str(sheet)})
    raise Stop(f"TRELLIS made {', '.join(models)}: look at {sheet}, pick one:\n"
               f"  outfit.py {ctx.character} {ctx.outfit} --only trellis --pick {'|'.join(models)}")


def s_skeleton(ctx: Ctx, a) -> None:
    rigged = ctx.work / "rigged.glb"
    call([ctx.bpy, TOOLS / "explode2" / "outfit_skeleton.py", ctx.data(ctx.o["rig_fit"]),
          ctx.out("trellis", "picked"), rigged], ok="SKELETON_OK")
    ctx.record("skeleton", status="done", outputs={"rigged": str(rigged)})


def s_paint(ctx: Ctx, a) -> None:
    o, paint = ctx.o, ctx.work / "paint"
    if a.accept is not None and (paint / "result").is_dir():
        painted = next(iter(glob.glob(str(paint / "result" / "*_painted.glb"))), None)
        ctx.record("paint", status="done", outputs={"painted": painted,
                                                    "check": str(paint / "result" / "after_0_body_0.png")})
        if o["kind"] == "character" and painted:          # its painted, reweighted body: what outfits fit onto
            characters.update(ctx.character, rig_fit=ctx.rel(painted))
        return
    rigged = ctx.out("reweight", "rigged") if o["kind"] == "character" else ctx.out("skeleton", "rigged")
    cmd = [ctx.bpy, TOOLS / "repaint" / "paint_outfit.py", rigged, paint,
           ctx.out("front", "draw"), ctx.own("roles", "roles", "roles"), ctx.tool(o["paint_look"])]
    call(cmd + (["--redo"] + a.redo if a.redo else []), ok="PAINT_OUTFIT_DONE")
    check = paint / "result" / "after_0_body_0.png"
    ctx.record("paint", status="gate", outputs={"check": str(check)})
    raise Stop(f"painted: look at {check} (and the other after_*.png beside it)\n"
               f"  continue: outfit.py {ctx.character} {ctx.outfit} --only paint --accept 1\n"
               f"  repaint views: outfit.py {ctx.character} {ctx.outfit} --only paint --redo <view> ...")


def s_views(ctx: Ctx, a) -> None:
    o, views = ctx.o, ctx.work / "views"
    call([ctx.bpy, TOOLS / "explode" / "explode_render.py", ctx.painted(), views,
          f"greedy:{ctx.data(o['greedy_dirs'])}:{o.get('views', 32)}", "--diag", ctx.work / "diag_step3_render.json"])
    ctx.record("views", status="done", outputs={"views": str(views)})


def sam_prompts(ctx: Ctx) -> Path:
    p = ctx.o["sam"]["prompts"]
    if isinstance(p, str):
        return ctx.tool(p)
    path = ctx.work / "sam_prompts.json"
    path.write_text(json.dumps(p, indent=1), encoding="utf-8")
    return path


def s_sam3(ctx: Ctx, a) -> None:
    minutes = pod(ctx, "sam3", a, token=False, extra=["--prompts", sam_prompts(ctx)])
    n = len(glob.glob(str(ctx.work / "views" / "masks" / "*__*.png")))
    ctx.record("sam3", status="done", pod_minutes=minutes, masks=n, outputs={"masks": str(ctx.work / "views" / "masks")})


def s_cut(ctx: Ctx, a) -> None:
    o = ctx.o
    cmd = [ctx.bpy, TOOLS / "explode" / "explode_label.py", ctx.out("views", "views"), "--facing-power", 8,
           "--belt-gate", "--crease-snap", "--dirs", o.get("views", 32), "--out", ctx.work / "cut",
           "--diag", ctx.work / "diag_step5_label.json"]
    if "prompt_to_part" in o.get("sam", {}):
        cmd += ["--prompt-map", ctx.file]
    call(cmd, ok="LABEL_OK")
    ctx.record("cut", status="done", outputs={"cut": str(ctx.work / "cut"),
                                              "sheet": str(ctx.work / "cut" / "PARTS_SHEET.png")})


def s_holopart(ctx: Ctx, a) -> None:
    if not ctx.o.get("holopart", True):
        ctx.record("holopart", status="skipped", note="outfit: holopart false")
        return
    minutes = pod(ctx, "holopart", a)
    ctx.record("holopart", status="done", pod_minutes=minutes,
               outputs={"output": str(ctx.work / "holopart" / "output.glb")})


def s_merge(ctx: Ctx, a) -> None:
    cut = ctx.work / "cut"
    shutil.copy(ctx.out("views", "views") / "cams.json", cut / "cams.json")
    hp = ctx.work / "holopart" / "output.glb"
    has_hp = ctx.step("holopart").get("status") == "done" and hp.is_file()
    call([ctx.bpy, TOOLS / "explode" / "explode_merge.py", cut] + ([hp] if has_hp else []), ok="MERGE_OK")
    if has_hp:
        call([ctx.bpy, TOOLS / "explode" / "explode_show.py", cut, hp])
    ctx.record("merge", status="done", outputs={"shells": str(cut / "shells_parts.glb")})


def s_worn(ctx: Ctx, a) -> None:
    o = ctx.o
    body, note = ctx.data(o["rig_fit"]), None
    if o.get("worn_on"):
        other = Ctx(ctx.character, o["worn_on"])
        if other.step("paint").get("status") != "done":
            note = f"{o['worn_on']} not painted yet: worn on {o['rig_fit']}"   # recorded only once the test ran
        else:
            body = other.painted()
    worn = ctx.work / "worn"
    # A cut keeps the rest of the mesh as "body": only the pieces are worn (piece_weights has no rule for it).
    pieces = sorted(set(o.get("sam", {}).get("prompt_to_part", {}).values()) - {"body"})
    only = ["--only", ",".join(pieces)] if pieces else []
    call([ctx.bpy, TOOLS / "explode" / "explode_pose.py", "--texture", "--aligned", "--rigid", "--hide-under", *only,
          body, ctx.data(o["roles"]), worn, f"outfit={ctx.out('merge', 'shells')}"])
    sheet = next(iter(glob.glob(str(worn / "POSE_COMPARE*.png"))), None)
    ctx.record("worn", status="done", body=str(body), note=note, outputs={"sheet": sheet})


def s_slots(ctx: Ctx, a) -> None:
    o, slots = ctx.o, ctx.work / "slots"
    call([ctx.bpy, TOOLS / "explode2" / "armour_slots.py", ctx.data(o["rig_game"]), ctx.data(o["roles"]),
          ctx.out("merge", "shells"), slots], ok="SLOTS_OK")
    ctx.record("slots", status="done", outputs={"slots": str(slots / "slots_parts.glb")})


def s_sheet(ctx: Ctx, a) -> None:
    sheet = ctx.work / "slots" / "SLOTS_SHEET.png"
    call([ctx.bpy, TOOLS / "explode2" / "pieces_sheet.py", ctx.out("slots", "slots"), sheet, "--slots"],
         ok="PIECES_OK")
    ctx.record("sheet", status="done", outputs={"sheet": str(sheet)})


def s_export(ctx: Ctx, a) -> None:
    out = call([sys.executable, "-m", "tools.boss_sprite_pipeline.export_outfit", ctx.character, ctx.outfit],
               ok="EXPORT_OK")
    ctx.record("export", status="done", result=out.split("EXPORT_OK", 1)[1].strip()[:400])


def s_install(ctx: Ctx, a) -> None:
    """Into the game (install_outfit.py): body: the hero entry, written once accepted; armour / cut: the pieces'
    stats must exist, then equip_install.py makes the packs, icons and items."""
    from tools.boss_sprite_pipeline import install_outfit as io
    if ctx.o["kind"] == "body":
        entry = io.hero(ctx)
        there = io.listed(entry)
        if there is None and a.accept is None:
            ctx.record("install", status="gate", entry=entry)
            raise Stop(f"the hero entry to add to {io.SELECTION.name}:\n{json.dumps(entry, indent=1)}\n"
                       f"  write it: outfit.py {ctx.character} {ctx.outfit} --only install --accept 1")
        if there is None:
            entry = io.add_hero(entry)
        ctx.record("install", status="done", entry=entry, note=None if there is None else "already listed")
        return
    missing = io.missing_bases(ctx)
    if missing:
        ctx.record("install", status="gate", missing_bases=missing)
        raise Stop(f"no stats yet for {', '.join(missing)}: fill them in on the page (install) or in "
                   f"{io.BASES.name}, then run install again")
    out = call([sys.executable, "-m", "tools.boss_sprite_pipeline.equip_install", ctx.character, ctx.outfit],
               ok="EQUIP_INSTALL_OK")
    items = json.loads(out.split("EQUIP_INSTALL_OK", 1)[1].strip().splitlines()[0])["items"]
    ctx.record("install", status="done", missing_bases=[], items=items)


RUN = {"concept": s_concept, "rig": s_rig, "reweight": s_reweight, "roles": s_roles, "game_rig": s_game_rig,
       "clips": not_built, "sprites": not_built, "grip": s_grip,
       "front": lambda c, a: view_gate(c, "front", a), "back": lambda c, a: view_gate(c, "back", a),
       "sides": s_sides, "trellis": s_trellis, "skeleton": s_skeleton, "paint": s_paint, "views": s_views, "sam3": s_sam3,
       "cut": s_cut, "holopart": s_holopart, "merge": s_merge, "worn": s_worn, "slots": s_slots, "sheet": s_sheet,
       "export": s_export, "install": s_install}


def backfill(ctx: Ctx) -> None:
    existing = ctx.o.get("existing")
    if not existing:
        sys.exit("this outfit has no 'existing' outputs to backfill")
    for step, outs in existing.items():
        files = {k: v for k, v in outs.items() if isinstance(v, str) and k != "picked"}
        missing = [v for v in files.values() if not ctx.data(v).exists()]
        extra = {k: v for k, v in outs.items() if not isinstance(v, str) and k != "picked"}
        ctx.record(step, status="done" if not missing else "missing", backfilled=True,
                   outputs={k: str(ctx.data(v)) for k, v in files.items()}, missing=missing,
                   **({"picked": outs["picked"]} if "picked" in outs else {}), **extra)
    for step in ("front", "back"):
        s = ctx.step(step)
        if "draw" not in s.get("outputs", {}) and "gate" in s.get("outputs", {}):
            g = json.loads(Path(s["outputs"]["gate"]).read_text(encoding="utf-8"))
            s["outputs"]["draw"] = next(t["draw"] for t in g["attempts"] if t["attempt"] == g["accepted"])
    if "trellis" in existing:
        t = ctx.step("trellis")
        t["outputs"]["picked"] = t["outputs"][existing["trellis"]["picked"]]
    ctx.save()
    print(f"backfilled {ctx.run_json}")


def status(ctx: Ctx) -> None:
    print(f"{ctx.character}/{ctx.outfit} ({ctx.o['kind']}), run: {ctx.run_json}")
    for name in STEPS[ctx.o["kind"]]:
        s = ctx.step(name)
        st = s.get("status", "-")
        extra = "  ".join(f"{k}={Path(v).name if isinstance(v, str) else v}" for k, v in s.get("outputs", {}).items())
        print(f"  {name:9s} {st:8s} {extra}")
        for m in s.get("missing", []):
            print(f"            missing: {m}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("character")
    ap.add_argument("outfit")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--backfill", action="store_true")
    ap.add_argument("--from", dest="start")
    ap.add_argument("--only")
    ap.add_argument("--to", help="stop before this step (the page's run-on: up to the next pod or local step)")
    ap.add_argument("--host")
    ap.add_argument("--port")
    ap.add_argument("--retry")
    ap.add_argument("--accept", type=int)
    ap.add_argument("--pick", choices=tuple(MODEL_VIEWS))
    ap.add_argument("--models", help=f"TRELLIS models, comma-separated, kept in run.json: {', '.join(MODEL_VIEWS)} "
                                     f"(default: the outfit's trellis_models, else {DEFAULT_MODELS})")
    ap.add_argument("--view", choices=SIDE_ORDER, help="sides: the view --accept / --retry answers")
    ap.add_argument("--redo", nargs="+")
    ap.add_argument("--use", help="front / back / sides (--view): an image you have as the next attempt, checked and "
                                  "shown like a drawing (path: absolute or relative to the data root)")
    a = ap.parse_args(argv)
    ctx = Ctx(a.character, a.outfit)
    if a.models:
        models = [m for m in a.models.split(",") if m]
        bad = sorted(set(models) - set(MODEL_VIEWS))
        if bad or not models:
            sys.exit(f"unknown models {bad}; choose from {list(MODEL_VIEWS)}")
        ctx.run["models"] = models
        ctx.save()
    if a.backfill:
        backfill(ctx)
    if a.status or a.backfill:
        status(ctx)
        return
    steps = STEPS[ctx.o["kind"]]
    for s in (a.only, a.start, a.to):
        if s and s not in steps:
            sys.exit(f"{s} is not a step of a {ctx.o['kind']} outfit: {steps}")
    todo = [a.only] if a.only else steps[steps.index(a.start):] if a.start else [s for s in steps if not ctx.done(s)]
    if a.to and not a.only:
        todo = [s for s in todo if steps.index(s) < steps.index(a.to)]
    global LOG
    for name in todo:
        print(f"=== {name}", flush=True)
        (ctx.work / "logs").mkdir(parents=True, exist_ok=True)
        LOG = open(ctx.work / "logs" / f"{name}.log", "a", encoding="utf-8")
        LOG.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {name} {' '.join(sys.argv[1:])}\n")
        COST[0] = 0.0
        try:
            miss = outfit_fields.missing(ctx.o, name)
            if miss:
                raise Stop("this step needs settings the files do not have (Outfit / character settings):\n  "
                           + "\n  ".join(miss))
            if name in NOT_BUILT.get(ctx.o["kind"], ()):
                not_built(ctx, a)
            RUN[name](ctx, a)
        except Stop as stop:
            LOG.write(f"STOPPED: {stop}\n")
            LOG.close()
            note_cost(ctx, name)
            print(f"\nSTOPPED at {name}: {stop}")
            sys.exit(2)
        LOG.close()
        note_cost(ctx, name)
        if name in POD_STEPS and not any(s in POD_STEPS and not ctx.done(s) for s in steps[steps.index(name) + 1:]):
            print("\nstop the pod  (no pod step left for this outfit)", flush=True)
        if a.only:
            break
        a.accept = a.retry = a.pick = a.redo = a.view = a.use = None   # those answered the first step only
    print("\nOUTFIT_DONE" if not a.only else f"\nSTEP_DONE {a.only}")


def note_cost(ctx: Ctx, name: str) -> None:
    """Add the $ the step's commands printed (paint: one line per view) to its cost in run.json."""
    if COST[0]:
        ctx.record(name, cost_usd=round(ctx.step(name).get("cost_usd", 0) + COST[0], 3))


if __name__ == "__main__":
    # Its children's lines can hold any character (pod logs); outfit_web reads this output as UTF-8.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
