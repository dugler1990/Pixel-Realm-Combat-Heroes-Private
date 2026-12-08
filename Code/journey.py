"""A journey's rules about places (docs/game_modes/PLAN_step5_world_map.md 3-6): spawn points walked
on, where he comes back after death, where he enters a level picked on the world map, and the in-game
menu's rows. Main2 calls these; they read and write the journey's progress record (save_store PROGRESS).

Kept in progress:
- "last_spawn": {"piece", "id"}: the last spawn point he walked onto, in any level (death brings him
  back there).
- "level_spawns": {piece: spawn point id}: per level, the last spawn point walked onto in it.
- "arrivals": {piece: [x, y]}: per level, where he last arrived in it across a border (game px, feet).
- "visited": the pieces he has been in (Main2 adds the level he is in on each save): unlocked.

Pure Python: no pygame, so the server and the tests can use it.
"""
import math

# A spawn point is a disc of this radius on the ground (game px): drawn that size in the level, and the
# hero has walked onto it when his feet are inside.
SPAWN_POINT_RADIUS_PX = 75

# The in-game menu (Esc in a level).
RESUME, SETTINGS, EXIT_TO_MENU = "Resume", "Settings", "Exit to menu"
GAME_MENU_ROWS = (RESUME, SETTINGS, EXIT_TO_MENU)

# How a level picked on the world map is entered (entry_point).
CURRENT, SPAWN, ARRIVAL, START = "current", "spawn", "arrival", "start"


def game_menu_rows():
    """The in-game menu's rows, top to bottom. The same in a match; Exit to menu ends it there."""
    return list(GAME_MENU_ROWS)


# --- spawn points -----------------------------------------------------------------------------------

def spawn_point_at(world, piece, feet, radius=SPAWN_POINT_RADIUS_PX):
    """The spawn point of `piece` his feet stand on (the nearest, if two overlap), else None."""
    best = None
    for point in world.spawn_points(piece):
        d = math.hypot(feet[0] - point.at[0], feet[1] - point.at[1])
        if d <= radius and (best is None or d < best[0]):
            best = (d, point)
    return None if best is None else best[1]


def reach_spawn_point(progress, point):
    """`progress` with `point` as the last spawn point walked onto, in its level and in all."""
    out = dict(progress)
    out["last_spawn"] = {"piece": point.piece, "id": point.id}
    out["level_spawns"] = dict(out.get("level_spawns") or {}, **{point.piece: point.id})
    return out


def note_arrival(progress, piece, feet):
    """`progress` with `feet` as where he last arrived in `piece`."""
    out = dict(progress)
    out["arrivals"] = dict(out.get("arrivals") or {}, **{piece: [float(feet[0]), float(feet[1])]})
    return out


def _usable(world, piece, is_built):
    return piece in world.levels and is_built(piece)


def respawn_target(world, progress, is_built, hero_class=None):
    """Where a hero who died comes back: (piece, position in its game px). The last spawn point he
    walked onto; if there is none (or its level is gone), his class's start in the world, at its first
    spawn point, or (piece, None) for the level's own player spawn. None when the world has no start."""
    last = (progress or {}).get("last_spawn") or {}
    if _usable(world, last.get("piece"), is_built):
        point = world.spawn_point(last["piece"], last.get("id"))
        if point is not None:
            return point.piece, point.at
    start = world.start(hero_class)
    if start is None:
        return None
    points = world.spawn_points(start[0])
    return (start[0], points[0].at) if points else (start[0], None)


def entry_point(world, progress, piece):
    """How he enters `piece` picked on the world map: (kind, position in its game px or None).
    - CURRENT: the level he is in; resumes where he stood (progress "position").
    - SPAWN: the last spawn point he walked onto in that level.
    - ARRIVAL: where he last arrived in it across a border.
    - START: the level's own start (position None)."""
    progress = progress or {}
    if piece == progress.get("piece") and progress.get("position") is not None:
        return CURRENT, tuple(progress["position"])
    point = world.spawn_point(piece, (progress.get("level_spawns") or {}).get(piece))
    if point is not None:
        return SPAWN, point.at
    arrived = (progress.get("arrivals") or {}).get(piece)
    if arrived is not None:
        return ARRIVAL, tuple(arrived)
    return START, None


def unlocked(world, progress, is_built):
    """The levels he can pick on the world map: those he has been in, still in the game."""
    return [p for p in (progress or {}).get("visited", []) if _usable(world, p, is_built)]


# --- the world map's arrows -------------------------------------------------------------------------

def step(centres, current, direction):
    """The level the arrow `direction` ((dx, dy), screen axes) moves to from `current`: of the others
    (`centres`: {piece: (x, y)}), the nearest within 45 degrees of the direction; if none is, the nearest
    anywhere on that side; else `current`."""
    if current not in centres:
        return current
    cx, cy = centres[current]
    dx, dy = direction
    in_cone, on_side = [], []
    for piece, (x, y) in centres.items():
        if piece == current:
            continue
        along = (x - cx) * dx + (y - cy) * dy
        across = abs((x - cx) * dy - (y - cy) * dx)
        if along <= 0:
            continue
        d = math.hypot(x - cx, y - cy)
        (in_cone if across <= along else on_side).append((d, piece))
    for group in (in_cone, on_side):
        if group:
            return min(group)[1]
    return current
