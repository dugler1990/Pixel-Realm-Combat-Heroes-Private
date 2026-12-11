"""land_edge: the wall ring along a level's land outline blocks feet everywhere along it, in a quad tree
built with it, and blocks the walk grid there. A made-up square of land; no real level."""

import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = REPO_ROOT / "Code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import pygame  # noqa: E402

import collision_core  # noqa: E402
from hashRect import HashableRect  # noqa: E402
from land_edge import LAND_WALL_ITEM_ID, LAND_WALL_THICKNESS_PX, wall_pieces  # noqa: E402
from navigation.walk_grid import build_walk_grid  # noqa: E402
from QuadTree import QuadTree, QuadTreeManager  # noqa: E402
from world_file import inside_polygon  # noqa: E402

WORLD = pygame.Rect(0, 0, 4000, 3000)
LAND = [[(300.0, 200.0), (3700.0, 400.0), (3500.0, 2800.0), (200.0, 2600.0)]]


def _tree():
    items = [HashableRect(rect, _id=LAND_WALL_ITEM_ID, mask=mask) for rect, mask in wall_pieces(LAND)]
    return QuadTree(items=items, depth=8, bounding_rect=WORLD, manager=QuadTreeManager())


def test_feet_cannot_walk_off_the_land_anywhere_along_the_edge():
    tree = _tree()
    centre = (1950, 1500)
    poly = LAND[0]
    escaped = 0
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        for k in range(1, 40):
            s = k / 40
            edge = (a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s)
            # Start 60 px inside the edge, walk 3 px a step straight out for 200 px.
            dx, dy = edge[0] - centre[0], edge[1] - centre[1]
            length = (dx * dx + dy * dy) ** 0.5
            ux, uy = dx / length, dy / length
            foot = pygame.Rect(0, 0, 30, 16)
            foot.center = (round(edge[0] - ux * 60), round(edge[1] - uy * 60))
            for _ in range(70):
                mx, my = collision_core.blocked_step(foot, round(ux * 3), round(uy * 3), tree)
                foot.move_ip(mx, my)
            # Pushed into the wall he may slide along it, but never past the outline.
            if not inside_polygon(foot.center, poly):
                escaped += 1
    assert escaped == 0


def test_walk_grid_is_blocked_along_the_edge():
    grid = build_walk_grid(_tree(), WORLD.width, WORLD.height, 50, 50)
    # Cells on the left edge (x from 300 down to 200 over y 200..2600) are blocked; the middle is not.
    col, row = grid.world_to_cell(250, 1400)
    assert not grid.is_walkable(col, row)
    col, row = grid.world_to_cell(1950, 1500)
    assert grid.is_walkable(col, row)
    blocked = sum(row.count(True) for row in grid.blocked)
    perimeter = 3400 + 2400 + 3300 + 2400
    assert blocked >= perimeter / 50  # at least one cell per 50 px of edge
    assert LAND_WALL_THICKNESS_PX < 50 * 3


def test_a_level_with_only_a_land_outline_gets_the_ring_and_nothing_else():
    """Sunspine Refined (level 18) is in no world file: its ring comes from level_modes.json's land outline."""
    import match_rules
    from land_edge import LandEdge

    outline = match_rules.load()["levels"]["18"]["land_outline_game_px"]
    edge = LandEdge.for_level("../levels/Frostreach/sunspine_7x6_refined", 18)
    assert edge is not None and edge.world is None and edge.piece is None
    assert edge.strips == [] and edge.red_lines() == []
    assert len(edge.wall_items) == len(wall_pieces(outline))
    assert edge.land[0][0] == (float(outline[0][0][0]), float(outline[0][0][1]))


def test_a_level_in_neither_file_gets_no_edge():
    from land_edge import LandEdge

    assert LandEdge.for_level("../levels/tmx", 6) is None
