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
