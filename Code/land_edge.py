"""The land edge of a level that is in a world file (PLAN_game_modes.md 5.4).

An invisible wall ring along the land outline, in the obstacle quad tree and the walk grids, so the
hero, enemies and units cannot walk off the land into the black. Built the same on the server (it
builds the same Level4).

The ring goes into the tree when the tree is built (LayoutManager.initialize_layout reads
`land_wall_items`), not inserted afterwards: QuadTree.insert keeps an item that spans two
sub-quadrants in only the last one, so parts of an inserted wall would not block.

Levels not in a world file get none of this (`LandEdge.for_level` returns None).
"""
import math

import pygame

import world_file
from hashRect import HashableRect

# The wall ring: a band this wide centred on the land outline (game px).
LAND_WALL_THICKNESS_PX = 40
# The ring is cut into pieces no longer than this along the outline (game px), each one obstacle item.
LAND_WALL_PIECE_PX = 200
# The quad-tree id of every ring piece. Not -1: QuadTree.hit skips items with the query's id, and the
# walk grid (navigation/walk_grid.py) and other probes query with HashableRect's default id, -1, so
# items with id -1 (the map's own walls) never block the walk grid.
LAND_WALL_ITEM_ID = -900_000


def _capsule(a, b, half):
    """(rect, mask) of the band of half-width `half` round the segment a-b, round at both ends."""
    left = math.floor(min(a[0], b[0]) - half) - 1
    top = math.floor(min(a[1], b[1]) - half) - 1
    right = math.ceil(max(a[0], b[0]) + half) + 1
    bottom = math.ceil(max(a[1], b[1]) + half) + 1
    rect = pygame.Rect(left, top, right - left, bottom - top)
    surface = pygame.Surface(rect.size, pygame.SRCALPHA)
    pa = (round(a[0] - left), round(a[1] - top))
    pb = (round(b[0] - left), round(b[1] - top))
    colour = (255, 255, 255, 255)
    pygame.draw.line(surface, colour, pa, pb, 2 * half)
    pygame.draw.circle(surface, colour, pa, half)
    pygame.draw.circle(surface, colour, pb, half)
    return rect, pygame.mask.from_surface(surface)


def wall_pieces(polygons, thickness=LAND_WALL_THICKNESS_PX, piece_px=LAND_WALL_PIECE_PX):
    """The ring along each closed outline, as (rect, mask) pieces."""
    half = max(1, int(round(thickness / 2)))
    out = []
    for poly in polygons:
        n = len(poly)
        for i in range(n):
            a, b = poly[i], poly[(i + 1) % n]
            length = math.hypot(b[0] - a[0], b[1] - a[1])
            count = max(1, int(math.ceil(length / piece_px)))
            for k in range(count):
                s0, s1 = k / count, (k + 1) / count
                p0 = (a[0] + (b[0] - a[0]) * s0, a[1] + (b[1] - a[1]) * s0)
                p1 = (a[0] + (b[0] - a[0]) * s1, a[1] + (b[1] - a[1]) * s1)
                out.append(_capsule(p0, p1, half))
    return out


class LandEdge:
    def __init__(self, world, piece):
        self.world = world
        self.piece = piece
        # Static obstacle items, for the quad tree to be built with.
        self.wall_items = [HashableRect(rect, _id=LAND_WALL_ITEM_ID, mask=mask)
                           for rect, mask in wall_pieces(world.land(piece))]

    @classmethod
    def for_level(cls, layouts_dir):
        """The land edge of the level in `layouts_dir`, or None when it is in no world file."""
        found = world_file.find_level(layouts_dir)
        if found is None:
            return None
        world, piece = found
        return cls(world, piece)
