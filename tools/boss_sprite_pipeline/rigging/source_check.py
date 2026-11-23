"""Source check: is a clip's own motion possible for a body, before it is mapped onto anyone.

The stick has no thickness, so an arm through its own head shows nothing until a character wears the clip
(roll_back_00: forearm 2.9 cm from the middle of its head at f18). Per frame, each forearm, hand and upper
arm against the line head -> head end, and each forearm and hand against the line hips -> neck; a
distance under the limit is inside any human. Limits in head lengths (the stick's head -> head end,
16.2 cm): HEAD 0.43 = 7 cm, TORSO 0.37 = 6 cm. Pure numpy, no Blender; result cached per BVH file.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import sources
from .sources import bvh
from .blocks.shapes import closest

HEAD, TORSO = 0.43, 0.37
VERSION = 1


def spans(frames: list) -> str:
    out = []
    for f in frames:
        if out and f == out[-1][1] + 1:
            out[-1][1] = f
        else:
            out.append([f, f])
    return ", ".join(f"f{a}-{b}" if a != b else f"f{a}" for a, b in out)


def check(text: str, source: str = "soma") -> list:
    """[{"what": "hand.L in head", "frames": [...], "span": "f18-19", "cm": closest}], empty = possible."""
    clip = bvh.read(text)
    pos = bvh.positions(clip)
    by = {r: j for j, r in sources.label(clip.names, source).items()}
    ends = getattr(sources.get(source), "ENDS", {})
    by.update({k: v for k, v in ends.items() if v in pos})
    if not all(r in by for r in ("head", "head_end", "root", "neck")):
        return []
    p = lambda r: pos[by[r]]
    unit = float(np.linalg.norm(p("head_end")[0] - p("head")[0]))
    out = []
    for s in (".L", ".R"):
        for part, a, b, vs in (("upper_arm", "upper_arm", "forearm", ("head",)), ("forearm", "forearm", "hand", ("head", "torso")),
                               ("hand", "hand", "hand_end", ("head", "torso"))):
            if a + s not in by or b + s not in by:
                continue
            for what in vs:
                c, d, lim = ("head", "head_end", HEAD) if what == "head" else ("root", "neck", TORSO)
                A, E, C, D = p(a + s), p(b + s), p(c), p(d)
                dist = np.array([np.linalg.norm(np.subtract(*closest(A[i], E[i], C[i], D[i]))) for i in range(len(A))])
                bad = np.flatnonzero(dist < lim * unit)
                if len(bad):
                    fr = [int(i) + 1 for i in bad]
                    out.append({"what": f"{part}{s} in {what}", "frames": fr, "span": spans(fr),
                                "head_lengths": round(float(dist.min()) / unit, 2)})
    return out


def check_all(clips: list, cache: Path) -> dict:
    """{clip id: problems} of [(clip id, bvh path, source)], remembered in the cache json by file size,
    time and this file's VERSION; only new or changed files are read. A missing or unreadable BVH is left out."""
    try:
        old = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    new, out = {}, {}
    for cid, bvh, source in clips:
        try:
            st = Path(bvh).stat()
            key = [VERSION, HEAD, TORSO, st.st_size, int(st.st_mtime)]
            hit = old.get(cid)
            new[cid] = hit if hit and hit["key"] == key else {"key": key, "problems": check(Path(bvh).read_text(), source)}
        except (OSError, ValueError, KeyError, IndexError):
            continue
        out[cid] = new[cid]["problems"]
    if new != old:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(new), encoding="utf-8")
    return out
