"""Death on a journey (PLAN_step5_world_map.md 4): he comes back with full health and energy and keeps his
wounds, conditions, venoms, experience, gold and items; deaths +1. On level 6 built headless (client
path), as Main2._respawn does it."""

import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (REPO_ROOT / "Code", REPO_ROOT / "Server"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pygame  # noqa: E402
import pytest  # noqa: E402

pygame.init()
pygame.display.set_mode((1280, 720))

import hero_record  # noqa: E402
import hero_rules  # noqa: E402
import venom  # noqa: E402
from headless_level import build_headless_level  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_software_display():
    pygame.display.quit()
    pygame.display.init()
    pygame.display.set_mode((1280, 720))
    yield


def test_back_from_death_full_health_and_energy_wounds_and_conditions_kept():
    level = build_headless_level(level_number=6, is_server=False)
    hero = level.player
    now = pygame.time.get_ticks()
    hero.wounds.hit("arm_l", 10.0, now)
    hero.wounds.hit("leg_r", 100.0, now)                 # broken
    level.condition_clock.start(hero, "haste", now)
    assert venom.start(hero, "snake_venom", 1.0, now)
    hero.exp, hero.gold, hero.energy = 345, 21, 3.0
    limbs, broken = dict(hero.wounds.limb_hp), set(hero.wounds.broken)
    before = hero_record.write(hero, now=now)

    hero.health = 0
    hero.die()
    assert hero.is_dead and hero.health == 0
    assert hero_record.afflictions(hero, now)["conditions"] == []     # dying dropped them...
    assert hero.afflictions_at_death["conditions"] and hero.afflictions_at_death["venoms"]   # ...kept here

    hero_rules.count_death(hero)                        # as Main2._respawn
    hero_rules.revive(hero)
    hero_record.restore_afflictions(hero, hero.afflictions_at_death, now)
    assert not hero.is_dead
    assert hero.health == hero.stats["health"] and hero.energy == hero.stats["energy"]
    assert hero.wounds.limb_hp == limbs and hero.wounds.broken == broken
    assert (hero.exp, hero.gold) == (345, 21)
    after = hero_record.write(hero, now=now)
    assert [c["name"] for c in after["conditions"]] == [c["name"] for c in before["conditions"]]
    assert set(after["venoms"]) == set(before["venoms"])
    assert after["items"] == before["items"]
    assert after["counters"]["deaths"] == 1
