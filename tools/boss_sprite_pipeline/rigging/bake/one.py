"""One bake: BVH clips onto a character's rig version. Runs under .venv-bpy, in the repo's folder. blender/read_write reads and writes,
rigging.map computes (the character's template). Every setting comes from the character file and its template.

    -m tools.boss_sprite_pipeline.rigging.bake.one --character <id> [--version N] [--source soma] <bvh_dir> <out_dir>
                    [--template <name>] [--off <use,use>] [--set <setting>=<json value>] [--from <results dir>]
    -m tools.boss_sprite_pipeline.rigging.bake.one --rig <rig.glb> --roles <roles.json> --char <character.json> --body <body.json>
                    [--source soma] [--pair-id <character id>] <bvh_dir> <out_dir>

The second form is for scratch runs and the pod: roles are {part: bone}, --char is a character file.
--template: bake with another template than the character's (its map and off kept where that template has them); --off
adds uses switched off; --set: one setting's value for this bake only (as if in the character's map). --from: Kinematic
Refinement's results, <results dir>/<clip>.bvh, handed to the template's adopt step (bake/kinref.py makes them; target
files from the rig version's kinref/ folder, blender/kinref_target).

Facts the method rests on (measured, see NOTES_retarget_kimodo.md):
  * SOMA legs are Leg -> Shin -> Foot (no UpLeg); the labeller in rigging/sources/soma.py has them.
  * The BVH rest skeleton lies along +X, so the transfer is a world-space delta against a reference
    pose (frame 1 by default), never an absolute copy.

Writes <out_dir>/animated.blend (+ animated.glb unless SKIP_GLB=1) with one action per clip, and
<out_dir>/run.json: rig version, resolved settings with sources, pairs, and per clip one entry per check (map/checks).
Logs one line per clip: POSE_CHECK <clip> ok|FAIL worst <src>><bone> <deg> deg at frame <f>.
"""
from __future__ import annotations

import dataclasses
import datetime
import glob
import json
import os
import subprocess
import sys

from ..blocks import paths
from ..body.body import Body
from ..map import character as C
from ..map import checks
from ..map import templates
from ..map.match import pose_for
from ..rig import glb as G
from ..rig import version as V
from ..sources import kinref

MODULE = "tools.boss_sprite_pipeline.rigging.bake.one"


def command(py, *args) -> list:
    """The command that bakes, to be run in paths.REPO under Blender's python."""
    return [str(py), "-m", MODULE, *(str(a) for a in args)]


def log(*a):
    print("[retarget]", *a, flush=True)


def reference(vals) -> dict | None:
    """The idle pose's rotations {source joint: 3x3} when the reference pose is a file, else None."""
    if vals["reference_pose"] in ("frame1", "tpose"):
        return None
    import numpy as np
    data = json.load(open(vals["reference_pose"]))
    return {k: np.array(v)[:3, :3] for k, v in data["rots"].items()}


def other_template(char, name: str):
    """The character on another template: its map and off kept where that template has them."""
    t = templates.get(name)
    names, declared = set(t.names()), {s.name for s in t.declared()}
    return dataclasses.replace(char, template=name, map={k: v for k, v in char.map.items() if k in declared},
                               off=[o for o in char.off if o in names])


def kinref_target(vdir) -> dict:
    """The rig version's kinref target files: its npz fields and the T-pose bones."""
    import numpy as np
    d = vdir / kinref.FOLDER
    z = dict(np.load(d / kinref.TARGET))
    tp = json.loads((d / kinref.TPOSE).read_text(encoding="utf-8"))["bones"]
    return {"z": z, "tpose": {b: np.array(m) for b, m in tp.items()}}


def kinref_given(path: str, target: dict, body, roles: dict, n: int, frame_time: float) -> dict:
    """One clip's result as the pose's `given` (its joints mapped back by the target skeleton it was given)."""
    cors = target["z"]["vgrp_cors"].astype(float)
    G, hips, _ = kinref.read_result(open(path, encoding="utf-8").read(), kinref.write_bvh(target["z"], frame_time=frame_time), cors)
    return kinref.given(G, hips, cors, target["tpose"], roles, body.frame, n)


def _opt(argv, flag):
    if flag in argv:
        i = argv.index(flag)
        v = argv[i + 1]
        del argv[i:i + 2]
        return v
    return None


def main(argv):
    argv = list(argv)
    cid = _opt(argv, "--character")
    vnum = _opt(argv, "--version")
    source = _opt(argv, "--source") or "soma"
    rig_glb, roles_path, char_path, body_path = (_opt(argv, k) for k in ("--rig", "--roles", "--char", "--body"))
    pair_id = _opt(argv, "--pair-id") or ""
    template_name, extra_off, from_dir = _opt(argv, "--template"), _opt(argv, "--off"), _opt(argv, "--from")
    sets = []
    while "--set" in argv:
        sets.append(_opt(argv, "--set").split("=", 1))
    if len(argv) != 2:
        raise SystemExit(__doc__)
    bvh_dir, out_dir = (os.path.abspath(x) for x in argv)
    os.makedirs(out_dir, exist_ok=True)

    if cid:
        char = C.Character.load(cid)
        n = int(vnum) if vnum else int(char.rig)
        rec = V.load(cid, n)
        rig_glb, roles, measured = rec["glb_path"], rec["roles"], rec["body"]
        if measured is None:
            raise SystemExit(f"{cid} v{n} has no body.json: rigging.rig.run_step.measure_body writes it")
        rig_id = {"character": cid, "version": n, "bone_hash": rec["bone_hash"], "roles_hash": rec["roles_hash"]}
    else:
        if not (rig_glb and roles_path and char_path and body_path):
            raise SystemExit("--character, or all of --rig --roles --char --body")
        roles, measured = json.load(open(roles_path)), json.load(open(body_path))
        char = C.Character.from_json(json.load(open(char_path)))
        char.id = pair_id or char.id
        bones = G.skeleton(rig_glb)
        rig_id = {"character": pair_id or None, "version": None, "glb": rig_glb,
                  "bone_hash": G.bone_hash(bones), "roles_hash": V.roles_hash(roles)}
    if template_name:
        char = other_template(char, template_name)
    if extra_off:
        char.off = list(dict.fromkeys(char.off + extra_off.split(",")))
    char.map = {**char.map, **{k: json.loads(v) for k, v in sets}}
    if from_dir and not cid:
        raise SystemExit("--from needs --character (its rig version's kinref target)")
    char.validate()
    settings = char.resolve(source)
    vals = {k: v["value"] for k, v in settings.items()}
    template = char.steps()

    from ..blender import read_write, skin      # only after argument errors, so they show without Blender

    idle_rots = reference(vals)
    target = kinref_target(V.vdir(cid, n)) if from_dir else None

    tgt, mesh, rig = read_write.load_target(rig_glb)
    body = Body.from_rig(rig, roles, template.kind, measured)
    geo = skin.thinned(tgt, mesh, roles, template.kind)
    log(f"rig {os.path.basename(rig_glb)} height {rig['height']:.3f}, source {source}, template {template.name}")

    results = {}
    pairs_report = None
    for bvh in sorted(glob.glob(os.path.join(bvh_dir, "*.bvh"))):
        clip = read_write.read_clip(bvh)
        pose, pairs_report = pose_for(clip, source, body, idle_rots)
        if from_dir:
            path = os.path.join(from_dir, clip["name"] + ".bvh")
            if not os.path.isfile(path):
                log("NO_RESULT", clip["name"], path)
                continue
            pose.given = kinref_given(path, target, body, roles, pose.n, clip["frame_time"])
        template.run(pose, vals, char.off)
        log(" ", clip["name"], f"driving {len(pose.pairs)} bones")
        rot, loc = pose.keys()
        read_write.write_action(tgt, clip["name"], pose.source.frames, rot, loc, {body.bones[p]: q for p, q in pose.held.items()})
        res = checks.measure(pose, template, skin.crossings(geo, body.rest, pose.world(), template.kind, pose.n))
        pc, w = res["pose"], res["pose"]["worst"]
        if w:
            log("POSE_CHECK %s %s worst %s %.1f deg at frame %d (%d segments)%s"
                % (clip["name"], "FAIL" if pc["fail"] else "ok", w["bone"], w["deg"], w["frame"],
                   len(pose.lines), (" over %d: %s" % (pc["limit"], ", ".join(pc["fail"]))) if pc["fail"] else ""))
        for what, c in res["crossing"]["skin"].items():
            log("MESH_CHECK %s %s crosses on %d frames, worst %d" % (clip["name"], what, c["count"], c["worst"]))
        results[clip["name"]] = {"frames": pose.n, **res}
        log("retargeted", clip["name"], pose.n, "frames")

    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                             cwd=paths.REPO).stdout.strip()
    except Exception:  # noqa: BLE001
        sha = "?"
    run = {
        "when": datetime.datetime.now().isoformat(timespec="seconds"),
        "code": sha,
        "rig": rig_id,
        "source": source,
        "bvh_dir": bvh_dir,
        "settings": {k: v for k, v in settings.items()},
        "template": template.name,
        "from": from_dir,
        "follow": char.follow,
        "off": char.off,
        "bind_flags": C.bind_flags(vals, [u[0] for u in pairs_report["paired"]]) if pairs_report else {},
        "pairs": pairs_report,
        "bones_driven": len(pairs_report["paired"]) if pairs_report else 0,
        "clips": results,
        "points": {"head_bone": roles.get("head"), "head_top": body.tops.get("head")},
    }
    with open(os.path.join(out_dir, "run.json"), "w") as f:
        json.dump(run, f, indent=1)
    read_write.finish(tgt, mesh, out_dir, skip_glb=bool(os.environ.get("SKIP_GLB")), log=log)
    log("DONE")


if __name__ == "__main__":
    main(sys.argv[1:])
