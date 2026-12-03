"""Sinking (Code/sinking.py): the ground state on a body, on the CPU with stub bodies.

The ground cells under the feet (`_foot_materials`, which needs a posed mesh) are patched to the material
at the feet point. Numbers come from config/footprints.json.
"""
import math
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

CODE_DIR = Path(__file__).resolve().parents[1] / "Code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import pygame  # noqa: E402

pygame.init()

import sinking  # noqa: E402
import Support  # noqa: E402
import surfaces  # noqa: E402
from abilities.dash import DashAbility  # noqa: E402
from Entity import Entity  # noqa: E402
from Settings import VIEW_ELEVATION_DEG, evasion_data  # noqa: E402

HEIGHT = 80.0
DT = 1.0 / 30.0


def _body(feet=(100.0, 100.0)):
    return SimpleNamespace(mesh_skin=SimpleNamespace(height_px=HEIGHT), airborne=False, is_dead=False,
                           feet=feet, ground_state=None, _dash_runtime=None, _leap_runtime=None)


@pytest.fixture
def snow(monkeypatch):
    """Deep snow for x < 500, water from there; the feet point stands for the cells under the feet."""
    surfaces.reset()
    surfaces.set_surface((0, 0, 500, 500), "deep_snow")
    surfaces.set_surface((500, 0, 500, 500), "water")
    surfaces.enabled = True
    monkeypatch.setattr(Support, "mesh_ground_feet", lambda body: body.feet)
    monkeypatch.setattr(sinking, "_foot_materials", lambda body, skin, cfg: [surfaces.material_at(*body.feet)])
    yield surfaces.config()
    surfaces.reset()


def test_accessors_are_neutral_on_a_plain_object():
    thing = object()
    assert sinking.sink_px(thing) == 0.0
    assert sinking.drawn_offset(thing) == 0.0
    assert sinking.speed_mul(thing) == 1.0
    assert sinking.goal(thing) == 0.0
    assert sinking.climbing(thing) is False
    assert sinking.mesh_clip(thing) == (0.0, 0.0, (1.0, 1.0, 1.0))
    sinking.end_climb(thing)
    sinking.clear(thing)
    assert sinking.mesh_clip(None) == (0.0, 0.0, (1.0, 1.0, 1.0))


def test_ground_off_leaves_no_state():
    surfaces.reset()
    body = _body()
    sinking.update(body, DT)
    assert body.ground_state is None
    assert sinking.land(body, 1.0) is None
    assert body.ground_state is None


def test_ground_off_drops_the_state(snow):
    body = _body()
    sinking.update(body, DT)
    assert sinking.sink_px(body) > 0
    surfaces.enabled = False
    sinking.update(body, DT)
    assert body.ground_state is None


def test_no_mesh_no_state(snow):
    body = _body()
    body.mesh_skin = None
    sinking.update(body, DT)
    assert body.ground_state is None


def test_first_frame_snaps_then_it_eases_at_the_rate(snow):
    mats = snow["materials"]
    deep = mats["deep_snow"]["sink_frac"] * HEIGHT
    body = _body(feet=(450.0, 100.0))
    sinking.update(body, DT)
    assert sinking.sink_px(body) == pytest.approx(deep)
    assert sinking.goal(body) == pytest.approx(deep)
    assert sinking.speed_mul(body) == pytest.approx(mats["deep_snow"]["speed_mul"])
    assert sinking.drawn_offset(body) == pytest.approx(deep * math.cos(math.radians(VIEW_ELEVATION_DEG)))
    assert sinking.mesh_clip(body) == (pytest.approx(deep), snow["sink_line_px"], tuple(mats["deep_snow"]["shadow"]))

    body.feet = (510.0, 100.0)                  # a step onto water: under teleport_px, so it eases
    sinking.update(body, DT)
    assert sinking.goal(body) == 0.0
    assert sinking.sink_px(body) == pytest.approx(deep - snow["sink_rate_px_s"] * DT)
    assert sinking.speed_mul(body) == pytest.approx(mats["water"].get("speed_mul", 1.0))


def test_teleport_snaps(snow):
    body = _body()
    sinking.update(body, DT)
    body.feet = (body.feet[0] + 500 + snow["teleport_px"], 100.0)     # onto the water, further than teleport_px
    sinking.update(body, DT)
    assert sinking.sink_px(body) == 0.0
    assert sinking.mesh_clip(body) == (0.0, 0.0, (1.0, 1.0, 1.0))


def test_airborne_is_not_sunk_and_keeps_the_last_slow(snow):
    body = _body()
    sinking.update(body, DT)
    slow = sinking.speed_mul(body)
    body.airborne = True
    sinking.update(body, DT)
    assert sinking.sink_px(body) == 0.0
    assert sinking.speed_mul(body) == slow       # conditions.ground_speed_mul answers 1 in the air
    body.airborne = False
    sinking.update(body, DT)                    # the first frame down snaps
    assert sinking.sink_px(body) == pytest.approx(sinking.goal(body))


def test_landing_buries_and_the_climb_ends_at_the_walking_sink(snow):
    deep = snow["materials"]["deep_snow"]
    walking = deep["sink_frac"] * HEIGHT
    buried = deep["landing_sink_frac"] * HEIGHT
    body = _body()
    feet, depth, hole_radius, colour = sinking.land(body, 1.0)
    assert feet == body.feet
    assert depth == pytest.approx(buried)
    assert hole_radius == pytest.approx(snow["hole_radius_frac"] * HEIGHT)
    assert tuple(colour) == tuple(deep["spray"])
    assert sinking.climbing(body)

    sinking.update(body, DT)                    # the landing frame keeps the landing sink
    assert sinking.sink_px(body) == pytest.approx(buried)
    assert sinking.speed_mul(body) == pytest.approx(deep["speed_mul"] * snow["climb_speed_mul"])
    frames = 0
    while sinking.climbing(body):
        sinking.update(body, DT)
        frames += 1
        assert walking - 1e-9 <= sinking.sink_px(body) <= buried + 1e-9
        assert frames < 1000
    assert frames == math.ceil(snow["climb_out_s"] / DT - 1e-9)
    assert sinking.sink_px(body) == pytest.approx(walking)
    sinking.update(body, DT)
    assert sinking.speed_mul(body) == pytest.approx(deep["speed_mul"])


def test_no_burial_where_the_ground_has_none(snow):
    body = _body(feet=(600.0, 100.0))           # water
    assert sinking.land(body, 1.0) is None
    assert not sinking.climbing(body)
    assert sinking.land(_body(), 0.0) is None    # no charge


def test_dash_is_refused_while_climbing(snow):
    body = _body()
    sinking.land(body, 1.0)
    dash = DashAbility("slide", evasion_data["slide"])
    assert dash.try_start(body, None, direction="right") is False
    assert body._dash_runtime is None


def test_knockback_ends_the_climb(snow):
    body = _body()
    sinking.land(body, 1.0)
    Entity.cancel_displacement_abilities(body)
    assert not sinking.climbing(body)
    assert sinking.sink_px(body) > 0            # still in the hole; the next update eases it


def test_dead_clears(snow):
    body = _body()
    sinking.land(body, 1.0)
    body.is_dead = True
    sinking.update(body, DT)
    assert body.ground_state is None
