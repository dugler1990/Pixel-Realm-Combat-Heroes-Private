import time

import pygame

from game_logging import get_debug_logger

from ..entities.gather_states import (
    DELIVERING,
    GATHERING,
    HOLDING,
    IDLE,
    LOST,
    MOVING_TO_DROPOFF,
    MOVING_TO_NODE,
    WAITING_AT_NODE,
)
from ..jobs import haul, walker
from ..jobs.haul import Carry

_rts_log = get_debug_logger("rts")
_MOVE_LOG_INTERVAL = 0.5
_GATHER_REACH_RADIUS = 90.0


class GatherController:
    def __init__(self, registry=None):
        self.registry = registry
        self.tasks = {}
        self._wallet = None
        self._wallet_resolver = None
        self._last_logged_state = {}
        self._move_log_next = {}
        self._walk_grid_cache = None
        self._obstacle_quad_tree = None

    def set_wallet(self, wallet):
        self._wallet = wallet

    def set_wallet_resolver(self, resolver):
        """Callable(faction_id) -> ResourceWallet for per-faction delivery."""
        self._wallet_resolver = resolver

    def _wallet_for_worker(self, worker):
        if self._wallet_resolver is not None and worker is not None:
            fid = getattr(worker, "faction_id", "")
            wallet = self._wallet_resolver(fid)
            if wallet is not None:
                return wallet
        return self._wallet

    def set_navigation(self, walk_grid_cache=None, obstacle_quad_tree=None):
        if walk_grid_cache is not None:
            self._walk_grid_cache = walk_grid_cache
        if obstacle_quad_tree is not None:
            self._obstacle_quad_tree = obstacle_quad_tree

    def assign(self, worker, node, wallet=None):
        if worker is None or node is None:
            _rts_log.debug("assign rejected: worker=%s node=%s", worker, node)
            return False
        if not node.is_active():
            _rts_log.debug(
                "assign rejected: node inactive kind=%s", getattr(node, "node_kind", "")
            )
            return False
        if wallet is not None:
            self._wallet = wallet
        worker.assigned_node = node
        worker.assigned_dropoff = None
        worker.gather_lost = False
        worker.gather_state = MOVING_TO_NODE
        worker._registered = False
        worker._timer = 0.0
        worker.carry = None
        worker._dropoff_path_planned = False
        walker.clear(worker)
        self.tasks[id(worker)] = worker
        self._move_log_next.pop(id(worker), None)
        self._log_state(worker, "assign")
        _rts_log.debug(
            "assign ok worker@%s faction=%s -> node=%s cat=%s wallet_id=%s",
            worker.rect.center,
            worker.faction_id,
            getattr(node, "node_kind", "?"),
            node.resource_category,
            id(self._wallet),
        )
        if self._walk_grid_cache is not None and not walker.plan(
            worker, self._node_goal(worker, node), self._walk_grid_cache
        ):
            worker.gather_state = LOST
            worker.gather_lost = True
            _rts_log.warning(
                "assign: no path to node %s from %s",
                self._node_goal(worker, node),
                worker.rect.center,
            )
        return True

    def _node_goal(self, worker, node):
        if node is None:
            return None
        if hasattr(node, "gather_goal_for"):
            return node.gather_goal_for(worker)
        return node.gather_point

    def _dropoff_goal(self, dropoff):
        if dropoff is None:
            return None
        return getattr(dropoff, "dropoff_point", None) or dropoff.rect.center

    def cancel(self, worker):
        if worker is None:
            return
        if getattr(worker, "_registered", False) and worker.assigned_node is not None:
            worker.assigned_node.unregister_worker(worker)
        worker.assigned_node = None
        worker.assigned_dropoff = None
        worker.gather_state = IDLE
        worker._registered = False
        worker._dropoff_path_planned = False
        worker.carry = None
        walker.clear(worker)
        self.tasks.pop(id(worker), None)
        self._last_logged_state.pop(id(worker), None)
        _rts_log.debug(
            "gather cancel worker@%s", getattr(worker, "rect", None) and worker.rect.center
        )

    def update(self, dt, obstacle_sprites=None, wallet=None, walk_grid_cache=None, obstacle_quad_tree=None):
        if wallet is not None:
            self._wallet = wallet
        if walk_grid_cache is not None:
            self._walk_grid_cache = walk_grid_cache
        if obstacle_quad_tree is not None:
            self._obstacle_quad_tree = obstacle_quad_tree
        for worker in list(self.tasks.values()):
            self._step_worker(worker, float(dt or 0), obstacle_sprites)

    def _log_state(self, worker, reason=""):
        wid = id(worker)
        state = getattr(worker, "gather_state", "?")
        prev = self._last_logged_state.get(wid)
        if prev == state and reason not in ("assign", "deliver", "lost"):
            return
        self._last_logged_state[wid] = state
        _rts_log.debug(
            "gather state=%s worker@%s reason=%s lost=%s",
            state,
            worker.rect.center,
            reason,
            getattr(worker, "gather_lost", False),
        )

    def _begin_haul(self, worker, node):
        dropoff_kind = getattr(node, "dropoff_kind", "")
        category = getattr(worker.carry, "category", "") if worker.carry else ""
        dropoff = haul.pick_dropoff(self.registry, worker, dropoff_kind, category)
        worker.assigned_dropoff = dropoff
        worker._dropoff_path_planned = False
        if dropoff is None:
            worker.gather_state = HOLDING
            worker.move_target = None
            self._log_state(worker, "holding_no_dropoff")
            return
        worker.gather_state = MOVING_TO_DROPOFF
        self._log_state(worker, "gather_done")

    def _step_worker(self, worker, dt, obstacle_sprites):
        node = worker.assigned_node
        state = worker.gather_state

        if state == LOST:
            return

        if state == HOLDING:
            worker.move_target = None
            if node is None:
                return
            dropoff = haul.pick_dropoff(
                self.registry,
                worker,
                getattr(node, "dropoff_kind", ""),
                getattr(worker.carry, "category", "") if worker.carry else "",
            )
            if dropoff is None:
                return
            worker.assigned_dropoff = dropoff
            worker.gather_state = MOVING_TO_DROPOFF
            worker._dropoff_path_planned = False
            self._log_state(worker, "dropoff_found")
            state = MOVING_TO_DROPOFF

        if state == MOVING_TO_NODE:
            if not worker._registered:
                if node.has_free_slot() and node.register_worker(worker):
                    worker._registered = True
                else:
                    worker.gather_state = WAITING_AT_NODE
                    return
            if walker.step(
                worker,
                self._node_goal(worker, node),
                _GATHER_REACH_RADIUS,
                dt,
                self._walk_grid_cache,
            ):
                worker.gather_state = GATHERING
                worker._timer = node.gather_duration
                self._log_state(worker, "at_node")
            return

        if state == WAITING_AT_NODE:
            worker.move_target = None
            if node.has_free_slot() and node.register_worker(worker):
                worker._registered = True
                worker.gather_state = MOVING_TO_NODE
                if self._walk_grid_cache is not None:
                    walker.plan(
                        worker, self._node_goal(worker, node), self._walk_grid_cache
                    )
            return

        if state == GATHERING:
            worker.move_target = None
            worker._timer -= dt
            if worker._timer <= 0:
                node.complete_gather_cycle()
                if worker._registered:
                    node.unregister_worker(worker)
                    worker._registered = False
                worker.carry = Carry(node.resource_category)
                worker.carry.add(node.yield_amount)
                self._begin_haul(worker, node)
            return

        if state == MOVING_TO_DROPOFF:
            dropoff_kind = getattr(node, "dropoff_kind", "") if node is not None else ""
            category = getattr(worker.carry, "category", "") if worker.carry else ""
            dropoff = worker.assigned_dropoff
            if dropoff is None or not haul.dropoff_still_there(
                self.registry, worker, dropoff, dropoff_kind
            ):
                dropoff = haul.pick_dropoff(self.registry, worker, dropoff_kind, category)
                worker.assigned_dropoff = dropoff
                worker._dropoff_path_planned = False
            if dropoff is None:
                worker.gather_state = HOLDING
                worker.move_target = None
                self._log_state(worker, "holding_no_dropoff")
                return
            if not worker._dropoff_path_planned:
                worker._dropoff_path_planned = True
                drop_goal = self._dropoff_goal(dropoff)
                if self._walk_grid_cache is not None and not walker.plan(
                    worker, drop_goal, self._walk_grid_cache
                ):
                    worker.gather_state = LOST
                    worker.gather_lost = True
                    self._log_state(worker, "path_failed_dropoff")
                    return
            if walker.step(
                worker,
                self._dropoff_goal(dropoff),
                _GATHER_REACH_RADIUS,
                dt,
                self._walk_grid_cache,
            ):
                worker.gather_state = DELIVERING
                worker._timer = 0.25
                self._log_state(worker, "at_dropoff")
            return

        if state == DELIVERING:
            worker.move_target = None
            worker._timer -= dt
            if worker._timer > 0:
                return
            dropoff = worker.assigned_dropoff
            category = getattr(worker.carry, "category", "") if worker.carry else ""
            if dropoff is not None and not dropoff.accepts(category):
                worker.gather_state = LOST
                worker.gather_lost = True
                self._log_state(worker, "dropoff_reject")
                _rts_log.warning(
                    "gather LOST: dropoff %s rejects %s",
                    dropoff.dropoff_kind,
                    category,
                )
                return
            amount = getattr(worker.carry, "amount", 0) if worker.carry else 0
            wallet = self._wallet_for_worker(worker)
            delivered = haul.deliver(worker, wallet)
            if delivered:
                self._log_state(worker, "deliver")
            if node is not None and hasattr(node, "drain_ice"):
                node.drain_ice(amount)
            worker.assigned_dropoff = None
            if node is None or not node.is_active():
                worker.gather_state = LOST
                return
            worker._dropoff_path_planned = False
            if node.has_free_slot() and node.register_worker(worker):
                worker._registered = True
                worker.gather_state = MOVING_TO_NODE
                if self._walk_grid_cache is not None:
                    walker.plan(
                        worker, self._node_goal(worker, node), self._walk_grid_cache
                    )
            else:
                worker.gather_state = WAITING_AT_NODE

    def find_dropoff(self, sprites, building_type):
        for sprite in sprites:
            if getattr(sprite, "kind", "") == "rts_building":
                if getattr(sprite, "dropoff_kind", "") == str(building_type):
                    return sprite
        return None
