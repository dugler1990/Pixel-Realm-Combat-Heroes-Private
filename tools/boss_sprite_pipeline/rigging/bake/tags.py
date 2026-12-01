"""Review labels, for logging only: what a clip is good for. Nothing reads them to bake or play.

Two files in anim_library/:
  moves.json  the move list, one for all characters. A move is "stance/kind/move" (any/core/idle,
              sword_1h/attack/slash_1). "characters": {id: [prefixes]} limits what a character is offered
              (demon: ["any/core"]); a character not listed is offered every move.
  tags.json   the labels. A label is "potential", "garbage" or a move; a clip may have several.
              "source": {clip: [labels]}        the stick clip, the same for every character
              "mapped": {character: {clip: [{"version", "stamp", "labels", "at"}]}}
                        one mapping: "live" (the bake) or a snapshot name, stamped like the penetration paint
                        (paint_crossing.stamp). A remap changes the stamp: the old labels stay in the file as
                        history and are not shown as this mapping's.
"""
from __future__ import annotations

import json
import threading
import time

from ..blocks import paths
from . import paint_crossing as PC

STATUS = ("potential", "garbage")
PARTS = ("stance", "kind", "move")          # a move's path
SEED = {
    "_about": "Move list for the review labels (rigging/bake/tags.py). A move is stance/kind/move. "
              "characters: {id: [prefixes]} limits what a character is offered; not listed = every move.",
    "stances": ["any", "unarmed", "martial_arts", "sword_1h"],
    "moves": ["any/core/idle", "any/core/move", "any/core/attack", "any/evasion/slide", "any/evasion/leap_slam"],
    "characters": {"demon": ["any/core"]},
}
_LOCK = threading.Lock()


def _dir():
    return paths.generated() / "bosses" / "anim_library"


def _read(name, empty):
    p = _dir() / name
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else json.loads(json.dumps(empty))


def _write(name, data):
    p = _dir() / name
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
    tmp.replace(p)


def moves() -> dict:
    return _read("moves.json", SEED)


def add_move(move: str) -> dict:
    """Add stance/kind/move to the list (its stance too, when new)."""
    parts = move.strip().strip("/").split("/")
    if len(parts) != len(PARTS) or not all(parts):
        raise ValueError("a move is stance/kind/move, e.g. sword_1h/attack/slash_1")
    move = "/".join(parts)
    with _LOCK:
        m = moves()
        if parts[0] not in m["stances"]:
            m["stances"].append(parts[0])
        if move not in m["moves"]:
            m["moves"].append(move)
        _write("moves.json", m)
    return m


def _version_stamp(character_id, clip_id, version):
    base, clip, _ = PC.files(character_id, clip_id, None if version == "live" else version)
    try:
        return PC.stamp(character_id, base, clip)
    except OSError:
        return None


def get(clip_id: str, character_id: str | None, version: str | None) -> dict:
    """The clip's source labels; this mapping's labels (current stamp only); older or other mappings' as history."""
    t = _read("tags.json", {"source": {}, "mapped": {}})
    out = {"source": t["source"].get(clip_id, []), "mapped": None, "history": []}
    if not character_id:
        return out
    now = _version_stamp(character_id, clip_id, version) if version else None
    out["mapped_exists"] = now is not None
    for e in t["mapped"].get(character_id, {}).get(clip_id, []):
        if version and e["version"] == version and now is not None and e["stamp"] == now:
            out["mapped"] = e["labels"]
        else:
            out["history"].append({"version": e["version"], "labels": e["labels"], "at": e.get("at"),
                                   "old": e["version"] == version})
    return out


def set_labels(clip_id: str, labels: list, character_id: str | None = None, version: str | None = None) -> dict:
    """Source labels (no character) or one mapping's (character and version: "live" or a snapshot name)."""
    known = set(STATUS) | set(moves()["moves"])
    bad = [x for x in labels if x not in known]
    if bad:
        raise ValueError("unknown labels: " + ", ".join(bad))
    labels = list(dict.fromkeys(labels))
    with _LOCK:
        t = _read("tags.json", {"source": {}, "mapped": {}})
        if not character_id:
            if labels:
                t["source"][clip_id] = labels
            else:
                t["source"].pop(clip_id, None)
        else:
            stamp = _version_stamp(character_id, clip_id, version)
            if stamp is None:
                raise ValueError(f"no {version} mapping of {clip_id} on {character_id}")
            rows = t["mapped"].setdefault(character_id, {}).setdefault(clip_id, [])
            rows[:] = [e for e in rows if not (e["version"] == version and e["stamp"] == stamp)]
            if labels:
                rows.append({"version": version, "stamp": stamp, "labels": labels,
                             "at": time.strftime("%Y-%m-%d %H:%M")})
            if not rows:
                del t["mapped"][character_id][clip_id]
        _write("tags.json", t)
    return get(clip_id, character_id, version)


def summary(character_id: str) -> dict:
    """{label: {"source": [clips], "mapped": [clip@version]}}, the mapped ones only where still current."""
    t = _read("tags.json", {"source": {}, "mapped": {}})
    out = {}
    for clip, labels in t["source"].items():
        for x in labels:
            out.setdefault(x, {"source": [], "mapped": []})["source"].append(clip)
    for clip, rows in t["mapped"].get(character_id, {}).items():
        for e in rows:
            if _version_stamp(character_id, clip, e["version"]) != e["stamp"]:
                continue
            for x in e["labels"]:
                out.setdefault(x, {"source": [], "mapped": []})["mapped"].append(f"{clip}@{e['version']}")
    return out
