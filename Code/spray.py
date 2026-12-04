"""Snow (or sand) thrown up by a buried landing (docs/footprints/PLAN_deep_snow.md 5).

A few dozen CPU particles, each a tiny sprite in the camera's y-sort: sorted by the ground point under it,
drawn at its height above that point (draw_sorted), so the ones in front of the hero cover him and the
ones behind don't. Every number comes from config/footprints.json (surfaces.config()).
"""
from __future__ import annotations

import math

import pygame

_GOLDEN = 0.6180339887498949       # spreads the launch angles evenly over the particles, no randomness
_ALPHA_LEVELS = 16                 # fade steps: one cached dot picture per step
_dots = {}
group = None                       # the camera's y-sort group (the grains go in it), set by it each frame


def _dot(colour, size, level):
    """A soft round dot `size` px wide in `colour` (0-1 rgb), at fade step `level` of _ALPHA_LEVELS."""
    key = (colour, size, level)
    found = _dots.get(key)
    if found is None:
        found = pygame.Surface((size, size), pygame.SRCALPHA)
        rgb = tuple(int(round(255 * min(max(c, 0.0), 1.0))) for c in colour)
        r = size / 2.0
        for y in range(size):
            for x in range(size):
                d = math.hypot(x + 0.5 - r, y + 0.5 - r) / r
                if d < 1.0:
                    a = (1.0 - d * d) * level / _ALPHA_LEVELS
                    found.set_at((x, y), rgb + (int(round(255 * a)),))
        _dots[key] = found
    return found


class SprayParticle(pygame.sprite.Sprite):
    """One grain of spray. rect is its ground point (the y-sort key); z its height in true px."""

    casts_shadow = False

    def __init__(self, group, ground, velocity, vz, colour, cfg):
        super().__init__(group)
        self.gx, self.gy = float(ground[0]), float(ground[1])
        self.vx, self.vy = velocity            # world px/s (y already on the ground's squash)
        self.z, self.vz = 0.0, float(vz)
        self.colour = tuple(colour)
        self.life = float(cfg["spray_life_s"])
        self.gravity = float(cfg["spray_gravity"])
        self.size = int(cfg["spray_size_px"])
        self.age = 0.0
        self.rect = pygame.Rect(int(self.gx), int(self.gy), 1, 1)
        self.image = _dot(self.colour, self.size, _ALPHA_LEVELS)    # for code that reads any sprite's image

    def update(self, dt=None, **_):
        dt = float(dt or 0.0)
        if dt > 1.0:
            dt /= 1000.0                        # some callers pass milliseconds
        self.age += dt
        if self.age >= self.life:
            self.kill()
            return
        self.gx += self.vx * dt
        self.gy += self.vy * dt
        self.vz -= self.gravity * dt
        self.z = max(0.0, self.z + self.vz * dt)
        self.rect.topleft = (int(self.gx), int(self.gy))

    def draw_sorted(self, backend, offset):
        from Settings import VIEW_ELEVATION_DEG

        level = int(_ALPHA_LEVELS * (1.0 - self.age / self.life))
        if level <= 0:
            return
        img = _dot(self.colour, self.size, level)
        x = self.gx - self.size / 2.0 - offset.x
        y = self.gy - self.z * math.cos(math.radians(VIEW_ELEVATION_DEG)) - self.size / 2.0 - offset.y
        backend.blit(img, (int(round(x)), int(round(y))), cache_key=("spray", self.colour, self.size, level))


def burst(group, centre, rim_radius, charge, colour, cfg, sin_elev):
    """spray_count x charge particles from the rim of a crater of `rim_radius` ground px around `centre`
    (world px), thrown out and up at spray_speed_px_s, between spray_angle_deg above the ground."""
    n = int(round(cfg["spray_count"] * charge))
    lo, hi = (math.radians(a) for a in cfg["spray_angle_deg"])
    speed = float(cfg["spray_speed_px_s"])
    out = []
    for i in range(n):
        az = 2.0 * math.pi * i / max(n, 1)
        up = lo + (hi - lo) * ((i * _GOLDEN) % 1.0)
        c, s = math.cos(az), math.sin(az)
        ground = (centre[0] + rim_radius * c, centre[1] + rim_radius * s * sin_elev)
        flat = speed * math.cos(up)
        out.append(SprayParticle(group, ground, (flat * c, flat * s * sin_elev), speed * math.sin(up), colour, cfg))
    return out
