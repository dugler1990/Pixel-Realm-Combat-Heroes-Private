from __future__ import annotations

import numpy as np
from PIL import Image

from tools.painted_map_pipeline.world_levels.colour_align import (
    align_to_paired_padding,
)


def _scene(height=80, width=160, join=60):
    palette = np.asarray(
        [
            (12, 58, 104),
            (28, 82, 132),
            (92, 132, 164),
            (188, 210, 224),
        ],
        dtype=np.uint8,
    )
    target_palette = np.asarray(
        [
            (34, 78, 118),
            (52, 104, 146),
            (112, 148, 176),
            (204, 220, 230),
        ],
        dtype=np.uint8,
    )
    yy, xx = np.indices((height, width))
    classes = (xx // 8 + yy // 8) % len(palette)
    source_rgb = palette[classes]
    source = np.dstack((source_rgb, np.full((height, width), 255, dtype=np.uint8)))
    locked = np.zeros((height, width), dtype=np.uint8)
    pending = np.zeros_like(locked)
    locked[:, :join] = 255
    pending[:, join:] = 255
    accepted = np.zeros_like(source_rgb)
    accepted[:, :join] = target_palette[classes[:, :join]]
    return source, accepted, locked, pending, join, target_palette[classes]


def test_paired_colour_alignment_maps_new_art_and_preserves_geometry():
    source, accepted, locked, pending, join, expected = _scene()
    source[0:10, join + 20 : join + 30, :3] = 0
    painted_pending = (pending > 0) & (source[..., :3].sum(axis=2) > 20)
    before_error = np.abs(
        source[painted_pending, :3].astype(np.int16) - expected[painted_pending].astype(np.int16)
    ).mean()

    aligned, info = align_to_paired_padding(
        Image.fromarray(source),
        Image.fromarray(accepted),
        Image.fromarray(locked),
        Image.fromarray(pending),
    )
    result = np.asarray(aligned)
    after_error = np.abs(
        result[painted_pending, :3].astype(np.int16) - expected[painted_pending].astype(np.int16)
    ).mean()

    assert after_error < before_error * 0.35
    # Under the padding the model's own pixels are recoloured too (the padding is pasted
    # over them later; a feather fades into them), so there they become padding colours.
    assert np.array_equal(result[:, :join, :3], accepted[:, :join])
    assert np.all(result[0:10, join + 20 : join + 30, :3] == 0)
    assert info["corrected_pixels"] == int(painted_pending.sum())
    assert info["strength"] == 1.0
    accepted_colours = {tuple(int(v) for v in colour) for colour in accepted[accepted.sum(2) > 20]}
    used = {tuple(int(v) for v in colour) for colour in result[painted_pending][:, :3]}
    assert used <= accepted_colours


def test_alignment_learns_from_raw_after_the_cut_erases_the_overlap():
    raw, accepted, locked, pending, join, expected = _scene()
    cut = raw.copy()
    cut[:, :join, :3] = 0
    cut[0:10, join + 20 : join + 30, :3] = 0
    painted_pending = (pending > 0) & (cut[..., :3].sum(axis=2) > 20)
    before_error = np.abs(
        cut[painted_pending, :3].astype(np.int16) - expected[painted_pending].astype(np.int16)
    ).mean()

    aligned, info = align_to_paired_padding(
        Image.fromarray(cut),
        Image.fromarray(accepted),
        Image.fromarray(locked),
        Image.fromarray(pending),
        raw=Image.fromarray(raw),
    )
    result = np.asarray(aligned)
    after_error = np.abs(
        result[painted_pending, :3].astype(np.int16) - expected[painted_pending].astype(np.int16)
    ).mean()

    assert after_error < before_error * 0.35
    assert np.all(result[:, :join, :3] == 0)
    assert np.all(result[0:10, join + 20 : join + 30, :3] == 0)
    assert info["corrected_pixels"] == int(painted_pending.sum())
    accepted_colours = {tuple(int(v) for v in colour) for colour in accepted[accepted.sum(2) > 20]}
    used = {tuple(int(v) for v in colour) for colour in result[painted_pending][:, :3]}
    assert used <= accepted_colours


def _noise_scene(height=80, width=160, join=60, seed=5):
    """Per-pixel noise of the same four colours: a shift of even one pixel breaks most pairs.

    The 8 px checkerboard above keeps about half its pairs right under a small shift, which
    is enough for the per-bin median to recover, so it cannot show the drift doing harm.
    """
    source, accepted, locked, pending, join, _ = _scene(height, width, join)
    palette = np.unique(source[..., :3].reshape(-1, 3), axis=0)
    targets = np.unique(accepted[:, :join].reshape(-1, 3), axis=0)
    classes = np.random.default_rng(seed).integers(0, len(palette), (height, width))
    raw = np.dstack((palette[classes], np.full((height, width), 255, dtype=np.uint8)))
    accepted = np.zeros_like(accepted)
    accepted[:, :join] = targets[classes[:, :join]]
    return raw, accepted, locked, pending, targets[classes]


def _pending_error(image, expected, pending):
    painted = (pending > 0) & (image[..., :3].sum(axis=2) > 20)
    return np.abs(image[painted, :3].astype(np.int16) - expected[painted].astype(np.int16)).mean()


def test_drifted_pairs_fail_and_the_offset_puts_them_back():
    """The model drew everything (dx, dy) off; dragging the padding by the same fixes the map."""
    from tools.painted_map_pipeline.world_levels.result_ingest import _shift_black

    raw, accepted, locked, pending, expected = _noise_scene()
    dx, dy = 3, -2
    drifted = np.asarray(_shift_black(Image.fromarray(raw), dx, dy))
    before = _pending_error(raw, expected, pending)

    def aligned_with(pair_source):
        out, _ = align_to_paired_padding(
            Image.fromarray(raw), Image.fromarray(accepted), Image.fromarray(locked),
            Image.fromarray(pending), raw=pair_source,
        )
        return _pending_error(np.asarray(out), expected, pending)

    misaligned = aligned_with(Image.fromarray(drifted))
    corrected = aligned_with(_shift_black(Image.fromarray(drifted), -dx, -dy))
    assert misaligned > before * 0.35
    assert corrected < before * 0.35


def test_the_band_a_shift_opens_is_black():
    from tools.painted_map_pipeline.world_levels.result_ingest import _shift_black

    raw = _noise_scene()[0]
    shifted = np.asarray(_shift_black(Image.fromarray(raw), -3, 2))
    assert np.all(shifted[:2, :, :3] == 0)          # down 2: the top rows are new
    assert np.all(shifted[:, -3:, :3] == 0)         # left 3: the right columns are new
    assert np.array_equal(shifted[2:, :-3], raw[:-2, 3:])


def _flat_new_cell_scene(seed=3, height=120, width=240, join=80):
    """Padding with full contrast. The model's picture is darker, and only half of it follows
    the padding's detail -- the other half is detail of its own, as when the model drew things
    in slightly different places. Each colour group's median then sits between the two, which
    is what makes the swap grey."""
    import cv2

    rng = np.random.default_rng(seed)

    def field():
        f = cv2.GaussianBlur(rng.random((height, width)).astype(np.float32), (0, 0), 2)
        return (f - f.min()) / (f.max() - f.min())

    def blue(lightness):
        return np.stack([20 + 200 * lightness, 60 + 170 * lightness, 110 + 130 * lightness],
                        axis=-1).astype(np.uint8)

    padding_detail, own_detail = field(), field()
    raw_rgb = (blue(0.5 * padding_detail + 0.5 * own_detail).astype(np.float32) * 0.7 + 20)
    raw = np.dstack((raw_rgb.astype(np.uint8), np.full((height, width), 255, np.uint8)))
    locked = np.zeros((height, width), np.uint8)
    locked[:, :join] = 255
    accepted = np.zeros((height, width, 3), np.uint8)
    accepted[:, :join] = blue(padding_detail)[:, :join]
    return raw, accepted, locked, 255 - locked, join


def _lightness(rgb):
    import cv2

    return cv2.cvtColor(np.ascontiguousarray(rgb), cv2.COLOR_RGB2LAB)[..., 0].astype(np.float32)


def test_match_restores_the_padding_contrast_the_swap_loses():
    raw, accepted, locked, pending, join = _flat_new_cell_scene()
    images = [Image.fromarray(a) for a in (raw, accepted, locked, pending)]
    padding_spread = _lightness(accepted[:, :join]).std()
    spreads = {}
    for method in ("swap", "match"):
        out, info = align_to_paired_padding(*images, method=method)
        assert info["method"] == method
        spreads[method] = _lightness(np.asarray(out)[:, join:, :3]).std() / padding_spread
    assert spreads["swap"] < 0.8
    assert abs(spreads["match"] - 1.0) < abs(spreads["swap"] - 1.0)
    assert abs(spreads["match"] - 1.0) < 0.1


def test_match_leaves_the_background_black_alone():
    """Black joined to the canvas edge is background: not recoloured."""
    raw, accepted, locked, pending, join = _flat_new_cell_scene()
    raw[0:10, join + 30 : join + 40, :3] = 0
    out, _ = align_to_paired_padding(*(Image.fromarray(a) for a in (raw, accepted, locked, pending)))
    assert not np.asarray(out)[0:10, join + 30 : join + 40, :3].any()


def test_dark_art_enclosed_by_paint_is_recoloured():
    """Black inside the art (a crevice) is art, not a gap: it is recoloured like the rest."""
    raw, accepted, locked, pending, join = _flat_new_cell_scene()
    raw[40:50, join + 30 : join + 40, :3] = 0
    out, info = align_to_paired_padding(*(Image.fromarray(a) for a in (raw, accepted, locked, pending)))
    assert np.asarray(out)[40:50, join + 30 : join + 40, :3].any()
    assert info["corrected_total"] == int(raw[..., :3].size // 3)


def test_both_sides_of_a_feathered_join_are_corrected():
    """The feather fades the padding into the model's pixels under it, so those are corrected
    the same way as the new cell; left raw they made a step at the join."""
    raw, accepted, locked, pending, join = _flat_new_cell_scene()
    out, info = align_to_paired_padding(*(Image.fromarray(a) for a in (raw, accepted, locked, pending)))
    out = np.asarray(out)
    under, new = _lightness(out[:, join - 6 : join, :3]).mean(), _lightness(out[:, join : join + 6, :3]).mean()
    raw_under = _lightness(raw[:, join - 6 : join, :3]).mean()
    assert info["corrected_under_padding"] == int((locked > 0).sum())
    assert abs(under - new) < abs(raw_under - new)


def test_every_drawn_pixel_is_recoloured_not_just_the_masked_ones():
    """Where colours are written does not depend on the masks: a drawn pixel outside both the
    new cell and the padding is recoloured exactly like the same colour inside the new cell."""
    raw, accepted, locked, pending, join = _flat_new_cell_scene()
    pending = pending.copy()
    pending[:, -12:] = 0  # a strip the model drew that is neither new cell nor padding
    out, info = align_to_paired_padding(*(Image.fromarray(a) for a in (raw, accepted, locked, pending)),
                                        method="swap")
    out = np.asarray(out)[..., :3]
    drawn = raw[..., :3].sum(axis=2) > 20
    assert info["corrected_total"] == int(drawn.sum())
    strip = np.zeros(drawn.shape, bool)
    strip[:, -12:] = True
    inside = (pending > 0) & drawn
    checked = 0
    for y, x in zip(*np.where(strip & drawn)):
        same = inside & (raw[..., :3] == raw[y, x, :3]).all(axis=2)
        if same.any():
            assert (out[same][0] == out[y, x]).all()
            checked += 1
    assert checked > 0


def test_an_unknown_colour_method_is_refused():
    import pytest

    raw, accepted, locked, pending, _ = _flat_new_cell_scene()
    with pytest.raises(ValueError, match="colour method"):
        align_to_paired_padding(*(Image.fromarray(a) for a in (raw, accepted, locked, pending)),
                                method="grade")


def test_the_padding_palette_is_built_once_per_padding():
    from tools.painted_map_pipeline.world_levels import colour_align

    _, accepted, locked, _, _ = _flat_new_cell_scene()
    rgb, mask = np.ascontiguousarray(accepted[..., :3]), locked > 0
    colour_align._PALETTE_CACHE.clear()
    first = colour_align._padding_palette(rgb, mask)
    second = colour_align._padding_palette(rgb, mask)
    assert len(colour_align._PALETTE_CACHE) == 1
    assert np.array_equal(first, second)
    assert np.array_equal(first, colour_align._build_padding_palette(rgb, mask))
    other = rgb.copy()
    other[mask] = 255 - other[mask]
    colour_align._padding_palette(other, mask)
    assert len(colour_align._PALETTE_CACHE) == 2


def test_a_feathered_paste_keeps_opaque_pixels_opaque():
    """The blend used to cut 254.99998 down to 254: alpha 254 along every feathered join."""
    from tools.painted_map_pipeline.world_levels.result_ingest import _paste_padding_feathered

    raw, accepted, locked, pending, join = _flat_new_cell_scene()
    placed = Image.fromarray(raw).convert("RGBA")
    padding = Image.fromarray(np.dstack((accepted[..., :3], np.full(locked.shape, 255, np.uint8))))
    _paste_padding_feathered(placed, padding, Image.fromarray(locked), Image.fromarray(pending), 13)
    assert (np.asarray(placed)[..., 3] == 255).all()


# -- "safe": only align what the padding is a reference for (PLAN_colour_control.md) -------------


def _wide_scene(new_rgb, height=160, width=640, join=200):
    """Blue padding that the model drew darker; from 200 px past the join the new cell is
    ``new_rgb``, so there is land like the padding and land of its own."""
    raw, accepted, locked, pending, _ = _flat_new_cell_scene(height=height, width=width, join=join)
    other = join + 200
    noise = np.random.default_rng(1).integers(-4, 5, (height, width - other, 1))
    raw = raw.copy()
    raw[:, other:, :3] = np.clip(np.asarray(new_rgb) + noise, 21, 255)
    return raw, accepted, locked, pending, join, other


def _images(*arrays):
    return [Image.fromarray(a) for a in arrays]


def test_safe_leaves_a_colour_the_padding_does_not_have_and_match_does_not():
    raw, accepted, locked, pending, join, other = _wide_scene((200, 40, 20))
    far = np.s_[:, other + 120 :]
    safe, info = align_to_paired_padding(*_images(raw, accepted, locked, pending), method="safe")
    match, _ = align_to_paired_padding(*_images(raw, accepted, locked, pending), method="match")
    assert np.array_equal(np.asarray(safe)[far], raw[far])
    moved = np.abs(np.asarray(match)[far].astype(int) - raw[far].astype(int))[..., :3].mean()
    assert moved > 20
    # the land like the padding is still aligned
    near = np.s_[:, join : join + 60]
    assert np.abs(np.asarray(safe)[near].astype(int) - raw[near].astype(int)).mean() > 5
    assert info["method"] == "safe" and info["reach"] == 32.0
    assert 0.2 < info["left_share"] < 0.8
    assert abs(info["padding_share"] + info["left_share"] - 1.0) < 0.002


def test_safe_aligns_known_colours_as_well_as_match():
    source, accepted, locked, pending, join, expected = _scene()
    before = _pending_error(source, expected, pending)
    out, info = align_to_paired_padding(*_images(source, accepted, locked, pending), method="safe")
    assert _pending_error(np.asarray(out), expected, pending) < before * 0.35
    assert info["padding_share"] == 1.0


def test_safe_does_not_darken_snow_beside_dark_padding():
    """Match gives the new cell the padding's light/dark proportions; safe learns lightness from
    the same land on both sides, so land that is lighter all over stays lighter."""
    raw, accepted, locked, pending, join, other = _wide_scene((235, 240, 245))
    accepted = accepted // 2
    raw[:, :other, :3] //= 2
    raw[..., :3] = np.maximum(raw[..., :3], 12)
    snow = np.s_[:, other + 120 :, :3]
    before = _lightness(raw[snow]).mean()
    out = {m: _lightness(np.asarray(align_to_paired_padding(
        *_images(raw, accepted, locked, pending), method=m)[0])[snow]).mean() for m in ("safe", "match")}
    assert abs(out["safe"] - before) < 1
    assert out["match"] < before - 20


def test_the_lightness_shift_is_held_past_the_lightest_value_seen():
    from tools.painted_map_pipeline.world_levels.colour_align import _lightness_shift

    copy = np.linspace(50, 150, 1000)
    shift = _lightness_shift(np.asarray([60.0, 100.0, 200.0, 240.0]), copy, copy + 10)
    assert np.allclose(shift, 10, atol=0.5)   # 240 stays 40 above 200: not flattened


def test_safe_at_strength_zero_changes_nothing_and_black_stays_black():
    raw, accepted, locked, pending, join = _flat_new_cell_scene()
    raw[0:10, join + 30 : join + 40, :3] = 0
    images = _images(raw, accepted, locked, pending)
    off, _ = align_to_paired_padding(*images, method="safe", strength=0.0)
    assert np.array_equal(np.asarray(off), raw)
    on, _ = align_to_paired_padding(*images, method="safe")
    assert not np.asarray(on)[0:10, join + 30 : join + 40, :3].any()


def test_a_longer_reach_aligns_more():
    raw, accepted, locked, pending, _, _ = _wide_scene((200, 40, 20))
    shares = [align_to_paired_padding(*_images(raw, accepted, locked, pending), method="safe",
                                      reach=reach)[1]["padding_share"] for reach in (13, 400)]
    assert shares[0] < shares[1]


def test_the_preview_says_what_safe_will_do():
    from tools.painted_map_pipeline.world_levels.colour_align import safe_preview

    raw, accepted, locked, pending, join, other = _wide_scene((200, 40, 20))
    padding, from_map, drawn, shares = safe_preview(*_images(raw, accepted, locked, pending))
    _, info = align_to_paired_padding(*_images(raw, accepted, locked, pending), method="safe")
    assert shares == {key: info[key] for key in ("padding_share", "map_share", "left_share")}
    assert padding[:, join : join + 60].min() > 0.9 and not padding[:, other + 120 :].any()
    assert drawn.all() and not from_map.any()


def _map_table(shift, colours):
    """A table in which every one of ``colours`` (RGB) is moved by ``shift`` (Lab)."""
    import cv2
    from tools.painted_map_pipeline.world_levels.colour_reference import CellPairs, Table

    lab = cv2.cvtColor(np.asarray(colours, np.uint8).reshape(-1, 1, 3), cv2.COLOR_RGB2LAB)
    lab = np.repeat(lab.reshape(-1, 3).astype(np.float32), 50, axis=0)
    return Table([CellPairs.of(lab, lab + np.asarray(shift, np.float32))])


def _flat(rgb, height=160, width=320):
    out = np.full((height, width, 4), 255, np.uint8)
    out[..., :3] = rgb
    return out


def test_a_cell_with_no_padding_aligns_to_the_map():
    """The map says this original colour ends 20 lighter; the model drew it as the original."""
    import pytest
    from tools.painted_map_pipeline.world_levels.colour_align import align_safe

    raw = _flat((90, 110, 140))
    none = np.zeros(raw.shape[:2], np.uint8)
    images = _images(raw, np.zeros_like(raw[..., :3]), none, 255 - none)
    table = _map_table((20, 0, 0), [(90, 110, 140)])
    out, info = align_safe(*images, learn="map", original=Image.fromarray(raw), table=table)
    lift = _lightness(np.asarray(out)[..., :3]).mean() - _lightness(raw[..., :3]).mean()
    assert 18 < lift < 22 and info["map_share"] == 1.0
    both, _ = align_safe(*images, learn="both", original=Image.fromarray(raw), table=table)
    assert np.array_equal(np.asarray(both), np.asarray(out))   # no padding: the map alone
    with pytest.raises(ValueError, match="requires accepted padding"):
        align_safe(*images, learn="padding")


def test_the_map_leaves_a_colour_it_has_never_seen():
    from tools.painted_map_pipeline.world_levels.colour_align import align_safe

    raw = _flat((210, 40, 20))
    none = np.zeros(raw.shape[:2], np.uint8)
    out, info = align_safe(*_images(raw, np.zeros_like(raw[..., :3]), none, 255 - none), learn="map",
                           original=Image.fromarray(raw), table=_map_table((20, 0, 0), [(90, 110, 140)]))
    assert np.array_equal(np.asarray(out), raw) and info["left_share"] == 1.0


def test_lasso_areas_leave_align_to_padding_or_to_another_cell():
    from tools.painted_map_pipeline.world_levels.colour_align import align_safe

    raw, accepted, locked, pending, join, other = _wide_scene((200, 40, 20))
    images = _images(raw, accepted, locked, pending)
    plain = np.asarray(align_safe(*images)[0])
    box = lambda x0, x1: [[x0, 0], [x1, 0], [x1, 159], [x0, 159]]  # noqa: E731
    near, red = box(join + 10, join + 190), box(other + 100, other + 230)
    middle = np.s_[60:100, join + 70 : join + 130]
    red_middle = np.s_[60:100, other + 150 : other + 180]

    left = np.asarray(align_safe(*images, regions=[{"polygon": near, "mode": "leave"}])[0])
    assert np.array_equal(left[middle], raw[middle]) and not np.array_equal(plain[middle], raw[middle])
    assert np.array_equal(left[:, join + 195 :], plain[:, join + 195 :])   # outside: not changed

    told = np.asarray(align_safe(*images, regions=[{"polygon": red, "mode": "padding"}])[0])
    assert np.array_equal(plain[red_middle], raw[red_middle])
    assert not np.array_equal(told[red_middle], raw[red_middle])

    table = _map_table((30, 0, 0), [(200, 40, 20)])
    cell = [{"polygon": red, "mode": "cell", "table": table}]
    matched = np.asarray(align_safe(*images, original=Image.fromarray(raw), regions=cell)[0])
    lift = _lightness(matched[red_middle][..., :3]).mean() - _lightness(raw[red_middle][..., :3]).mean()
    assert 20 < lift < 40

    both = [{"polygon": near, "mode": "padding"}, {"polygon": near, "mode": "leave"}]
    assert np.array_equal(np.asarray(align_safe(*images, regions=both)[0])[middle], raw[middle])  # last wins


def test_match_and_swap_give_the_same_pixels_as_before_safe_was_added():
    import hashlib

    raw, accepted, locked, pending, _ = _flat_new_cell_scene()
    before = {"match": "f6f8ff4e11be7577", "swap": "8a2867d3cc9140e2"}
    for method, digest in before.items():
        out, _ = align_to_paired_padding(*_images(raw, accepted, locked, pending), method=method)
        assert hashlib.sha1(np.asarray(out).tobytes()).hexdigest()[:16] == digest
