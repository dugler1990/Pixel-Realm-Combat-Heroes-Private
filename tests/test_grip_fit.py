"""explode2/grip_fit.py: the held weapon's geometry (numpy only)."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools", "boss_sprite_pipeline", "explode2"))
import grip_fit  # noqa: E402


def stick(handle_r=0.02, blade_r=0.05):
    """A round stick 1 long up Z: a thin handle (bottom 20 %), a wide blade above."""
    rng = np.random.default_rng(0)
    z = np.linspace(0, 1, 400)
    a = rng.uniform(0, 2 * np.pi, z.size)
    r = np.where(z < 0.2, handle_r, blade_r)
    return np.column_stack([r * np.cos(a), r * np.sin(a), z])


def test_the_handle_is_the_bottom_end_and_the_grip_sits_offset_up_it():
    s = grip_fit.weapon_axis(stick(), "bottom", 0.1)
    assert s["axis"] @ (0, 0, 1) == pytest.approx(1, abs=1e-3)
    assert s["grip"][2] == pytest.approx(0.1, abs=0.02)
    assert s["radius"] == pytest.approx(0.02, abs=0.005)


def test_handle_top_turns_the_axis():
    s = grip_fit.weapon_axis(stick(), "top", 0.1)
    assert s["axis"] @ (0, 0, 1) == pytest.approx(-1, abs=1e-3)
    assert s["grip"][2] == pytest.approx(0.9, abs=0.02)


def test_handle_gap_is_negative_inside_the_handle():
    g = grip_fit.handle_gap([(0, 0, 0), (0.5, 0, 3), (2, 0, 0)], np.zeros(3), (0, 0, 1), 1.0)
    assert g.tolist() == pytest.approx([-1.0, -0.5, 1.0])


def test_inside_palm_is_wrist_side_and_under_the_palm_surface():
    K, along, palm = np.zeros(3), np.array((1.0, 0, 0)), np.array((0, 0, 1.0))
    P = [(-0.1, 0, 0.05), (0.1, 0, 0.05), (-0.1, 0, 0.2)]
    assert grip_fit.inside_palm(P, K, along, palm, 0.1).tolist() == [True, False, False]
