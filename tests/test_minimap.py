"""Minimap math, faction-building colors, fog of war, and building memory. No window."""

import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = Path(__file__).resolve().parents[1]
CODE = REPO_ROOT / "Code"
if str(CODE) not in sys.path:
    sys.path.insert(0, str(CODE))

import pygame  # noqa: E402

from faction_colors import faction_outline_color  # noqa: E402
from game_settings import GameSettings  # noqa: E402
from minimap import (  # noqa: E402
    MINIMAP_CORNER,
    MINIMAP_SIZE,
    MODE_ENEMIES,
    MODE_FACTIONS,
    SightGrid,
    building_dot_color,
    corner_rect,
    faction_buildings,
    plate_size,
    update_building_memory,
    world_to_widget,
)
from SettingsMenu import SettingsMenu  # noqa: E402

pygame.init()

CELL = 150


def cell_center(col, row):
    return (col * CELL + CELL // 2, row * CELL + CELL // 2)


class Mark:
    def __init__(self, x, y, faction, kind="rts_building", living=True):
        self.rect = pygame.Rect(0, 0, 0, 0)
        self.rect.center = (x, y)
        self.faction_id = faction
        self.kind = kind
        self._living = living

    def alive(self):
        return self._living


def test_corner_rect_places_the_widget_and_rejects_an_unknown_corner():
    window = (800, 400)
    square, margin = (100, 100), 10
    assert corner_rect("bottom_right", window, square, margin).topleft == (690, 290)
    assert corner_rect("bottom_left", window, square, margin).topleft == (10, 290)
    assert corner_rect("top_left", window, square, margin).topleft == (10, 10)
    assert corner_rect("top_right", window, square, margin).topleft == (690, 10)
    wide = corner_rect("bottom_right", window, (100, 50), margin)
    assert wide.topleft == (690, 340)
    assert wide.size == (100, 50)
    try:
        corner_rect("middle", window, square, margin)
    except ValueError:
        pass
    else:
        raise AssertionError("unknown corner was accepted")


def test_world_point_maps_from_the_ground_origin_not_world_zero():
    ground = pygame.Rect(1000, 500, 100, 50)
    widget = (11, 11)
    assert world_to_widget((1000, 500), ground, widget) == (0, 0)
    assert world_to_widget((1100, 550), ground, widget) == (10, 10)
    assert world_to_widget((1050, 525), ground, widget) == (5, 5)
    assert world_to_widget((0, 0), ground, widget) == (0, 0)
    assert world_to_widget((5000, 9000), ground, widget) == (10, 10)


def test_plate_keeps_the_ground_shape_with_the_long_side_at_minimap_size():
    assert plate_size(pygame.Rect(0, 0, 22473, 12258)) == (MINIMAP_SIZE, 120)
    assert plate_size(pygame.Rect(0, 0, 100, 400)) == (55, MINIMAP_SIZE)
    assert plate_size(pygame.Rect(-300, 40, 600, 600)) == (MINIMAP_SIZE, MINIMAP_SIZE)


def _grid():
    return SightGrid(0, 0, 20 * CELL, 20 * CELL, CELL, 3)


def test_stamp_reveals_a_disc_and_leaves_the_outside_unseen():
    grid = _grid()
    new = grid.update([cell_center(10, 10)])
    assert len(new) == 29  # cells within 3 of the center cell, all inside the grid
    assert grid.is_visible(cell_center(10, 10))
    assert grid.is_visible(cell_center(13, 10))
    assert not grid.is_visible(cell_center(14, 10))
    assert grid.explored[grid.index_of(cell_center(14, 10))] == 0
    assert grid.explored[grid.index_of(cell_center(12, 12))] == 1


def test_leaving_keeps_ground_explored_but_not_visible():
    grid = _grid()
    grid.update([cell_center(10, 10)])
    grid.update([cell_center(1, 1)])
    assert not grid.is_visible(cell_center(10, 10))
    assert grid.explored[grid.index_of(cell_center(10, 10))] == 1
    assert grid.is_visible(cell_center(1, 1))


def test_moving_inside_the_same_cell_changes_nothing():
    grid = _grid()
    grid.update([cell_center(10, 10)])
    visible = set(grid.visible)
    assert grid.update([(10 * CELL + 1, 10 * CELL + 149)]) == []
    assert grid.visible == visible


def test_building_memory_survives_lost_sight_and_drops_when_resighted_gone():
    grid = _grid()
    x, y = cell_center(10, 10)
    hall = Mark(x, y, "eskimo")
    memory = {}

    grid.update([(x, y)])
    assert update_building_memory(memory, [hall], grid) is True
    assert memory == {(x, y): "eskimo"}
    assert update_building_memory(memory, [hall], grid) is False

    grid.update([cell_center(1, 1)])
    assert update_building_memory(memory, [], grid) is False
    assert memory == {(x, y): "eskimo"}

    grid.update([(x, y)])
    assert update_building_memory(memory, [], grid) is True
    assert memory == {}


def test_building_colors_leave_neutrals_white_and_reuse_outline_colors():
    assert faction_outline_color("enemy") == (255, 72, 72)
    assert faction_outline_color("neutral") == (220, 200, 90)
    eskimo = faction_outline_color("eskimo")
    assert building_dot_color("eskimo", MODE_FACTIONS, "eskimo") == eskimo
    assert building_dot_color("", MODE_FACTIONS, "eskimo") == (255, 255, 255)
    assert building_dot_color("neutral", MODE_ENEMIES, "eskimo") == (255, 255, 255)
    assert building_dot_color(None, MODE_ENEMIES, "eskimo") == (255, 255, 255)
    assert building_dot_color("jungle_tribe", MODE_ENEMIES, "eskimo") == (255, 72, 72)
    assert building_dot_color("jungle", MODE_ENEMIES, "jungle_tribe") == faction_outline_color(
        "jungle_tribe"
    )
    assert building_dot_color("eskimo", MODE_ENEMIES, "eskimo") == eskimo


def test_only_living_rts_buildings_are_marks():
    chief = Mark(0, 0, "eskimo", kind="chief")
    node = Mark(1, 1, "eskimo", kind="resource_node")
    dead = Mark(2, 2, "eskimo", living=False)
    live = Mark(3, 3, "neutral")
    assert faction_buildings([chief, dead, node, live, "not a sprite"]) == [live]


def _press(key):
    return pygame.event.Event(pygame.KEYDOWN, key=key)


def test_map_page_changes_color_and_corner_with_the_d_pad():
    settings = GameSettings()
    menu = SettingsMenu(settings)
    assert len(menu._rows()) == menu._root_count()
    menu.visible = True
    menu.selected_row = len(settings.MENU_ROWS)
    menu.handle_events([_press(pygame.K_RETURN)])
    assert menu.page == "map"
    assert settings.minimap_color_mode == MODE_FACTIONS
    assert settings.minimap_corner == MINIMAP_CORNER
    menu.handle_events([_press(pygame.K_RIGHT)])
    assert settings.minimap_color_mode == MODE_ENEMIES
    menu.handle_events([_press(pygame.K_DOWN)])
    menu.handle_events([_press(pygame.K_LEFT)])
    assert settings.minimap_corner == "top_right"
    menu.handle_events([_press(pygame.K_ESCAPE)])
    assert menu.page == "root"
    assert menu.visible
    assert menu.selected_row == len(settings.MENU_ROWS)
