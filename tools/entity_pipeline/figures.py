"""Cut an idle sheet into one clean sprite per warrior.

Any flat sheet: parchment, black, magenta, with or without grid lines and captions
(find_figures). A sheet that is not one flat colour is cut with rembg when installed.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
from PIL import Image

from tools.sprite_assets.cut_sheet import _reading_order, distance_from, flat_background, sheet_background
from tools.sprite_assets.pack_sequence import write_contact_sheet
from tools.sprite_assets.remove_bg import matte_black_bg, trim_transparent

# How far a hand-drawn cell sits outside the figure. The Necron boxes match at this pad.
CELL_PAD = 5
# A found box is the same cell when every edge is this close to the hand box.
BOX_TOLERANCE_PX = 12
# Less of the picture than this in the sheet's colour: not a flat sheet (rembg cuts it).
FLAT_SHARE = 0.45


@dataclass
class Figure:
    name: str
    box: tuple[int, int, int, int]
    caption: str
    mask: np.ndarray | None = field(default=None, repr=False, compare=False)
    flags: list[str] = field(default_factory=list)


def _parchment_colour(rgb: np.ndarray) -> np.ndarray:
    """The sheet colour, from the light flat pixels inside the border."""
    h, w = rgb.shape[:2]
    y0, y1 = h // 10, h - h // 10
    x0, x1 = w // 10, w - w // 10
    inset = rgb[y0:y1, x0:x1]
    lum = inset.mean(axis=2)
    mx = inset.max(axis=2)
    mn = inset.min(axis=2)
    sat = (mx - mn) / np.maximum(mx, 1.0)
    samples = inset[(lum > 160) & (sat < 0.4)]
    if len(samples) < 64:
        return np.median(inset.reshape(-1, 3), axis=0)
    return np.median(samples, axis=0)


def _overlaps_x(body: tuple[int, int, int, int], scrap: tuple[int, int, int, int]) -> bool:
    x0 = max(body[0] - 40, scrap[0])
    x1 = min(body[2] + 40, scrap[2])
    return x1 - x0 >= min(12, scrap[2] - scrap[0])


def _read_caption(crop: Image.Image) -> str | None:
    """The caption text, when a reader is available. Otherwise None."""
    try:
        import pytesseract
    except ImportError:
        return None
    try:
        text = pytesseract.image_to_string(crop, config="--psm 7")
    except Exception:
        return None
    slug = re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")
    return slug or None


def _sheet_colour(rgb: np.ndarray) -> np.ndarray:
    """The sheet's colour: parchment from inside the border, any other from the border itself."""
    if float(np.median(rgb[rgb.shape[0] // 10: -rgb.shape[0] // 10, rgb.shape[1] // 10: -rgb.shape[1] // 10])) > 140:
        return _parchment_colour(rgb)
    return np.asarray(sheet_background(rgb), dtype=np.float32)


def _flat_share(rgb: np.ndarray, colour: np.ndarray) -> float:
    """How much of the picture is the sheet's own colour: 0.63-0.74 on the sheets so far, 0.37 on a
    battle scene. Under FLAT_SHARE it is not a sheet on one colour."""
    return float((distance_from(rgb, tuple(int(v) for v in colour)) < 28).mean())


def _sheet_field(rgb: np.ndarray, colour: np.ndarray, block: int = 32) -> np.ndarray:
    """The sheet's colour at every pixel. Parchment darkens toward its corners, so one colour
    would call a dark corner a figure: each block takes the median of its sheet-like pixels,
    blocks covered by a figure take their nearest neighbour's, then it is smoothed."""
    from scipy import ndimage

    h, w = rgb.shape[:2]
    gh, gw = -(-h // block), -(-w // block)
    near = distance_from(rgb, tuple(int(v) for v in colour)) < 60
    grid = np.zeros((gh, gw, 3), dtype=np.float32)
    have = np.zeros((gh, gw), dtype=bool)
    for i in range(gh):
        for j in range(gw):
            cell = (slice(i * block, (i + 1) * block), slice(j * block, (j + 1) * block))
            px = rgb[cell][near[cell]]
            if len(px) >= block * block // 4:
                grid[i, j], have[i, j] = np.median(px, axis=0), True
    if not have.any():
        return np.broadcast_to(colour, rgb.shape).astype(np.float32)
    _d, (iy, ix) = ndimage.distance_transform_edt(~have, return_indices=True)
    grid = ndimage.median_filter(grid[iy, ix], size=(3, 3, 1))
    return np.dstack([np.asarray(Image.fromarray(grid[:, :, k]).resize((w, h), Image.BILINEAR))
                      for k in range(3)])


def _rembg_alpha(image: Image.Image) -> np.ndarray:
    try:
        from rembg import remove
    except ImportError:
        raise RuntimeError("the sheet is not drawn on one flat colour; redraw it on a flat background "
                           "(the sheet prompt asks for one), or install rembg to cut it anyway") from None
    return np.asarray(remove(image.convert("RGB")).convert("RGBA"))[:, :, 3]


def _hairlines(content: np.ndarray, min_len: int, clear: int = 3, max_gap: int = 15) -> np.ndarray:
    """Grid and frame lines: straight, thin (sheet on both sides), at least ``min_len`` long."""
    from scipy import ndimage

    sheet = ~content

    def sheet_at(dy: int, dx: int) -> np.ndarray:
        out = np.ones_like(sheet)
        h, w = sheet.shape
        out[max(0, -dy):h + min(0, -dy), max(0, -dx):w + min(0, -dx)] = \
            sheet[max(0, dy):h + min(0, dy), max(0, dx):w + min(0, dx)]
        return out

    thin_v = ndimage.binary_closing(content & sheet_at(0, clear) & sheet_at(0, -clear), np.ones((max_gap, 1), bool))
    thin_h = ndimage.binary_closing(content & sheet_at(clear, 0) & sheet_at(-clear, 0), np.ones((1, max_gap), bool))
    lines = ndimage.binary_opening(thin_v, np.ones((min_len, 1), bool))
    lines |= ndimage.binary_opening(thin_h, np.ones((1, min_len), bool))
    return ndimage.binary_dilation(lines, iterations=2) & content


def _box(sl, own: np.ndarray) -> tuple[int, int, int, int]:
    ys, xs = np.nonzero(own)
    return (sl[1].start + int(xs.min()), sl[0].start + int(ys.min()),
            sl[1].start + int(xs.max()) + 1, sl[0].start + int(ys.max()) + 1)


def _gap(a: tuple, b: tuple) -> int:
    return max(0, a[0] - b[2], b[0] - a[2], a[1] - b[3], b[1] - a[3])


def _split_wide(mask: np.ndarray, box: tuple, width: float) -> list[np.ndarray]:
    """A blob much wider than a figure is figures touching: cut it at its emptiest column."""
    x0, y0, x1, y1 = box
    if x1 - x0 < 1.8 * width:
        return [mask]
    cols = mask[y0:y1, x0:x1].sum(axis=0)
    lo, hi = int((x1 - x0) * 0.2), int((x1 - x0) * 0.8)
    cut = lo + int(np.argmin(cols[lo:hi]))
    if cols[cut] > 0.08 * cols.max():
        return [mask]
    left, right = mask.copy(), mask.copy()
    left[:, x0 + cut:] = False
    right[:, :x0 + cut] = False
    out = []
    for part in (left, right):
        ys, xs = np.nonzero(part)
        if len(xs):
            out += _split_wide(part, (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1), width)
    return out


def find_figures(image: Image.Image) -> list[Figure]:
    """One figure per warrior on any flat sheet: parchment, black, magenta, with or without grid lines.

    1. The sheet colour; a rim that is not one colour goes to rembg instead.
    2. Grid and frame lines are taken out, so a figure touching one is not glued to its neighbours.
    3. Big pieces are bodies; the caption under a body is read and dropped; a loose spear tip or
       shield within reach joins the nearest body; specks go.
    4. A line piece that touches one body only and does not reach the rim is that body's spear.
    5. A body much wider than the rest is split at its emptiest column.
    Each figure carries its own mask (the sprite is only those pixels) and flags for the page.
    """
    from scipy import ndimage

    rgb = np.asarray(image.convert("RGB"), dtype=np.float32)
    h, w = rgb.shape[:2]
    side = min(h, w)
    colour = _sheet_colour(rgb)
    if _flat_share(rgb, colour) < FLAT_SHARE:
        content = _rembg_alpha(image) > 128
    else:
        dist = np.abs(rgb - _sheet_field(rgb, colour)).max(axis=2)
        content = dist > max(28.0, float(np.median(dist)) + 14.0)
    rim = max(12, side // 64)
    content[:rim], content[-rim:], content[:, :rim], content[:, -rim:] = False, False, False, False
    lines = _hairlines(content, max(60, int(side * 0.15)))
    labels, _count = ndimage.label(content & ~lines, structure=np.ones((3, 3), bool))

    min_area, min_h = max(800, int(0.003 * h * w)), max(40, int(0.05 * h))
    text_h = max(18, int(0.025 * h))
    bodies, scraps = [], []
    for idx, sl in enumerate(ndimage.find_objects(labels), start=1):
        if sl is None:
            continue
        own = labels[sl] == idx
        area = int(own.sum())
        box = _box(sl, own)
        bw, bh = box[2] - box[0], box[3] - box[1]
        if (bw > w * 0.55 or bh > h * 0.6) and area < 0.08 * bw * bh:
            continue  # a decorative frame
        piece = {"idx": idx, "box": box, "area": area}
        if bh >= min_h and area >= min_area:
            if bw >= 4 * bh and area < 0.3 * bw * bh:
                continue  # a divider rule with ornaments
            bodies.append(piece)
        elif area >= 12 and not (min(bw, bh) <= 3 and max(bw, bh) >= 20):
            scraps.append(piece)  # a hairline stub left of a grid line is not a scrap
    if not bodies:
        return []

    owner = np.zeros((h, w), dtype=np.int32)
    for n, body in enumerate(bodies, start=1):
        owner[labels == body["idx"]] = n
    captions: dict[int, list[tuple]] = {}
    reach = max(12, int(side * 0.03))
    margin = rim + int(side * 0.02)
    for scrap in scraps:
        sb = scrap["box"]
        under = [n for n, body in enumerate(bodies, start=1)
                 if sb[3] - sb[1] <= text_h and body["box"][3] - 4 <= sb[1] <= body["box"][3] + 48
                 and _overlaps_x(body["box"], sb)]
        if under:
            captions.setdefault(under[0], []).append(sb)
            continue
        if min(sb[0], sb[1], w - sb[2], h - sb[3]) < margin:
            continue  # the sheet's corner ornament, not a weapon tip
        n, body = min(enumerate(bodies, start=1), key=lambda nb: _gap(nb[1]["box"], sb))
        if _gap(body["box"], sb) <= reach:
            owner[labels == scrap["idx"]] = n
    line_labels, _ = ndimage.label(lines, structure=np.ones((3, 3), bool))
    for idx, sl in enumerate(ndimage.find_objects(line_labels), start=1):
        if sl is None:
            continue
        own = line_labels[sl] == idx
        box = _box(sl, own)
        if max(box[2] - box[0], box[3] - box[1]) > side * 0.35 or box[0] <= rim + 2 or box[1] <= rim + 2 \
                or box[2] >= w - rim - 2 or box[3] >= h - rim - 2:
            continue
        grown = ndimage.binary_dilation(line_labels == idx, iterations=2)
        touching = set(np.unique(owner[grown])) - {0}
        if len(touching) != 1:
            continue
        n = touching.pop()
        bx0, by0, bx1, by1 = bodies[n - 1]["box"]
        ys, xs = np.nonzero(own)
        inside = ((xs + sl[1].start > bx0 + 2) & (xs + sl[1].start < bx1 - 2)
                  & (ys + sl[0].start > by0 + 2) & (ys + sl[0].start < by1 - 2)).mean()
        if inside >= 0.5:  # a spear in his hand; a cell frame runs round the outside of the body
            owner[line_labels == idx] = n

    masks = []
    for n in range(1, len(bodies) + 1):
        masks.append((owner == n, sorted(captions.get(n, []))))
    widths = [bodies[n]["box"][2] - bodies[n]["box"][0] for n in range(len(bodies))]
    width = float(np.median(widths))
    found = []
    for mask, caption in masks:
        ys, xs = np.nonzero(mask)
        box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
        parts = _split_wide(mask, box, width) if len(bodies) >= 3 else [mask]
        for part in parts:
            ys, xs = np.nonzero(part)
            found.append((part, (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1),
                          caption if len(parts) == 1 else [], len(parts) > 1))

    heights = [b[3] - b[1] for _m, b, _c, _s in found]
    tall = float(np.median(heights))
    order = _reading_order([b for _m, b, _c, _s in found])
    named: list[Figure] = []
    used: set[str] = set()
    for n, i in enumerate(order):
        mask, box, caption, split = found[i]
        slug = None
        if caption:
            crop = image.crop((min(c[0] for c in caption), min(c[1] for c in caption),
                               max(c[2] for c in caption), max(c[3] for c in caption)))
            slug = _read_caption(crop)
        name = base = slug or f"warrior_{n:02d}"
        k = 2
        while name in used:
            name, k = f"{base}_{k}", k + 1
        used.add(name)
        flags = (["split from a wider blob"] if split else []) + \
                (["much taller than the rest"] if box[3] - box[1] > 2.2 * tall else []) + \
                (["much smaller than the rest"] if box[3] - box[1] < 0.35 * tall else [])
        bottom = max([box[3]] + [c[3] for c in caption])
        cell = (max(0, box[0] - CELL_PAD), max(0, box[1] - CELL_PAD), min(w, box[2] + CELL_PAD), min(h, bottom + CELL_PAD))
        named.append(Figure(name=name, box=cell, caption=slug or "", mask=mask, flags=flags))
    return named


def _drop_caption_crumbs(image: Image.Image) -> Image.Image:
    """Remove a short leftover underline. A detached weapon is taller and stays."""
    from scipy import ndimage

    rgba = np.asarray(image.convert("RGBA")).copy()
    opaque = rgba[:, :, 3] > 16
    labels, count = ndimage.label(opaque)
    if count <= 1:
        return Image.fromarray(rgba, "RGBA")
    sizes = np.asarray(ndimage.sum(np.ones_like(opaque), labels, index=np.arange(1, count + 1)))
    main = int(np.argmax(sizes)) + 1
    for idx, sl in enumerate(ndimage.find_objects(labels), start=1):
        if sl is None or idx == main:
            continue
        height = sl[0].stop - sl[0].start
        area = int(sizes[idx - 1])
        if height <= 16 and area < 400:
            rgba[labels == idx, 3] = 0
    return Image.fromarray(rgba, "RGBA")


def cut_sprite(image: Image.Image) -> Image.Image:
    """Remove a flat sheet without punching holes in light paint.

    The sheet is whatever colour touches the border. White cloth and gold that
    happen to be a similar colour stay, because they sit inside the outline.
    A wide patch of the exact sheet colour showing through a frame is removed.
    """
    from scipy import ndimage

    rgb_image = image.convert("RGB")
    rgb = np.asarray(rgb_image, dtype=np.float32)
    dist = distance_from(rgb, sheet_background(rgb))
    height, width = dist.shape
    clear = flat_background(rgb, pockets=True)
    rgba = np.array(rgb_image.convert("RGBA"))
    rgba[clear, 3] = 0
    # The sheet's anti-aliased crumbs sit outside the ink. Keep peeling them.
    # The white cloth is inside that ink, so the peel stops at the outline.
    for _pass in range(64):
        transparent = rgba[:, :, 3] < 16
        padded = np.pad(transparent, 1, constant_values=True)
        touching = np.zeros_like(transparent)
        for dy in range(3):
            for dx in range(3):
                if dy == 1 and dx == 1:
                    continue
                touching |= padded[dy:dy + height, dx:dx + width]
        fringe = touching & (dist < 130) & (rgba[:, :, 3] >= 16)
        if not fringe.any():
            break
        rgba[fringe, 3] = 0
    # Gray crumbs left on the outline: low saturation, not the gold or the cloth.
    for _pass in range(4):
        transparent = rgba[:, :, 3] < 16
        padded = np.pad(transparent, 1, constant_values=True)
        touching = np.zeros_like(transparent)
        for dy in range(3):
            for dx in range(3):
                if dy == 1 and dx == 1:
                    continue
                touching |= padded[dy:dy + height, dx:dx + width]
        rgb = rgba[:, :, :3].astype(np.int16)
        saturation = rgb.max(axis=2) - rgb.min(axis=2)
        luminance = rgb.mean(axis=2)
        crumbs = touching & (rgba[:, :, 3] >= 16) & (saturation <= 18) & (luminance >= 80)
        if not crumbs.any():
            break
        rgba[crumbs, 3] = 0
    # The remaining dotted ring is the light pixel on the outside of the ink.
    transparent = rgba[:, :, 3] < 16
    padded = np.pad(transparent, 1, constant_values=True)
    touching = np.zeros_like(transparent)
    for dy in range(3):
        for dx in range(3):
            if dy == 1 and dx == 1:
                continue
            touching |= padded[dy:dy + height, dx:dx + width]
    luminance = rgba[:, :, :3].mean(axis=2)
    rgba[touching & (rgba[:, :, 3] >= 16) & (luminance > 45), 3] = 0
    # Dots sticking out of the silhouette: a pixel with almost no figure around it.
    for _pass in range(6):
        transparent = rgba[:, :, 3] < 16
        padded = np.pad(transparent, 1, constant_values=True)
        empty = np.zeros(transparent.shape, dtype=np.int16)
        for dy in range(3):
            for dx in range(3):
                if dy == 1 and dx == 1:
                    continue
                empty += padded[dy:dy + height, dx:dx + width]
        dots = (rgba[:, :, 3] >= 16) & (empty >= 6)
        if not dots.any():
            break
        rgba[dots, 3] = 0
    opaque = rgba[:, :, 3] >= 16
    labels, count = ndimage.label(opaque)
    if count:
        sizes = ndimage.sum(np.ones_like(opaque), labels, index=np.arange(1, count + 1))
        for index, size in enumerate(sizes, start=1):
            if size < 24:
                rgba[labels == index, 3] = 0
    return Image.fromarray(rgba, "RGBA")


def matte_parchment(image: Image.Image, colour: tuple[int, int, int] | np.ndarray) -> Image.Image:
    """Make the sheet colour transparent, the way matte_black_bg keys on black."""
    rgba = np.asarray(image.convert("RGBA")).copy()
    rgb = rgba[:, :, :3].astype(np.float32)
    dist = distance_from(rgb, tuple(int(round(v)) for v in colour))
    # The caption underline is only a little darker than the sheet. The figure's
    # own paint sits much further away, so this threshold takes the line with the sheet.
    thr, soft = 52.0, 12.0
    t = np.clip((dist - thr) / soft, 0.0, 1.0)
    keyed = (t * 255.0).astype(np.float32)
    # Keep whatever alpha the caption crop already cleared.
    rgba[:, :, 3] = np.minimum(rgba[:, :, 3].astype(np.float32), keyed).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def cut_sheet(image: Image.Image, out_dir: Path, *, prefix: str) -> list[Figure]:
    """Write layout.json (boxes, and flags for the page), contact.png and cells/<name>.png.

    Every name starts with prefix (the session): a name is also the Graphics/Monsters folder and the
    monster_data key, shared by every session. A sprite keeps only its own figure's pixels, so a
    neighbour's spear or a grid line inside its box is not in it.
    """
    from scipy import ndimage

    out_dir = Path(out_dir)
    cells_dir = out_dir / "cells"
    cells_dir.mkdir(parents=True, exist_ok=True)
    figures = [replace(fig, name=f"{prefix}_{fig.name}") for fig in find_figures(image)]
    if not figures:
        raise RuntimeError("no figures found on the sheet")
    rgb = np.asarray(image.convert("RGB"), dtype=np.float32)
    colour = _sheet_colour(rgb)
    alpha = _rembg_alpha(image) if _flat_share(rgb, colour) < FLAT_SHARE else None
    clean, kept = [], []
    for fig in figures:
        x0, y0, x1, y1 = fig.box
        crop = image.convert("RGBA").crop(fig.box)
        if alpha is not None:
            sprite = np.asarray(crop).copy()
            sprite[:, :, 3] = alpha[y0:y1, x0:x1]
        elif max(colour) < 60:
            sprite = np.asarray(matte_black_bg(crop)).copy()
        else:
            sprite = np.asarray(matte_parchment(crop, colour)).copy()
        sprite[~ndimage.binary_dilation(fig.mask[y0:y1, x0:x1], iterations=2), 3] = 0
        out = trim_transparent(_drop_caption_crumbs(Image.fromarray(sprite, "RGBA")))
        if int((np.asarray(out)[:, :, 3] > 16).sum()) < 400:
            continue  # nothing left once the sheet colour is keyed out (a faint shadow)
        out.save(cells_dir / f"{fig.name}.png")
        clean.append(out)
        kept.append(fig)
    layout = {"named_boxes": [[fig.name, list(fig.box)] for fig in kept]}
    flags = {fig.name: fig.flags for fig in kept if fig.flags}
    if flags:
        layout["flags"] = flags
    (out_dir / "layout.json").write_text(json.dumps(layout, indent=2) + "\n", encoding="utf-8")
    write_contact_sheet(clean, out_dir / "contact.png", cols=min(4, len(clean)), cell=160)
    return kept


def box_deltas(
    found: list[tuple[int, int, int, int]],
    hand: list[tuple[str, tuple[int, int, int, int]]],
) -> list[tuple[str, tuple[int, int, int, int]]]:
    """Each hand box and how far the nearest found box is, edge by edge."""

    def iou(a, b) -> float:
        x0, y0 = max(a[0], b[0]), max(a[1], b[1])
        x1, y1 = min(a[2], b[2]), min(a[3], b[3])
        inter = max(0, x1 - x0) * max(0, y1 - y0)
        if inter == 0:
            return 0.0
        area_a = (a[2] - a[0]) * (a[3] - a[1])
        area_b = (b[2] - b[0]) * (b[3] - b[1])
        return inter / (area_a + area_b - inter)

    report = []
    for name, hb in hand:
        best = max(found, key=lambda box: iou(hb, box))
        delta = tuple(abs(best[i] - hb[i]) for i in range(4))
        report.append((name, delta))
    return report
