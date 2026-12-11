"""Corner map of the current level, with fog of war.

The plate is the camera's TMX ground, shrunk once per camera, so every mark sits on the
ground the camera draws. Each ground cell is unseen (black), explored (ground and the
buildings as last seen), or visible (live enemies too). Sight comes from the player and
from friendly units (team_id "friendly"). Buildings give no sight. A new camera (layout
change, F5) starts the fog again. Color mode and corner come from the settings menu.

Marks the level hands over (set_marks): the red line along each crossing strip and the spawn
points, drawn over the fog, since where the borders and spawn points are is known. On a journey
the explored cells go into the level's record (explored_record / set_explored, level_state.py),
so the fog does not start black again after a crossing or a Continue.
"""

import base64
import math
import time
import zlib

import pygame

from faction_colors import faction_outline_color
from game_logging import get_debug_logger
from rts.assets import normalize_faction_id
from Settings import TILESIZE

MINIMAP_CORNER = "bottom_right"
MINIMAP_MARGIN = 12
MINIMAP_SIZE = 220
DOT_RADIUS = 4
BUILDING_DOT_RADIUS = 3
UNIT_DOT_RADIUS = 2
SIGHT_RADIUS_TILES = 6

MODE_FACTIONS = "factions"
MODE_ENEMIES = "enemies"

_PLATE_EMPTY = (24, 26, 32)
_PLATE_EDGE = (230, 230, 230)
_DOT_RING = (20, 20, 20)
_DOT_FILL = (255, 255, 255)
_NEUTRAL = (255, 255, 255)
_UNSEEN = (0, 0, 0, 255)
_SEEN = (0, 0, 0, 0)
_MARK_LINE_PX = 2       # a crossing strip's red line on the widget
_SPAWN_MARK_RADIUS = 3  # a spawn point on the widget
_SPAWN_MARK = (240, 212, 138)

_log = get_debug_logger("tmx_layout")


def corner_rect(corner, window_size, widget_size, margin):
    """Widget rect for `corner` of a window. Origin stays on screen."""
    width, height = window_size
    w, h = widget_size
    if corner == "top_left":
        x, y = margin, margin
    elif corner == "top_right":
        x, y = width - margin - w, margin
    elif corner == "bottom_left":
        x, y = margin, height - margin - h
    elif corner == "bottom_right":
        x, y = width - margin - w, height - margin - h
    else:
        raise ValueError(f"unknown minimap corner {corner!r}")
    return pygame.Rect(max(0, x), max(0, y), w, h)


def ground_rect(camera):
    """The camera's ground bounds in world pixels, or None before the ground exists."""
    if getattr(camera, "min_x", None) is None:
        return None
    w = camera.max_x - camera.min_x
    h = camera.max_y - camera.min_y
    if w <= 0 or h <= 0:
        return None
    return pygame.Rect(camera.min_x, camera.min_y, w, h)


def plate_size(ground):
    """Widget size with the ground's shape. The long side is MINIMAP_SIZE."""
    long_side = max(ground.w, ground.h)
    short_side = max(1, round(MINIMAP_SIZE * min(ground.w, ground.h) / long_side))
    if ground.w >= ground.h:
        return (MINIMAP_SIZE, short_side)
    return (short_side, MINIMAP_SIZE)


def world_to_widget(point, ground, widget_size):
    """Map a world point onto a widget pixel. Both edges of the ground land on the widget."""
    widget_w, widget_h = widget_size
    if ground.w <= 0 or ground.h <= 0 or widget_w <= 0 or widget_h <= 0:
        return (0, 0)
    x = int(round((point[0] - ground.x) / ground.w * (widget_w - 1)))
    y = int(round((point[1] - ground.y) / ground.h * (widget_h - 1)))
    return (min(widget_w - 1, max(0, x)), min(widget_h - 1, max(0, y)))


def build_plate(camera, ground, size):
    """The camera's ground shrunk to `size`.

    Reads the ground chunks (or the single ground surface when chunking is off), never
    ground_sprites: on painted maps their images are 1x1 placeholders after chunking.
    Chunk edges are floored in integers, so neighbouring chunks meet without a seam.
    """
    plate = pygame.Surface(size)
    plate.fill(_PLATE_EMPTY)
    sources = list((getattr(camera, "ground_chunks", None) or {}).values())
    if not sources and getattr(camera, "ground_surface", None) is not None:
        sources = [(camera.ground_surface, ground)]
    plate_w, plate_h = size
    for surface, bounds in sources:
        x0 = (bounds.left - ground.x) * plate_w // ground.w
        x1 = (bounds.right - ground.x) * plate_w // ground.w
        y0 = (bounds.top - ground.y) * plate_h // ground.h
        y1 = (bounds.bottom - ground.y) * plate_h // ground.h
        if x1 <= x0 or y1 <= y0:
            continue
        plate.blit(pygame.transform.smoothscale(surface, (x1 - x0, y1 - y0)), (x0, y0))
    return plate


class SightGrid:
    """Explored and visible ground cells. Plain Python, so a later world fog can share it.

    `explored` only grows. `visible` is rebuilt from the sight sources, and only when a
    source has moved into a different cell.
    """

    def __init__(self, x, y, w, h, cell, radius_tiles):
        self.x = x
        self.y = y
        self.cell = cell
        self.cols = max(1, math.ceil(w / cell))
        self.rows = max(1, math.ceil(h / cell))
        self.explored = bytearray(self.cols * self.rows)
        self.visible = set()
        r = int(radius_tiles)
        self._offsets = [
            (dc, dr)
            for dc in range(-r, r + 1)
            for dr in range(-r, r + 1)
            if dc * dc + dr * dr <= r * r
        ]
        self._last_sources = None

    def cell_of(self, point):
        col = int((point[0] - self.x) // self.cell)
        row = int((point[1] - self.y) // self.cell)
        return (min(self.cols - 1, max(0, col)), min(self.rows - 1, max(0, row)))

    def index_of(self, point):
        col, row = self.cell_of(point)
        return row * self.cols + col

    def is_visible(self, point):
        return self.index_of(point) in self.visible

    def update(self, points):
        """Stamp a disc around each point. Returns the indices explored for the first time."""
        cells = tuple(sorted({self.cell_of(p) for p in points}))
        if cells == self._last_sources:
            return []
        self._last_sources = cells
        cols, rows = self.cols, self.rows
        visible = set()
        for col, row in cells:
            for dc, dr in self._offsets:
                c = col + dc
                r = row + dr
                if 0 <= c < cols and 0 <= r < rows:
                    visible.add(r * cols + c)
        self.visible = visible
        explored = self.explored
        new = [i for i in visible if not explored[i]]
        for i in new:
            explored[i] = 1
        return new


def building_dot_color(faction_id, mode, player_faction_id):
    """Faction buildings use outline colors. Neutrals are white in both modes.

    Enemy mode keeps your faction and paints every other faction with the enemy
    outline color.
    """
    fid = normalize_faction_id(faction_id)
    if fid in ("", "neutral"):
        return _NEUTRAL
    if mode == MODE_ENEMIES and fid != normalize_faction_id(player_faction_id):
        return faction_outline_color("enemy")
    return faction_outline_color(fid)


def faction_buildings(interactables):
    """Living RTS dropoff buildings. Chiefs, nodes, and build sites are not buildings."""
    found = []
    for obj in interactables or ():
        if str(getattr(obj, "kind", "")).strip().lower() != "rts_building":
            continue
        alive = getattr(obj, "alive", None)
        if callable(alive) and not alive():
            continue
        found.append(obj)
    return found


def _center_key(rect):
    cx, cy = rect.center
    return (int(round(cx)), int(round(cy)))


def update_building_memory(memory, buildings, grid):
    """Refresh remembered buildings in visible cells. True if `memory` changed.

    `memory` maps a building's rounded center to its faction. Outside sight an entry
    neither moves nor disappears; inside sight it is rewritten or dropped.
    """
    live = {
        _center_key(b.rect): normalize_faction_id(getattr(b, "faction_id", ""))
        for b in buildings
    }
    changed = False
    for key, fid in live.items():
        if grid.is_visible(key) and memory.get(key) != fid:
            memory[key] = fid
            changed = True
    for key in list(memory):
        if key not in live and grid.is_visible(key):
            del memory[key]
            changed = True
    return changed


def _make_dot(radius, fill, ring=None):
    diameter = radius * 2 + 1
    dot = pygame.Surface((diameter, diameter), pygame.SRCALPHA)
    if ring is None:
        pygame.draw.circle(dot, fill, (radius, radius), radius)
    else:
        pygame.draw.circle(dot, ring, (radius, radius), radius)
        pygame.draw.circle(dot, fill, (radius, radius), max(1, radius - 1))
    return dot


class Minimap:
    def __init__(self, backend):
        self.backend = backend
        self._camera = None
        self._ground = None
        self._size = None
        self._plate = None
        self._mask = None
        self._mask_cells = None
        self._buildings_surface = None
        self._buildings_sig = None
        self._grid = None
        self._memory = {}
        self._dot = _make_dot(DOT_RADIUS, _DOT_FILL, _DOT_RING)
        self._unit_dots = {}
        self._lines = []           # (colour, width, [world points]): crossing strips
        self._spawns = []          # world points: spawn points
        self._marks_surface = None
        self._pending_explored = None   # an explored record waiting for the grid (set_explored)

    def set_marks(self, lines, spawn_points):
        """The level's crossing strips ((colour, width, [world points]), as ground_lines) and spawn
        points (world points), drawn over the fog."""
        self._lines = list(lines or [])
        self._spawns = [tuple(p) for p in spawn_points or []]
        if self._grid is not None:
            self._bake_marks()

    def explored_record(self):
        """The explored cells as plain data (a level record's "explored"), or None before the fog
        exists and with nothing waiting to be put on it."""
        grid = self._grid
        if grid is None:
            return self._pending_explored
        return {"x": grid.x, "y": grid.y, "cell": grid.cell, "cols": grid.cols, "rows": grid.rows,
                "cells": base64.b64encode(zlib.compress(bytes(grid.explored))).decode("ascii")}

    def set_explored(self, record):
        """Put explored cells written by explored_record back, now or when the fog is made. A record of
        another grid (the level's ground changed) is dropped and logged."""
        self._pending_explored = record
        if self._grid is not None:
            self._apply_explored()

    def draw(self, camera, player_xy, player_faction_id, interactables, friendly_units,
             enemies, color_mode, corner):
        """Update the fog from this frame's sight sources, then draw the widget.

        `player_faction_id` only colors buildings. `friendly_units` give sight and are
        always drawn; `enemies` are drawn only where a cell is visible.
        """
        if camera is not self._camera and not self._reset(camera):
            return
        new = self._grid.update([player_xy] + [u.rect.center for u in friendly_units])
        if new:
            self._reveal(new)
        update_building_memory(self._memory, faction_buildings(interactables), self._grid)
        self._sync_buildings(color_mode, player_faction_id)

        origin = corner_rect(corner, self.backend.get_size(), self._size, MINIMAP_MARGIN).topleft
        self._blit(self._plate, origin)
        self._blit(self._mask, origin)
        if self._marks_surface is not None:
            self._blit(self._marks_surface, origin)
        self._blit(self._buildings_surface, origin)
        friendly_dot = self._unit_dot(faction_outline_color("friendly"))
        for unit in friendly_units:
            self._blit_mark(friendly_dot, UNIT_DOT_RADIUS, unit.rect.center, origin)
        enemy_dot = self._unit_dot(faction_outline_color("enemy"))
        for enemy in enemies:
            center = enemy.rect.center
            if self._grid.is_visible(center):
                self._blit_mark(enemy_dot, UNIT_DOT_RADIUS, center, origin)
        self._blit_mark(self._dot, DOT_RADIUS, player_xy, origin)

    def release(self):
        """Drop the GPU textures for this widget. Safe to call twice."""
        if self.backend is None:
            return
        for surface in (self._plate, self._mask, self._buildings_surface, self._dot, self._marks_surface,
                        *self._unit_dots.values()):
            self._drop(surface)
        self._marks_surface = None
        self._camera = None
        self._plate = None
        self._mask = None
        self._mask_cells = None
        self._buildings_surface = None
        self._buildings_sig = None
        self._dot = None
        self._unit_dots = {}

    def _reset(self, camera):
        """New camera, new ground: rebuild the plate and start the fog and memory again."""
        ground = ground_rect(camera)
        if ground is None:
            return False
        for surface in (self._plate, self._mask, self._buildings_surface, self._marks_surface):
            self._drop(surface)
        size = plate_size(ground)
        started = time.perf_counter()
        self._plate = build_plate(camera, ground, size)
        _log.info(
            "minimap plate %dx%d from ground %dx%d built in %.0f ms",
            size[0], size[1], ground.w, ground.h, (time.perf_counter() - started) * 1000.0,
        )
        self._ground = ground
        self._size = size
        self._grid = SightGrid(ground.x, ground.y, ground.w, ground.h, TILESIZE, SIGHT_RADIUS_TILES)
        self._mask_cells = pygame.Surface((self._grid.cols, self._grid.rows), pygame.SRCALPHA)
        self._mask_cells.fill(_UNSEEN)
        self._mask = pygame.Surface(size, pygame.SRCALPHA)
        self._rescale_mask()
        self._memory = {}
        self._buildings_surface = None
        self._buildings_sig = None
        self._camera = camera
        self._apply_explored()
        self._bake_marks()
        return True

    def _apply_explored(self):
        record, grid = self._pending_explored, self._grid
        self._pending_explored = None
        if not record:
            return
        if [record.get(k) for k in ("x", "y", "cell", "cols", "rows")] != [grid.x, grid.y, grid.cell,
                                                                            grid.cols, grid.rows]:
            _log.warning("minimap: the explored record is of another ground, dropped")
            return
        try:
            cells = zlib.decompress(base64.b64decode(record["cells"]))
        except (KeyError, ValueError, zlib.error) as exc:
            _log.warning("minimap: the explored record cannot be read (%s), dropped", exc)
            return
        if len(cells) != len(grid.explored):
            _log.warning("minimap: the explored record is of another size, dropped")
            return
        grid.explored[:] = cells
        self._reveal([i for i, seen in enumerate(grid.explored) if seen])

    def _bake_marks(self):
        """The crossing strips and spawn points on a plate-sized layer, kept until the next reset."""
        self._drop(self._marks_surface)
        if not self._lines and not self._spawns:
            self._marks_surface = None
            return
        layer = pygame.Surface(self._size, pygame.SRCALPHA)
        for colour, _width, points in self._lines:
            pts = [world_to_widget(p, self._ground, self._size) for p in points]
            if len(pts) >= 2:
                pygame.draw.lines(layer, colour, False, pts, _MARK_LINE_PX)
        for point in self._spawns:
            centre = world_to_widget(point, self._ground, self._size)
            pygame.draw.circle(layer, _DOT_RING, centre, _SPAWN_MARK_RADIUS)
            pygame.draw.circle(layer, _SPAWN_MARK, centre, _SPAWN_MARK_RADIUS - 1)
        self._marks_surface = layer

    def _reveal(self, indices):
        cols = self._grid.cols
        for i in indices:
            self._mask_cells.set_at((i % cols, i // cols), _SEEN)
        self._rescale_mask()

    def _rescale_mask(self):
        """Scale the one-pixel-per-cell mask into the same plate-sized surface, so its id stays."""
        pygame.transform.scale(self._mask_cells, self._size, self._mask)
        pygame.draw.rect(self._mask, _PLATE_EDGE, self._mask.get_rect(), 1)
        self._drop(self._mask)

    def _sync_buildings(self, color_mode, player_faction_id):
        """Bake the remembered buildings when memory, mode, or your faction changes."""
        signature = (
            tuple(sorted(self._memory.items())),
            color_mode,
            normalize_faction_id(player_faction_id),
        )
        if signature == self._buildings_sig:
            return False
        self._drop(self._buildings_surface)
        layer = pygame.Surface(self._size, pygame.SRCALPHA)
        for center, faction_id in self._memory.items():
            color = building_dot_color(faction_id, color_mode, player_faction_id)
            pygame.draw.circle(layer, color, world_to_widget(center, self._ground, self._size),
                               BUILDING_DOT_RADIUS)
        self._buildings_surface = layer
        self._buildings_sig = signature
        return True

    def _unit_dot(self, color):
        dot = self._unit_dots.get(color)
        if dot is None:
            dot = _make_dot(UNIT_DOT_RADIUS, color)
            self._unit_dots[color] = dot
        return dot

    def _blit_mark(self, surface, radius, point, origin):
        px, py = world_to_widget(point, self._ground, self._size)
        self._blit(surface, (origin[0] + px - radius, origin[1] + py - radius))

    def _drop(self, surface):
        """Forget a surface's texture. Call after editing its pixels or before replacing it."""
        if surface is not None and self.backend is not None:
            self.backend.invalidate_texture(surface)

    def _blit(self, surface, dest):
        self.backend.blit(surface, dest, cache_key=id(surface))
