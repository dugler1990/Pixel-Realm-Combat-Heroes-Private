"""A fog region in a level: its ordeal, its fluid fog, its whispers, and the hero's jumps.

The level (or a suite scene) owns one FogRegion per region and calls tick() every frame:

    region = FogRegion(level, config)
    region.tick(pygame.time.get_ticks())
    region.close()            # layout unload, scene teardown

All rules live in the config (ice_fog.config). This file only applies events to the level.
"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional, Tuple

from ice_fog.config import FogOrdealConfig
from ice_fog.fluid_fog import FogFluidDrip
from ice_fog.ordeal import FogOrdeal

Point = Tuple[float, float]


def move_hero(hero, pos: Point) -> None:
    """Put the hero at a world point in one frame, standing still."""
    hero.hitbox.center = (int(pos[0]), int(pos[1]))
    hero.velocity.update(0, 0)
    hero.direction.update(0, 0)
    hero.plant_sprite_on_hitbox()


class FogRegion:
    def __init__(
        self,
        level,
        config: FogOrdealConfig,
        *,
        walkable: Optional[Callable[[float, float], bool]] = None,
    ):
        self.level = level
        self.config = config
        self.ordeal = FogOrdeal(config)
        self.drip = FogFluidDrip()
        # walkable(x, y): can the hero stand there. None: every landing point is taken as is.
        self.walkable = walkable
        self.teleports = 0                 # wraps since the region was built
        self.last_chord: Optional[Tuple[Point, Point]] = None
        self._fog_on = False

    # --- per frame ---

    def tick(self, now_ms: int) -> List[Dict]:
        hero = self.level.player
        direction = getattr(hero, "direction", None)
        walked = direction is None or direction.length_squared() > 0
        events = self.ordeal.update_position(
            hero.hitbox.centerx, hero.hitbox.centery, now_ms=now_ms, walked=walked
        )
        for event in events:
            kind = event.get("type")
            if kind in ("teleported", "contained"):
                to = self._landing(event["to"])
                move_hero(hero, to)
                if kind == "teleported":
                    self.teleports += 1
                    self.last_chord = (event["from"], to)
            elif kind == "whisper":
                dialogue = getattr(self.level, "dialogue", None)
                if dialogue is not None and event.get("line_id"):
                    dialogue.push_whisper_line(event["line_id"], now_ms)
        self._tick_fog(now_ms)
        return events

    def close(self) -> None:
        """Give the fluid its own look back. Call when the level drops the region."""
        self._set_fog(False)

    # --- the hero's landing point ---

    def _landing(self, to: Point) -> Point:
        """The landing point, pulled toward the centre until the hero can stand on it."""
        if self.walkable is None or self.walkable(to[0], to[1]):
            return to
        circle = self.ordeal.circle
        dx, dy = to[0] - circle.cx, to[1] - circle.cy
        reach = circle.distance(to[0], to[1])
        step = max(1.0, float(self.config.inset))
        at = reach - step
        while at > 0:
            x, y = circle.cx + dx / reach * at, circle.cy + dy / reach * at
            if self.walkable(x, y):
                return (x, y)
            at -= step
        return (circle.cx, circle.cy)

    # --- fluid fog ---

    def fog_wanted(self) -> bool:
        """Fog shows while the region is in view, until an escape that clears it for good."""
        cleared = (
            self.ordeal.released
            and not self.config.retrap
            and not self.config.fog_after_escape
        )
        return not cleared and self._in_view()

    def _in_view(self) -> bool:
        camera = getattr(getattr(self.level, "layout_manager", None), "visible_sprites", None)
        offset = getattr(camera, "offset", None)
        half_w = getattr(camera, "half_width", None)
        half_h = getattr(camera, "half_height", None)
        if offset is None or half_w is None or half_h is None:
            return True
        circle = self.ordeal.circle
        nearest_x = min(max(circle.cx, offset.x), offset.x + 2 * half_w)
        nearest_y = min(max(circle.cy, offset.y), offset.y + 2 * half_h)
        return circle.distance(nearest_x, nearest_y) < circle.r

    def _set_fog(self, on: bool) -> None:
        if on == self._fog_on:
            return
        fluid = getattr(self.level, "fluid_smoke", None)
        if on:
            self.drip.attach(fluid)
            self.drip.burst(fluid, self.ordeal.circle)
        else:
            self.drip.detach(fluid)
            self.drip.reset()
        self._fog_on = on

    def _tick_fog(self, now_ms: int) -> None:
        self._set_fog(self.fog_wanted())
        if self._fog_on:
            self.drip.tick(getattr(self.level, "fluid_smoke", None), self.ordeal.circle, now_ms)
