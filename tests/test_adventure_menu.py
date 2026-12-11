"""The title menu's Adventure list: Continue, New, Load, Back, and Load's list of save slots
(PLAN_game_modes.md section 3, step 2b). In the style of test_m5_polish: a fake game, keys as a fake input."""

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
import pytest  # noqa: E402

pygame.init()

import save_store  # noqa: E402
from StartMenu import StartMenu  # noqa: E402

BARB = "../Graphics/Player/barb/"


class _FakeInput:
    def __init__(self, pressed):
        self._pressed = set(pressed)

    def is_key_just_pressed(self, key):
        return key in self._pressed


@pytest.fixture(autouse=True)
def _clock(monkeypatch):
    """Each save a minute after the one before, so 'most recently played' is never a tie."""
    ticks = iter(range(1_800_000_000, 1_900_000_000, 60))
    monkeypatch.setattr(save_store, "_now", lambda: float(next(ticks)))


def _game(tmp_path):
    opened = []
    return SimpleNamespace(in_start_menu=True, multiplayer_pending=False, adventure_pending=False,
                           saves=save_store.LocalFiles(str(tmp_path)), open_slot=opened.append, opened=opened)


def _press(menu, key):
    menu.input_manager = _FakeInput([key])
    menu.handle_events()


def _adventure(game):
    menu = StartMenu(game, _FakeInput([]))
    menu.class_names = {BARB: "Barbarian"}
    assert menu.options[menu.selected_option] == "Adventure"
    _press(menu, pygame.K_RETURN)
    return menu


def _save(store, name, piece, gold=0):
    slot = store.new_slot()
    store.commit(slot, {save_store.HERO: {"class": BARB, "name": name, "power_level": 2, "gold": gold},
                        save_store.PROGRESS: {"world": "frostreach/07", "piece": piece}})
    return slot


def test_no_saves_greys_continue_and_load_and_steps_over_them(tmp_path):
    menu = _adventure(_game(tmp_path))
    assert menu.options == ["Continue", "New", "Load", "Back"]
    assert [built for _, built in menu.entries] == [False, True, False, True]
    assert menu.options[menu.selected_option] == "New"
    _press(menu, pygame.K_UP)            # Continue is greyed: stays
    assert menu.options[menu.selected_option] == "New"
    _press(menu, pygame.K_DOWN)          # over Load
    assert menu.options[menu.selected_option] == "Back"
    _press(menu, pygame.K_RETURN)
    assert menu.view == "main" and menu.options[menu.selected_option] == "Adventure"


def test_new_goes_to_the_hero_screen_as_an_adventure(tmp_path):
    game = _game(tmp_path)
    menu = _adventure(game)
    _press(menu, pygame.K_RETURN)        # on New
    assert game.adventure_pending is True and game.in_start_menu is False and game.opened == []


def test_continue_opens_the_most_recently_played_slot(tmp_path):
    game = _game(tmp_path)
    first = _save(game.saves, "Barbarian", "frostreach/07/01")
    second = _save(game.saves, "Barbarian 2", "frostreach/07/02")
    game.saves.commit(first, {save_store.HERO: {"class": BARB, "name": "Barbarian", "power_level": 4}})
    menu = _adventure(game)
    assert [built for _, built in menu.entries] == [True, True, True, True]
    assert menu.options[menu.selected_option] == "Continue"
    _press(menu, pygame.K_RETURN)
    assert game.opened == [first] and second != first


def test_load_lists_the_slots_and_opens_one(tmp_path):
    game = _game(tmp_path)
    first = _save(game.saves, "Barbarian", "frostreach/07/01")
    second = _save(game.saves, "Barbarian 2", "frostreach/07/02")
    menu = _adventure(game)
    menu.selected_option = menu.options.index("Load")
    _press(menu, pygame.K_RETURN)
    assert menu.view == "load"
    assert menu.options == ["Barbarian 2", "Barbarian", "Back"]          # most recent first
    line = menu.details[0]
    assert line.startswith("Barbarian · Level 2 · Frostreach 07/02 · ")
    _press(menu, pygame.K_DOWN)
    _press(menu, pygame.K_RETURN)
    assert game.opened == [first]
    _press(menu, pygame.K_ESCAPE)                                         # back to Adventure, on Load
    assert menu.view == "adventure" and menu.options[menu.selected_option] == "Load"
    assert second


def test_a_save_that_cannot_be_loaded_is_greyed_in_load(tmp_path):
    game = _game(tmp_path)
    slot = _save(game.saves, "Barbarian", "frostreach/07/01")
    head = tmp_path / slot / save_store.HEAD
    head.write_text("{}", encoding="utf-8")
    for gen in tmp_path.joinpath(slot).iterdir():
        if gen.is_dir():
            for f in gen.iterdir():
                f.write_text("{}", encoding="utf-8")
    menu = _adventure(game)
    assert [built for _, built in menu.entries] == [False, True, True, True]   # no Continue; Load shows why
    menu.selected_option = menu.options.index("Load")
    _press(menu, pygame.K_RETURN)
    assert [built for _, built in menu.entries] == [False, True]
    assert menu.details[0] == "Damaged: cannot be loaded"
    assert menu.options[menu.selected_option] == "Back"
