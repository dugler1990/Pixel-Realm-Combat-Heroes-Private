"""Single map modes (Code/match_rules.py, docs/game_modes/PLAN_step6_modes.md): the rules object of each mode,
looked up from the match's mode and the level, run against a stand-in level (pure rules), and on level 6
built headless where the real level is needed (the smallest level the headless tests build)."""

import math
import os
import sys
from pathlib import Path
from types import SimpleNamespace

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
        self.revived = []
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

    def revive_hero(self, body, feet):
        self.revived.append((body, feet))


def _fake(number=15):
    return FakeLevel(_world_land(number))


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


# --- score ------------------------------------------------------------------------------------------

def test_a_heros_kill_scores_its_experience_for_him_anything_else_nothing_a_cleared_wave_all():
    rules = match_rules.rules_for(STRONGHOLD, 15)
    level = FakeLevel(_world_land(15))
    level.bodies = {"a": object(), "b": object()}          # two heroes: score per hero id
    rules.start(level)
    _run(rules, level, 21)                                  # wave 1: 8 bodies
    wave = list(level.spawned)
    assert len(wave) == 8
    rules.on_kill(wave[0], level.bodies["a"])
    rules.on_kill(wave[1], level.bodies["b"])
    rules.on_kill(wave[2], level.bodies["a"])
    rules.on_kill(wave[3], object())                         # another enemy, a summon
    rules.on_kill(wave[4], None)                             # the ground's heat, nobody known
    assert rules.scores == {"a": 20, "b": 10} and rules.kills == {"a": 2, "b": 1}
    assert rules.cleared == 0
    for enemy in wave[5:]:
        rules.on_kill(enemy, None)
    assert rules.cleared == 1                                # the wave cleared: 100 each
    assert rules.scores == {"a": 120, "b": 110} and rules.total_score() == 230


# --- match end --------------------------------------------------------------------------------------

def _kill_all(rules, level, killer=None):
    for enemy in list(level.spawned):
        rules.on_kill(enemy, killer)
    level.spawned.clear()


def test_stronghold_is_won_when_the_last_wave_is_dead():
    rules = match_rules.rules_for(STRONGHOLD, 15)
    level = _fake()
    rules.start(level)
    hero = level.bodies["local"]
    for _ in range(4):
        _run(rules, level, 60)
        _kill_all(rules, level, hero)
        assert rules.result is None                   # waves still to come
    _run(rules, level, 60)                             # the fifth
    assert rules.result is None                        # its enemies alive
    _kill_all(rules, level, hero)
    rules.tick(level, 0.5)
    r = rules.result
    assert r["outcome"] == match_rules.WON and r["waves"] == 5 and r["waves_total"] == 5
    assert r["kills"] == 80 and r["score"] == 80 * 10 + 5 * 100


def test_stronghold_is_lost_when_the_heart_falls():
    rules = match_rules.rules_for(STRONGHOLD, 16)
    level = _fake(16)
    rules.start(level)
    _run(rules, level, 30)
    level.heart.health, level.heart.is_dead = 0, True
    rules.tick(level, 0.5)
    assert rules.result["outcome"] == match_rules.LOST and rules.result["reason"] == "heart"


def test_a_fallen_hero_comes_back_at_the_heart_until_his_revives_are_used_then_it_is_lost():
    rules = match_rules.rules_for(STRONGHOLD, 15)
    level = _fake()
    rules.start(level)
    hero = level.bodies["local"]
    hx, hy = level.heart.centre
    for n in range(3):
        rules.on_hero_down(hero)
        assert rules.view()["revives_left"] == {"local": 2 - n}
        _run(rules, level, 4.5)
        assert len(level.revived) == n                 # not before 5 s
        _run(rules, level, 1.0)
        assert len(level.revived) == n + 1
        assert level.revived[-1] == (hero, (hx, hy + 120))
    assert rules.result is None
    rules.on_hero_down(hero)
    assert rules.result["outcome"] == match_rules.LOST and rules.result["reason"] == "revives"


def test_endless_is_never_won_and_ends_when_the_heart_falls_with_the_waves_held():
    rules = match_rules.rules_for(ENDLESS, 15)
    level = _fake()
    rules.start(level)
    for _ in range(7):
        _run(rules, level, 60)
        _kill_all(rules, level)
    assert rules.result is None and len(rules.waves) == 7 and rules.cleared == 7
    level.heart.is_dead = True
    rules.tick(level, 0.5)
    r = rules.result
    assert r["outcome"] == match_rules.LOST and r["waves"] == 7 and r["waves_total"] is None


def test_the_score_table_keeps_the_best_per_level_mode_and_hero_rule(tmp_path):
    import score_table
    root = str(tmp_path)
    size = match_rules.load()["numbers"]["score_table_size"]
    places = [score_table.record(15, STRONGHOLD, "fresh", {"score": s, "time_s": 100.0}, size, root=root)[0]
              for s in (300, 900, 100, 900)]
    assert places == [1, 1, 3, 2]                      # an equal score with the same time goes after
    assert score_table.best(15, STRONGHOLD, "fresh", root=root)["score"] == 900
    assert score_table.best(15, ARCADE, "fresh", root=root) is None
    for s in range(20):
        score_table.record(15, STRONGHOLD, "fresh", {"score": 1000 + s, "time_s": 1.0}, size, root=root)
    table = score_table.read(root)["15/stronghold/fresh"]
    assert len(table) == size == 10 and table[0]["score"] == 1019
    with open(score_table.path(root), "w", encoding="utf-8") as fh:
        fh.write("{broken")
    assert score_table.read(root) == {}                  # damaged: empty, logged, no crash


# --- arcade -----------------------------------------------------------------------------------------

class FakeHero:
    def __init__(self, feet):
        self.feet = feet
        self.is_dead = False


@pytest.mark.parametrize("number", NEW_LEVELS)
def test_arcade_waves_come_round_the_hero_on_land_and_walk_to_the_nearest_hero(number):
    import world_file
    rules = match_rules.rules_for(ARCADE, number)
    level = _fake(number)
    spawn = {15: (13000, 4800), 16: (1810, 5793), 17: (11400, 6075), 18: (8590, 5220)}[number]
    hero = FakeHero(spawn)
    level.bodies = {"local": hero}
    rules.random.seed(number)
    rules.start(level)
    assert level.heart is None                         # no heart in Arcade
    _run(rules, level, 299)
    assert [w["size"] for w in rules.waves] == [8, 12, 16, 20, 24] and rules.result is None
    distance = rules.numbers["entry_distance_px"]
    for enemy in level.spawned:
        assert world_file.distance_to_land(enemy.feet, rules.land) == 0, (number, enemy.feet)
        d = math.hypot(enemy.feet[0] - spawn[0], enemy.feet[1] - spawn[1])
        assert distance - 300 < d < distance + 300
    enemy = level.spawned[0]
    enemy.rect = SimpleNamespace(center=(spawn[0] + 50, spawn[1]))
    assert enemy.march_goal(enemy) == spawn
    other = FakeHero((spawn[0] + 70, spawn[1]))
    level.bodies["b"] = other
    assert enemy.march_goal(enemy) == other.feet       # the nearest hero
    hero.is_dead = other.is_dead = True
    assert enemy.march_goal(enemy) is None


def test_arcade_ends_at_time_up_or_when_the_hero_falls():
    rules = match_rules.rules_for(ARCADE, 15)
    level = _fake()
    level.bodies = {"local": FakeHero((13000, 4800))}
    rules.start(level)
    _run(rules, level, 120)
    assert rules.view()["timer_label"] == "Time left" and rules.view()["timer_s"] == pytest.approx(180)
    _run(rules, level, 180)
    assert rules.result["outcome"] == match_rules.TIME_UP and rules.result["time_s"] == pytest.approx(300)

    rules = match_rules.rules_for(ARCADE, 15)
    level = _fake()
    level.bodies = {"local": FakeHero((13000, 4800))}
    rules.start(level)
    _run(rules, level, 30)
    rules.on_hero_down(level.bodies["local"])
    assert rules.result["outcome"] == match_rules.LOST and rules.result["reason"] == "fallen"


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


def _level6_stronghold(level):
    """Stronghold on level 6 with a heart 300 px right of the hero and no waves of its own."""
    data = {"numbers": match_rules.load()["numbers"], "waves": [],
            "levels": {"6": {"modes": [STRONGHOLD], "entry_directions_deg": [0],
                             "heart": [level.player.hitbox.centerx + 300, level.player.hitbox.centery]}}}
    rules = match_rules.rules_for(STRONGHOLD, 6, data)
    level.rules = rules
    rules.start(level)
    return rules


def test_the_killing_hit_is_credited_to_the_hero_whose_hit_it_was(level6):
    from Interaction import InteractionContext

    rules = _level6_stronghold(level6)
    hero = level6.player
    hx, hy = hero.hitbox.midbottom
    by_hero = level6.spawn_wave_enemy("raccoon", (hx - 200, hy), 0, rules.march_goal)
    by_heat = level6.spawn_wave_enemy("raccoon", (hx - 400, hy), 0, rules.march_goal)
    assert by_hero.state_id is None and by_hero.team_id == "enemy"
    resolver = level6.interaction_resolver
    resolver.apply(InteractionContext(kind="damage", source_kind="player_weapon", source=hero, owner=hero,
                                      source_team=hero.team_id, target=by_hero, amount=by_hero.health + 1,
                                      attack_type="physical"))
    resolver.apply(InteractionContext(kind="damage", source_kind="environment", source=object(),
                                      source_team="environment", target=by_heat, amount=by_heat.health + 1,
                                      attack_type="heat"))
    assert by_hero.is_dead and by_heat.is_dead and by_hero.last_hit_by is hero
    level6.check_enemy_deaths()
    assert rules.kills == {"local": 1}
    exp = by_hero.exp
    assert exp > 0 and rules.scores == {"local": exp}       # its experience; the heat's kill nothing


def test_the_heart_is_hit_by_enemies_not_by_the_hero_and_is_never_shoved(level6):
    from Interaction import InteractionContext

    rules = _level6_stronghold(level6)
    heart, hero = rules.heart, level6.player
    before = heart.rect.topleft
    resolver = level6.interaction_resolver
    resolver.apply(InteractionContext(kind="damage", source_kind="player_weapon", source=hero, owner=hero,
                                      source_team=hero.team_id, target=heart, amount=50, attack_type="physical"))
    assert heart.health == 1000                              # his own swing passes it
    resolver.apply(InteractionContext(kind="damage", source_kind="enemy_melee", source=None,
                                      source_team="enemy", target=heart, amount=50, attack_type="physical"))
    assert heart.health == 950
    resolver.apply(InteractionContext(kind="impulse", source_kind="enemy_melee", source_team="enemy",
                                      target=heart, impulse_x=500, impulse_y=0))
    level6.run(1 / 60)
    assert heart.rect.topleft == before and heart.alive()


def test_every_loss_reason_has_words_for_the_result_screen():
    from MatchResult import MatchResult  # noqa: F401  (imports REASON_NAMES)

    for reason in ("heart", "revives", "fallen"):
        assert match_rules.REASON_NAMES[reason]
