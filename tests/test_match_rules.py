"""Single map modes (Code/match_rules.py, docs/game_modes/PLAN_step6_modes.md): the rules object of each mode,
looked up from the match's mode and the level, run against a stand-in level (pure rules), and on level 6
built headless where the real level is needed (the smallest level the headless tests build)."""

import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (REPO_ROOT / "Code", REPO_ROOT / "Server"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pytest  # noqa: E402

import match_rules  # noqa: E402
from game_session import ARCADE, ENDLESS, SKIRMISH, STRONGHOLD  # noqa: E402

NEW_LEVELS = (15, 16, 17, 18)


# --- lookup -----------------------------------------------------------------------------------------

def test_the_four_new_levels_offer_every_mode_and_others_skirmish_only():
    for number in NEW_LEVELS:
        assert match_rules.modes_for(number) == [SKIRMISH, STRONGHOLD, ENDLESS, ARCADE]
    for number in (6, 14, 99):
        assert match_rules.modes_for(number) == [SKIRMISH]


def test_rules_per_mode_none_for_skirmish_or_a_mode_the_level_lacks():
    assert match_rules.rules_for(SKIRMISH, 15) is None
    assert match_rules.rules_for(None, 15) is None
    assert match_rules.rules_for(STRONGHOLD, 6) is None
    assert isinstance(match_rules.rules_for(STRONGHOLD, 15), match_rules.Stronghold)
    assert isinstance(match_rules.rules_for(ENDLESS, 16), match_rules.EndlessStronghold)
    assert isinstance(match_rules.rules_for(ARCADE, 18), match_rules.Arcade)
    for mode in (STRONGHOLD, ENDLESS, ARCADE):
        rules = match_rules.rules_for(mode, 17)
        assert rules.mode == mode and rules.spawn_areas is False and rules.result is None


def test_the_rules_clock_counts_only_ticks():
    rules = match_rules.rules_for(ARCADE, 15)
    for _ in range(10):
        rules.tick(None, 0.5)
    assert rules.time == pytest.approx(5.0)
    assert rules.view()["time_s"] == pytest.approx(5.0)


# --- a stand-in level -------------------------------------------------------------------------------

class FakeHeart:
    def __init__(self, centre, health):
        self.centre = (int(round(centre[0])), int(round(centre[1])))
        self.health = self.max_health = float(health)
        self.is_dead = False


class FakeEnemy:
    def __init__(self, monster, feet, wave, goal, exp=10):
        self.monster_name, self.feet, self.match_wave, self.march_goal = monster, feet, wave, goal
        self.exp = exp


class FakeLevel:
    """What the rules call on a level, recorded."""

    def __init__(self, land=None):
        self.land = land
        self.heart = None
        self.spawned = []
        self.bodies = {"local": object()}

    def land_outline(self):
        return self.land

    def add_heart(self, centre, health):
        self.heart = FakeHeart(centre, health)
        return self.heart

    def spawn_wave_enemy(self, monster, feet, wave, goal):
        enemy = FakeEnemy(monster, feet, wave, goal)
        self.spawned.append(enemy)
        return enemy

    def heroes(self):
        return dict(self.bodies)


def _world_land(number):
    import world_file
    from level_layouts import LEVEL_TO_LAYOUT
    found = world_file.find_level(LEVEL_TO_LAYOUT[number])
    return found[0].land(found[1]) if found else None


def _run(rules, level, seconds, dt=0.5):
    for _ in range(int(round(seconds / dt))):
        rules.tick(level, dt)


# --- waves ------------------------------------------------------------------------------------------

def test_stronghold_waves_come_on_time_with_their_sizes_and_then_no_more():
    data = match_rules.load()
    rules = match_rules.rules_for(STRONGHOLD, 15)
    level = FakeLevel(_world_land(15))
    rules.start(level)
    assert level.heart.centre == tuple(data["levels"]["15"]["heart"])
    assert level.heart.health == data["numbers"]["heart_health"] == 1000
    _run(rules, level, 400)
    waves = rules.waves
    assert [w["at_s"] for w in waves] == [20, 80, 140, 200, 260]
    assert [w["size"] for w in waves] == [8, 12, 16, 20, 24]
    for w in waves:                       # spawned in the tick its time came (ticks are 0.5 s)
        assert w["at_s"] <= w["spawned_s"] < w["at_s"] + 0.5 + 1e-9
    assert rules.next_wave_in() is None and rules.waves_total() == 5
    types = {e.monster_name for e in level.spawned}
    assert types == {"ice_ghost", "ice_mage", "raccoon", "spirit"}


@pytest.mark.parametrize("number", NEW_LEVELS)
def test_every_wave_body_stands_on_land_and_the_way_to_the_heart_is_land(number):
    import world_file
    rules = match_rules.rules_for(STRONGHOLD, number)
    land = _world_land(number)
    level = FakeLevel(land)
    rules.start(level)
    land = rules.land
    assert land, "every level with modes has a land outline"
    margin = 150
    for entry in rules.entries:
        # Where the data put it: on land already, not moved onto it.
        hx, hy = level.heart.centre
        assert world_file.distance_to_land(entry, land) == 0
        steps = 40
        for k in range(steps + 1):
            p = (hx + (entry[0] - hx) * k / steps, hy + (entry[1] - hy) * k / steps)
            assert world_file.distance_to_land(p, land) == 0, (number, entry, p)
            assert min(world_file.nearest_on_line(p, poly, closed=True)[0] for poly in land) >= margin
    _run(rules, level, 300)
    for enemy in level.spawned:
        assert world_file.distance_to_land(enemy.feet, land) == 0, (number, enemy.feet)


def test_wave_enemies_walk_to_the_heart_until_it_falls():
    rules = match_rules.rules_for(STRONGHOLD, 15)
    level = FakeLevel(_world_land(15))
    rules.start(level)
    _run(rules, level, 21)
    enemy = level.spawned[0]
    assert enemy.march_goal(enemy) == level.heart.centre
    level.heart.is_dead = True
    assert enemy.march_goal(enemy) is None


def test_endless_rounds_come_on_one_period_each_larger_by_the_growth_capped():
    rules = match_rules.rules_for(ENDLESS, 15)
    assert rules.waves_total() is None
    at0, g0 = rules.wave_plan(0)
    at5, g5 = rules.wave_plan(5)                       # round 2, its first wave
    assert (at0, at5) == (20, 320)
    assert [c for _, c, _ in g5] == [5, 5]             # 4 * 1.25 = 5
    at9, g9 = rules.wave_plan(9)
    assert at9 == 560 and [c for _, c, _ in g9] == [8, 8, 5, 8, 2, 2]   # 6,6,4,6,1,1 * 1.25 rounded up
    far = rules.wave_plan(50)[1]
    assert sum(c for _, c, _ in far) <= match_rules.load()["numbers"]["max_wave_enemies"]


# --- in a real level (level 6, headless) ------------------------------------------------------------

@pytest.fixture
def level6():
    import pygame
    from headless_level import build_headless_level

    pygame.display.quit()
    pygame.display.init()
    pygame.display.set_mode((1280, 720))
    return build_headless_level(level_number=6, is_server=False)


def test_a_mode_turns_the_spawn_areas_off_skirmish_keeps_them(level6):
    calls = []
    level6.spawner.handle_spawn_areas = lambda *a, **k: calls.append(1)
    level6.run(1 / 60)
    assert calls == [1]                                   # no rules: as before
    rules = match_rules.Stronghold(6, {"numbers": {}, "levels": {}})
    level6.rules = rules
    for _ in range(3):
        level6.run(1 / 60)
    assert calls == [1]                                   # a mode: never
    assert rules.time == pytest.approx(3 / 60)
