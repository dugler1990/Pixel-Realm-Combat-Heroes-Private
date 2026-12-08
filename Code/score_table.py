"""The best scores of Single map modes, on this computer (docs/game_modes/PLAN_step6_modes.md 5).

One table per level, mode and hero rule, the best `size` runs (score, then the shorter time first), in one
file beside the save slots: <saves>/scores.json (save_store.saves_dir()). Written the way the save store
writes a record: a sealed envelope (format and checksum), through a temporary file renamed over the old one.
A damaged file is logged and starts empty; never a crash.

Pure Python: no pygame.
"""
import logging
import os
import time

import save_store

FILE_NAME = "scores.json"
_log = logging.getLogger(__name__)


def path(root=None):
    return os.path.join(root or save_store.saves_dir(), FILE_NAME)


def key(level, mode, hero_rule):
    return f"{level}/{mode}/{hero_rule}"


def read(root=None):
    """{table key: [entry, ...]} as stored; {} when there is none or it cannot be read."""
    try:
        envelope = save_store.read_sealed(path(root))
    except save_store.SaveError as exc:
        _log.warning("scores: %s", exc)
        return {}
    if envelope is None:
        return {}
    data = envelope.get("data")
    return data if isinstance(data, dict) else {}


def best(level, mode, hero_rule, root=None):
    table = read(root).get(key(level, mode, hero_rule)) or []
    return table[0] if table else None


def _order(entry):
    return (-int(entry.get("score", 0)), float(entry.get("time_s", 0.0)))


def record(level, mode, hero_rule, entry, size, root=None, now=None):
    """Put `entry` ({"score", "time_s", ...}) into its table, keep the best `size`. Returns (place from 1 or
    None when it is not among them, the best entry before this one or None)."""
    tables = read(root)
    k = key(level, mode, hero_rule)
    table = list(tables.get(k) or [])
    before = table[0] if table else None
    entry = dict(entry, at=now if now is not None else time.time())
    table.append(entry)
    table.sort(key=_order)
    table = table[:max(1, int(size))]
    place = next((i + 1 for i, e in enumerate(table) if e is entry), None)
    tables[k] = table
    folder = os.path.dirname(path(root))
    os.makedirs(folder, exist_ok=True)
    try:
        save_store.write_json(path(root), save_store.seal({"format": save_store.FORMAT, "key": "scores",
                                                           "data": tables}))
    except OSError as exc:
        _log.warning("scores: not written: %s", exc)
    return place, before
