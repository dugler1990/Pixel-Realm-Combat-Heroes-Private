"""One worker tends one chinampa. Walk and haul use the shared jobs helpers."""

import pygame

from game_logging import get_debug_logger

from ..jobs import haul, walker
from ..jobs.haul import Carry
from .plot import FAILED, FULL, MUD, RIPE, STANDING, SUNK, THIN
from .task import ACT, CLEAR, CUT, DELIVER, DREDGE, HOLD, IDLE, SOW, WALK_HEARTH, WALK_PLOT

_rts_log = get_debug_logger("rts")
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
        worker.carry = None
        worker._tend_plot = None
        worker._tend_action = ""
        worker._tend_timer = 0.0
        worker.assigned_dropoff = None
        walker.clear(worker)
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
        worker.carry = None
        worker._tend_plot = None
        worker._tend_action = ""
        worker._tend_timer = 0.0
        walker.clear(worker)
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
        carry = getattr(worker, "carry", None)
        if carry is None:
            return 0
        return int(carry.pieces or 0)

    def _lookup_dropoff(self, worker, block):
        return haul.pick_dropoff(
            self.registry,
            worker,
            block.config.dropoff_kind,
            block.config.category,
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
        if worker.carry is not None:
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
            walker.plan(worker, self._dropoff_goal(dropoff), self._walk_grid_cache)
            return
        if job == "idle":
            if worker.tend_state != IDLE:
                worker.tend_state = IDLE
                worker.move_target = None
            return
        worker._tend_plot = index
        worker._tend_action = job
        worker.tend_state = WALK_PLOT
        walker.plan(worker, block.bank_points[index], self._walk_grid_cache)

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
                    if worker.carry is None:
                        worker.carry = Carry(block.config.category)
                    worker.carry.add(amount)
            elif action == CLEAR:
                plot.clear()
            block.mark_drawn()
        worker._tend_plot = None
        worker._tend_action = ""
        worker._tend_timer = 0.0
        self._choose(worker, block)

    def _deliver(self, worker, block):
        wallet = self._wallet_for(worker)
        haul.deliver(worker, wallet)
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
            if walker.step(
                worker,
                goal,
                _REACH,
                dt,
                self._walk_grid_cache,
                instant=self.instant_arrival,
            ):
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
            dropoff = worker.assigned_dropoff
            if dropoff is None or not haul.dropoff_still_there(
                self.registry, worker, dropoff, block.config.dropoff_kind
            ):
                dropoff = self._lookup_dropoff(worker, block)
                worker.assigned_dropoff = dropoff
            if dropoff is None:
                worker.tend_state = HOLD
                worker.assigned_dropoff = None
                worker.move_target = None
                return
            if walker.step(
                worker,
                self._dropoff_goal(dropoff),
                _REACH,
                dt,
                self._walk_grid_cache,
                instant=self.instant_arrival,
            ):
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
