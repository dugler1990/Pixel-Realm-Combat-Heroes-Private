"""Swimming (Code/PLAN_swimming.md).

Depth is ground: the materials `shallow_water` (wading) and `water` (deep: swimming) in config/footprints.json,
sunk and slowed by sinking.py like deep snow. This module is the rest:
- which water edges he may walk across (hold_edges, from Entity.move): a cliff face is never walked onto, deep
  water is never walked out of onto plain ground (V climbs out), walking off plain ground into deep water drops
  him in (entry);
- the swim state (update, after sinking.update): `body.swimming`, the cold water on his temperature;
- V (try_v): dive off a cliff into deep water, or climb out at a low edge;
- the dive and the climb out as runtimes (busy / tick, from Player.update).
Attacks while swimming are refused in abilities/player_controller.py; swim fast pays stamina in Player.update.

Ground kinds: "deep" (water), "shallow" (shallow_water), "cliff", "land" (anything else, or no ground set).
Values: PLAN_swimming.md, proposed and accepted for now (Douglas 2026-12-06).
"""
from __future__ import annotations

import math

import pygame

import sinking
import surfaces
import temperature

WATER_K = 0.1              # cold water on the outer layer while he swims: 5 x damage_rules.AIR_K
V_REACH_PX = 24            # V finds the cliff (dive) or the low edge (climb out) this far ahead of his feet
DIVE_MAX_PX = 400          # deep water this far ahead past the cliff: a drawn face is screen px tall
DIVE_IN_PX = 24            # he lands this far past the water's edge
DIVE_BASE_S = 0.25         # the dive's time: base + distance / speed
DIVE_SPEED_PX_S = 500.0
DIVE_ARC_PX = 40           # the dive's rise at its middle (written into the hitbox, as the leap does)
ENTRY_DEPTH_FRAC = 1.0     # into deep water (a dive, a drop off a low edge): under to this x height ...
ENTRY_S = 0.6              # ... then up to the swim sink over this
CLIMB_IN_PX = 16           # climbing out puts his feet this far onto the land past the edge
CLIMB_OUT_S = 0.8
SPLASH_RIM_PX = 12         # the splash: the snow spray (footprints.json spray_*), from this ring, water colour

_KINDS = {"water": "deep", "shallow_water": "shallow", "cliff": "cliff"}
_BLOCKED = {("deep", "land"), ("deep", "cliff"), ("land", "cliff"), ("shallow", "cliff")}
_CARDINAL = {"right": (1.0, 0.0), "left": (-1.0, 0.0), "down": (0.0, 1.0), "up": (0.0, -1.0)}


def kind_at(x, y):
    """The ground kind at world (x, y)."""
    return _KINDS.get(surfaces.material_at(x, y), "land")


def crossing_allowed(a, b):
    """May his feet go from ground kind `a` to `b` by walking or swimming?"""
    return (a, b) not in _BLOCKED


def _feet(body):
    from Support import ground_feet

    return ground_feet(body)


def _on(body):
    return getattr(body, "swims", False) and surfaces.enabled and not getattr(body, "is_dead", False)


# --- walking across edges ---------------------------------------------------------------------------------
def hold_edges(body, x0, y0):
    """Entity.move, after the walls: a step its edges forbid is taken back (both axes, else the one that is
    allowed, so he slides along the edge). Walking off plain ground into deep water drops him in. Its sprite
    is still where the step started (x0, y0), so the feet there are ground_feet now."""
    if not _on(body) or body.airborne:
        return
    hb = body.hitbox
    x1, y1 = hb.x, hb.y
    if (x1, y1) == (x0, y0):
        return
    fx, fy = _feet(body)
    a = kind_at(fx, fy)
    to = (x0, y0)
    for nx, ny in ((x1, y1), (x1, y0), (x0, y1)):
        if (nx, ny) != (x0, y0) and crossing_allowed(a, kind_at(fx + nx - x0, fy + ny - y0)):
            to = (nx, ny)
            break
    if to != (x1, y1):
        hb.x, hb.y = to
        if to[0] == x0:
            body.velocity.x = 0.0
            body._carry_x = 0.0
        if to[1] == y0:
            body.velocity.y = 0.0
            body._carry_y = 0.0
    if to != (x0, y0) and a == "land" and kind_at(fx + to[0] - x0, fy + to[1] - y0) == "deep":
        body.plant_sprite_on_hitbox()
        entry(body)


def entry(body):
    """Into deep water off the ground: under (ENTRY_DEPTH_FRAC), up to the swim sink over ENTRY_S, a splash."""
    feet = sinking.plunge(body, ENTRY_DEPTH_FRAC, ENTRY_S)
    if feet is None:
        return
    import spray

    colour = surfaces.config()["materials"]["water"].get("spray")
    if colour is not None and spray.group is not None:
        spray.burst(spray.group, feet, SPLASH_RIM_PX, 1.0, colour, surfaces.config(), surfaces.sin_elev())


# --- the swim state -----------------------------------------------------------------------------------------
def update(body, now=None):
    """After sinking.update: he swims while his feet are on deep water (not in the air). Entering, cold water
    acts on him (a temperature source at the level's air, WATER_K); leaving, it stops."""
    deep = _on(body) and not body.airborne and kind_at(*_feet(body)) == "deep"
    if deep == bool(getattr(body, "swimming", False)):
        return
    body.swimming = deep
    now = pygame.time.get_ticks() if now is None else now
    if deep:
        air = float(getattr(getattr(body, "level", None), "air", 0.0) or 0.0)
        temperature.add_source(body, "water", air, WATER_K, now)
    else:
        temperature.remove_source(body, "water", now)


# --- V: dive, climb out -------------------------------------------------------------------------------------
def _facing(body):
    """A unit ground vector where he faces: the mesh hero's heading, else his 4-way direction."""
    skin = getattr(body, "mesh_skin", None)
    if skin is not None and getattr(skin, "facing_deg", None) is not None:
        a = math.radians(skin.facing_deg)
        return math.cos(a), math.sin(a)
    return _CARDINAL[body.get_direction_as_string()]


def _ahead(fx, fy, vx, vy, reach, step=4):
    """(distance, kind) every `step` px ahead of (fx, fy), out to `reach`."""
    for d in range(step, int(reach) + 1, step):
        yield d, kind_at(fx + vx * d, fy + vy * d)


def busy(body):
    return getattr(body, "_dive_runtime", None) is not None or getattr(body, "_climb_out_runtime", None) is not None


def try_v(body):
    """V: in deep water, climb out at a low edge ahead; on the ground, dive off a cliff ahead. True: started."""
    if not _on(body) or busy(body) or body.airborne:
        return False
    fx, fy = _feet(body)
    vx, vy = _facing(body)
    if getattr(body, "swimming", False):
        return _climb_out(body, fx, fy, vx, vy)
    return _dive(body, fx, fy, vx, vy)


def _dive(body, fx, fy, vx, vy):
    if kind_at(fx, fy) not in ("land", "cliff"):
        return False
    first = next(((d, k) for d, k in _ahead(fx, fy, vx, vy, V_REACH_PX) if k != "land"), None)
    if first is None or first[1] != "cliff":
        return False
    water = next((d for d, k in _ahead(fx, fy, vx, vy, DIVE_MAX_PX) if k == "deep"), None)
    if water is None:
        return False
    dist = water + DIVE_IN_PX
    if kind_at(fx + vx * dist, fy + vy * dist) != "deep":
        return False
    hb = body.hitbox
    body._dive_runtime = {"t": 0.0, "dur": DIVE_BASE_S + dist / DIVE_SPEED_PX_S, "from": (hb.x, hb.y),
                          "to": (hb.x + int(round(vx * dist)), hb.y + int(round(vy * dist)))}
    body.velocity.update(0, 0)
    body.direction.update(0, 0)
    body.running = False
    return True


def _climb_out(body, fx, fy, vx, vy):
    first = next(((d, k) for d, k in _ahead(fx, fy, vx, vy, V_REACH_PX) if k != "deep"), None)
    if first is None or first[1] != "land":
        return False
    dist = first[0] + CLIMB_IN_PX
    if kind_at(fx + vx * dist, fy + vy * dist) != "land":
        return False
    hb = body.hitbox
    hb.x += int(round(vx * dist))
    hb.y += int(round(vy * dist))
    body.plant_sprite_on_hitbox()
    body.velocity.update(0, 0)
    body.direction.update(0, 0)
    body.running = False
    sinking.rise(body, CLIMB_OUT_S)        # at the edge, still at the swim sink: up out of it
    body._climb_out_runtime = {"t": 0.0, "dur": CLIMB_OUT_S}
    return True


def tick(body, dt):
    """Player.update, instead of walking, while a dive or a climb out runs."""
    if dt is None or dt <= 0:
        from Settings import FPS

        dt = 1.0 / FPS
    body.distance_moved = 0.0
    dive = getattr(body, "_dive_runtime", None)
    if dive is not None:
        dive["t"] += dt
        k = min(dive["t"] / dive["dur"], 1.0)
        (x0, y0), (x1, y1) = dive["from"], dive["to"]
        arc = DIVE_ARC_PX * 4.0 * k * (1.0 - k)
        body.hitbox.x = int(round(x0 + (x1 - x0) * k))
        body.hitbox.y = int(round(y0 + (y1 - y0) * k - arc))
        body.plant_sprite_on_hitbox()
        if k >= 1.0:
            body._dive_runtime = None
            entry(body)
        return
    climb = getattr(body, "_climb_out_runtime", None)
    if climb is not None:
        climb["t"] += dt
        if climb["t"] >= climb["dur"]:
            body._climb_out_runtime = None
