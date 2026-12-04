import pygame

from rts.build.site import BuildSite
from rts.entities import DropoffBuilding, ResourceNode, RtsWorker
from rts.farm.block import ChinampaBlock
from rts.farm.config import ChinampaConfig
from rts.registry import RtsWorldRegistry
from rts.tmx_config import dropoff_config, resource_node_config
from rts.world_sim import RtsWorldSim


def _pygame():
    pygame.init()
    if not pygame.display.get_surface():
        pygame.display.set_mode((1, 1))


def test_assign_is_exclusive_across_gather_tend_build():
    _pygame()
    registry = RtsWorldRegistry()
    sim = RtsWorldSim()
    sim.set_registry(registry)
    worker = RtsWorker((0, 0), [], "jungle_tribe", "worker_jungle")
    registry.register_worker(worker)

    node = ResourceNode(
        (40, 0), [], resource_node_config("fruit_grove", "jungle_tribe"), registry
    )
    DropoffBuilding((0, 40), [], dropoff_config("village_hearth", "jungle_tribe"), registry)
    block = ChinampaBlock((200, 200), [], ChinampaConfig(), registry, faction_id="jungle_tribe")
    site = BuildSite(pygame.Rect(400, 400, 80, 80), "jungle_tribe", requires="lake_mud")
    registry.register_build_site(site)
    wallet = sim.get_wallet("jungle_tribe")
    wallet.set("material", 50)

    assert sim.assign_gather(worker, node, wallet)
    assert worker.job == "gather"
    assert id(worker) in sim.gather_controller.tasks
    assert id(worker) not in sim.tend_controller.tasks
    assert id(worker) not in sim.build_controller.tasks

    assert sim.assign_tend(worker, block)
    assert worker.job == "tend"
    assert id(worker) in sim.tend_controller.tasks
    assert id(worker) not in sim.gather_controller.tasks
    assert id(worker) not in sim.build_controller.tasks

    assert sim.assign_build(worker, site, "chinampa", wallet=wallet)
    assert worker.job == "build"
    assert id(worker) in sim.build_controller.tasks
    assert id(worker) not in sim.gather_controller.tasks
    assert id(worker) not in sim.tend_controller.tasks

    assert sim.assign_gather(worker, node, wallet)
    assert worker.job == "gather"
    assert id(worker) in sim.gather_controller.tasks
    assert id(worker) not in sim.build_controller.tasks

    assert sim.assign_tend(worker, block)
    sim.cancel_worker_jobs(worker)
    assert worker.job is None
    assert id(worker) not in sim.gather_controller.tasks
    assert id(worker) not in sim.tend_controller.tasks
    assert id(worker) not in sim.build_controller.tasks
    assert block.tender is None
