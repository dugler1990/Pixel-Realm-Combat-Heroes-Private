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


# --- contact (plan: 1. Contact) --------------------------------------------------------------------
# On when something set surfaces (a test scene now; a level's surface.json later).
enabled = False
debug_contact = False       # draw the contact texture over the ground (red)


class _Contact:
    target = None           # backend print target, or None
    origin = (0, 0)         # world px of texel (0, 0)
    texel = 2
    bodies = []             # (sprite, feet world) drawn this frame
    backend = None


contact = _Contact()


def before_ground(group, focus):
    """The contact pass: every mesh body near the ground, seen from below, into a camera-local texture.
    Runs once per frame before the ground draw (YsortCameraGroup.custom_draw)."""
    backend = group.backend
    contact.target = None
    contact.bodies = []
    if not enabled or not getattr(backend, "supports_prints", False):
        return
    from Support import mesh_feet_world

    cfg = config()
    texel = int(cfg["texel_px"])
    margin = int(cfg["view_margin_px"])
    view_w, view_h = backend.get_size()
    ox = (int(group.offset.x) - margin) // texel * texel
    oy = (int(group.offset.y) - margin) // texel * texel
    w = -(-(view_w + 2 * margin) // texel)
    h = -(-(view_h + 2 * margin) // texel)
    target = backend.print_target("contact", w, h)
    if target is None:
        return
    reach = pygame.Rect(ox, oy, w * texel, h * texel)
    fogged = group._fogged_buildings()
    backend.begin_print(target)
    try:
        for sprite in group.sprites():
            skin = getattr(sprite, "mesh_skin", None)
            if skin is None or getattr(sprite, "airborne", False):
                continue
            feet = mesh_feet_world(sprite)
            if not reach.collidepoint(feet) or not takes_prints(material_at(*feet)):
                continue
            if fogged and group._in_fog(sprite, focus, fogged):
                continue
            backend.set_print_press(cfg["press_height_frac"] * skin.height_px, cfg["press_curve"], texel)
            skin.draw(backend, (feet[0] - ox, feet[1] - oy), wearer=sprite)
            contact.bodies.append((sprite, feet))
    finally:
        backend.end_print()
    contact.target, contact.origin, contact.texel, contact.backend = target, (ox, oy), texel, backend


def after_ground(group):
    """Right after the ground chunks: the debug view (later: the draw layer)."""
    if contact.target is None or not debug_contact:
        return
    ox, oy = contact.origin
    t = contact.target
    group.backend.draw_print_debug(
        t, (ox - group.offset.x, oy - group.offset.y, t["w"] * contact.texel, t["h"] * contact.texel))


def read_contact():
    """(array (h, w), origin world px, texel px) of the last contact pass, or None. Tests only: a GPU stall."""
    if contact.target is None:
        return None
    return contact.backend.read_print_target(contact.target), contact.origin, contact.texel


def reset():
    """Off, no surfaces, nothing drawn."""
    global enabled, debug_contact
    enabled = False
    debug_contact = False
    clear_surfaces()
    contact.target = None
    contact.bodies = []
