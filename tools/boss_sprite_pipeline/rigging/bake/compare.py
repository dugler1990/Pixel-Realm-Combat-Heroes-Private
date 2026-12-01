"""Two bakes of one clip side by side, with numbers. No Blender.

    python -m tools.boss_sprite_pipeline.rigging.bake.compare <character> <clip> <snapshot>       snapshot vs current
    python -m tools.boss_sprite_pipeline.rigging.bake.compare <a.glb> <b.glb> [<a run.json> <b run.json>]

Motion: every bone's rotation (degrees) and position (metres, bone-local) from the split clip glbs, the worst over the
clip. Numbers: every number in the two run.json clip entries that is not the same.
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import numpy as np

from ..blocks import paths
from ..blocks.settings import Setting, defaults
from ..body.body_type import RENAMED
from ..rig.glb import CHUNK, HEADER

SETTINGS = [Setting("show", "int", "rows printed of each list", default=5, min=1)]
SNAPSHOT_ARGS = ("character", "clip", "snapshot")
FILE_ARGS = ("a glb", "b glb", "a run.json", "b run.json")


def read_clip(path) -> dict:
    """{(node, "rotation" | "translation"): (times, values)} of a clip glb's one animation."""
    raw = Path(path).read_bytes()
    head, chunk = struct.calcsize(HEADER), struct.calcsize(CHUNK)
    size = struct.unpack(CHUNK, raw[head:head + chunk])[0]
    g = json.loads(raw[head + chunk:head + chunk + size])
    blob = raw[head + chunk + size + chunk:]

    def accessor(i):
        a = g["accessors"][i]
        v = g["bufferViews"][a["bufferView"]]
        at = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        w = 1 if a["type"] == "SCALAR" else int(a["type"][-1])
        return np.frombuffer(blob, np.float32, a["count"] * w, at).reshape(a["count"], w).astype(float)     # animations are floats

    anims = g.get("animations") or []
    if len(anims) != 1:
        raise ValueError(f"{path}: {len(anims)} animations, want 1")
    out = {}
    for c in anims[0]["channels"]:
        s = anims[0]["samplers"][c["sampler"]]
        key = (g["nodes"][c["target"]["node"]].get("name"), c["target"]["path"])
        if key[1] in ("rotation", "translation"):
            out[key] = (accessor(s["input"])[:, 0], accessor(s["output"]))
    return out


def at_times(curve, times):
    t, v = curve
    return np.stack([np.interp(times, t, v[:, k]) for k in range(v.shape[1])], axis=1)


def motion(a: dict, b: dict) -> dict:
    """{"deg": [(bone, worst, seconds)...] worst first, "m": the same for positions, "only": channels in one bake}."""
    deg, met = [], []
    for key in sorted(set(a) & set(b)):
        times = np.union1d(a[key][0], b[key][0])
        x, y = at_times(a[key], times), at_times(b[key], times)
        if key[1] == "rotation":
            x, y = (q / np.linalg.norm(q, axis=1, keepdims=True) for q in (x, y))
            x = np.where((x * y).sum(axis=1, keepdims=True) < 0, -x, x)
            half = np.linalg.norm(x - y, axis=1) / 2             # accurate near zero, unlike acos of the dot
            off, out = np.degrees(2 * 2 * np.arcsin(np.clip(half, 0, 1))), deg
        else:
            off, out = np.linalg.norm(x - y, axis=1), met
        i = int(off.argmax())
        out.append((key[0], float(off[i]), float(times[i])))
    worst = lambda rows: sorted(rows, key=lambda r: -r[1])
    return {"deg": worst(deg), "m": worst(met), "only": sorted(set(a) ^ set(b))}


def flat(d, at="") -> dict:
    out = {}
    items = d.items() if isinstance(d, dict) else enumerate(d) if isinstance(d, list) else ()
    for k, v in items:
        p = f"{at}/{k}" if at else str(k)
        out.update(flat(v, p) if isinstance(v, (dict, list)) else {p: v})
    return out


def numbers(a: dict, b: dict) -> list:
    """[(name, a, b)] of every value that differs or is in one only."""
    x, y = flat(a), flat(b)
    return [(k, x.get(k), y.get(k)) for k in sorted(set(x) | set(y)) if x.get(k) != y.get(k)]


# a check's entry today -> where a bake from before 2026-11-23 has it (pose_check, body_check, mesh_check)
OLD_ENTRIES = {"bend": "joint_bend", "reach": "placement", "gap": "gap", "mirror": "left_right", "jolt": "pops",
               "slide": "foot_slide", "loop": "loop_seam"}
OLD_PLAIN = ("frame_time", "height", "head_end")


def renamed_parts(d):
    """d with every part renamed since (body_type.RENAMED), as a key or a value, in today's name, at any depth."""
    if isinstance(d, dict):
        return {RENAMED.get(k, k): renamed_parts(v) for k, v in d.items()}
    if isinstance(d, list):
        return [renamed_parts(v) for v in d]
    return RENAMED.get(d, d) if isinstance(d, str) else d


def new_names(entry: dict) -> dict:
    """One clip's entry of a run.json with one entry per check, in today's check and part names, whatever its age."""
    entry = renamed_parts(entry)
    if not set(entry) & {"pose_check", "body_check", "mesh_check"}:
        return entry
    body = entry.get("body_check") or {}
    off = {"skipped": body["skipped"]} if "skipped" in body else None
    out = {k: entry[k] for k in ("frames", "proportions", "lengths") if k in entry}
    if "pose_check" in entry:
        out["pose"] = entry["pose_check"]
    out.update({new: off or body[old] for new, old in OLD_ENTRIES.items() if off or old in body})
    out.update({k: body[k] for k in OLD_PLAIN if k in body})
    cross = {}
    if off or "inside" in body:
        cross["tubes"] = off or body["inside"]
    if entry.get("mesh_check") is not None:
        cross["skin"] = entry["mesh_check"]
    if cross:
        out["crossing"] = cross
    return out


def clip_entry(path) -> dict:
    run = json.loads(Path(path).read_text(encoding="utf-8"))
    return new_names(next(iter(run.get("clips", {}).values()), {}))


def files(cid: str, clip: str, snapshot: str) -> tuple:
    """(snapshot glb, current glb, snapshot run.json, current run.json)."""
    d = paths.character_dir(cid)
    n = json.loads((d / "character.json").read_text(encoding="utf-8"))["rig"]
    s = d / "snapshots" / snapshot / clip
    return (s / f"{clip}.glb", d / "view" / f"v{n}" / "clips" / f"{clip}.glb",
            s / "bake" / "run.json", d / "bakes" / clip / "run.json")


def report(a_glb, b_glb, a_run=None, b_run=None, show=defaults(SETTINGS)["show"]) -> list[str]:
    m = motion(read_clip(a_glb), read_clip(b_glb))
    lines = ["worst rotation: " + ", ".join(f"{b} {v:.4f} deg at {t:.2f} s" for b, v, t in m["deg"][:show]),
             "worst position: " + ", ".join(f"{b} {v:.7f} m at {t:.2f} s" for b, v, t in m["m"][:show])]
    if m["only"]:
        lines.append(f"in one bake only: {m['only'][:show]}")
    if a_run and b_run:
        diff = numbers(clip_entry(a_run), clip_entry(b_run))
        lines.append(f"numbers that differ: {len(diff)}")
        lines += [f"  {k}: {x} -> {y}" for k, x, y in diff[:show]]
    return lines


def main(argv):
    if len(argv) == len(SNAPSHOT_ARGS):
        argv = [str(p) for p in files(*argv)]
    if len(argv) not in (2, len(FILE_ARGS)):
        raise SystemExit(__doc__)
    print("\n".join(report(*argv)))


if __name__ == "__main__":
    main(sys.argv[1:])
