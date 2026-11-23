"""Deterministic colour alignment against accepted padding.

Steps, written to every pixel the model drew. Background black (joined to the canvas edge)
stays black; dark art enclosed by paint is recoloured like the rest. The caller pastes the
padding over the result afterwards, so a feathered paste always fades between two corrected
sides:

1. Swap: one shift per colour group, learned from the model's raw picture and the accepted
   padding at the same spots.
2. Brightness mix ("match" only): the new cell's lightness is remapped so dark, mid and light
   occur in the same proportions as in the padding. The swap alone pulls toward grey, because
   the model drew details in slightly different places and each group's median mixes them.
3. Join fix ("match" only): the place-by-place difference between the padding and the model's
   swapped copy of it, smoothed over ``JOIN_SIGMA`` px, carried into the new cell and faded out
   over ``JOIN_FADE`` px. Corrects chunk by chunk where the eye compares the two sides.
4. Snap: each pixel becomes the nearest of 256 colours that occur in the accepted padding.

"safe" does the same only where the padding is a reference (``colour_trust``): a colour far from
every colour learned from is left as the model drew it. Its brightness curve is learned from the
model's copy of the padding, not from the new cell, so land of a different lightness keeps it.

Level 06 attempt 1, learned on half the padding and scored on the other half (16 px chunk
error / brightness spread vs padding): swap 14.4 / 0.92, match 12.2 / 1.05.
"""

from __future__ import annotations

import hashlib

import cv2
import numpy as np
from PIL import Image

CONTENT_MIN_RGB_SUM = 20
LAB_BIN_SIZE = 8
MIN_PAIRS = 1_000
MIN_BIN_SAMPLES = 20
MAX_PAIR_SAMPLES = 250_000
LUT_NEIGHBOURS = 8
PALETTE_COLOURS = 256
PALETTE_SAMPLE = 120_000
JOIN_SIGMA = 24
JOIN_FADE = 200
JOIN_SCALE = 4  # the join fix is smoothed over 24 px, so it is worked out at 1/4 size
LIGHTNESS_BINS = 4096  # brightness mix ranks lightness in 1/16-unit steps (L is 0-255 here)
COLOUR_METHODS = ("match", "safe", "swap")
# "safe": Lab distance (OpenCV's 0-255 scale) to the nearest learned colour. Up to TRUST_NEAR the
# colour is known; from ``reach`` on it is not.
TRUST_NEAR = 12
DEFAULT_REACH = 32
TRUST_SIGMA = 24  # trust is smoothed over this many px, so a texture is not half aligned
OWN_SIGMA = 3
CURVE_STEPS = 256
LEARN_FROM = ("padding", "both", "map")
PADDING_FADE = 600  # "both": the padding's say fades over this many px from it, then the map's
AREA_FEATHER = 40  # px inside a lasso's edge over which it comes in


def _painted(rgb: np.ndarray, within: np.ndarray | None = None) -> np.ndarray:
    """Pixels that are art, not background black (``footprint.background``, at this module's
    threshold). Dark art enclosed by paint counts as art. ``within``: only that area is looked
    at (the rest is treated as bright), so black elsewhere on the canvas cannot reach into it."""
    from .footprint import background

    summed = rgb[..., :3].astype(np.int32).sum(axis=2)
    if within is not None:
        summed = np.where(within, summed, 255 * 3)
    return ~background(summed, threshold=CONTENT_MIN_RGB_SUM)


def _paired_delta_lut(
    source_rgb: np.ndarray,
    accepted_rgb: np.ndarray,
    pairs: np.ndarray,
) -> tuple[np.ndarray, int, np.ndarray]:
    """One Lab shift per colour group, from raw model pixels and accepted padding at the same
    spots. ``pairs``: where both are art (not background black). Also returns each lookup cell's
    Lab distance to the nearest group learned from."""
    source = source_rgb[pairs]
    target = accepted_rgb[pairs]
    if len(source) < MIN_PAIRS:
        raise ValueError(
            f"paired colour alignment needs at least {MIN_PAIRS} painted padding pixels, got {len(source)}"
        )
    if len(source) > MAX_PAIR_SAMPLES:
        indices = np.linspace(0, len(source) - 1, MAX_PAIR_SAMPLES, dtype=np.int64)
        source, target = source[indices], target[indices]

    source_lab = cv2.cvtColor(
        source.reshape(-1, 1, 3), cv2.COLOR_RGB2LAB
    ).reshape(-1, 3).astype(np.float32)
    target_lab = cv2.cvtColor(
        target.reshape(-1, 1, 3), cv2.COLOR_RGB2LAB
    ).reshape(-1, 3).astype(np.float32)
    keys, inverse = np.unique(
        source_lab.astype(np.int32) // LAB_BIN_SIZE,
        axis=0,
        return_inverse=True,
    )

    representatives, deltas = [], []
    for index in range(len(keys)):
        members = inverse == index
        if int(members.sum()) < MIN_BIN_SAMPLES:
            continue
        representatives.append(np.median(source_lab[members], axis=0))
        deltas.append(np.median(target_lab[members] - source_lab[members], axis=0))
    representatives = np.asarray(representatives, dtype=np.float32)
    deltas = np.asarray(deltas, dtype=np.float32)
    if not len(representatives):
        raise ValueError("paired colour alignment found no populated colour bins")

    levels = np.arange(256 // LAB_BIN_SIZE, dtype=np.float32) * LAB_BIN_SIZE
    levels += LAB_BIN_SIZE / 2
    lightness, green_red, blue_yellow = np.meshgrid(levels, levels, levels, indexing="ij")
    grid = np.stack((lightness, green_red, blue_yellow), axis=-1).reshape(-1, 3)
    lookup = np.empty_like(grid)
    reference_distance = np.empty(len(grid), dtype=np.float32)
    neighbour_count = min(LUT_NEIGHBOURS, len(representatives))
    for start in range(0, len(grid), 1024):
        cells = grid[start : start + 1024]
        distance = ((cells[:, None, :] - representatives[None, :, :]) ** 2).sum(axis=2)
        nearest = np.argpartition(distance, neighbour_count - 1, axis=1)[:, :neighbour_count]
        nearest_distance = np.take_along_axis(distance, nearest, axis=1)
        reference_distance[start : start + len(cells)] = np.sqrt(nearest_distance.min(axis=1))
        weight = 1.0 / (nearest_distance + 16.0)
        lookup[start : start + len(cells)] = (
            deltas[nearest] * weight[..., None]
        ).sum(axis=1) / weight.sum(axis=1)[:, None]
    return lookup, len(representatives), reference_distance


_PALETTE_CACHE: dict[str, np.ndarray] = {}


def _padding_palette(accepted_rgb: np.ndarray, locked: np.ndarray) -> np.ndarray:
    """Up to 256 colours that actually occur in the accepted padding.

    The k-means is seeded, so the same padding always gives the same palette: it is kept per
    padding (hash of its pixels and mask) for the life of the process. Every attempt of a level
    shares one padding, so in the review page only the first align of a level pays for it.
    """
    key = hashlib.sha1(
        np.ascontiguousarray(accepted_rgb[locked]).tobytes()
        + np.packbits(locked).tobytes()
        + repr((locked.shape, PALETTE_COLOURS, PALETTE_SAMPLE, CONTENT_MIN_RGB_SUM)).encode()
    ).hexdigest()
    if key not in _PALETTE_CACHE:
        _PALETTE_CACHE[key] = _build_padding_palette(accepted_rgb, locked)
    return _PALETTE_CACHE[key].copy()


def _build_padding_palette(accepted_rgb: np.ndarray, locked: np.ndarray) -> np.ndarray:
    """``locked``: the padding pixels to take colours from (the caller leaves background out)."""
    pixels = accepted_rgb[locked]
    if len(pixels) > PALETTE_SAMPLE:
        pixels = pixels[np.linspace(0, len(pixels) - 1, PALETTE_SAMPLE, dtype=np.int64)]
    unique = np.unique(pixels, axis=0)
    if len(unique) <= PALETTE_COLOURS:
        return unique
    lab = cv2.cvtColor(
        pixels.reshape(-1, 1, 3), cv2.COLOR_RGB2LAB
    ).reshape(-1, 3).astype(np.float32)
    cv2.setRNGSeed(0)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.1)
    _, _, centers = cv2.kmeans(
        lab, PALETTE_COLOURS, None, criteria, 3, cv2.KMEANS_PP_CENTERS
    )
    chosen = [pixels[int(((lab - center) ** 2).sum(axis=1).argmin())] for center in centers]
    return np.unique(np.asarray(chosen, dtype=np.uint8), axis=0)


def _snap_to_palette(rgb: np.ndarray, mask: np.ndarray, palette: np.ndarray) -> None:
    """Replace masked pixels with the nearest real padding colour."""
    if not mask.any() or not len(palette):
        return
    palette_lab = cv2.cvtColor(
        palette.reshape(-1, 1, 3), cv2.COLOR_RGB2LAB
    ).reshape(-1, 3).astype(np.float32)
    levels = np.arange(32, dtype=np.float32) * 8 + 4
    lightness, green_red, blue_yellow = np.meshgrid(levels, levels, levels, indexing="ij")
    grid = np.stack((lightness, green_red, blue_yellow), axis=-1).reshape(-1, 3)
    nearest = np.empty(len(grid), dtype=np.int32)
    for start in range(0, len(grid), 1024):
        block = grid[start : start + 1024]
        distance = ((block[:, None, :] - palette_lab[None, :, :]) ** 2).sum(axis=2)
        nearest[start : start + len(block)] = distance.argmin(axis=1)
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.int32) // 8
    bins = lab[..., 0] * 1024 + lab[..., 1] * 32 + lab[..., 2]
    rgb[mask] = palette[nearest[bins]][mask]


def _lab(rgb: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)


def _apply_lookup(rgb: np.ndarray, lookup: np.ndarray, strength: float) -> np.ndarray:
    """The swap: each pixel shifted by its colour group's learned Lab shift (float Lab out)."""
    lab = _lab(rgb)
    return lab + lookup[_lookup_cells(lab)] * float(strength)


def _lookup_cells(lab: np.ndarray) -> np.ndarray:
    quantized = lab.astype(np.int32) // LAB_BIN_SIZE
    return quantized[..., 0] * 1024 + quantized[..., 1] * 32 + quantized[..., 2]


def _trust(
    rgb: np.ndarray, reference_distance: np.ndarray, write: np.ndarray, reach: float
) -> np.ndarray:
    """0 to 1 per pixel: how well the padding covers its colour. 1 up to ``TRUST_NEAR`` from a
    learned colour, 0 from ``reach`` on, smooth between, then smoothed over ``TRUST_SIGMA`` px of
    drawn picture (at 1/``JOIN_SCALE`` size, as the join fix). 0 where nothing is drawn."""
    distance = reference_distance[_lookup_cells(_lab(rgb))]
    ramp = np.clip((float(reach) - distance) / max(float(reach) - TRUST_NEAR, 1e-6), 0.0, 1.0)
    trust = (ramp * ramp * (3.0 - 2.0 * ramp)).astype(np.float32)
    height, width = write.shape
    small = (max(1, -(-width // JOIN_SCALE)), max(1, -(-height // JOIN_SCALE)))
    drawn = write.astype(np.float32)

    def blur(values: np.ndarray) -> np.ndarray:
        return cv2.GaussianBlur(
            cv2.resize(values, small, interpolation=cv2.INTER_AREA), (0, 0), TRUST_SIGMA / JOIN_SCALE
        )

    smooth = blur(trust * drawn) / np.maximum(blur(drawn), 1e-6)
    smooth = cv2.resize(smooth, (width, height), interpolation=cv2.INTER_LINEAR)
    # Never more than its own (lightly smoothed): an unknown pixel among known ones stays unknown.
    own = cv2.GaussianBlur(trust * drawn, (0, 0), OWN_SIGMA) / np.maximum(
        cv2.GaussianBlur(drawn, (0, 0), OWN_SIGMA), 1e-6)
    return np.clip(np.minimum(smooth, own), 0.0, 1.0) * drawn


def _lightness_shift(lightness: np.ndarray, copy: np.ndarray, target: np.ndarray) -> np.ndarray:
    """The shift that gives the model's ``copy`` of the padding the padding's own lightness mix,
    rank for rank. Past the lightest and darkest value of the copy the last shift is held (a
    remap would flatten a highlight brighter than any in the padding)."""
    ranks = np.linspace(0.005, 0.995, CURVE_STEPS)
    at = np.quantile(copy, ranks)
    shift = np.quantile(target, ranks) - at
    at, first = np.unique(at, return_inverse=True)
    shift = np.bincount(first, weights=shift) / np.bincount(first)
    return np.interp(lightness, at, shift).astype(np.float32)


def _match_lightness(
    lab: np.ndarray, region: np.ndarray, target: np.ndarray, apply_to: np.ndarray
) -> np.ndarray:
    """Remap lightness so that inside ``region`` its distribution equals ``target``.

    The mapping is learned from ``region`` (rank for rank) and applied to every pixel of
    ``apply_to``, so pixels outside the region with the same lightness get the same answer.
    Only L moves; the hue the swap chose is kept. Ranks are counted per lightness step of
    1/16 (``LIGHTNESS_BINS``) instead of per pixel: same answer to well under one L unit,
    without sorting millions of pixels.
    """
    if not region.any() or not len(target):
        return lab

    def step(values: np.ndarray) -> np.ndarray:
        return np.clip((values * (LIGHTNESS_BINS / 256.0)).astype(np.int32), 0, LIGHTNESS_BINS - 1)

    counts = np.bincount(step(lab[..., 0][region]), minlength=LIGHTNESS_BINS)
    below = np.cumsum(counts) - counts
    # Middle rank of equal values: with few distinct colours, the lowest rank would send a
    # whole colour to the bottom of its share of the target.
    last = below + counts - 1
    rank = (below + np.maximum(last, below)) / 2.0 / max(int(counts.sum()) - 1, 1)
    remap = np.interp(
        np.clip(rank, 0.0, 1.0), np.linspace(0.0, 1.0, len(target)), np.sort(target)
    )
    out = lab.copy()
    out[..., 0][apply_to] = remap[step(lab[..., 0][apply_to])]
    return out


def _join_correction(difference: np.ndarray, known: np.ndarray, locked: np.ndarray) -> np.ndarray:
    """``difference`` (Lab) where ``known``, smoothed, carried to every pixel, faded from the padding.

    Smoothed by normalised convolution so the gaps in ``known`` do not pull it toward zero.
    Beyond the smoothing's reach each pixel takes the nearest smoothed value, then the whole
    correction fades with distance from the padding. The smoothing and the fill are worked out
    at 1/``JOIN_SCALE`` size and scaled back up: the result is a 24 px blur, so the small grid
    loses nothing visible. The fade is full size.
    """
    height, width = known.shape
    small = (max(1, -(-width // JOIN_SCALE)), max(1, -(-height // JOIN_SCALE)))
    weight_mask = known.astype(np.float32)
    weighted = (difference * weight_mask[..., None]).astype(np.float32)
    blur = lambda x: cv2.GaussianBlur(x, (0, 0), JOIN_SIGMA / JOIN_SCALE)  # noqa: E731
    weight = blur(cv2.resize(weight_mask, small, interpolation=cv2.INTER_AREA))
    reached = weight > 0.02
    if not reached.any():
        return np.zeros_like(difference)
    local = blur(cv2.resize(weighted, small, interpolation=cv2.INTER_AREA)) / np.maximum(
        weight, 1e-6
    )[..., None]
    _, labels = cv2.distanceTransformWithLabels(
        (~reached).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
    )
    ys, xs = np.where(reached)
    by_label = np.zeros(int(labels.max()) + 1, dtype=np.int64)
    by_label[labels[reached]] = np.arange(len(ys))
    filled = cv2.resize(
        np.ascontiguousarray(local[ys[by_label[labels]], xs[by_label[labels]]], dtype=np.float32),
        (width, height),
        interpolation=cv2.INTER_LINEAR,
    )
    to_padding = cv2.distanceTransform((~locked).astype(np.uint8), cv2.DIST_L2, 5)
    return filled * np.exp(-to_padding / JOIN_FADE)[..., None]


def align_to_paired_padding(
    image: Image.Image,
    accepted_padding: Image.Image,
    locked_mask: Image.Image,
    pending_mask: Image.Image,
    *,
    raw: Image.Image | None = None,
    strength: float = 1.0,
    method: str = "match",
    reach: float = DEFAULT_REACH,
) -> tuple[Image.Image, dict]:
    """Recolour the new cell from same-spot pairs, then snap it to real accepted-padding colours.

    ``accepted_padding`` is the neighbours' pixels. ``raw`` is the model output before cut or
    warp. The pairs are read from ``raw`` when it is passed, because a cut deletes the model's
    overlap. ``method`` is "match" (swap, brightness mix, join fix, snap), "safe" (the same,
    only as far as the padding is a reference; ``reach`` = how unlike a padding colour may be) or
    "swap" (swap and snap only, the earlier behaviour). Every drawn pixel of ``image`` is written, background
    black is not; the caller pastes the padding over the result.
    """
    if strength < 0:
        raise ValueError("paired colour alignment strength must be non-negative")
    if method not in COLOUR_METHODS:
        raise ValueError(f"colour method must be one of {COLOUR_METHODS}, got {method!r}")
    if method == "safe":
        return align_safe(image, accepted_padding, locked_mask, pending_mask, raw=raw,
                          strength=strength, reach=reach)
    rgba = np.asarray(image.convert("RGBA")).copy()
    accepted = np.asarray(accepted_padding.convert("RGB"))
    locked = np.asarray(locked_mask.convert("L")) > 0
    pending = np.asarray(pending_mask.convert("L")) > 0
    if not locked.any():
        raise ValueError("paired colour alignment requires accepted padding")
    if rgba.shape[:2] != accepted.shape[:2] or locked.shape != pending.shape:
        raise ValueError("paired colour alignment inputs must share one canvas size")
    pair_source = image if raw is None else raw
    if pair_source.size != image.size:
        raise ValueError("raw generation must share the placed image's canvas size")

    pair_rgb = np.asarray(pair_source.convert("RGB"))
    rgb = rgba[..., :3]
    # Every pixel the model drew is recoloured; only background black is left (black joined
    # to the canvas edge; dark art enclosed by paint is recoloured like the rest). The masks
    # below choose what the colours are learned from, never where they are written, so a later
    # step (padding paste, feather, padding strips left out) always sees a recoloured image.
    write = _painted(rgb)
    painted_pending = pending & write
    painted_under = locked & write
    accepted_art = locked & _painted(accepted, locked)
    painted_locked = accepted_art & _painted(pair_rgb)
    lookup, populated_bins, _ = _paired_delta_lut(pair_rgb, accepted, painted_locked)
    corrected = _apply_lookup(rgb, lookup, strength)
    if method == "match":
        accepted_lab = _lab(accepted)
        corrected = _match_lightness(
            corrected, painted_pending, accepted_lab[..., 0][painted_locked], write
        )
        model_copy = _apply_lookup(pair_rgb, lookup, strength)
        corrected = corrected + _join_correction(accepted_lab - model_copy, painted_locked, locked) * float(strength)
    corrected_rgb = cv2.cvtColor(np.clip(corrected, 0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB)
    rgb[write] = corrected_rgb[write]
    palette = _padding_palette(accepted, accepted_art)
    _snap_to_palette(rgb, write, palette)
    return Image.fromarray(rgba), {
        "method": method,
        "strength": float(strength),
        "paired_pixels": int(locked.sum()),
        "corrected_pixels": int(painted_pending.sum()),
        "corrected_under_padding": int(painted_under.sum()),
        "corrected_total": int(write.sum()),
        "populated_colour_bins": int(populated_bins),
        "palette_colours": int(len(palette)),
    }



def _areas(regions, shape: tuple[int, int]):
    """Each lasso area with how much it counts per pixel: 0 outside, 1 from ``AREA_FEATHER`` px in."""
    for region in regions:
        mask = np.zeros(shape, np.uint8)
        points = np.rint(np.asarray(region["polygon"], dtype=np.float32)).astype(np.int32)
        cv2.fillPoly(mask, [points], 1)
        yield region, np.clip(cv2.distanceTransform(mask, cv2.DIST_L2, 5) / AREA_FEATHER, 0.0, 1.0)


def _map_shift(rgb: np.ndarray, original: np.ndarray, write: np.ndarray, table,
               sure: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Lab shift per pixel that brings the picture's average colours to what ``table``
    (``colour_reference.Table``) says the original's become on the map, and how well the table
    knows the place. One shift per colour of the picture, so the same land moves the same way
    everywhere and no halo forms where land changes. ``sure``: a lasso, taken at its word."""
    from . import colour_reference as reference

    height, width = write.shape
    both = write & _painted(original)
    low_new, _ = reference.painted_low(rgb, both)
    low_original, has = reference.painted_low(original, both)
    shift = np.zeros(low_new.shape, np.float32)
    trust = np.zeros(has.shape, np.float32)
    if has.any() and not table.empty:
        new = low_new[has]
        expected, distance = table.expected(low_original[has])
        sureness = np.ones(len(new), np.float32) if sure else reference.known(distance)
        wanted = (expected - new) * sureness[:, None]
        keys = reference._groups(new)
        count = np.maximum(np.bincount(keys, minlength=reference._GROUPS), 1)
        for k in range(3):
            shift[..., k][has] = (np.bincount(keys, weights=wanted[:, k], minlength=len(count)) / count)[keys]
        trust[has] = sureness
        weight = cv2.GaussianBlur(has.astype(np.float32), (0, 0), 4)
        shift = cv2.GaussianBlur(shift, (0, 0), 4) / np.maximum(weight, 1e-4)[..., None]
        trust = cv2.GaussianBlur(trust, (0, 0), 4) / np.maximum(weight, 1e-4)
    up = lambda x: cv2.resize(x, (width, height), interpolation=cv2.INTER_LINEAR)  # noqa: E731
    return up(shift), np.clip(up(trust), 0.0, 1.0)


def _safe_weights(rgb, locked, write, reference_distance, reach, learn, map_trust):
    """Per pixel: how much the padding's answer counts, how much the map's."""
    nothing = np.zeros(write.shape, np.float32)
    padding = nothing
    if learn != "map":
        padding = _trust(rgb, reference_distance, write, reach)
        if learn == "both":
            away = cv2.distanceTransform((~locked).astype(np.uint8), cv2.DIST_L2, 5)
            padding = padding * np.exp(-away / PADDING_FADE)
    if map_trust is None:
        return padding, nothing
    return padding, (1.0 - padding) * map_trust * write


def _safe_inputs(image, accepted_padding, locked_mask, raw, learn, original, regions):
    if learn not in LEARN_FROM:
        raise ValueError(f"learn from must be one of {LEARN_FROM}, got {learn!r}")
    rgb = np.asarray(image.convert("RGB"))
    accepted = np.asarray(accepted_padding.convert("RGB"))
    locked = np.asarray(locked_mask.convert("L")) > 0
    pair_rgb = rgb if raw is None else np.asarray(raw.convert("RGB"))
    if rgb.shape != accepted.shape or pair_rgb.shape != rgb.shape:
        raise ValueError("paired colour alignment inputs must share one canvas size")
    uses_padding = learn != "map" or any(r["mode"] == "padding" for r in regions)
    if learn == "both" and not locked.any():
        learn, uses_padding = "map", any(r["mode"] == "padding" for r in regions)
    if uses_padding and not locked.any():
        raise ValueError("paired colour alignment requires accepted padding")
    uses_map = learn != "padding" or any(r["mode"] == "cell" for r in regions)
    if uses_map and original is None:
        raise ValueError("aligning to the map needs the cell's original")
    original_rgb = None if original is None else np.asarray(original.convert("RGB"))
    return rgb, pair_rgb, accepted, locked, learn, uses_padding, original_rgb


def _learn_padding(pair_rgb, accepted, locked):
    art = locked & _painted(accepted, locked)
    pairs = art & _painted(pair_rgb)
    lookup, groups, distance = _paired_delta_lut(pair_rgb, accepted, pairs)
    return art, pairs, lookup, groups, distance


def align_safe(
    image: Image.Image,
    accepted_padding: Image.Image,
    locked_mask: Image.Image,
    pending_mask: Image.Image,
    *,
    raw: Image.Image | None = None,
    strength: float = 1.0,
    reach: float = DEFAULT_REACH,
    learn: str = "padding",
    original: Image.Image | None = None,
    table=None,
    regions: tuple | list = (),
) -> tuple[Image.Image, dict]:
    """Align only what there is a reference for (method "safe").

    ``learn``: "padding"; "both" (the padding near it, the map further in; the map alone when
    there is no padding); "map". ``table``: the map's ``colour_reference.Table``, with
    ``original`` the cell's own original. ``regions``: lasso areas, later ones on top, each
    {"polygon", "mode": "leave" | "padding" | "cell", "strength", and for "cell" its "table"}.
    Strength 0 = untouched. Background black is never written.
    """
    if strength < 0:
        raise ValueError("paired colour alignment strength must be non-negative")
    rgba = np.asarray(image.convert("RGBA")).copy()
    rgb, pair_rgb, accepted, locked, learn, uses_padding, original_rgb = _safe_inputs(
        image, accepted_padding, locked_mask, raw, learn, original, regions)
    pending = np.asarray(pending_mask.convert("L")) > 0
    if learn != "padding" and (table is None or table.empty):
        raise ValueError("no accepted cell to learn the map's colours from yet")
    write = _painted(rgb)
    drawn = rgb.astype(np.float32)
    groups, colours, distance, from_padding = 0, 0, None, drawn
    if uses_padding:
        art, pairs, lookup, groups, distance = _learn_padding(pair_rgb, accepted, locked)
        corrected = _apply_lookup(rgb, lookup, 1.0)
        accepted_lab, model_copy = _lab(accepted), _apply_lookup(pair_rgb, lookup, 1.0)
        copy_lightness = model_copy[..., 0][pairs]
        target_lightness = accepted_lab[..., 0][pairs]
        for picture in (corrected, model_copy):
            picture[..., 0] += _lightness_shift(picture[..., 0], copy_lightness, target_lightness)
        corrected = corrected + _join_correction(accepted_lab - model_copy, pairs, locked)
        snapped = cv2.cvtColor(np.clip(corrected, 0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB)
        palette = _padding_palette(accepted, art)
        colours = len(palette)
        _snap_to_palette(snapped, write, palette)
        from_padding = snapped.astype(np.float32)

    def shifted(shift: np.ndarray) -> np.ndarray:
        lab = _lab(rgb)
        to_rgb = lambda x: cv2.cvtColor(  # noqa: E731
            np.rint(np.clip(x, 0, 255)).astype(np.uint8), cv2.COLOR_LAB2RGB).astype(np.float32)
        # Added as a difference, so Lab's rounding does not move pixels the shift leaves alone.
        return np.clip(drawn + to_rgb(lab + shift) - to_rgb(lab), 0, 255)

    from_map, map_trust = drawn, None
    if learn != "padding":
        shift, map_trust = _map_shift(rgb, original_rgb, write, table)
        from_map = shifted(shift)  # the shift already holds the table's sureness
    padding_weight, map_weight = _safe_weights(rgb, locked, write, distance, reach, learn, map_trust)
    s = float(strength)
    rest = 1.0 - padding_weight if map_trust is not None else 0.0 * padding_weight
    out = (drawn + (s * padding_weight)[..., None] * (from_padding - drawn)
           + (s * rest)[..., None] * (from_map - drawn))
    for region, inside in _areas(regions, write.shape):
        mode, own = region["mode"], float(region.get("strength", 1.0))
        if mode == "leave":
            target = drawn
        elif mode == "padding":
            target = drawn + own * (from_padding - drawn)
        else:
            shift, _ = _map_shift(rgb, original_rgb, write & (inside > 0), region["table"], sure=True)
            target = drawn + own * (shifted(shift) - drawn)
        out = out + inside[..., None] * (target - out)
        padding_weight = padding_weight * (1 - inside) + inside * (own if mode == "padding" else 0)
        map_weight = map_weight * (1 - inside) + inside * (own if mode == "cell" else 0)
    rgba[..., :3][write] = np.clip(np.rint(out), 0, 255).astype(np.uint8)[write]
    cell = pending & write
    return Image.fromarray(rgba), {
        "method": "safe",
        "strength": s,
        "reach": float(reach),
        "learn": learn,
        "map_cells": int(table.cells) if learn != "padding" else 0,
        "areas": len(regions),
        "paired_pixels": int(locked.sum()),
        "corrected_pixels": int(cell.sum()),
        "corrected_total": int(write.sum()),
        "populated_colour_bins": int(groups),
        "palette_colours": int(colours),
        **_shares(padding_weight, map_weight, cell),
    }


def _shares(padding: np.ndarray, from_map: np.ndarray, cell: np.ndarray) -> dict:
    """Of the new cell's drawn pixels: how much is aligned to the padding, to the map (or another
    cell), and left as drawn."""
    if not cell.any():
        return {"padding_share": 0.0, "map_share": 0.0, "left_share": 1.0}
    by_padding, by_map = float(padding[cell].mean()), float(from_map[cell].mean())
    return {"padding_share": round(by_padding, 3), "map_share": round(by_map, 3),
            "left_share": round(max(0.0, 1.0 - by_padding - by_map), 3)}


def safe_preview(
    image: Image.Image,
    accepted_padding: Image.Image,
    locked_mask: Image.Image,
    pending_mask: Image.Image,
    *,
    reach: float = DEFAULT_REACH,
    learn: str = "padding",
    original: Image.Image | None = None,
    table=None,
    regions: tuple | list = (),
) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict]:
    """What "safe" would align, without aligning: the padding's and the map's weight per pixel,
    where the picture is drawn, and the shares. ``image``: the model output, moved by the offset."""
    rgb, _, accepted, locked, learn, _, original_rgb = _safe_inputs(
        image, accepted_padding, locked_mask, None, learn, original, regions)
    pending = np.asarray(pending_mask.convert("L")) > 0
    write = _painted(rgb)
    distance = _learn_padding(rgb, accepted, locked)[4] if learn != "map" else None
    map_trust = None
    if learn != "padding":
        if table is None or table.empty:
            raise ValueError("no accepted cell to learn the map's colours from yet")
        map_trust = _map_shift(rgb, original_rgb, write, table)[1]
    padding, from_map = _safe_weights(rgb, locked, write, distance, reach, learn, map_trust)
    for region, inside in _areas(regions, write.shape):
        own = float(region.get("strength", 1.0))
        padding = padding * (1 - inside) + inside * (own if region["mode"] == "padding" else 0)
        from_map = from_map * (1 - inside) + inside * (own if region["mode"] == "cell" else 0)
    return padding, from_map, write, _shares(padding, from_map, pending & write)
