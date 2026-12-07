"""hero_rules: experience, hero level, attribute points, upgrades, gold, pickups (PLAN_game_modes.md 5.2).

The numbers are the ones the game used before the rules moved here; the level-up test is the fix for
the stale copy that lost upgrades and counted strength and agility twice."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = REPO_ROOT / "Code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import pytest  # noqa: E402

import hero_rules  # noqa: E402
from PlayerConfiguration import PlayerConfiguration  # noqa: E402
from stamina import max_stamina  # noqa: E402

BARB = {"health": 2000, "energy": 20, "attack": 10, "magic": 7, "speed": 5,
        "strength": 20, "vitality": 20, "agility": 4, "charisma": 3}


def _old_formula(base, final):
    """PlayerConfiguration.update_game_variables before the move, verbatim."""
    final = dict(final)
    final["attack"] = base["attack"] + final["strength"] * 2
    final["energy"] = base["magic"] + final["magic"] * 50
    final["health"] = base["vitality"] + final["vitality"] * 50
    final["speed"] = base["speed"] + final["agility"] * 0.2
    final["stamina"] = max_stamina(final)
    return final


def test_derive_stats_is_the_hero_screen_formula():
    chosen = dict(BARB, strength=23, vitality=22, agility=6, magic=8)
    assert hero_rules.derive_stats(BARB, chosen) == _old_formula(BARB, chosen)


def test_new_hero_screen_spends_points_as_before():
    screen = PlayerConfiguration(input_manager=None, base_stats=BARB, remaining_points=10)
    screen.final_stats["strength"] += 3
    screen.update_game_variables()
    assert screen.final_stats == _old_formula(BARB, dict(BARB, strength=23))


def _hero(stats, exp=0, power_level=1):
    hero = SimpleNamespace(stats=stats, exp=exp, power_level=power_level, gold=0,
                           max_stats={"health": 300, "energy": 140, "attack": 20, "magic": 10, "speed": 10},
                           upgrade_cost={"health": 100, "energy": 100, "attack": 100, "magic": 100, "speed": 100})
    hero.player_config = PlayerConfiguration(input_manager=None, base_stats=stats, remaining_points=2,
                                             level_up=True)
    return hero


def test_exp_and_level_up():
    hero = _hero(dict(BARB))
    assert hero_rules.level_up_threshold(1) == 1000
    assert hero_rules.level_up_threshold(3) == 9000
    hero_rules.gain_exp(hero, 999)
    assert not hero_rules.try_level_up(hero)
    hero_rules.gain_exp(hero, 5)
    assert hero_rules.try_level_up(hero)
    assert (hero.power_level, hero.exp, hero.player_config.remaining_points) == (2, 0, 22)


def test_level_up_applies_to_current_stats_once():
    """Trap C: an upgrade bought before the level-up stays, and a strength point adds 2 attack once."""
    stats = hero_rules.derive_stats(BARB, dict(BARB))
    hero = _hero(dict(stats), exp=1000)
    hero.max_stats["attack"] = 10_000
    hero.upgrade_cost["attack"] = 100
    attack_before = stats["attack"]
    hero_rules.buy_upgrade(hero, "attack")            # attack * 1.2, exp 900 left
    attack_now = hero.stats["attack"]
    assert attack_now == pytest.approx(attack_before * 1.2)
    hero.exp = 1000
    assert hero_rules.try_level_up(hero)
    screen = hero.player_config
    screen.reopen(hero.stats)                         # what Level4.check_level_up does
    screen.final_stats["strength"] += 1
    screen.final_stats["agility"] += 1
    screen.remaining_points -= 2
    screen.update_game_variables()
    hero.stats = dict(screen.final_stats)             # Level4.update_player_stats
    assert hero.stats["attack"] == pytest.approx(attack_now + 2)
    assert hero.stats["speed"] == pytest.approx(stats["speed"] + 0.2)
    assert hero.stats["health"] == stats["health"]
    assert hero.stats["strength"] == BARB["strength"] + 1


def test_buy_upgrade_cost_and_cap():
    hero = _hero(dict(BARB, health=250), exp=150)
    hero_rules.buy_upgrade(hero, "health")
    assert hero.stats["health"] == 300                # 250 * 1.2 = 300 = the cap
    assert hero.exp == 50
    assert hero.upgrade_cost["health"] == pytest.approx(140)
    hero_rules.buy_upgrade(hero, "health")            # at the cap, and cannot pay: nothing
    assert (hero.stats["health"], hero.exp) == (300, 50)


def test_gold_and_pickups():
    room = []
    inventory = SimpleNamespace(has_room_for=lambda item: not room,
                                add_item=lambda item: (room.append(item) or True) if not room else False)
    hero = SimpleNamespace(gold=5, inventory=inventory)
    coin = SimpleNamespace(effect_type="gold", effect={"gold": 12})
    empty_coin = SimpleNamespace(effect_type="gold", effect={"gold": 0})
    potion = SimpleNamespace(effect_type="consumable", effect={"health": 10})
    assert hero_rules.gold_of(coin) == 12 and hero_rules.gold_of(potion) is None
    assert hero_rules.pick_up(hero, coin) and hero.gold == 17
    assert not hero_rules.pick_up(hero, empty_coin) and hero.gold == 17
    assert hero_rules.can_pick_up(hero, potion) and hero_rules.pick_up(hero, potion)
    assert not hero_rules.can_pick_up(hero, potion) and hero_rules.can_pick_up(hero, coin)
    assert hero_rules.can_afford(hero, 17) and not hero_rules.can_afford(hero, 18)
    hero_rules.spend_gold(hero, 7)
    hero_rules.gain_gold(hero, 3)
    assert hero.gold == 13
