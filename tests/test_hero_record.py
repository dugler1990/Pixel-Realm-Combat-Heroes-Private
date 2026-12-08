"""hero_record: a hero written from one level and applied to a hero built in another is the same hero,
field by field (PLAN_game_modes.md 5.2, step 2a). Two real headless levels (Server/headless_level.py)."""

import json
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
import venom  # noqa: E402
from headless_level import build_headless_level  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_software_display():
    # As test_headless_level: a clean software display before building a real Level4.
    pygame.display.quit()
    pygame.display.init()
    pygame.display.set_mode((1280, 720))
    yield


def _level():
    return build_headless_level(level_number=6, is_server=False)


def _put(level, slot_id, item_id, qty=1):
    inv = level.player.inventory
    slot = inv.slot(slot_id)
    slot.item, slot.quantity = level.make_item(item_id), qty


def _changed_hero(level):
    """The level's hero with something changed in every field the record keeps."""
    hero = level.player
    now = pygame.time.get_ticks()
    hero.stats["strength"] += 3
    hero.stats["attack"] += 6
    hero.power_level, hero.exp, hero.gold = 4, 1234, 77
    hero.player_config.remaining_points = 5
    hero.upgrade_cost["speed"] = 196.0
    hero.health, hero.energy, hero.stamina = 123.5, 17.25, 33.0
    inv = hero.inventory
    for slot in inv.slots:
        slot.clear()
    _put(level, "waist", "simple_belt")                 # opens one belt pocket
    _put(level, "armor", "barb_fullplate_chest")
    _put(level, "pack_0", "frozen_fish", 4)
    _put(level, "pack_5", "snowflake_charm")
    _put(level, "belt_0", "frost_potion", 2)
    inv.slot("pack_5").item.durability = 12
    inv.hand_item, inv.hand_qty = level.make_item("antivenom"), 3
    inv._changed()
    hero.wounds.hit("arm_l", 10.0, now)
    hero.wounds.hit("leg_r", 100.0, now)                # breaks, bleeds
    level.condition_clock.start(hero, "haste", now)
    assert venom.start(hero, "snake_venom", 1.0, now)
    return hero


def _same(a, b, path="record"):
    """Equal, floats to 1e-6, with the path of the first difference."""
    if isinstance(a, dict):
        assert isinstance(b, dict) and set(a) == set(b), f"{path}: keys {set(a) ^ set(b)}"
        for key in a:
            _same(a[key], b[key], f"{path}.{key}")
    elif isinstance(a, list):
        assert isinstance(b, list) and len(a) == len(b), f"{path}: {a} != {b}"
        for i, (x, y) in enumerate(zip(a, b)):
            _same(x, y, f"{path}[{i}]")
    elif isinstance(a, float) or isinstance(b, float):
        assert a == pytest.approx(b, abs=1e-6), f"{path}: {a} != {b}"
    else:
        assert a == b, f"{path}: {a!r} != {b!r}"


def test_record_round_trip_between_two_levels():
    first = _level()
    hero = _changed_hero(first)
    record = hero_record.write(hero, hero_id="h1", revision=3, now=pygame.time.get_ticks())
    saved = json.loads(json.dumps(record))              # plain data
    assert saved["wounds"]["broken"] == ["leg_r"] and saved["venoms"] and saved["conditions"]
    assert saved["warmth"]["layers"] and saved["wounds"]["bleed_left_ms"]["leg_r"] > 0

    second = _level()
    rebuilt = second.player
    assert rebuilt is not hero and rebuilt.gold == 0
    now = pygame.time.get_ticks()
    hero_record.apply(saved, rebuilt, second.make_item, now=now)
    again = hero_record.write(rebuilt, hero_id="h1", revision=3, now=now)
    _same(record, again)

    # The live hero, not only its record.
    inv = rebuilt.inventory
    assert [(s.id, s.item.item_id, s.quantity) for s in inv.slots if not s.empty] == \
        [("armor", "barb_fullplate_chest", 1), ("waist", "simple_belt", 1), ("pack_0", "frozen_fish", 4),
         ("pack_5", "snowflake_charm", 1), ("belt_0", "frost_potion", 2)]
    assert inv.slot("pack_5").item.durability == 12
    assert (inv.hand_item.item_id, inv.hand_qty) == ("antivenom", 3)
    assert rebuilt.has_belt and rebuilt.belt_capacity == 1
    assert rebuilt.defence.worn                            # the chest piece protects him
    assert rebuilt.stats is not hero.stats and rebuilt.stats == hero.stats
    assert rebuilt.wounds.broken == {"leg_r"} and rebuilt.wounds.speed_factor() == hero.wounds.speed_factor()
    assert "haste" in [d.name for d in second.condition_clock.defs if d.id in rebuilt.conditions]
    assert rebuilt.venom_wake is not None                  # the new level settles his venom


def test_start_gear_is_given_once():
    """A new hero gets his start gear; a hero brought in by his record gets none again, even naked."""
    level = _level()
    hero = level.player
    assert hero.start_gear_given and not hero.inventory.slot("waist").empty   # the simple belt
    for slot in hero.inventory.slots:
        slot.clear()
    hero.inventory._changed()
    record = hero_record.write(hero, now=pygame.time.get_ticks())
    assert record["start_gear_given"] and record["items"] == []

    other = _level()
    hero_record.apply(record, other.player, other.make_item, now=pygame.time.get_ticks())
    other._seed_start_equipment()                       # what a level build does after the hero is in
    other._seed_start_equipment()
    assert all(s.empty for s in other.player.inventory.slots)


def _level_with(hero):
    """A level built the way Main2.start_level builds it: from a hero record."""
    from game_settings import GameSettings
    from headless_level import ensure_headless_display
    from inputManager import InputManager
    from level_layouts import LEVEL_TO_LAYOUT
    from Level4_tmxdev import Level4
    from render_backend import StubBackend
    ensure_headless_display()
    return Level4(InputManager(), hero["class"], LEVEL_TO_LAYOUT[6], hero["stats"], level_number=6,
                  game_settings=GameSettings(), backend=StubBackend(1280, 720), mesh_pack=hero.get("mesh_pack"),
                  hero=hero)


def test_level_built_from_a_record_is_that_hero():
    first = _level()
    record = hero_record.write(_changed_hero(first), now=pygame.time.get_ticks())
    second = _level_with(json.loads(json.dumps(record)))
    _same(record["items"], hero_record.write(second.player)["items"])
    assert (second.player.gold, second.player.power_level, second.player.exp) == (77, 4, 1234)
    assert second.player.wounds.broken == {"leg_r"}


def test_fresh_hero_restarts_from_the_chosen_stats():
    """Trap A: upgrades bought in a run change that hero only; a Restart builds from the chosen stats."""
    from PlayerSelection import unlocked_player_base_stats, unlocked_player_directory
    chosen = dict(unlocked_player_base_stats[0], strength=25)
    fresh = hero_record.fresh(unlocked_player_directory[0], None, chosen)
    level = _level_with(fresh)
    hero = level.player
    assert hero.stats == chosen and hero.stats is not fresh["stats"] and fresh["stats"] is not chosen
    hero.exp = 10_000
    hero.max_stats["attack"] = 10_000
    import hero_rules
    hero_rules.buy_upgrade(hero, "attack")
    assert hero.stats["attack"] != chosen["attack"]
    assert fresh["stats"] == chosen and level.player_base_stats == chosen
    again = _level_with(fresh)                              # Restart after death
    assert again.player.stats == chosen and again.player.exp == 0


def test_unknown_item_is_dropped_not_fatal():
    level = _level()
    record = hero_record.write(_changed_hero(level), now=pygame.time.get_ticks())
    record["items"].append({"slot": "pack_7", "item_id": "no_such_item", "qty": 1, "durability": None})
    record["items"].append({"slot": "no_such_slot", "item_id": "frozen_fish", "qty": 1, "durability": None})
    other = _level()
    hero_record.apply(record, other.player, other.make_item, now=pygame.time.get_ticks())
    assert other.player.inventory.slot("pack_7").empty
