"""The minimap on a journey (PLAN_step5_world_map.md 7): the crossing strips' red line and the spawn points
drawn over the fog; the explored cells written to a level's record and read back, so the fog does not
start black again after a crossing or a Continue. A fake camera; then level 6 built headless (client
path) twice."""

import json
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

import pygame  # noqa: E402
import pytest  # noqa: E402

pygame.init()
pygame.display.set_mode((1280, 720))

from minimap import Minimap  # noqa: E402
from land_edge import place_feet  # noqa: E402


class _Backend:
    def __init__(self):
        self.blits = []

    def get_size(self):
        return (1280, 720)

    def blit(self, surface, dest, cache_key=None):
        self.blits.append(surface)

    def invalidate_texture(self, surface):
        pass


def _camera():
    ground = pygame.Surface((200, 100))
    ground.fill((90, 90, 90))
    return SimpleNamespace(min_x=0, max_x=6000, min_y=0, max_y=3000, ground_surface=ground, ground_chunks={})


def _draw(minimap, camera, at):
    minimap.draw(camera, at, None, (), [], [], "factions", "bottom_right")


def test_red_line_and_spawn_points_drawn_over_the_fog():
    backend = _Backend()
    minimap = Minimap(backend)
    minimap.set_marks([((230, 30, 30), 10, [(0, 1500), (6000, 1500)])], [(3000, 600)])
    _draw(minimap, _camera(), (100, 100))
    layer = minimap._marks_surface
    assert layer is not None and backend.blits.index(layer) > backend.blits.index(minimap._mask)
    w, h = layer.get_size()
    assert layer.get_at((w // 2, round(1500 / 3000 * (h - 1))))[:3] == (230, 30, 30)
    assert layer.get_at((round(0.5 * (w - 1)), round(0.2 * (h - 1))))[:3] == (240, 212, 138)


def test_explored_record_round_trip_and_another_ground_dropped():
    camera = _camera()
    first = Minimap(_Backend())
    assert first.explored_record() is None
    _draw(first, camera, (300, 300))
    _draw(first, camera, (4000, 2500))
    record = json.loads(json.dumps(first.explored_record()))
    seen = bytes(first._grid.explored)
    assert sum(seen) > 0

    again = Minimap(_Backend())
    again.set_explored(record)
    assert again.explored_record() == record            # waiting for the fog: kept as it is
    _draw(again, camera, (4000, 2500))
    assert bytes(again._grid.explored) == seen

    other = Minimap(_Backend())
    other.set_explored(dict(record, cols=record["cols"] + 1))
    _draw(other, camera, (300, 300))
    assert sum(other._grid.explored) < sum(seen)        # dropped: only what he sees now


@pytest.fixture
def _clean_software_display():
    pygame.display.quit()
    pygame.display.init()
    pygame.display.set_mode((1280, 720))
    yield


def test_a_level_record_keeps_the_explored_fog(_clean_software_display):
    from headless_level import build_headless_level
    level = build_headless_level(level_number=6, is_server=False)
    start = level.player.hitbox.center
    level._draw_minimap()
    place_feet(level.player, (start[0] + 2000, start[1]))
    level._draw_minimap()
    seen = bytes(level.minimap._grid.explored)
    record = json.loads(json.dumps(level.write_state()))
    assert "explored" in record
    del level

    pygame.display.quit()
    pygame.display.init()
    pygame.display.set_mode((1280, 720))
    again = build_headless_level(level_number=6, is_server=False)
    assert again.read_state(record) is True
    again._draw_minimap()                                # at the start: seen before too
    assert bytes(again.minimap._grid.explored) == seen
