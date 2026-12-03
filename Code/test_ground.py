"""A piece of a real level's painted ground in the test-suite arena, and taking it away again.

The arena has no ground of its own: the floor is the clear colour. lay_cutout adds one ground sprite and
rebuilds the ground; clear_cutout removes it and leaves the arena bare. Both drop the old ground
textures first: the backend caches them by id(surface), and a new surface can reuse an old id.
"""
from __future__ import annotations

import os

import pygame

_TAG = "_test_ground"


def _drop_ground_textures(group):
    for surface, _ in group.ground_chunks.values():
        group.backend.invalidate_texture(surface)
    if group.ground_surface is not None:
        group.backend.invalidate_texture(group.ground_surface)
    group.ground_chunks = {}
    group.ground_surface = None


def clear_cutout(level):
    group = level.layout_manager.visible_sprites
    _drop_ground_textures(group)
    for sprite in list(group.ground_sprites):
        if getattr(sprite, _TAG, False):
            sprite.kill()
    if group.ground_sprites:
        group.create_ground_surface()


def pre_cut(source, cut_center, cut_size, out_path):
    """Cut `cut_size` px around `cut_center` out of a big level image once and save it (the snow level's
    background is 277 Mpx: one load takes ~40 s). Returns out_path; does nothing when it exists."""
    if os.path.isfile(out_path):
        return out_path
    if not os.path.isfile(source):
        raise FileNotFoundError(source)
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None
    left, top = cut_center[0] - cut_size[0] // 2, cut_center[1] - cut_size[1] // 2
    with Image.open(source) as im:
        cut = im.crop((left, top, left + cut_size[0], top + cut_size[1])).convert("RGB")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    cut.save(out_path)
    return out_path


SNOW_CLASSES = ("snow", "deep_snow", "cliff", "water")     # class index 1..4; 0 = none


def classify_snow(rgb, c):
    """Ground classes of a snow image (h, w, 3), one per `c['cell_px']` cell (PLAN_deep_snow.md 1):
    water = blue and dark on a 5x5-cell smoothed image, as clean regions; cliff = blue, textured cells
    near water and land; deep snow = bright and smooth; snow = the rest; one 3x3 majority pass.
    Returns uint8 (rows, cols): 0 none, then SNOW_CLASSES."""
    import numpy as np
    from scipy import ndimage as nd

    cell = int(c["cell_px"])
    h, w = rgb.shape[0] // cell, rgb.shape[1] // cell
    px = rgb[:h * cell, :w * cell].astype(np.float32)
    mean = px.reshape(h, cell, w, cell, 3).mean(axis=(1, 3))
    lum = mean.mean(axis=2)
    std = px.mean(axis=2).reshape(h, cell, w, cell).std(axis=(1, 3))
    blue = nd.uniform_filter(mean[..., 2] - mean[..., 0], 5)
    lum_s = nd.uniform_filter(lum, 5)
    std_s = nd.uniform_filter(std, 3)
    min_cells = int(c["min_region_cells"])

    def clean(mask):
        """Regions under min_cells dropped, holes under min_cells filled."""
        lab, n = nd.label(mask)
        sizes = nd.sum(mask, lab, range(1, n + 1)) if n else np.zeros(0)
        keep = np.isin(lab, 1 + np.nonzero(sizes >= min_cells)[0])
        lab2, n2 = nd.label(~keep)
        sizes2 = nd.sum(~keep, lab2, range(1, n2 + 1)) if n2 else np.zeros(0)
        return keep | np.isin(lab2, 1 + np.nonzero(sizes2 < min_cells)[0])

    water = clean((blue > c["water_blue"]) & (lum_s < c["water_lum"]))
    deep = ~water & (lum > c["deep_lum"]) & (std < c["deep_std"])
    near = int(c["cliff_near_cells"])
    near_water = nd.binary_dilation(water, iterations=near)
    near_land = nd.binary_dilation(~water & ~(blue > c["cliff_blue"]), iterations=near)
    cliff = clean(~water & ~deep & near_water & near_land & (blue > c["cliff_blue"]) & (std_s > c["cliff_std"]))
    deep = clean(deep) & ~water & ~cliff
    cls = np.ones((h, w), np.uint8)                               # snow
    cls[deep], cls[cliff], cls[water] = 2, 3, 4
    votes = np.stack([nd.uniform_filter((cls == k).astype(np.float32), 3) for k in range(5)])
    cls = votes.argmax(axis=0).astype(np.uint8)
    # last: every patch under min_cells (any class) takes the class most of its border has
    for _ in range(3):
        changed = False
        for k in range(1, 5):
            lab, n = nd.label(cls == k)
            if not n:
                continue
            sizes = nd.sum(cls == k, lab, range(1, n + 1))
            for i in np.nonzero(sizes < min_cells)[0]:
                patch = lab == i + 1
                border = nd.binary_dilation(patch) & ~patch
                counts = np.bincount(cls[border], minlength=5)
                counts[k] = 0
                if counts.any():
                    cls[patch] = int(np.argmax(counts))
                    changed = True
        if not changed:
            break
    return cls


def lay_cutout(level, source, cut_center, cut_size, world_center):
    """Cut `cut_size` px around `cut_center` (source px) out of `source` and lay it with its centre at
    `world_center`. Returns the world rect it covers. Raises FileNotFoundError when the art is missing
    (it is gitignored: a worktree gets it as a hard link, docs/WORKTREES.md step 2)."""
    if not os.path.isfile(source):
        raise FileNotFoundError(source)
    clear_cutout(level)
    image = pygame.image.load(source).convert_alpha()
    cut = pygame.Rect((0, 0), cut_size)
    cut.center = cut_center
    cut = cut.clip(image.get_rect())
    group = level.layout_manager.visible_sprites
    sprite = pygame.sprite.Sprite(group.ground_sprites)
    setattr(sprite, _TAG, True)
    sprite.image = image.subsurface(cut).copy()
    sprite.rect = sprite.image.get_rect(center=world_center)
    _drop_ground_textures(group)
    group.create_ground_surface()
    return sprite.rect.copy()
