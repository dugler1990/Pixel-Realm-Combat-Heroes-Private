"""M5 polish: 'network' debug-logging channel + 'Multiplayer (dev)' menu entry.

Covers the wiring that's cheap to unit-test. The full menu->level->connect path
can't run headlessly (dummy-SDL fires a spurious QUIT and pygame.quit() hangs),
so that stays a human check; here we verify the channel registration/default and
that selecting the menu entry arms the multiplayer bootstrap.
"""

import logging
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = REPO_ROOT / "Code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import pygame  # noqa: E402

pygame.init()
pygame.font.init()

import game_logging  # noqa: E402
from StartMenu import StartMenu  # noqa: E402


def test_network_channel_is_registered():
    game_logging.setup_debug_logging()
    log = game_logging.get_debug_logger("network")
    # A registered channel maps to its real logger; an unregistered key falls
    # back to game.unknown.* (which is never configured / never emits).
    assert log.name == "game.network"
    assert "network" in game_logging._CHANNEL_TO_LOGGER
    assert "network" in game_logging._DEFAULT_CHANNELS


def test_network_channel_off_by_default():
    game_logging.setup_debug_logging()
    log = game_logging.get_debug_logger("network")
    # Default config has network disabled, so the per-frame diagnostic is a
    # no-op and singleplayer is unaffected.
    assert not log.isEnabledFor(logging.DEBUG)


class _FakeInput:
    def __init__(self, pressed):
        self._pressed = set(pressed)

    def is_key_just_pressed(self, key):
        return key in self._pressed


def _fake_game():
    return SimpleNamespace(in_start_menu=True, multiplayer_pending=False)


def _press(menu, key):
    menu.input_manager = _FakeInput([key])
    menu.handle_events()


def _single_map(game, monkeypatch, dev=False):
    """The menu, opened on Single map's list."""
    if dev:
        monkeypatch.setenv("PRCH_DEV_MENU", "1")
    else:
        monkeypatch.delenv("PRCH_DEV_MENU", raising=False)
    menu = StartMenu(game, _FakeInput([]))
    menu.selected_option = menu.options.index("Single map")
    _press(menu, pygame.K_RETURN)
    return menu


def test_main_list_opens_on_adventure_and_steps_over_greyed_entries(monkeypatch):
    monkeypatch.delenv("PRCH_DEV_MENU", raising=False)
    menu = StartMenu(_fake_game(), _FakeInput([]))
    assert menu.options == ["Adventure", "Single map", "Worlds", "Social", "Settings"]
    assert menu.options[menu.selected_option] == "Adventure"
    _press(menu, pygame.K_UP)       # the top: stays
    assert menu.options[menu.selected_option] == "Adventure"
    _press(menu, pygame.K_DOWN)
    assert menu.options[menu.selected_option] == "Single map"
    _press(menu, pygame.K_DOWN)     # over Worlds and Social
    assert menu.options[menu.selected_option] == "Settings"


def test_single_map_lists_alone_and_online_and_back_returns(monkeypatch):
    menu = _single_map(_fake_game(), monkeypatch)
    assert menu.options == ["Play alone", "Play online", "Back"]
    _press(menu, pygame.K_ESCAPE)
    assert menu.options[menu.selected_option] == "Single map"


def test_local_coop_shows_only_with_the_dev_flag_and_arms_the_bootstrap(monkeypatch):
    game = _fake_game()
    menu = _single_map(game, monkeypatch, dev=True)
    menu.selected_option = menu.options.index("Local co-op (dev)")
    _press(menu, pygame.K_RETURN)
    assert game.multiplayer_pending is True
    assert game.in_start_menu is False


def test_play_alone_does_not_arm_multiplayer(monkeypatch):
    game = _fake_game()
    menu = _single_map(game, monkeypatch)
    assert "Local co-op (dev)" not in menu.options
    menu.selected_option = menu.options.index("Play alone")
    _press(menu, pygame.K_RETURN)
    assert game.multiplayer_pending is False
    assert game.in_start_menu is False
