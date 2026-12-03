"""Timed clip parts: a clip as named parts, each played by a game value from 0 to 1, not by the clock.

A part (clips.json, e.g. the jump's `timing`) is one of
    {"frames": [a, b], "curve": "linear" | "ease_out", "power": k}   clip frames a..b (from 1), by a value 0..1
    {"hold": f}                                                       one clip frame
The game says which part plays and its value (player_mesh: the leap's charge, time since launch). This module knows
nothing about any move.
"""
from __future__ import annotations


def eased(t, part):
    """The part's curve at t (0..1). ease_out: fast first, slowing to the end, 1 - (1 - t)^power."""
    t = min(1.0, max(0.0, float(t)))
    curve = part.get("curve", "linear")
    if curve == "linear":
        return t
    if curve == "ease_out":
        return 1.0 - (1.0 - t) ** float(part["power"])
    raise ValueError(f"unknown curve {curve!r}")


def part_frame(part, t, start=None):
    """The clip frame (from 1) the part shows at value t. Every frame of a..b gets an equal share of 0..1, so b
    shows before t reaches 1 (the shown frame is rounded down). `start` begins the part at another frame."""
    if "hold" in part:
        return int(part["hold"])
    a, b = (int(x) for x in part["frames"])
    if start is not None:
        a = int(start)
    n = b - a + 1
    if n <= 1:
        return b
    return a + min(int(eased(t, part) * n), n - 1)
