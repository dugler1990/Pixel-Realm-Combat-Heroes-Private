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
