"""Sinking: how deep a body stands in the ground, how much the ground slows it, the landing burial and the
climb out (docs/footprints/PLAN_deep_snow.md 2-4, PLAN_refactor_ground.md).

Mesh bodies (the hero) are cut by the mesh shader (mesh_clip); sprite bodies (monsters) are drawn lower
with the rows under the ground left out (sprite_cut), and hit there (sunk_shape).

The state is one GroundState on the body (`body.ground_state`, None until the ground first acts on it).
Only this module writes it; everything else reads through the accessors below, which take any object and
answer neutral (no sink, speed x1, not climbing) where there is no state. Imports neither footprints nor
spray: the landing sequence is run by its caller (abilities/leap_slam.py).
"""
from __future__ import annotations

import math

import pygame

import hit_core
import surfaces
from Settings import VIEW_ELEVATION_DEG

_NO_TINT = (1.0, 1.0, 1.0)


class GroundState:
    __slots__ = ("sink_px", "tint", "speed_mul", "climb", "goal", "feet", "height")

    def __init__(self):
        self.sink_px = 0.0          # how deep it stands in the ground, true px
        self.tint = _NO_TINT        # the band just above the cut (the material's shadow tint)
        self.speed_mul = 1.0        # the ground's slow under its feet (conditions.speed_of)
        self.climb = None           # climbing out of a buried landing: {"from", "t", "dur"[, "fresh"]}
        self.goal = 0.0             # the walking sink under its feet
        self.feet = None            # ground feet at the last update (teleport check); None: snap
        self.height = None          # a sprite body's height, true px (_sprite_height), taken once


def _state(body):
    state = getattr(body, "ground_state", None)
    if state is None:
        state = body.ground_state = GroundState()
    return state


# --- accessors: any object, neutral when it has no state ---------------------------------------------
def sink_px(body):
    """How deep `body` stands in the ground, true px."""
    state = getattr(body, "ground_state", None)
    return state.sink_px if state is not None else 0.0


def drawn_offset(body):
    """How far down the screen `body` is drawn for its sink: sink x cos(elev)."""
    sink = sink_px(body)
    return sink * math.cos(math.radians(VIEW_ELEVATION_DEG)) if sink else 0.0


def speed_mul(body):
    """The ground's slow under `body`'s feet (x the climb's while it climbs out)."""
    state = getattr(body, "ground_state", None)
    return state.speed_mul if state is not None else 1.0


def goal(body):
    """The walking sink under `body`'s feet, true px (what the sink eases or climbs to)."""
    state = getattr(body, "ground_state", None)
    return state.goal if state is not None else 0.0


def climbing(body):
    """Climbing out of a buried landing."""
    state = getattr(body, "ground_state", None)
    return state is not None and state.climb is not None


def mesh_clip(body):
    """(height px, band px, band tint) for backend.set_mesh_clip: the part of a sunk mesh under the ground
    is not drawn. (0, 0, white) = no clip."""
    sink = sink_px(body)
    if sink <= 0.0:
        return 0.0, 0.0, _NO_TINT
    return sink, surfaces.config()["sink_line_px"], body.ground_state.tint


def sprite_cut(body):
    """A sunk sprite body as it is drawn: (px down the screen, rows of its image shown, from the top). It is
    drawn that much lower and the rows that would be under the ground are left out. None: not sunk, or a
    mesh body (mesh_clip)."""
    state = getattr(body, "ground_state", None)
    if state is None or state.sink_px <= 0.0 or getattr(body, "mesh_skin", None) is not None:
        return None
    down = int(round(drawn_offset(body)))
    if down <= 0:
        return None
    from Support import ground_feet

    return down, max(int(ground_feet(body)[1]) - body.rect.top - down, 0)


_TOPS = {}      # (id(mask), rows) -> (mask, its top rows): the mask is held so its id is not reused


def sunk_shape(body):
    """The hit shape of a sunk sprite body: its frame mask where it is drawn (sprite_cut), the rows under
    the ground left out, so hidden legs can't be hit. None: not sunk (hit_core then uses mask at rect)."""
    cut = sprite_cut(body)
    mask = getattr(body, "mask", None)
    if cut is None or mask is None or mask.get_size() != body.rect.size:
        return None
    down, rows = cut
    key = (id(mask), rows)
    entry = _TOPS.get(key)
    if entry is None or entry[0] is not mask:
        top = pygame.Mask((mask.get_size()[0], rows))
        top.draw(mask, (0, 0))
        entry = _TOPS[key] = (mask, top)
    return hit_core.Shape(entry[1], body.rect.x, body.rect.y + down)


def end_climb(body):
    """Knockback ends a climb out of the snow (PLAN_deep_snow.md 4)."""
    state = getattr(body, "ground_state", None)
    if state is not None:
        state.climb = None


def plunge(body, frac, dur):
    """Into deep water off the ground (swimming.entry: a dive, a drop off a low edge): under to frac x height,
    then up to the walking (swim) sink over `dur`, as the climb out of a burial (update). Returns his ground
    feet, or None where the ground is off."""
    skin = getattr(body, "mesh_skin", None)
    if not surfaces.enabled or (skin is None and not _sprite_body(body)):
        return None
    from Support import ground_feet

    state = _state(body)
    if skin is not None:
        height = skin.height_px
    else:
        if state.height is None:
            state.height = _sprite_height(body)
        height = state.height
    state.sink_px = frac * height
    state.feet = ground_feet(body)
    state.climb = {"from": state.sink_px, "t": 0.0, "dur": dur, "fresh": True}
    return state.feet


def rise(body, dur):
    """Out of the water at a low edge (swimming: V): from the sink he has now to the walking sink where he
    stands over `dur` (update's climb)."""
    if not surfaces.enabled:
        return
    from Support import ground_feet

    state = _state(body)
    state.feet = ground_feet(body)
    state.climb = {"from": state.sink_px, "t": 0.0, "dur": dur, "fresh": True}


def clear(body):
    """No ground state (dead, or the ground is off)."""
    if getattr(body, "ground_state", None) is not None:
        body.ground_state = None


# --- the ground under a body ---------------------------------------------------------------------------
def _foot_materials(body, skin, cfg):
    """The material (or None) of each ground cell (mask_px) under his feet now: the posed points within the
    press height (press_height_frac) of his lowest point, put on the ground where the camera draws them. From
    the lowest point, not the ground: the run clip's feet never come that close to it."""
    import numpy as np

    import mesh_points
    from Support import mesh_ground_feet

    pack = skin.skin.pack
    scale = skin.height_px / max(pack.height_units, 1e-6)
    p = mesh_points.cloud(pack).posed(skin.skin.frame_index)
    z = p[:, 2] * scale
    q = p[z <= z.min() + cfg["press_height_frac"] * skin.height_px]
    yaw = math.radians(skin.yaw_deg())
    c, s = math.cos(yaw), math.sin(yaw)
    fx, fy = mesh_ground_feet(body)
    wx = fx + (q[:, 0] * c - q[:, 1] * s) * scale
    wy = fy - (q[:, 0] * s + q[:, 1] * c) * scale * surfaces.sin_elev()
    grid = int(cfg["mask_px"])
    cells = np.unique(np.stack([wx // grid, wy // grid], axis=1).astype(np.int64), axis=0)
    return [surfaces.material_at((cx + 0.5) * grid, (cy + 0.5) * grid) for cx, cy in cells]


def _sprite_body(body):
    """A body drawn as a sprite: it has a hitbox and an image."""
    return getattr(body, "hitbox", None) is not None and getattr(body, "image", None) is not None


def _sprite_height(body):
    """A sprite body's height, true px: the height of its figure on screen (the opaque rows of its frame)
    / cos(elev), so sink_frac hides the same share of it as of a mesh body."""
    return body.image.get_bounding_rect().height / math.cos(math.radians(VIEW_ELEVATION_DEG))


def _sprite_foot_materials(body, cfg):
    """The material (or None) of each ground cell (mask_px) under a sprite body's footprint
    (hit_core.foot_shape's box); a body without one: the cell at its ground feet."""
    from Support import ground_feet

    grid = int(cfg["mask_px"])
    foot = hit_core.foot_shape(body)
    if foot is None:
        return [surfaces.material_at(*ground_feet(body))]
    box = foot.rect
    return [surfaces.material_at((cx + 0.5) * grid, (cy + 0.5) * grid)
            for cy in range(box.top // grid, (box.bottom - 1) // grid + 1)
            for cx in range(box.left // grid, (box.right - 1) // grid + 1)]


def _mean(names, key, default, cfg):
    """The mean of materials.<name>.<key> over `names` (None, or a material without it: `default`)."""
    mats = cfg["materials"]
    return sum(mats[n].get(key, default) if n is not None else default for n in names) / len(names)


def update(body, dt):
    """Advance the body's sink toward the ground under its feet: eased at sink_rate_px_s; airborne 0; the
    first frame down and a teleport (> teleport_px) snap; dead, or the ground off: no state. Also its
    speed_mul, the mean speed_mul under its feet (PLAN_deep_snow.md 3; conditions.speed_of reads it). Mesh
    bodies, and sprite bodies (a hitbox and an image)."""
    skin = getattr(body, "mesh_skin", None)
    if (not surfaces.enabled or getattr(body, "is_dead", False)
            or (skin is None and not _sprite_body(body))):
        clear(body)
        return
    cfg = surfaces.config()
    if body.airborne:
        state = getattr(body, "ground_state", None)
        if state is not None:
            state.sink_px = 0.0
            state.feet = state.climb = None    # the first frame down snaps, or land() sets the depth
        return
    from Support import ground_feet, mesh_ground_feet

    state = _state(body)
    if skin is not None:
        feet = mesh_ground_feet(body)
        names = _foot_materials(body, skin, cfg)
        height = skin.height_px
    else:
        feet = ground_feet(body)
        names = _sprite_foot_materials(body, cfg)
        if state.height is None:
            state.height = _sprite_height(body)
        height = state.height
    goal_px = state.goal = _mean(names, "sink_frac", 0.0, cfg) * height
    state.speed_mul = _mean(names, "speed_mul", 1.0, cfg)
    prev = state.feet
    climb = state.climb
    if climb is not None:                      # climbing out of a landing: by time, eased; slower
        if not climb.pop("fresh", False):      # the landing frame keeps the landing sink
            climb["t"] += dt if dt and dt > 0 else 0.0
        k = min(climb["t"] / climb["dur"], 1.0) if climb["dur"] > 0 else 1.0
        state.sink_px = goal_px + (climb["from"] - goal_px) * 0.5 * (1.0 + math.cos(math.pi * k))
        state.speed_mul *= cfg["climb_speed_mul"]
        if k >= 1.0:
            state.climb = None
    elif prev is None or math.hypot(feet[0] - prev[0], feet[1] - prev[1]) > cfg["teleport_px"]:
        state.sink_px = goal_px
    else:
        step = cfg["sink_rate_px_s"] * (dt if dt and dt > 0 else 0.0)
        state.sink_px += max(-step, min(step, goal_px - state.sink_px))
    state.feet = feet
    name = surfaces.material_at(*feet)
    tint = cfg["materials"][name].get("shadow") if name is not None else None
    state.tint = tuple(tint) if tint else _NO_TINT


def land(body, charge):
    """A leap slam lands (PLAN_deep_snow.md 4): where the ground under his feet has a landing_sink_frac he
    is buried to max(walking sink, landing_sink_frac x height x charge) and climbs back to the walking sink
    over climb_out_s x charge (update). Returns (feet, depth px, hole radius px, spray colour or None) for
    the caller's hole and spray, or None where there is no burial. Mesh bodies only (sprite bodies: later)."""
    skin = getattr(body, "mesh_skin", None)
    if not surfaces.enabled or skin is None or charge <= 0:
        return None
    from Support import mesh_ground_feet

    cfg = surfaces.config()
    feet = mesh_ground_feet(body)
    name = surfaces.material_at(*feet)
    frac = cfg["materials"][name].get("landing_sink_frac", 0.0) if name is not None else 0.0
    if frac <= 0:
        return None
    h = skin.height_px
    walking = _mean(_foot_materials(body, skin, cfg), "sink_frac", 0.0, cfg) * h
    sink = max(walking, frac * h * charge)
    state = _state(body)
    state.sink_px, state.goal, state.feet = sink, walking, feet
    state.climb = {"from": sink, "t": 0.0, "dur": cfg["climb_out_s"] * charge, "fresh": True}
    return feet, sink, cfg["hole_radius_frac"] * h, cfg["materials"][name].get("spray")
