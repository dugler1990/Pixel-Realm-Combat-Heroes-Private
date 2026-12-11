"""The hero's counters (PLAN_step5_world_map.md 2): deaths, kills, time played, levels visited; kept in the
hero record and shown on the Load list line."""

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

import pygame  # noqa: E402

pygame.init()

import hero_rules  # noqa: E402
import save_store  # noqa: E402
from StartMenu import StartMenu, counter_parts  # noqa: E402


def test_counters_start_at_zero_and_count():
    hero = SimpleNamespace()
    assert hero_rules.counters(hero) == {"deaths": 0, "kills": 0, "played_s": 0, "levels_visited": 0}
    hero_rules.count_kill(hero)
    hero_rules.count_kill(hero)
    hero_rules.count_death(hero)
    hero_rules.add_play_time(hero, 61.5)
    hero_rules.add_play_time(hero, 3600)
    hero_rules.set_levels_visited(hero, 2)
    assert hero.counters == {"deaths": 1, "kills": 2, "played_s": 3661.5, "levels_visited": 2}


def test_counters_kept_from_a_record_without_some_are_filled():
    hero = SimpleNamespace(counters={"kills": 4})          # a record written before a counter existed
    assert hero_rules.counters(hero)["deaths"] == 0 and hero.counters["kills"] == 4


def test_load_line_shows_the_counters(tmp_path):
    store = save_store.LocalFiles(str(tmp_path))
    slot = store.new_slot()
    store.commit(slot, {save_store.HERO: {"class": "../Graphics/barb/", "name": "Barbarian", "power_level": 3,
                                          "counters": {"deaths": 1, "kills": 12, "played_s": 3725.0,
                                                       "levels_visited": 2}},
                        save_store.PROGRESS: {"world": "frostreach/07", "piece": "frostreach/07/02"}})
    info = store.list_slots()[0]
    assert info.counters["kills"] == 12
    menu = StartMenu(SimpleNamespace(saves=store), SimpleNamespace(is_key_just_pressed=lambda k: False))
    menu.class_names = {"../Graphics/barb/": "Barbarian"}
    line = menu.slot_line(info)
    assert line.startswith("Barbarian · Level 3 · Frostreach 07/02 · 12 kills · 1 death · 2 levels · "
                           "1 h 02 min played · ")
    assert counter_parts(None) == []                       # an older save: no counters shown
