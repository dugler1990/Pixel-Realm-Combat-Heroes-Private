"""Footprints: which ground takes prints, and the settings (docs/footprints/PLAN_footprints.md).

No GL here. Every number comes from config/footprints.json.
"""
from __future__ import annotations

import json
import os

import pygame

_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "footprints.json")
_config = None

# (rect, material), later entries win where they overlap.
_surfaces: list[tuple[pygame.Rect, str]] = []


def config() -> dict:
    global _config
    if _config is None:
        with open(_CONFIG_PATH, encoding="utf-8") as f:
            _config = json.load(f)
    return _config


def set_surface(rect, material):
    """World rect `rect` is `material` (a key of config()['materials'])."""
    if material not in config()["materials"]:
        raise KeyError(f"no material {material!r} in footprints.json")
    _surfaces.append((pygame.Rect(rect), material))


def clear_surfaces():
    _surfaces.clear()


def material_at(x, y):
    """The material at world (x, y), or None where nothing was set."""
    for rect, material in reversed(_surfaces):
        if rect.collidepoint(x, y):
            return material
    return None


def takes_prints(material):
    return material is not None and config()["materials"][material].get("thickness_px", 0) > 0
