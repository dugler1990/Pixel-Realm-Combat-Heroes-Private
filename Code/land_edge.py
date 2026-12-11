"""The land edge of a level that is in a world file (PLAN_game_modes.md 5.4).

- An invisible wall ring along the land outline, in the obstacle quad tree and the walk grids, so
  the hero, enemies and units cannot walk off the land into the black. Built the same on the server
  (it builds the same Level4).
- The crossing strips (world_file.crossing_strips), worked out when the level is built: where the
  hero touching the ring crosses to the neighbour (Main2).

The ring goes into the tree when the tree is built (LayoutManager.initialize_layout reads
`land_wall_items`), not inserted afterwards: QuadTree.insert keeps an item that spans two
sub-quadrants in only the last one, so parts of an inserted wall would not block.

A level in no world file but with a land outline in Code/config/level_modes.json (Sunspine Refined)
gets the wall ring only: no world, no crossing strips, no spawn points. Any other level gets none of
this (`LandEdge.for_level` returns None).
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

# The red line along a crossing strip, drawn on the land outline (game px wide).
CROSSING_LINE_COLOUR = (230, 30, 30)
CROSSING_LINE_WIDTH_PX = 10

# The hero is in a crossing strip when his feet are within (half the ring + his foot radius + this)
# of its line: he is touching the ring there.
CROSSING_TOUCH_SLACK_PX = 8

# Arriving in the neighbour, the hero's feet stand this far inward from its land edge (game px):
# clear of its ring.
CROSSING_ARRIVAL_MARGIN_PX = 150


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
    def __init__(self, world, piece, strips=(), land=None):
        # None for a level with only an outline (from_land): no neighbours, no spawn points.
        self.world = world
        self.piece = piece
        # Where the hero crosses to a built neighbour (world_file.crossing_strips).
        self.strips = list(strips)
        # The land (polygons, game px).
        self.land = land if land is not None else world.land(piece)
        # Static obstacle items, for the quad tree to be built with.
        self.wall_items = [HashableRect(rect, _id=LAND_WALL_ITEM_ID, mask=mask)
                           for rect, mask in wall_pieces(self.land)]

    @classmethod
    def from_land(cls, polygons):
        """The wall ring alone, along `polygons` (game px)."""
        land = [[(float(x), float(y)) for x, y in poly] for poly in polygons]
        return cls(None, None, (), land=land)

    @classmethod
    def for_level(cls, layouts_dir, level_number=None):
        """The land edge of the level in `layouts_dir`: from its world file; else, for `level_number`,
        from the land outline in level_modes.json; else None."""
        found = world_file.find_level(layouts_dir)
        if found is not None:
            world, piece = found
            strips = world.crossing_strips(piece, lambda other: world_file.level_built(world, other))
            return cls(world, piece, strips)
        if level_number is None:
            return None
        import match_rules
        place = (match_rules.load().get("levels") or {}).get(str(level_number)) or {}
        outline = place.get("land_outline_game_px")
        return cls.from_land(outline) if outline else None

    def touch_distance(self, entity):
        """How near his feet must come to a strip's line for `entity` to be touching the ring there."""
        _, _, w, h = entity.wall_foot()
        return LAND_WALL_THICKNESS_PX / 2.0 + max(w, h) / 2.0 + CROSSING_TOUCH_SLACK_PX

    def red_lines(self):
        """The red line along each crossing strip, for YsortCameraGroup.ground_lines."""
        return [(CROSSING_LINE_COLOUR, CROSSING_LINE_WIDTH_PX, strip.points) for strip in self.strips]

    def strip_at(self, point, within):
        """The nearest strip within `within` of `point`, or None."""
        best = None
        for strip in self.strips:
            d = strip.distance(point)
            if d <= within and (best is None or d < best[0]):
                best = (d, strip)
        return None if best is None else best[1]


def feet_point(entity):
    """The centre of the footprint the walls stop (Entity.wall_foot), in world px."""
    dx, dy, w, h = entity.wall_foot()
    return (entity.hitbox.x + dx + w / 2.0, entity.hitbox.y + dy + h / 2.0)


def place_feet(entity, point):
    """Stand `entity` still with its footprint's centre at `point`."""
    dx, dy, w, h = entity.wall_foot()
    entity.hitbox.topleft = (int(round(point[0] - dx - w / 2.0)), int(round(point[1] - dy - h / 2.0)))
    if hasattr(entity, "plant_sprite_on_hitbox"):
        entity.plant_sprite_on_hitbox()
    else:
        entity.rect.center = entity.hitbox.center
    for name in ("velocity", "direction"):
        vec = getattr(entity, name, None)
        if vec is not None:
            vec.update(0, 0)
