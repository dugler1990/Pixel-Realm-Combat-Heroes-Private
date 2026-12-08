"""The world map screen (PLAN_step5_world_map.md 5): opens on his current level; only levels he has been in
can be picked; arrows move between them; Enter starts the one selected; Esc goes back. The area-07 world
file as it is, a fake backend."""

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

import world_file  # noqa: E402
from WorldMap import WorldMap  # noqa: E402

P1, P2, P3 = "frostreach/07/01", "frostreach/07/02", "frostreach/07/03"


class _Keys:
    def __init__(self, *keys):
        self.keys = set(keys)

    def is_key_just_pressed(self, key):
        return key in self.keys


def _press(screen, key):
    screen.input_manager = _Keys(key)
    return screen.handle_events()


def _screen():
    return WorldMap(SimpleNamespace(backend=SimpleNamespace(invalidate_texture=lambda s: None)), _Keys())


def test_opens_on_the_current_level_and_moves_between_visited_ones():
    world = world_file.find_world("frostreach/07")
    screen = _screen()
    screen.open(world, {"piece": P2, "position": [100.0, 200.0], "visited": [P1, P2]}, lambda p: True)
    assert screen.selected == P2 and screen.selectable == [P1, P2]
    assert screen.built == [P1, P2, P3]               # 03 drawn dark: built, not visited
    assert len(screen.areas) == 25
    assert _press(screen, pygame.K_DOWN) is None and screen.selected == P1    # 07/01 lies south of 07/02
    assert _press(screen, pygame.K_DOWN) is None and screen.selected == P1    # nothing further: stays
    _press(screen, pygame.K_UP)
    assert screen.selected == P2
    assert _press(screen, pygame.K_RETURN) == ("start", P2)
    assert _press(screen, pygame.K_ESCAPE) == ("back",)


def test_a_level_no_longer_built_cannot_be_picked():
    world = world_file.find_world("frostreach/07")
    screen = _screen()
    screen.open(world, {"piece": P2, "visited": [P1, P2]}, lambda p: p != P2)
    assert screen.selectable == [P1] and screen.selected == P1
