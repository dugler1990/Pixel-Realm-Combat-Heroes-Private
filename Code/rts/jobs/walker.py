"""Shared path plan / step / clear for gather, tend, and build."""

import pygame

from game_logging import get_debug_logger
from navigation.grid_pathfinder import find_path
from navigation.unit_footprint import pathfinding_footprint_for_unit

_rts_log = get_debug_logger("rts")
_STUCK_REPLAN_SECONDS = 2.0
_STUCK_MOVE_PX = 4.0


def clear(worker):
    worker._walk_path = []
    worker._walk_index = 0
    worker._walk_goal = None
    worker._walk_still_time = 0.0
    worker._walk_still_pos = None
    worker.move_target = None


def plan(worker, goal, walk_grid_cache) -> bool:
    """Copy of GatherController._plan_path_to, stored on the shared walk fields."""
    if goal is None:
        worker._walk_path = []
        worker._walk_index = 0
        return False
    grid = None
    if walk_grid_cache is not None:
        fw, fh = pathfinding_footprint_for_unit(worker)
        grid = walk_grid_cache.get(fw, fh)
    if grid is None:
        worker._walk_path = []
        worker._walk_index = 0
        _rts_log.warning(
            "path failed worker@%s -> %s reason=no walk grid for footprint",
            worker.rect.center,
            goal,
        )
        return False
    path = find_path(grid, worker.rect.center, goal)
    if not path:
        worker._walk_path = []
        worker._walk_index = 0
        _rts_log.warning(
            "path failed worker@%s -> %s",
            worker.rect.center,
            goal,
        )
        return False
    path[-1] = pygame.math.Vector2(goal[0], goal[1])
    worker._walk_path = path
    worker._walk_index = 0
    worker._walk_goal = (int(goal[0]), int(goal[1]))
    worker._walk_still_time = 0.0
    worker._walk_still_pos = pygame.math.Vector2(worker.rect.center)
    _rts_log.debug(
        "path plan %d waypoints worker@%s -> %s",
        len(path),
        worker.rect.center,
        goal,
    )
    return True


def step(worker, goal, reach, dt, walk_grid_cache, instant=False) -> bool:
    """Return True once arrived at goal within reach. Sets move_target while walking."""
    if goal is None:
        return False
    if instant:
        worker.rect.center = (int(goal[0]), int(goal[1]))
        clear(worker)
        return True

    goal_tuple = (int(goal[0]), int(goal[1]))
    if goal_tuple != getattr(worker, "_walk_goal", None):
        if not plan(worker, goal, walk_grid_cache):
            worker._walk_goal = goal_tuple
            worker._walk_path = []
            worker._walk_index = 0

    path = getattr(worker, "_walk_path", None) or []
    idx = int(getattr(worker, "_walk_index", 0))
    on_last = path and idx >= len(path) - 1
    if path and idx < len(path) and not on_last:
        target = (int(path[idx].x), int(path[idx].y))
    elif on_last and goal is not None:
        target = goal_tuple
    elif path and idx < len(path):
        target = (int(path[idx].x), int(path[idx].y))
    else:
        target = goal_tuple

    pos = pygame.math.Vector2(worker.rect.center)
    target_vec = pygame.math.Vector2(target)
    if pos.distance_to(target_vec) <= float(reach):
        if path and idx < len(path) - 1:
            worker._walk_index = idx + 1
            worker._walk_still_time = 0.0
            worker._walk_still_pos = pygame.math.Vector2(worker.rect.center)
            return False
        clear(worker)
        return True

    worker.move_target = pygame.math.Vector2(target)
    still_pos = getattr(worker, "_walk_still_pos", None)
    if still_pos is None or pos.distance_to(still_pos) > _STUCK_MOVE_PX:
        worker._walk_still_time = 0.0
        worker._walk_still_pos = pos
    else:
        worker._walk_still_time = float(getattr(worker, "_walk_still_time", 0.0)) + float(dt or 0)
        if worker._walk_still_time >= _STUCK_REPLAN_SECONDS:
            _rts_log.debug("path replan worker@%s reason=stuck", worker.rect.center)
            plan(worker, goal, walk_grid_cache)
            worker._walk_still_time = 0.0
            worker._walk_still_pos = pygame.math.Vector2(worker.rect.center)
    return False
