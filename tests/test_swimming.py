"""Swimming (Code/PLAN_swimming.md): edges, the stamina drain, the water hole as ground, the clips. No window."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "Code"))

import player_mesh  # noqa: E402
import stamina  # noqa: E402
import surfaces  # noqa: E402
import swimming  # noqa: E402
import water_hole  # noqa: E402


@pytest.fixture
def ground():
    """Plain ground x < 100, cliff 100-200, deep water 200-400, shallow 400-500."""
    surfaces.reset()
    surfaces.set_surface((100, 0, 100, 500), "cliff")
    surfaces.set_surface((200, 0, 200, 500), "water")
    surfaces.set_surface((400, 0, 100, 500), "shallow_water")
    surfaces.enabled = True
    yield
    surfaces.reset()


def test_kinds(ground):
    assert [swimming.kind_at(x, 10) for x in (50, 150, 250, 450)] == ["land", "cliff", "deep", "shallow"]


@pytest.mark.parametrize("a, b, ok", [
    ("land", "deep", True),        # a low edge: he drops in
    ("deep", "land", False),       # out only with V
    ("land", "cliff", False),      # a face is never walked onto
    ("deep", "cliff", False),
    ("cliff", "deep", True),       # standing on a face cell he may still go in (it never happens by walking)
    ("deep", "shallow", True),     # the beach
    ("shallow", "land", True),
])
def test_crossings(a, b, ok):
    assert swimming.crossing_allowed(a, b) is ok


class _Body:
    stamina = 100.0
    level = None


def test_drain_pays_whole_points_and_keeps_the_rest(monkeypatch):
    monkeypatch.setattr(stamina.temperature, "exert", lambda *a: None)
    body = _Body()
    for _ in range(10):
        stamina.drain(body, 3.0, 0.1, 0)
    assert body.stamina + body._stamina_owed == pytest.approx(100.0 - 3.0)
    assert body.stamina == 97.0 or body.stamina == 98.0


def test_pit_is_shallow_at_the_edge_deep_inside_ground_on_the_slope():
    w, h = 600, 600
    lay = water_hole.layout_at("pit", w / 2, h / 2, 260)
    cls = water_hole.ground_classes(lay, w, h, 4, 40)
    row = int(lay.water.cy // 4)
    left = int((lay.water.cx - lay.water.rx) // 4)
    assert cls[row, left + 2] == 1                       # 8-12 px in: shallow
    assert cls[row, int(lay.water.cx // 4)] == 2          # the middle: deep
    assert cls[int((lay.opening.cy - lay.opening.ry + 8) // 4), int(lay.opening.cx // 4)] == 0    # the slope
    assert not (cls == 3).any()


def test_cliff_is_a_face_over_deep_water():
    w, h = 500, 500
    lay = water_hole.layout_at("cliff", w / 2, h / 2, 200)
    cls = water_hole.ground_classes(lay, w, h, 4, 40)
    col = int(lay.opening.cx // 4)
    assert cls[int((lay.waterline - 8) // 4), col] == 3
    assert cls[int((lay.waterline + 8) // 4), col] == 2
    assert not (cls == 1).any()


def test_flat_is_deep_to_the_rim():
    lay = water_hole.layout_at("flat", 250, 250, 200)
    cls = water_hole.ground_classes(lay, 500, 500, 4, 40)
    assert set(np.unique(cls)) == {0, 2}


@pytest.mark.parametrize("kw, want", [
    (dict(swimming=True), "tread"),
    (dict(swimming=True, moving=True), "swim"),
    (dict(swimming=True, moving=True, running=True), "swim_fast"),
    (dict(diving=True), "dive"),
    (dict(climbing_out=True), "climb_out"),
    (dict(swimming=True, attacking=True), "tread"),
])
def test_clips(kw, want):
    args = dict(attacking=False, moving=False)
    args.update(kw)
    assert player_mesh.choose_clip(**args) == want


def test_clip_fallbacks_reach_clips_a_pack_has():
    ranges = {"idle": 0, "move": 1, "run": 2, "jump": 3}
    assert [player_mesh.clip_in(ranges, c) for c in ("tread", "swim", "swim_fast", "dive", "climb_out")] == \
        ["idle", "move", "run", "jump", "idle"]
