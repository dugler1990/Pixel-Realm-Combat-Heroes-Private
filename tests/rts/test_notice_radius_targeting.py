import math
import random

import pygame
import pytest
from unittest.mock import MagicMock

import benchmark_runtime  # noqa: F401  benchmark_broadphase needs it imported first
from benchmark_broadphase import MovingEntityBroadphaseAdapter
from combat_unit import CombatUnit
from hashRect import HashableRect
from Interaction import InteractionResolver


@pytest.fixture(scope="module", autouse=True)
def _pygame_display():
    pygame.init()
    if not pygame.display.get_surface():
        pygame.display.set_mode((1, 1))


def _enemy_at(center, entity_id, team_id="enemy_1"):
    enemy = MagicMock()
    enemy.id = entity_id
    enemy.team_id = team_id
    enemy.health = 10
    enemy.rect = pygame.Rect(0, 0, 20, 20)
    enemy.rect.center = center
    return enemy


def _grid(enemies):
    grid = MovingEntityBroadphaseAdapter(
        pygame.Rect(-3000, -3000, 6000, 6000), backend="grid", grid_cell_size=450
    )
    for enemy in enemies:
        grid.insert(HashableRect(enemy.rect, enemy.id))
    return grid


def _retaliating_unit(notice_radius):
    """A neutral_passive unit retaliating against enemy_1, with the real targeting methods."""
    resolver = InteractionResolver()
    level = MagicMock()
    level.interaction_resolver = resolver

    unit = MagicMock(spec=CombatUnit)
    unit.combat_context = {"level": level}
    unit.rect = pygame.Rect(0, 0, 20, 20)
    unit.rect.center = (0, 0)
    unit.id = 1
    unit.team_id = "neutral_passive"
    unit.combat_config = {"notice_radius": notice_radius}
    unit.recent_attacker_team_id = None
    unit.recent_attacker_until_ms = 0
    unit._aggro_target_cache = None
    unit._aggro_cache_frame = -1
    unit._aggro_cache_prefer_team = None
    resolver.faction_policy.register_retaliation(unit, "enemy_1", 1000)
    unit.retaliate_team_id = "enemy_1"
    unit.retaliate_until_ms = 10**12  # never runs out while the tests run
    for name in (
        "get_target_distance_direction",
        "_is_valid_aggro_target",
        "_notice_radius",
        "_current_prefer_team",
        "_aggro_cache_valid",
        "_nearest_hostile",
    ):
        setattr(unit, name, getattr(CombatUnit, name).__get__(unit, CombatUnit))
    return unit


def test_select_hostile_target_respects_notice_radius():
    near = _enemy_at((80, 0), 2)
    far = _enemy_at((800, 0), 3)
    unit = _retaliating_unit(notice_radius=100)

    target = CombatUnit.select_hostile_target(
        unit, entity_id_map={2: near, 3: far}, entity_quad_tree=_grid([near, far])
    )
    assert target is near


def test_nearest_hostile_is_exact_near_the_box_edge():
    """The first box reaches one grid cell (450 px) plus the margin past the fighter.

    A hostile in that box's corner can be further than one just outside its side, so a hit
    only settles the search when it lies within the reach itself.
    """
    unit = _retaliating_unit(notice_radius=2000)
    traps = (
        # In the corner (665 px) vs just outside the side (600 px).
        (_enemy_at((470, 470), 2), _enemy_at((0, 600), 3)),
        # Well inside the box (212 px) vs a little nearer on the axis (200 px).
        (_enemy_at((150, 150), 2), _enemy_at((0, 200), 3)),
    )
    for further, nearer in traps:
        unit._aggro_target_cache = None
        target = CombatUnit.select_hostile_target(
            unit,
            entity_id_map={further.id: further, nearer.id: nearer},
            entity_quad_tree=_grid([further, nearer]),
        )
        assert target is nearer


def test_nearest_hostile_matches_brute_force():
    rng = random.Random(1234)
    notice_radius = 2000
    unit = _retaliating_unit(notice_radius)

    def distance(enemy):
        return math.hypot(enemy.rect.centerx, enemy.rect.centery)

    def anywhere():
        return rng.randint(-2500, 2500), rng.randint(-2500, 2500)

    def out_of_sight():
        angle, radius = rng.uniform(0, 2 * math.pi), rng.uniform(2100, 2450)
        return int(radius * math.cos(angle)), int(radius * math.sin(angle))

    for layout in range(60):
        # Every fifth layout has nobody in sight: the box grows to the full radius and finds none.
        place = out_of_sight if layout % 5 == 4 else anywhere
        enemies = [
            _enemy_at(place(), 2 + i, team_id=rng.choice(("enemy_1", "neutral_passive")))
            for i in range(80)
        ]
        hostiles = [e for e in enemies if e.team_id == "enemy_1"]
        in_sight = [e for e in hostiles if distance(e) <= notice_radius]
        expected = min(in_sight, key=distance) if in_sight else None

        # The saved target sets where the search starts: none, nothing found last time,
        # a hostile in sight (start at its distance), a hostile out of sight.
        kind = layout % 4
        if kind == 0:
            unit._aggro_target_cache = None
        elif kind == 1:
            unit._aggro_target_cache = False
        elif kind == 2 and in_sight:
            unit._aggro_target_cache = rng.choice(in_sight)
        else:
            beyond = [e for e in hostiles if distance(e) > notice_radius]
            unit._aggro_target_cache = rng.choice(beyond) if beyond else None
        unit._aggro_cache_frame = 0  # long expired at frame 1000, so a search runs

        target = CombatUnit.select_hostile_target(
            unit,
            frame_number=1000,
            entity_id_map={e.id: e for e in enemies},
            entity_quad_tree=_grid(enemies),
        )
        if expected is None:
            assert target is None, f"layout {layout}"
        else:
            assert target is not None, f"layout {layout}"
            assert distance(target) == distance(expected), f"layout {layout}"
