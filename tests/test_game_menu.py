"""The in-game menu (PLAN_step5_world_map.md 1): Esc in a level opens Resume / Settings / Exit to menu, only
when nothing else in the level uses Esc. A fake input and fake levels; Main2's own check."""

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
os.chdir(CODE_DIR)   # the game's modules read their files from Code

import pygame  # noqa: E402

pygame.init()

import journey  # noqa: E402
from GameMenu import GameMenu  # noqa: E402


class _Keys:
    def __init__(self, *keys):
        self.keys = set(keys)

    def is_key_just_pressed(self, key):
        return key in self.keys

    def is_key_pressed(self, key):
        return False


def _press(menu, key):
    menu.input_manager = _Keys(key)
    return menu.handle_events()


def test_rows_and_keys():
    menu = GameMenu(None, _Keys())
    menu.open("Frostreach 07/02")
    assert menu.options == ["Resume", "Settings", "Exit to menu"] and menu.selected_option == 0
    assert _press(menu, pygame.K_ESCAPE) == journey.RESUME
    assert _press(menu, pygame.K_RETURN) == journey.RESUME
    assert _press(menu, pygame.K_DOWN) is None
    assert _press(menu, pygame.K_RETURN) == journey.SETTINGS
    _press(menu, pygame.K_DOWN)
    _press(menu, pygame.K_DOWN)                     # stays on the last row
    assert _press(menu, pygame.K_RETURN) == journey.EXIT_TO_MENU
    menu.open()
    assert menu.selected_option == 0


def _level(talking=False, whisper=False, trading=False, rts=False, **over):
    dialogue = SimpleNamespace(blocks_gameplay=lambda: talking, whisper_active=lambda: whisper,
                               trade=SimpleNamespace(visible=trading))
    base = dict(player_dead=False, game_paused=False, wave_menu_open=False, mp_client=None,
                dialogue=dialogue, rts_session=SimpleNamespace(is_active=lambda: rts))
    base.update(over)
    return SimpleNamespace(**base)


def test_esc_is_the_menus_only_when_nothing_else_uses_it():
    import Main2
    free = Main2.Game._esc_is_free

    def game(level, busy=False):
        return SimpleNamespace(level=level, gate=SimpleNamespace(busy=busy))

    assert free(game(_level())) is True
    for over in ({"game_paused": True},            # inventory, upgrade, attack selection, attributes
                 {"talking": True}, {"whisper": True}, {"trading": True},
                 {"rts": True}, {"wave_menu_open": True}, {"player_dead": True},
                 {"mp_client": object()}):        # an online match cannot pause
        assert free(game(_level(**over))) is False, over
    assert free(game(_level(), busy=True)) is False
    assert free(game(None)) is False
