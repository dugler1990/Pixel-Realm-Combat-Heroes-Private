"""world_file: neighbours, the shift between levels, crossing strips, arrival on land, the crossing
latch (PLAN_game_modes.md 5.3, 5.4). A made-up world of two 1000 px levels, A above B; no real level."""

import json
import math
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = REPO_ROOT / "Code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import pytest  # noqa: E402

import world_file  # noqa: E402
from world_file import CrossingLatch, World  # noqa: E402

A, B, C = "test/01/01", "test/01/02", "test/01/03"


def _square(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def _world(b_land=None):
    """A's land stops 50 px above its bottom edge (the border, y = 1000 in A); B sits right under A
    (A -> B shifts by (0, -1000)) and its land starts 30 px below its top edge. C is to A's right."""
    return {
        "region": "test", "area": "01",
        "levels": {
            A: {"level_folder": "a_level", "level_number": 901,
                "land_outline_game_px": [{"points": _square(100, 100, 900, 950)}],
                "neighbours": {B: {"add_game_px": [0, -1000]}, C: {"add_game_px": [-1000, 0]}}},
            B: {"level_folder": "b_level", "level_number": 902,
                "land_outline_game_px": [{"points": b_land or _square(100, 30, 900, 900)}],
                "neighbours": {A: {"add_game_px": [0, 1000]}}},
            C: {"level_folder": "c_level", "level_number": 903,
                "land_outline_game_px": [{"points": _square(30, 100, 900, 900)}],
                "neighbours": {A: {"add_game_px": [1000, 0]}}},
        },
        "borders": [
            {"pair": [A, B], "kind": "land",
             "game_px_in_01": [[0, 1000], [1000, 1000]], "game_px_in_02": [[0, 0], [1000, 0]]},
            {"pair": [A, C], "kind": "land",
             "game_px_in_01": [[1000, 0], [1000, 1000]], "game_px_in_03": [[0, 0], [0, 1000]]},
        ],
    }


def _only_b(piece):
    return piece == B


def test_lookup_neighbours_and_shift():
    w = World(_world())
    assert w.piece_for_folder("../levels/Test/b_level") == B
    assert w.piece_for_folder("../levels/Test/b_level/") == B
    assert w.piece_for_folder("../levels/Test/other") is None
    assert w.level_number(B) == 902
    assert sorted(b.neighbour for b in w.borders(A)) == [B, C]
    assert [b.neighbour for b in w.borders(B)] == [A]
    assert w.borders(B)[0].line == [(0.0, 0.0), (1000.0, 0.0)]
    assert w.to_neighbour(A, B, (500, 960)) == (500, -40)
    assert w.to_neighbour(B, A, (500, -40)) == (500, 960)
    assert w.display_name("frostreach/07/02") == "Frostreach 07/02"


def test_strip_follows_the_land_near_the_border():
    w = World(_world())
    strips = w.crossing_strips(A, _only_b, reach=300)
    assert len(strips) == 1 and strips[0].neighbour == B
    pts = strips[0].points
    # The bottom edge (50 px from the border) and the sides up to 300 px from the border.
    assert all(p[1] >= 700 - world_file.STRIP_SAMPLE_PX for p in pts)
    assert min(p[1] for p in pts) == pytest.approx(700, abs=world_file.STRIP_SAMPLE_PX)
    assert strips[0].distance((500, 950)) < 1
    assert strips[0].distance((500, 500)) > 400


def test_no_strip_where_the_neighbour_is_not_built_or_far():
    w = World(_world())
    assert w.crossing_strips(A, lambda piece: False) == []
    # C is not built here: A's right side (30 px from C's land) has no strip.
    assert all(s.neighbour == B for s in w.crossing_strips(A, _only_b))
    # B's land only reaches x = 500: past about 500 + sqrt(300^2 - 30^2) = 798 the border has no land
    # within reach on B's side.
    w = World(_world(b_land=_square(100, 30, 500, 900)))
    xs = [p[0] for p in w.crossing_strips(A, _only_b, reach=300)[0].points if p[1] > 940]
    assert max(xs) == pytest.approx(500 + math.sqrt(300 ** 2 - 30 ** 2), abs=world_file.STRIP_SAMPLE_PX)


def test_point_near_two_borders_goes_with_the_nearer():
    w = World(_world())
    strips = w.crossing_strips(A, lambda piece: True, reach=300)
    near_b = [s for s in strips if s.neighbour == B]
    near_c = [s for s in strips if s.neighbour == C]
    assert near_b and near_c
    # (900, 950): 50 px from A|B, 100 px from A|C.
    assert min(s.distance((900, 950)) for s in near_b) < 1
    # (900, 800): 200 px from A|B, 100 px from A|C.
    assert min(s.distance((900, 800)) for s in near_c) < 1
    assert min(s.distance((900, 800)) for s in near_b) > 50


def test_arrival_is_on_the_neighbours_land_and_inward():
    w = World(_world())
    # Shifted to (500, -40): above B's land (top edge y = 30); nearest land point (500, 30), 100 inward.
    assert w.arrival(A, B, (500, 960), margin=100) == pytest.approx((500, 130))
    # Back the other way: (500, 1040) is below A's land (bottom y = 950).
    assert w.arrival(B, A, (500, 40), margin=100) == pytest.approx((500, 850))
    # Already well inside: stays where he is.
    assert w.arrival(A, B, (500, 1400), margin=100) == pytest.approx((500, 400))
    # Inside but too near the edge: pushed in to the margin.
    assert w.arrival(A, B, (500, 1050), margin=100) == pytest.approx((500, 130))
    # Off a corner: along both edges' normals, so clear of both.
    x, y = w.arrival(A, B, (0, 900), margin=100)
    assert world_file.inside_polygon((x, y), w.land(B)[0])
    assert x - 100 > 60 and y - 30 > 60


def test_world_files_prefer_finished_over_draft(tmp_path):
    region = tmp_path / "Test"
    region.mkdir()
    (region / "world_test_01.draft.json").write_text(json.dumps(_world()), encoding="utf-8")
    assert [Path(p).name for p in world_file.world_files(str(tmp_path))] == ["world_test_01.draft.json"]
    (region / "world_test_01.json").write_text(json.dumps(_world()), encoding="utf-8")
    assert [Path(p).name for p in world_file.world_files(str(tmp_path))] == ["world_test_01.json"]
    world, piece = world_file.find_level("../levels/Test/a_level", levels_dir=str(tmp_path))
    assert piece == A and world.id == "test/01"
    assert world_file.find_level("../levels/Test/nowhere", levels_dir=str(tmp_path)) is None


def test_start_names_a_piece_of_the_world(tmp_path):
    data = _world()
    assert World(data).start() is None
    data["start"] = {"piece": A, "at": "player_spawn"}
    assert World(data).start() == (A, "player_spawn")
    data["start"] = {"piece": "test/09/09"}
    assert World(data).start() is None
    region = tmp_path / "Test"
    region.mkdir()
    (region / "world_test_01.draft.json").write_text(json.dumps(_world()), encoding="utf-8")
    assert world_file.find_world("test/01", levels_dir=str(tmp_path)).id == "test/01"
    assert world_file.find_world("test/02", levels_dir=str(tmp_path)) is None


def test_the_real_area_07_starts_in_07_01():
    world = world_file.find_world("frostreach/07")
    assert world.start() == ("frostreach/07/01", "player_spawn")
    assert world.level_number("frostreach/07/01") == 16


def test_latch_fires_once_until_he_leaves_the_strip():
    latch = CrossingLatch()          # just arrived: not armed
    assert latch.step(True) is False  # arrived standing in the strip
    assert latch.step(True) is False  # standing still: nothing
    assert latch.step(False) is False  # walks out
    assert latch.step(True) is True    # and back in: crosses
    assert latch.step(True) is False   # still in: once only
    latch = CrossingLatch()
    assert latch.step(False) is False  # arrived clear of the strip
    assert latch.step(True) is True
