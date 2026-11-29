"""Colours fixed by hand: what a selection touches, and what it becomes."""

from __future__ import annotations

import cv2
import numpy as np
import pytest
from PIL import Image

from tools.painted_map_pipeline.world_levels.colour_edits import (
    Fixer,
    apply_fixes,
    check_fixes,
    colour_around,
)

BLUE, RED = (40, 70, 130), (150, 50, 40)


def _scene(size=240):
    """Left half blue, right half red, a little grain, black border."""
    rng = np.random.default_rng(0)
    rgb = np.zeros((size, size, 3), np.int32)
    rgb[:, : size // 2], rgb[:, size // 2 :] = BLUE, RED
    rgb = np.clip(rgb + rng.integers(-6, 7, rgb.shape), 1, 255).astype(np.uint8)
    rgb[:8], rgb[-8:], rgb[:, :8], rgb[:, -8:] = 0, 0, 0, 0
    return rgb


def _lab(rgb):
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(float)


TARGET = [140.0, 120.0, 140.0]


def test_only_the_clicked_colour_moves_and_its_average_lands_on_the_target():
    drawn = _scene()
    fixer = Fixer(drawn, drawn)
    out = fixer.apply(check_fixes([{"colour": fixer.colour_at((60, 120)), "do": "match", "target": TARGET}]))
    inside = np.s_[40:200, 30:100]
    assert np.abs(_lab(out)[inside].reshape(-1, 3).mean(axis=0) - TARGET).max() < 1.5
    assert (out[:, 130:] == drawn[:, 130:]).all()          # red untouched
    assert (out[drawn.sum(axis=2) == 0] == 0).all()        # background stays black
    # grain (contrast) is kept
    assert abs(_lab(out)[inside][..., 0].std() - _lab(drawn)[inside][..., 0].std()) < 1.0


def test_leave_gives_the_models_pixels_back_also_where_align_changed_the_colour():
    drawn = _scene()
    aligned = np.where(drawn.sum(axis=2, keepdims=True) > 0, np.uint8(90), np.uint8(0)).repeat(3, axis=2)
    fixer = Fixer(drawn, aligned)
    out = fixer.apply(check_fixes([{"colour": fixer.colour_at((180, 120)), "do": "leave"}]))
    assert (out[40:200, 150:210] == drawn[40:200, 150:210]).all()
    assert (out[:, :100] == aligned[:, :100]).all()


def test_a_lasso_limits_a_colour_and_the_last_fix_wins():
    drawn = _scene()
    fixer = Fixer(drawn, drawn)
    lasso = [[20, 20], [100, 20], [100, 120], [20, 120]]
    blue = fixer.colour_at((60, 60))
    one = {"colour": blue, "polygon": lasso, "do": "match", "target": TARGET}
    out = fixer.apply(check_fixes([one]))
    assert (out[130:] == drawn[130:]).all() and (out[60, 60] != drawn[60, 60]).any()
    back = fixer.apply(check_fixes([one, {"colour": blue, "do": "leave"}]))
    assert (back[40:100, 40:100] == drawn[40:100, 40:100]).all()


def test_off_strength_0_and_unfinished_change_nothing():
    drawn = _scene()
    fixer = Fixer(drawn, drawn)
    fix = {"colour": fixer.colour_at((60, 60)), "do": "match", "target": TARGET}
    for change in ({"on": False}, {"strength": 0}, {"do": None}):
        assert (fixer.apply(check_fixes([{**fix, **change}])) == drawn).all()


def test_how_alike_widens_the_selection():
    drawn = _scene()
    fixer = Fixer(drawn, drawn)
    blue = fixer.colour_at((60, 60))
    shares = [fixer.share(fixer.select(check_fixes([{"colour": blue, "alike": a}])[0])) for a in (5, 15, 50)]
    assert shares[0] <= shares[1] <= shares[2] and 0.4 < shares[1] < 0.6


def test_clicks_off_the_land_are_refused_and_alpha_is_kept():
    drawn = _scene()
    fixer = Fixer(drawn, drawn)
    for point in ((-4, 10), (2, 2), (9999, 5)):
        with pytest.raises(ValueError):
            fixer.colour_at(point)
    with pytest.raises(ValueError):
        colour_around(np.zeros((50, 50, 3), np.uint8), (20, 20))
    rgba = np.dstack([drawn, np.full(drawn.shape[:2], 77, np.uint8)])
    out = apply_fixes(Image.fromarray(drawn), Image.fromarray(rgba), None, check_fixes(
        [{"polygon": [[20, 20], [200, 20], [200, 200]], "do": "match", "target": TARGET}]))
    assert (np.asarray(out)[..., 3] == 77).all()


def test_the_whole_cell_follows_an_accepted_one():
    from tools.painted_map_pipeline.world_levels.colour_reference import CellPairs, Table

    original = _scene(480)
    darker = np.where(original.sum(axis=2, keepdims=True) > 0, np.clip(original.astype(int) - 25, 1, 255), 0)
    table = Table([CellPairs.of(_lab(original[40:440:4, 40:440:4]).reshape(-1, 3),
                                _lab(darker.astype(np.uint8)[40:440:4, 40:440:4]).reshape(-1, 3))], min_bin=1)
    fixer = Fixer(original, original, original=original, table=lambda source: table)
    out = fixer.apply(check_fixes([{"whole": True, "do": "cell", "from": "05"}]))
    spot = np.s_[100:380, 60:180]
    wanted, got = darker[spot].mean(), out[spot].mean()
    assert abs(got - wanted) < 4 < abs(original[spot].mean() - wanted)
    with pytest.raises(ValueError):
        check_fixes([{"whole": True, "do": "match", "target": TARGET}])


def test_outlines_sit_on_the_colour_and_like_reads_any_picture():
    drawn = _scene()
    fixer = Fixer(drawn, drawn)
    blue = fixer.colour_at((60, 120))
    line = fixer.outline(fixer.like(drawn, blue, 15))[..., 3] > 0
    ys, xs = np.nonzero(line)
    assert len(xs) and xs.max() < 130                      # only round the blue half
    assert (fixer.outline(fixer.select(check_fixes([{"colour": blue}])[0]))[..., 3] > 0)[:, 130:].sum() == 0
    padded = drawn.copy()
    padded[:, 170:] = drawn[:, 30:100]                     # blue pasted on the red side, as padding is
    assert (fixer.outline(fixer.like(padded, blue, 15))[..., 3] > 0)[:, 175:].any()
