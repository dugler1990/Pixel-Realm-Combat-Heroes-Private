"""The heart: the point the hero defends in Stronghold (docs/game_modes/PLAN_step6_modes.md 3).

A body enemies find, reach and strike like any hostile body: team "friendly" (hostile to enemies, an
ally of the hero, so his own swings pass it), health, a unit-sized body (enemies swing by centre
distance against their melee reach, so a big body would be out of reach while touching), not moved
by shoves, not hurt by the ground's heat, never moving. It is in the visible sprites (targeting and
the hit tree's id map), the attackable sprites (projectiles, area hits) and once in the entity tree,
inserted here by hand: only Entity.move inserts, and the heart never moves.

Drawn only, in code (no picture): a crystal the size of its body with its health bar above, and a
large marked circle on the ground round it (a ground mark of the camera group).
"""
import math

import pygame

from Entity import Entity
from hashRect import HashableRect

# The body, square, game px: about a unit's size.
HEART_BODY_PX = 64
# The marked circle drawn on the ground round it (draw only), game px.
HEART_RING_RADIUS_PX = 220
HEART_COLOUR = (214, 48, 64)          # the crystal and the ring
HEART_EDGE_COLOUR = (255, 214, 140)   # its outline and the ring's inner line
# The health bar above the body: size and gap, game px; colours full, low, empty.
HEART_BAR_W, HEART_BAR_H, HEART_BAR_GAP = 96, 10, 8
HEART_BAR_FULL, HEART_BAR_LOW, HEART_BAR_BACK = (90, 220, 110), (230, 60, 50), (20, 20, 24)


def crystal_surface(size=HEART_BODY_PX, colour=HEART_COLOUR, edge=HEART_EDGE_COLOUR):
    """The heart's body: a faceted crystal filling a `size` square."""
    out = pygame.Surface((size, size), pygame.SRCALPHA)
    c, r = size / 2.0, size / 2.0 - 1
    top, right, bottom, left = (c, 1), (size - 2, c), (c, size - 2), (1, c)
    mid = (c, c)
    light = tuple(min(255, v + 60) for v in colour)
    dark = tuple(max(0, v - 70) for v in colour)
    pygame.draw.polygon(out, (*light, 255), (top, right, mid))
    pygame.draw.polygon(out, (*colour, 255), (top, left, mid))
    pygame.draw.polygon(out, (*colour, 255), (bottom, right, mid))
    pygame.draw.polygon(out, (*dark, 255), (bottom, left, mid))
    pygame.draw.polygon(out, (*edge, 255), (top, right, bottom, left), 2)
    pygame.draw.circle(out, (*edge, 200), (int(c), int(c)), max(2, int(r * 0.18)))
    return out


def ring_surface(radius=HEART_RING_RADIUS_PX, colour=HEART_COLOUR, edge=HEART_EDGE_COLOUR):
    """The marked circle on the ground: a faint disc, a strong rim, an inner ring and eight ticks."""
    size = 2 * radius + 1
    out = pygame.Surface((size, size), pygame.SRCALPHA)
    c = (radius, radius)
    pygame.draw.circle(out, (*colour, 45), c, radius)
    pygame.draw.circle(out, (*colour, 220), c, radius, max(3, radius // 18))
    pygame.draw.circle(out, (*edge, 150), c, radius * 3 // 4, max(1, radius // 40))
    for k in range(8):
        a = k * math.pi / 4
        p0 = (c[0] + math.cos(a) * radius * 0.78, c[1] + math.sin(a) * radius * 0.78)
        p1 = (c[0] + math.cos(a) * radius * 0.95, c[1] + math.sin(a) * radius * 0.95)
        pygame.draw.line(out, (*edge, 200), p0, p1, max(2, radius // 40))
    return out


class Heart(Entity):
    casts_shadow = False
    takes_impulse = False   # shoves do not move it (can_receive_interaction)

    def __init__(self, level, centre, health):
        lm = level.layout_manager
        super().__init__(groups=[lm.visible_sprites, level.attackable_sprites],
                         layout_callback_update_quad_tree=lm.add_obstacle_sprite_to_quad_tree)
        self.level = level
        self.team_id = "friendly"
        self.sprite_type = "heart"
        self.max_health = float(health)
        self.health = float(health)
        self.image = crystal_surface()
        self.rect = self.image.get_rect(center=(int(round(centre[0])), int(round(centre[1]))))
        self.hitbox = self.rect.copy()
        # The same size as the rect: a mask of another size becomes a solid rect anyway (hit_core).
        self.mask = pygame.mask.Mask(self.rect.size, fill=True)
        self.centre = self.rect.center
        lm.entity_quad_tree.insert(HashableRect(self.rect, self.id, owner=self), alive=True,
                                   remove_existing=False)
        self._ring = (ring_surface(), self.centre)
        lm.visible_sprites.ground_marks.append(self._ring)

    # -- a body that does nothing by itself --------------------------------------------------------

    def update(self, *args, **kwargs):
        pass

    def check_effects(self, *args, **kwargs):
        pass                      # ground effects (heat, slippery) do not reach it

    def apply_environmental_damage(self, dt, resolver):
        pass                      # the ground's heat does not hurt it

    def fraction(self):
        return max(0.0, self.health) / self.max_health if self.max_health > 0 else 0.0

    def remove(self):
        """Out of the level: the tree, the groups and its circle (the test suite's teardown)."""
        marks = self.level.layout_manager.visible_sprites.ground_marks
        if self._ring in marks:
            marks.remove(self._ring)
        if self.alive():
            Entity.on_death(self)

    # -- drawn ---------------------------------------------------------------------------------------

    def draw_sorted(self, backend, offset):
        """The crystal and its health bar, drawn in the camera group's sorted pass."""
        x, y = self.rect.x - offset.x, self.rect.y - offset.y
        backend.blit(self.image, (x, y), cache_key=id(self.image))
        bar = pygame.Rect(0, 0, HEART_BAR_W, HEART_BAR_H)
        bar.midbottom = (x + self.rect.w / 2, y - HEART_BAR_GAP)
        backend.draw_rect(HEART_BAR_BACK, bar.inflate(4, 4), 0)
        f = self.fraction()
        if f > 0:
            colour = tuple(int(lo + (hi - lo) * f) for lo, hi in zip(HEART_BAR_LOW, HEART_BAR_FULL))
            backend.draw_rect(colour, pygame.Rect(bar.x, bar.y, max(1, int(bar.w * f)), bar.h), 0)
