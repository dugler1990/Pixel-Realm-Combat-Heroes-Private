"""Every clip: the check of each clip's own motion, remembered by file. (Baking every clip moves here in step 7.)"""
from __future__ import annotations

import json
from pathlib import Path

from .. import sources
from ..body.types import HUMAN
from ..map.checks import crossing
from ..sources import bvh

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
