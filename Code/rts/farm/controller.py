"""One worker tends one chinampa. Movement matches the gather controller."""

import pygame

from game_logging import get_debug_logger
from navigation.grid_pathfinder import find_path
from navigation.unit_footprint import pathfinding_footprint_for_unit

from .plot import FAILED, FULL, MUD, RIPE, STANDING, SUNK, THIN
from .task import ACT, CLEAR, CUT, DELIVER, DREDGE, HOLD, IDLE, SOW, WALK_HEARTH, WALK_PLOT

_rts_log = get_debug_logger("rts")
# Same stand-off as gathering. 16px is inside the worker's body once the block
# is an obstacle, so a real walk never counted as arrived and the strips stayed sunk.
_REACH = 90.0


class TendController:
    def __init__(self, registry=None):
        self.registry = registry
        self.tasks = {}
        self.instant_arrival = False
        self._wallet_resolver = None
        self._walk_grid_cache = None
        self._obstacle_quad_tree = None

    def set_wallet_resolver(self, resolver):
        self._wallet_resolver = resolver

    def set_navigation(self, walk_grid_cache=None, obstacle_quad_tree=None):
        if walk_grid_cache is not None:
            self._walk_grid_cache = walk_grid_cache
        if obstacle_quad_tree is not None:
            self._obstacle_quad_tree = obstacle_quad_tree

    def _wallet_for(self, worker):
        if self._wallet_resolver is None or worker is None:
            return None
        return self._wallet_resolver(getattr(worker, "faction_id", ""))

    def _grid_for_unit(self, unit):
        if self._walk_grid_cache is None:
            return None
        fw, fh = pathfinding_footprint_for_unit(unit)
        return self._walk_grid_cache.get(fw, fh)

    def assign(self, worker, block):
        if worker is None or block is None:
            return False
        previous = getattr(block, "tender", None)
        if previous is not None and previous is not worker:
            self.cancel(previous)
        old_block = getattr(worker, "assigned_farm", None)
        if (
            old_block is not None
            and old_block is not block
            and getattr(old_block, "tender", None) is worker
        ):
            old_block.tender = None
            old_block.tender_id = None
        block.tender = worker
        block.tender_id = id(worker)
        worker.assigned_farm = block
        worker.tend_state = IDLE
        worker._tend_carry = []
        worker._tend_plot = None
        worker._tend_action = ""
        worker._tend_timer = 0.0
        worker._tend_path = []
        worker._tend_path_index = 0
        worker._tend_path_planned = False
        worker.assigned_dropoff = None
        self.tasks[id(worker)] = worker
        self._choose(worker, block)
        return True

    def cancel(self, worker):
        if worker is None:
            return
        block = getattr(worker, "assigned_farm", None)
        if block is not None and getattr(block, "tender", None) is worker:
            block.tender = None
            block.tender_id = None
        worker.assigned_farm = None
        worker.tend_state = IDLE
        worker._tend_carry = []
        worker._tend_plot = None
        worker._tend_action = ""
        worker._tend_timer = 0.0
        worker._tend_path = []
        worker._tend_path_index = 0
        worker._tend_path_planned = False
        worker.move_target = None
        self.tasks.pop(id(worker), None)

    def update(self, dt, obstacle_sprites=None, walk_grid_cache=None, obstacle_quad_tree=None):
        if walk_grid_cache is not None:
            self._walk_grid_cache = walk_grid_cache
        if obstacle_quad_tree is not None:
            self._obstacle_quad_tree = obstacle_quad_tree
        dt = float(dt or 0)
        if self.registry is not None:
            for block in self.registry.all_farms():
                block.update(dt)
        for worker in list(self.tasks.values()):
            self._step(worker, dt, obstacle_sprites)

    def _carry_count(self, worker):
        return len(getattr(worker, "_tend_carry", None) or [])

    def _lookup_dropoff(self, worker, block):
        if self.registry is None:
            return None
        return self.registry.find_nearest_dropoff(
            worker.faction_id,
            block.config.dropoff_kind,
            worker.rect.center,
        )

    def _next_job(self, worker, block):
        cfg = block.config
        if self._carry_count(worker) >= cfg.bundle_size:
            return "haul", None
        plots = block.plots

        def nearest(indexes):
            origin = worker.rect.center
            return min(
                indexes,
                key=lambda i: (block.bank_points[i][0] - origin[0]) ** 2
                + (block.bank_points[i][1] - origin[1]) ** 2,
            )

        ripe = [
            i
            for i, plot in enumerate(plots)
            if plot.state == RIPE and plot.roll in (FULL, THIN)
        ]
        if ripe:
            return CUT, nearest(ripe)
        blight = [
            i
            for i, plot in enumerate(plots)
            if plot.state == STANDING and plot.roll == FAILED
        ]
        if blight:
            return CLEAR, nearest(blight)
        sunk = [i for i, plot in enumerate(plots) if plot.state == SUNK]
        if sunk:
            return DREDGE, nearest(sunk)
        mud = [i for i, plot in enumerate(plots) if plot.state == MUD]
        if mud:
            return SOW, nearest(mud)
        if self._carry_count(worker) > 0:
            return "haul", None
        return "idle", None

    def _choose(self, worker, block):
        job, index = self._next_job(worker, block)
        if job == "haul":
            dropoff = self._lookup_dropoff(worker, block)
            if dropoff is None:
                worker.tend_state = HOLD
                worker.assigned_dropoff = None
                worker.move_target = None
                return
            worker.assigned_dropoff = dropoff
            worker.tend_state = WALK_HEARTH
            worker._tend_path_planned = False
            self._plan(worker, self._dropoff_goal(dropoff))
            return
        if job == "idle":
            if worker.tend_state != IDLE:
                worker.tend_state = IDLE
                worker.move_target = None
            return
        worker._tend_plot = index
        worker._tend_action = job
        worker.tend_state = WALK_PLOT
        worker._tend_path_planned = False
        self._plan(worker, block.bank_points[index])

    def _action_still_valid(self, block, worker):
        index = worker._tend_plot
        if index is None or index >= len(block.plots):
            return False
        plot = block.plots[index]
        action = worker._tend_action
        if action == CUT:
            return plot.state == RIPE and plot.roll in (FULL, THIN)
        if action == CLEAR:
            return plot.state == STANDING and plot.roll == FAILED
        if action == DREDGE:
            return plot.state == SUNK
        if action == SOW:
            return plot.state == MUD
        return False

    def _finish_action(self, worker, block):
        index = worker._tend_plot
        plot = block.plots[index] if index is not None else None
        action = worker._tend_action
        if plot is not None:
            if action == DREDGE:
                plot.dredge()
            elif action == SOW:
                plot.sow()
            elif action == CUT:
                amount = plot.cut()
                if amount:
                    worker._tend_carry.append(amount)
            elif action == CLEAR:
                plot.clear()
            block.mark_drawn()
        worker._tend_plot = None
        worker._tend_action = ""
        worker._tend_timer = 0.0
        self._choose(worker, block)

    def _deliver(self, worker, block):
        wallet = self._wallet_for(worker)
        amount = sum(worker._tend_carry)
        if wallet is not None and amount and block.config.category:
            wallet.add(block.config.category, amount)
        worker._tend_carry = []
        worker.assigned_dropoff = None
        self._choose(worker, block)

    def _step(self, worker, dt, obstacle_sprites):
        block = getattr(worker, "assigned_farm", None)
        if block is None:
            return
        state = worker.tend_state
        if state in (IDLE, HOLD):
            self._choose(worker, block)
            state = worker.tend_state
            if state in (IDLE, HOLD):
                return

        if state == WALK_PLOT:
            goal = None
            if worker._tend_plot is not None:
                goal = block.bank_points[worker._tend_plot]
            if self._move(worker, goal, dt, obstacle_sprites):
                if self._action_still_valid(block, worker):
                    worker.tend_state = ACT
                    worker._tend_timer = block.config.action_seconds(worker._tend_action)
                else:
                    self._choose(worker, block)
            return

        if state == ACT:
            worker.move_target = None
            worker._tend_timer -= dt
            if worker._tend_timer <= 0:
                self._finish_action(worker, block)
            return

        if state == WALK_HEARTH:
            dropoff = self._lookup_dropoff(worker, block)
            if dropoff is None:
                worker.tend_state = HOLD
                worker.assigned_dropoff = None
                worker.move_target = None
                return
            worker.assigned_dropoff = dropoff
            if self._move(worker, self._dropoff_goal(dropoff), dt, obstacle_sprites):
                worker.tend_state = DELIVER
                worker._tend_timer = 0.25
            return

        if state == DELIVER:
            worker.move_target = None
            worker._tend_timer -= dt
            if worker._tend_timer <= 0:
                self._deliver(worker, block)

    def _dropoff_goal(self, dropoff):
        if dropoff is None:
            return None
        return getattr(dropoff, "dropoff_point", None) or dropoff.rect.center

    def _plan(self, worker, goal):
        worker._tend_path = []
        worker._tend_path_index = 0
        worker._tend_path_planned = True
        if goal is None or self.instant_arrival or self._walk_grid_cache is None:
            return
        grid = self._grid_for_unit(worker)
        if grid is None:
            return
        path = find_path(grid, worker.rect.center, goal)
        if not path:
            _rts_log.warning("tend path failed worker@%s -> %s", worker.rect.center, goal)
            return
        path[-1] = pygame.math.Vector2(goal[0], goal[1])
        worker._tend_path = path

    def _move(self, worker, goal, dt, obstacle_sprites):
        if goal is None:
            return False
        if self.instant_arrival:
            worker.rect.center = (int(goal[0]), int(goal[1]))
            worker.move_target = None
            return True
        # The bank is a straight line just south of the block. A grid path
        # from that strip walks off around the obstacle and never arrives.
        if self._at(worker, goal):
            worker.move_target = None
            worker._tend_path = []
            worker._tend_path_index = 0
            return True
        worker.move_target = pygame.math.Vector2(goal)
        return False

    def _at(self, worker, target):
        pos = pygame.math.Vector2(worker.rect.center)
        goal = pygame.math.Vector2(target)
        return pos.distance_to(goal) <= _REACH
