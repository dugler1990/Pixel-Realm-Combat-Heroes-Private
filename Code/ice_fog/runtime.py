"""A fog region in a level: its ordeal, its fluid fog, its whispers, and the hero's jumps.

The level (or a suite scene) owns one FogRegion per region and calls tick() every frame:

    region = FogRegion(level, config)
    region.tick(pygame.time.get_ticks())
    region.close()            # layout unload, scene teardown

All rules live in the config (ice_fog.config). This file only applies events to the level.
"""

from __future__ import annotations

import math
import random

from typing import Callable, Dict, List, Optional, Tuple

from ice_fog.config import FogOrdealConfig
from ice_fog.fluid_fog import FogFluidDrip
from ice_fog.ordeal import FogOrdeal

Point = Tuple[float, float]

# Weather.wind_direction, degrees, for the wind to blow toward each side of the screen
# (Weather.calculate_wind_force: x = cos, y = sin, y down). Read from the code, not yet seen
# in a window.
WIND_TOWARD = {"E": 0.0, "S": 90.0, "W": 180.0, "N": 270.0}


def _centre(sprite) -> Point:
    box = getattr(sprite, "hitbox", None) or getattr(sprite, "rect")
    return box.center


def forget_targets(level) -> None:
    """Every enemy chooses its target again next frame (combat_unit caches it about 2 s)."""
    for enemy in getattr(getattr(level, "spawner", None), "enemies", None) or ():
        if hasattr(enemy, "_aggro_target_cache"):
            enemy._aggro_target_cache = None


def remove_enemy(enemy) -> None:
    """Take an enemy out of the level, as the suite's remove_enemies does."""
    update = getattr(enemy, "layout_callback_update_quad_tree", None)
    if update is not None:
        from hashRect import HashableRect

        update(obstacle_sprite=HashableRect(enemy.rect, enemy.id), remove_existing=True, alive=False)
    enemy.kill()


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
        self.drip = FogFluidDrip(wind_scale=config.fog_wind_scale, rgb=config.fog_rgb,
                                 alpha_cap=config.fog_alpha_cap, gain=config.fog_gain)
        self._drip_amount = self.drip.amount      # full thickness; fog_thin_per_step takes off it
        self._weather_wind: Optional[Tuple[float, float]] = None   # the weather's own, while held
        # walkable(x, y): can the hero stand there. None: every landing point is taken as is.
        self.walkable = walkable
        self.teleports = 0                 # wraps since the region was built
        self.last_chord: Optional[Tuple[Point, Point]] = None
        self.counts: Dict[str, int] = {}   # event type -> how many, since the region was built
        self.whiteout = 0.0                # 0..1, the white over the whole view this frame
        self.ghosts: List = []             # the fog's own enemies, alive while he is trapped
        self._whiteout_ms: Optional[int] = None
        self._fog_on = False

    # --- per frame ---

    def tick(self, now_ms: int) -> List[Dict]:
        hero = self.level.player
        if getattr(self.level, "player_dead", False) or getattr(hero, "is_dead", False):
            # Dead: the fog lets go, so he comes back (spawn point) untrapped.
            events = self.ordeal.drop()
            if events:
                self.counts["dropped"] = self.counts.get("dropped", 0) + 1
                self._remove_ghosts()
                forget_targets(self.level)
            self._tick_wind()
            self._tick_fog(now_ms)
            self._tick_whiteout(now_ms)
            return events
        direction = getattr(hero, "direction", None)
        walked = direction is None or direction.length_squared() > 0
        events = self.ordeal.update_position(
            hero.hitbox.centerx, hero.hitbox.centery, now_ms=now_ms, walked=walked
        )
        jumped = False
        for event in events:
            kind = event.get("type")
            self.counts[kind] = self.counts.get(kind, 0) + 1
            if kind in ("teleported", "contained"):
                to = self._landing(event["to"])
                move_hero(hero, to)
                jumped = True
                if kind == "teleported":
                    self.teleports += 1
                    self.last_chord = (event["from"], to)
            elif kind == "whisper":
                dialogue = getattr(self.level, "dialogue", None)
                if dialogue is not None and event.get("line_id"):
                    dialogue.push_whisper_line(event["line_id"], now_ms)
            elif kind == "entered":
                self._spawn_ghosts()
                forget_targets(self.level)       # enemies outside choose again: he is hidden
            elif kind == "escaped":
                self._remove_ghosts()
                forget_targets(self.level)
        self._hold_ghosts()
        self._tick_wind()
        self._tick_fog(now_ms)
        self._tick_whiteout(now_ms)
        if jumped and self.config.whiteout_from_frac is not None:
            self.whiteout = 1.0            # a jump frame is always full white
        return events

    def draw(self, backend) -> None:
        """The white-out, over the world and under the UI."""
        if self.whiteout > 0.0:
            backend.fill((255, 255, 255, int(round(255 * self.whiteout))))

    def close(self) -> None:
        """Give the fluid and the wind back. Call when the level drops the region."""
        self._remove_ghosts()
        self._release_wind()
        self._set_fog(False)
        self.whiteout = 0.0

    # --- the white-out over the jump ---

    def _tick_whiteout(self, now_ms: int) -> None:
        """Trapped: white by how near the ring he is, so both ends of a jump are full white.
        Free: the white clears over whiteout_fade_ms."""
        frac = self.config.whiteout_from_frac
        elapsed = 0 if self._whiteout_ms is None else max(0, now_ms - self._whiteout_ms)
        self._whiteout_ms = now_ms
        if frac is None:
            self.whiteout = 0.0
            return
        if self.ordeal.tangled:
            circle = self.ordeal.circle
            hitbox = self.level.player.hitbox
            start = circle.r * frac
            full = circle.r - self.config.inset
            reach = circle.distance(hitbox.centerx, hitbox.centery)
            if full <= start:
                self.whiteout = 1.0 if reach >= full else 0.0
            else:
                self.whiteout = min(1.0, max(0.0, (reach - start) / (full - start)))
            return
        fade = self.config.whiteout_fade_ms
        self.whiteout = 0.0 if fade <= 0 else max(0.0, self.whiteout - elapsed / fade)

    # --- the fog's ghosts, and who can see him ---

    def hides(self, source, target) -> bool:
        """True: `source` may not chase `target`. The fog's ghosts chase nothing outside the ring;
        while he is trapped, nothing outside the ring chases him."""
        circle = self.ordeal.circle
        if getattr(source, "fog_region", None) is self:
            return not circle.is_inside(*_centre(target))
        if target is getattr(self.level, "player", None) and self.ordeal.tangled:
            return not circle.is_inside(*_centre(source))
        return False

    def _spawn_ghosts(self) -> None:
        spawner = getattr(self.level, "spawner", None)
        if spawner is None or not self.config.ghosts:
            return
        circle = self.ordeal.circle
        for spec in self.config.ghosts:
            for _ in range(spec.count):
                enemy = spawner.spawn_enemy({"type": spec.type, "pos": (0, 0)})
                if enemy is None:
                    continue
                angle = random.uniform(0.0, 2.0 * math.pi)
                reach = circle.r * random.uniform(0.4, 0.8)
                enemy.hitbox.center = (int(circle.cx + math.cos(angle) * reach),
                                       int(circle.cy + math.sin(angle) * reach))
                enemy.plant_sprite_on_hitbox()
                enemy.fog_region = self
                self.ghosts.append(enemy)

    def _hold_ghosts(self) -> None:
        """A ghost that has left the ring is put back on its inner edge."""
        circle = self.ordeal.circle
        edge = circle.r - self.config.inset
        alive = []
        for enemy in self.ghosts:
            if not enemy.alive():
                continue
            alive.append(enemy)
            x, y = enemy.hitbox.center
            reach = circle.distance(x, y)
            if reach > edge and reach > 0:
                enemy.hitbox.center = (int(circle.cx + (x - circle.cx) / reach * edge),
                                       int(circle.cy + (y - circle.cy) / reach * edge))
                enemy.plant_sprite_on_hitbox()
        self.ghosts = alive

    def _remove_ghosts(self) -> None:
        for enemy in self.ghosts:
            remove_enemy(enemy)
        self.ghosts = []

    # --- the wind clue ---

    def _tick_wind(self) -> None:
        """While he is trapped, hold the wind toward the next right step."""
        weather = getattr(self.level, "weather", None)
        step = self.ordeal.next_step(self.config.clue_route) if self.config.wind_clue else None
        if weather is None or step is None or not self.ordeal.tangled:
            self._release_wind()
            return
        if self._weather_wind is None:
            self._weather_wind = (weather.wind_direction, weather.wind_intensity)
        weather.wind_direction = WIND_TOWARD[step]
        if self.config.wind_clue_intensity is not None:
            weather.wind_intensity = self.config.wind_clue_intensity

    def _release_wind(self) -> None:
        weather = getattr(self.level, "weather", None)
        if self._weather_wind is not None and weather is not None:
            weather.wind_direction, weather.wind_intensity = self._weather_wind
        self._weather_wind = None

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

    def _view(self):
        """The camera's view, world px (x, y, w, h). None: no camera."""
        camera = getattr(getattr(self.level, "layout_manager", None), "visible_sprites", None)
        offset = getattr(camera, "offset", None)
        half_w = getattr(camera, "half_width", None)
        half_h = getattr(camera, "half_height", None)
        if offset is None or half_w is None or half_h is None:
            return None
        return (offset.x, offset.y, 2 * half_w, 2 * half_h)

    def _in_view(self) -> bool:
        view = self._view()
        if view is None:
            return True
        x, y, w, h = view
        circle = self.ordeal.circle
        nearest_x = min(max(circle.cx, x), x + w)
        nearest_y = min(max(circle.cy, y), y + h)
        return circle.distance(nearest_x, nearest_y) < circle.r

    def fog_thickness(self) -> float:
        """1 full; less with each right step when fog_thin_per_step is set."""
        per = self.config.fog_thin_per_step
        if per is None or not self.ordeal.tangled:
            return 1.0
        return max(0.0, 1.0 - per * len(self.ordeal.path.steps))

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
            self.drip.amount = self._drip_amount * self.fog_thickness()
            self.drip.tick(
                getattr(self.level, "fluid_smoke", None), self.ordeal.circle, now_ms, view=self._view()
            )
