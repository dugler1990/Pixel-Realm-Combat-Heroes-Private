"""A chinampa block: six mud rectangles, one obstacle, bank points outside the rect."""

import pygame

from ..assets import normalize_faction_id
from .config import ChinampaConfig
from .plot import FAILED, FULL, MUD, RIPE, SOWN, SPOILED, STANDING, SUNK, THIN, Plot

_COLORS = {
    (SUNK, None): (18, 36, 64, 255),
    (MUD, None): (96, 68, 42, 255),
    (SOWN, None): (62, 46, 30, 255),
    (STANDING, FULL): (64, 112, 46, 255),
    (STANDING, THIN): (118, 124, 58, 255),
    (STANDING, FAILED): (92, 78, 52, 255),
    (RIPE, FULL): (186, 154, 42, 255),
    (RIPE, THIN): (154, 140, 72, 255),
    (SPOILED, None): (46, 40, 34, 255),
}


def _color_for(plot):
    key = (plot.state, plot.roll if plot.state in (STANDING, RIPE) else None)
    return _COLORS.get(key, (40, 40, 40, 255))


class ChinampaBlock(pygame.sprite.Sprite):
    def __init__(self, pos, groups, config=None, registry=None, faction_id=""):
        super().__init__(groups)
        self.kind = "chinampa"
        self.config = config if config is not None else ChinampaConfig()
        self.faction_id = normalize_faction_id(faction_id)
        self.rts_selectable = True
        self.highlighted = False
        self.tender = None
        self.tender_id = None
        self.plots = [Plot(self.config) for _ in range(self.config.plot_count)]
        self.image = pygame.Surface(
            (self.config.width, self.config.height), pygame.SRCALPHA
        )
        self.rect = self.image.get_rect(center=pos)
        self.bank_points = self._bank_points()
        self.idle_point = (
            self.rect.centerx,
            self.rect.bottom + self.config.bank_margin,
        )
        self.display_name = "Chinampa"
        self.rts_definition = {
            "id": "chinampa",
            "display_name": self.display_name,
            "description": "Mud rectangles in a canal. One person tends them.",
            "actions": [],
        }
        self._redraw()
        if registry is not None:
            registry.register_farm(self)

    def _bank_points(self):
        count = max(1, len(self.plots))
        strip = self.rect.width / float(count)
        y = self.rect.bottom + self.config.bank_margin
        points = []
        for index in range(count):
            x = self.rect.left + strip * (index + 0.5)
            points.append((int(x), int(y)))
        return points

    def update(self, *args, **kwargs):
        """Pygame group hook. Do not advance the farm clock here.

        Visible sprites also get `update(dt)` from YsortCameraGroup. The plot
        clock must run once per frame from `tick`, called only by world_sim.
        """
        return

    def tick(self, dt):
        """Advance plot timers. Call from world_sim (and tests), not sprite update."""
        scaled = float(dt or 0) * float(self.config.clock_scale)
        changed = False
        for plot in self.plots:
            if plot.update(scaled):
                changed = True
        if changed:
            self._redraw()

    def mark_drawn(self):
        self._redraw()

    def _redraw(self):
        count = max(1, len(self.plots))
        strip = self.rect.width // count
        self.image.fill((12, 28, 48, 255))
        for index, plot in enumerate(self.plots):
            rect = pygame.Rect(index * strip + 1, 2, max(1, strip - 2), self.rect.height - 4)
            self.image.fill(_color_for(plot), rect)
        if self.highlighted:
            pygame.draw.rect(self.image, (225, 205, 130, 255), self.image.get_rect(), 2)
