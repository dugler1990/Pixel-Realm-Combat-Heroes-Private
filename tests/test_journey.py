"""A journey's places (PLAN_step5_world_map.md 3-6; Code/journey.py, world_file.py): spawn points walked
on, the respawn target after death, the world map's choice of entry point, its arrows, the in-game menu's
rows, starts per hero class. A made-up world of two levels, and the area-07 world file as it is."""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = REPO_ROOT / "Code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import pytest  # noqa: E402

import journey  # noqa: E402
import world_file  # noqa: E402
from world_file import World  # noqa: E402

A, B = "test/01/01", "test/01/02"


def _world():
    return World({
        "region": "test", "area": "01",
        "start": {"piece": A, "at": "player_spawn", "by_class": {"wizard": {"piece": B}}},
        "levels": {
            A: {"level_folder": "a_level", "level_number": 901,
                "game_to_world_px": {"x": [0.01, 100.0], "y": [0.01, 200.0]},
                "plan_outline_game_px": [[0, 0], [1000, 0], [1000, 1000]]},
            B: {"level_folder": "b_level", "level_number": 902,
                "game_to_world_px": {"x": [0.01, 100.0], "y": [0.01, 210.0]}},
        },
        "spawn_points": {
            A: [{"id": "camp", "name": "A camp", "at_game_px": [500, 400]}],
            B: [{"id": "start", "name": "B start", "at_game_px": [300, 300]},
                {"id": "ford", "name": "B ford", "at_game_px": [900, 300]}],
        },
    })


def _built(piece):
    return True


def test_spawn_points_from_the_world_file():
    w = _world()
    assert [(p.id, p.name, p.at) for p in w.spawn_points(B)] == [("start", "B start", (300.0, 300.0)),
                                                               ("ford", "B ford", (900.0, 300.0))]
    assert w.spawn_point(B, "ford").at == (900.0, 300.0)
    assert w.spawn_point(B, "nowhere") is None and w.spawn_points("test/01/09") == []


def test_start_per_hero_class():
    w = _world()
    assert w.start() == (A, "player_spawn")
    assert w.start("../Graphics/wizard/") == (B, "player_spawn")      # its row; no "at": the player spawn
    assert w.start("../Graphics/barb/") == (A, "player_spawn")        # no row of its own: the world's


def test_walking_onto_a_spawn_point_makes_it_the_last():
    w = _world()
    radius = journey.SPAWN_POINT_RADIUS_PX
    assert journey.spawn_point_at(w, A, (500 + radius + 1, 400)) is None
    point = journey.spawn_point_at(w, A, (500 + radius - 1, 400))
    assert point.id == "camp"
    progress = journey.reach_spawn_point({"visited": [A]}, point)
    assert progress["last_spawn"] == {"piece": A, "id": "camp"} and progress["level_spawns"] == {A: "camp"}
    progress = journey.reach_spawn_point(progress, journey.spawn_point_at(w, B, (905, 290)))
    assert progress["last_spawn"] == {"piece": B, "id": "ford"}
    assert progress["level_spawns"] == {A: "camp", B: "ford"} and progress["visited"] == [A]


def test_respawn_target_same_level_and_another_level():
    w = _world()
    # Walked onto A's camp, died in A: back in A at the camp.
    at_a = journey.reach_spawn_point({"piece": A}, w.spawn_point(A, "camp"))
    assert journey.respawn_target(w, at_a, _built) == (A, (500.0, 400.0))
    # Walked onto A's camp, crossed to B, died in B: back in A.
    in_b = dict(at_a, piece=B)
    assert journey.respawn_target(w, in_b, _built) == (A, (500.0, 400.0))
    # A no longer built: his class's start (B for a wizard), at its first spawn point.
    assert journey.respawn_target(w, in_b, lambda p: p != A, "../Graphics/wizard/") == (B, (300.0, 300.0))
    # No spawn point walked onto yet: the world's start, at its first spawn point.
    assert journey.respawn_target(w, {"piece": B}, _built) == (A, (500.0, 400.0))


def test_world_map_entry_point():
    w = _world()
    progress = {"piece": A, "position": [10.0, 20.0], "visited": [A, B]}
    # His current level: where he stood.
    assert journey.entry_point(w, progress, A) == (journey.CURRENT, (10.0, 20.0))
    # Another level, never entered in any way kept: its own start.
    assert journey.entry_point(w, progress, B) == (journey.START, None)
    # Where he last arrived across a border.
    progress = journey.note_arrival(progress, B, (850.0, 120.0))
    assert journey.entry_point(w, progress, B) == (journey.ARRIVAL, (850.0, 120.0))
    # The last spawn point walked onto in that level wins over the arrival.
    progress = journey.reach_spawn_point(progress, w.spawn_point(B, "ford"))
    assert journey.entry_point(w, progress, B) == (journey.SPAWN, (900.0, 300.0))
    # A spawn point the world file no longer has: the arrival.
    progress["level_spawns"][B] = "gone"
    assert journey.entry_point(w, progress, B) == (journey.ARRIVAL, (850.0, 120.0))


def test_unlocked_levels_are_the_visited_ones_still_built():
    w = _world()
    assert journey.unlocked(w, {"visited": [A, B, "test/01/09"]}, _built) == [A, B]
    assert journey.unlocked(w, {"visited": [A, B]}, lambda p: p == A) == [A]
    assert journey.unlocked(w, {}, _built) == []


def test_world_map_arrows():
    centres = {"a": (0, 0), "b": (10, 1), "c": (0, 10), "d": (-10, -10)}
    assert journey.step(centres, "a", (1, 0)) == "b"
    assert journey.step(centres, "a", (0, 1)) == "c"
    assert journey.step(centres, "a", (-1, 0)) == "d"       # 45 degrees off: still in the cone
    assert journey.step(centres, "b", (1, 0)) == "b"        # nothing to the right: stays
    assert journey.step({"a": (0, 0), "b": (10, 20)}, "a", (1, 0)) == "b"   # only on that side
    assert journey.step(centres, "missing", (1, 0)) == "missing"


def test_game_menu_rows():
    assert journey.game_menu_rows() == ["Resume", "Settings", "Exit to menu"]


def test_world_map_px_and_the_area_plan():
    w = _world()
    assert w.to_world_px(A, (1000, 500)) == pytest.approx((110.0, 205.0))
    assert w.plan_outline_world_px(A) == pytest.approx([(100.0, 200.0), (110.0, 200.0), (110.0, 210.0)])
    assert w.world_map_files() is None


def test_the_area_07_world_file():
    """The real draft: one spawn point per level at its own player spawn; the map picture and the plan."""
    world = world_file.find_world("frostreach/07")
    for piece in world.levels:
        points = world.spawn_points(piece)
        assert len(points) == 1
        folder = Path(world_file.LEVELS_DIR) / "Frostreach" / world.levels[piece]["level_folder"]
        text = (folder / "map.tmx").read_text(encoding="utf-8")
        assert f'x="{int(points[0].at[0])}" y="{int(points[0].at[1])}"' in text.split('name="player_spawn"', 2)[2]
    picture, areas = world.world_map_files()
    assert Path(picture).is_file()
    plan = world_file.load_areas(areas)
    assert len(plan) == 25 and plan[6].id == "07" and plan[6].name == "Bitter Floe Coast"
    assert world.start("../Graphics/barb/") == ("frostreach/07/01", "player_spawn")
