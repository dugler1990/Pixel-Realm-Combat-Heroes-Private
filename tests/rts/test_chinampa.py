import random

import pygame

from rts.build.states import BUILD_IDLE, CLEARING_SNOW
from rts.build.site import BuildSite
from rts.entities import DropoffBuilding, RtsWorker
from rts.farm.block import ChinampaBlock
from rts.farm.config import ChinampaConfig
from rts.farm.controller import TendController
from rts.farm.plot import (
    FAILED,
    FULL,
    MUD,
    RIPE,
    SOWN,
    SPOILED,
    STANDING,
    SUNK,
    THIN,
    Plot,
)
from rts.farm.task import ACT, HOLD
from rts.categories import FOOD
from rts.registry import RtsWorldRegistry
from rts.resources import ResourceWallet
from rts.tmx_config import dropoff_config
from rts.world_sim import RtsWorldSim

from fakes import FakeWorldAdapter


class _SeqRng:
    def __init__(self, values):
        self.values = list(values)
        self.index = 0

    def random(self):
        value = self.values[self.index]
        self.index += 1
        return value


def _pygame():
    pygame.init()
    if not pygame.display.get_surface():
        pygame.display.set_mode((1, 1))


def _hearth(registry, pos):
    return DropoffBuilding(pos, [], dropoff_config("village_hearth", "jungle_tribe"), registry)


def _block(registry, rng=None, pos=(400, 300)):
    cfg = ChinampaConfig(rng=rng)
    return ChinampaBlock(pos, [], cfg, registry, faction_id="jungle_tribe")


def _worker(pos):
    return RtsWorker(pos, [], "jungle_tribe", "worker_jungle")


def _controller(registry, wallet):
    controller = TendController(registry)
    controller.instant_arrival = True
    controller.set_wallet_resolver(lambda fid: wallet)
    return controller


def _tick_tend(controller, dt):
    """Plots grow in world_sim.tick now; tests that only drive Tend must advance them."""
    if controller.registry is not None:
        for block in controller.registry.all_farms():
            block.tick(dt)
    controller.update(dt)


class _BuildSpawnAdapter(FakeWorldAdapter):
    def __init__(self, registry):
        super().__init__()
        self._rts_registry = registry
        self.env = []
        self.obstacles = []

        class _LM:
            def __init__(self, host):
                self.host = host
                self.environment_interactables = host.env

            def register_obstacle_sprite(self, sprite, live=True):
                self.host.obstacles.append(sprite)

        self.level = type("Level", (), {"layout_manager": _LM(self)})()


def test_untended_plot_ripens_then_sinks():
    cfg = ChinampaConfig(rng=_SeqRng([0.1]))
    plot = Plot(cfg)
    plot.state = SOWN
    plot._timer = 0.01
    assert plot.update(0.02)
    assert plot.state == STANDING
    assert plot.roll == FULL
    plot._timer = 0.01
    assert plot.update(0.02)
    assert plot.state == RIPE
    plot._timer = 0.01
    assert plot.update(0.02)
    assert plot.state == SPOILED
    plot._timer = 0.01
    assert plot.update(0.02)
    assert plot.state == SUNK


def test_untended_mud_sinks_after_90s():
    plot = Plot(ChinampaConfig())
    plot.state = MUD
    plot._timer = 90
    assert not plot.update(89)
    assert plot.state == MUD
    assert plot.update(2)
    assert plot.state == SUNK


def test_cut_lands_in_mud_and_failed_clear_is_shorter():
    cfg = ChinampaConfig()
    assert cfg.clear_sec < cfg.cut_sec
    full = Plot(cfg)
    full.state = RIPE
    full.roll = FULL
    assert full.cut() == 9
    assert full.state == MUD
    thin = Plot(cfg)
    thin.state = RIPE
    thin.roll = THIN
    assert thin.cut() == 4
    assert thin.state == MUD
    blight = Plot(cfg)
    blight.state = STANDING
    blight.roll = FAILED
    assert blight.clear()
    assert blight.state == MUD


def test_ignored_failure_reaches_sunk():
    plot = Plot(ChinampaConfig(rng=_SeqRng([0.99])))
    plot.state = SOWN
    plot._timer = 0.01
    assert plot.update(0.02)
    assert plot.state == STANDING
    assert plot.roll == FAILED
    plot._timer = 0.01
    assert plot.update(0.02)
    assert plot.state == SPOILED
    plot._timer = 0.01
    assert plot.update(0.02)
    assert plot.state == SUNK


def test_seeded_rolls_hit_full_thin_and_failed():
    cfg = ChinampaConfig(rng=_SeqRng([0.1, 0.7, 0.95]))
    assert cfg.pick_roll() == FULL
    assert cfg.pick_roll() == THIN
    assert cfg.pick_roll() == FAILED


def test_tend_delivers_and_holds_without_a_hearth():
    _pygame()
    registry = RtsWorldRegistry()
    block = _block(registry, rng=_SeqRng([0.1, 0.1]))
    for plot in block.plots:
        plot.state = SOWN
        plot._timer = 300
    block.plots[0].state = RIPE
    block.plots[0].roll = FULL
    block.plots[0]._timer = 45
    block.plots[1].state = RIPE
    block.plots[1].roll = FULL
    block.plots[1]._timer = 45
    worker = _worker(block.bank_points[0])
    wallet = ResourceWallet()
    controller = _controller(registry, wallet)
    controller.assign(worker, block)
    for _ in range(40):
        _tick_tend(controller, 1.0)
    assert wallet.get(FOOD) == 0
    assert worker.tend_state == HOLD
    assert worker.carry.amount == 18
    _hearth(registry, block.idle_point)
    for _ in range(5):
        _tick_tend(controller, 1.0)
    assert wallet.get(FOOD) == 18
    assert worker.carry is None


def test_second_tender_replaces_the_first():
    _pygame()
    registry = RtsWorldRegistry()
    block = _block(registry)
    first = _worker((0, 0))
    second = _worker((20, 0))
    controller = _controller(registry, ResourceWallet())
    controller.assign(first, block)
    controller.assign(second, block)
    assert block.tender is second
    assert block.tender_id == id(second)
    assert id(first) not in controller.tasks
    assert id(second) in controller.tasks
    assert first.assigned_farm is None


def test_build_complete_spawns_chinampa_not_a_gather_node():
    _pygame()
    registry = RtsWorldRegistry()
    site = BuildSite(pygame.Rect(200, 200, 80, 80), "jungle_tribe", requires="lake_mud")
    registry.register_build_site(site)
    worker = RtsWorker(site.build_center, [], "jungle_tribe", "worker_jungle")
    registry.register_worker(worker)
    adapter = _BuildSpawnAdapter(registry)
    sim = RtsWorldSim()
    wallet = sim.get_wallet("jungle_tribe")
    wallet.set("material", 20)
    sim.build_controller.registry = registry
    sim.gather_controller.registry = registry
    sim.assign_build(worker, site, "chinampa", wallet=wallet, world_adapter=adapter)
    worker.rect.center = site.build_center
    worker.build_state = CLEARING_SNOW
    worker._build_timer = 0.001
    for _ in range(4):
        sim.build_controller.update(5.0, None)
    assert worker.build_state == BUILD_IDLE
    assert registry.nodes_for_faction("jungle_tribe") == []
    farms = registry.farms_for_faction("jungle_tribe")
    assert len(farms) == 1
    block = farms[0]
    assert block in adapter.obstacles
    assert all(point[1] > block.rect.bottom for point in block.bank_points)
    assert id(worker) in sim.tend_controller.tasks
    assert worker.assigned_farm is block
    assert id(worker) not in sim.gather_controller.tasks


def test_cancel_clears_the_tend_task():
    _pygame()
    registry = RtsWorldRegistry()
    block = _block(registry)
    worker = _worker(block.bank_points[0])
    sim = RtsWorldSim()
    sim.tend_controller.registry = registry
    sim.assign_tend(worker, block)
    assert worker.assigned_farm is block
    sim.cancel_worker_jobs(worker)
    assert worker.assigned_farm is None
    assert block.tender is None
    assert id(worker) not in sim.tend_controller.tasks


def test_bank_standoff_counts_as_arrived():
    """A worker standing just off the block can start work. 16px never did."""
    _pygame()
    registry = RtsWorldRegistry()
    block = _block(registry)
    point = block.bank_points[0]
    worker = _worker((point[0], point[1] + 40))
    controller = TendController(registry)
    controller.assign(worker, block)
    _tick_tend(controller, 0.05)
    assert worker.tend_state == ACT
    assert worker._tend_action == "dredge"

    far = _worker((point[0], point[1] + 200))
    controller.assign(far, block)
    _tick_tend(controller, 0.05)
    assert far.tend_state == "walk_plot"


def test_clear_timer_is_shorter_than_a_cut():
    _pygame()
    registry = RtsWorldRegistry()
    block = _block(registry)
    for plot in block.plots:
        plot.state = SOWN
        plot._timer = 300
    block.plots[0].state = STANDING
    block.plots[0].roll = FAILED
    block.plots[0]._timer = 60
    worker = _worker(block.bank_points[0])
    controller = _controller(registry, ResourceWallet())
    controller.assign(worker, block)
    _tick_tend(controller, 0.01)
    assert worker.tend_state == ACT
    assert worker._tend_action == "clear"
    assert worker._tend_timer == block.config.clear_sec

    block.plots[0].state = RIPE
    block.plots[0].roll = FULL
    block.plots[0]._timer = 45
    worker.carry = None
    controller.assign(worker, block)
    _tick_tend(controller, 0.01)
    assert worker._tend_action == "cut"
    assert worker._tend_timer == block.config.cut_sec


def _prime_steady(block):
    """Spread plots through a grow cycle so a 60 minute sample is not all startup."""
    cfg = block.config
    grow = cfg.sown_sec + cfg.standing_sec
    count = len(block.plots)
    for index, plot in enumerate(block.plots):
        elapsed = (index + 0.5) / count * grow
        if elapsed < cfg.sown_sec:
            plot.state = SOWN
            plot.roll = None
            plot._timer = cfg.sown_sec - elapsed
            continue
        plot._begin_standing()
        into = elapsed - cfg.sown_sec
        if plot.roll == FAILED:
            plot._timer = cfg.failed_standing_sec
        else:
            plot._timer = max(0.01, cfg.standing_sec - into)


def test_kept_up_block_feeds_about_four_mouths():
    _pygame()
    registry = RtsWorldRegistry()
    block = _block(registry, rng=random.Random(1))
    _prime_steady(block)
    _hearth(registry, block.idle_point)
    worker = _worker(block.bank_points[0])
    wallet = ResourceWallet()
    controller = _controller(registry, wallet)
    controller.assign(worker, block)
    minutes = 60
    for _ in range(minutes * 60):
        _tick_tend(controller, 1.0)
    rate = wallet.get(FOOD) / float(minutes)
    assert 3.2 <= rate <= 4.6, rate


def test_tend_on_a_real_grid_delivers_food():
    """Worker paths around the chinampa obstacle; plots leave sunk; food arrives."""
    from hashRect import HashableRect
    from navigation.walk_grid import WalkGrid
    from QuadTree import QuadTree, QuadTreeManager

    _pygame()
    cols, rows, cell = 16, 12, 50
    blocked = [[False] * cols for _ in range(rows)]
    # Chinampa centered near (400, 250); block its footprint on the grid.
    block_left, block_top = 6, 3
    block_w, block_h = 4, 2
    for row in range(block_top, block_top + block_h):
        for col in range(block_left, block_left + block_w):
            blocked[row][col] = True
    grid = WalkGrid(blocked, cell, cell, cols * cell, rows * cell)
    obstacles = pygame.sprite.Group()
    block_rect = pygame.Rect(
        block_left * cell, block_top * cell, block_w * cell, block_h * cell
    )
    wall = pygame.sprite.Sprite()
    wall.rect = block_rect
    obstacles.add(wall)
    quad = QuadTree(
        items=[HashableRect(block_rect)],
        depth=4,
        bounding_rect=pygame.Rect(0, 0, cols * cell, rows * cell),
        manager=QuadTreeManager(),
    )

    class _Cache:
        def get(self, footprint_w, footprint_h):
            return grid

    registry = RtsWorldRegistry()
    cfg = ChinampaConfig(rng=_SeqRng([0.1] * 12))
    cfg.dredge_sec = 0.4
    cfg.sow_sec = 0.25
    cfg.cut_sec = 0.35
    cfg.clear_sec = 0.2
    cfg.sown_sec = 2.5
    cfg.standing_sec = 3.0
    cfg.ripe_sec = 6.0
    cfg.mud_sink_sec = 20.0
    cfg.failed_standing_sec = 2.0
    cfg.spoil_sec = 1.5
    cfg.bank_margin = 64
    cfg.width = block_w * cell
    cfg.height = block_h * cell
    center = block_rect.center
    block = ChinampaBlock(center, [], cfg, registry, faction_id="jungle_tribe")
    hearth = DropoffBuilding(
        (center[0], block.rect.bottom + 120),
        [],
        dropoff_config("village_hearth", "jungle_tribe"),
        registry,
    )
    worker = RtsWorker(
        (center[0], block.rect.top - 40),
        [obstacles],
        "jungle_tribe",
        "worker_jungle",
    )
    wallet = ResourceWallet()
    controller = TendController(registry)
    controller.set_wallet_resolver(lambda fid: wallet)
    controller.set_navigation(walk_grid_cache=_Cache(), obstacle_quad_tree=quad)
    controller.assign(worker, block)
    saw_path = bool(worker._walk_path)

    for _ in range(1200):
        _tick_tend(controller, 0.05)
        if worker._walk_path:
            saw_path = True
        if worker.move_target is not None:
            worker.steer_toward(worker.move_target)
            if worker.status in ("move", "haul_ice") and worker.direction.length_squared() > 0:
                worker.move(worker.speed, quad, quad)
        if wallet.get(FOOD) > 0:
            break

    assert any(plot.state != SUNK for plot in block.plots)
    assert wallet.get(FOOD) > 0
    assert saw_path


def test_chinampa_walk_is_opt_in():
    from rts_validation_driver import RtsValidationDriver
    from rts_validation_runtime import RTS_VALIDATION_RUNTIME

    previous = list(RTS_VALIDATION_RUNTIME.scenario_filter)
    try:
        RTS_VALIDATION_RUNTIME.scenario_filter = ["all"]
        assert "chinampa_walk" not in RtsValidationDriver()._filtered_names()
        RTS_VALIDATION_RUNTIME.scenario_filter = ["chinampa_walk"]
        assert RtsValidationDriver()._filtered_names() == ["chinampa_walk"]
    finally:
        RTS_VALIDATION_RUNTIME.scenario_filter = previous
