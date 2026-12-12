"""Test suite scenes, run in the benchmark arena with the mesh hero (test_suite.py).

Each scene sets itself up, runs, decides PASS / FAIL (checked by numbers) or PROBE (for Douglas to
watch: the numbers are reported, not judged), then stays on screen for hold_seconds. The overlay says
what to look for. Enemies are placed by pixel around the hero; between scenes everything spawned is
removed and the hero is put back, unarmoured, in the middle.
"""
from __future__ import annotations

import copy
import math
import os
import time

import pygame

import carry
import contact_debug
import sinking
import stuck_arrows
import surfaces
import temperature
import venom as venom_module
import Player as player_module
from abilities.leap_slam import ChargedLeapSlamAbility
from test_suite_runtime import TEST_SUITE_RUNTIME as RUNTIME
from conditions import condition, speed_of
from damage_data import attack
from Entity import knockback_scale
from hashRect import HashableRect
from Interaction import InteractionContext
from Settings import TILESIZE, WALK_SPEED_FACTOR, ability_data, monster_data

ARCHER = "warrior_00"
FULL_PLATE = ("barb_fullplate_belt", "barb_fullplate_boot_l", "barb_fullplate_boot_r", "barb_fullplate_chest",
              "barb_fullplate_gauntlet_l", "barb_fullplate_gauntlet_r", "barb_fullplate_pants_l",
              "barb_fullplate_pants_r", "barb_fullplate_shoulder_l", "barb_fullplate_shoulder_r")


# --- helpers -------------------------------------------------------------------------------------

def spawn_at(level, monster, dx, dy):
    """A monster with its feet `dx, dy` px from the hero's feet."""
    enemy = level.spawner.spawn_enemy({"type": monster, "pos": (0, 0)})
    cx, cy = level.player.hitbox.midbottom
    enemy.hitbox.midbottom = (int(cx + dx), int(cy + dy))
    enemy.plant_sprite_on_hitbox()
    return enemy


def ring(level, monster, count, radius):
    return [spawn_at(level, monster, radius * math.cos(2 * math.pi * i / count),
                     radius * math.sin(2 * math.pi * i / count)) for i in range(count)]


def remove_enemies(level):
    for enemy in list(level.spawner.enemies):
        enemy.layout_callback_update_quad_tree(obstacle_sprite=HashableRect(enemy.rect, enemy.id),
                                               remove_existing=True, alive=False)
        enemy.kill()
    level.spawner.enemies.clear()
    for sprite in list(level.enemy_attack_sprites):
        sprite.kill()


def wear(level, item_ids):
    """Take everything off, then put these items on (real items from the item spawner)."""
    inv = level.player.inventory
    for slot in inv.body_slots():
        slot.clear()
    for item_id in item_ids:
        cfg = level.item_spawner.item_mapping.get(item_id)
        if cfg is None:
            raise KeyError(f"no item {item_id!r}")
        inv.wear(level.item_spawner.create_item(copy.deepcopy(cfg), [0, 0]))
    inv.sync_belt_from_waist()


class Scene:
    NAME = ""
    WATCH = ""              # one line: what Douglas should see
    SECONDS = 6.0           # how long it runs before it is decided (visible); headless runs FAST_SECONDS
    FAST_SECONDS = 4.0
    GRASS = None            # None leaves the grass; False clears it for this scene
    HOUR = None             # None leaves the layout clock; a number pins that hour

    def __init__(self):
        self.t = 0.0
        self.lines = []

    def setup(self, level):
        pass

    def tick(self, level, dt):
        pass

    def decide(self, level):
        """(status, details): status 'pass' / 'fail' / 'probe'."""
        return "probe", ""

    def on_hold(self, level, dt):
        """While the result is held on screen (--hold-seconds): keys for looking, nothing measured."""
        pass

    def teardown(self, level):
        pass


class HitLog:
    """Every interaction applied to the hero while installed: (ctx, landed, kind), kind = what the hit
    met when it landed ("plate" / "skin", contact_debug.kind_of: his pose at that moment), and every
    arrow sprite that stopped."""

    def __init__(self, level):
        from Particles import ParticleEffect

        self.level = level
        self.hits = []
        self.regions = []
        self.wounds = []          # (kind, health delta, flinched: the hit stamped hit_time)
        self.stopped = []
        self._original = level.interaction_resolver.land
        self._effect = ParticleEffect
        self._stop = ParticleEffect.stop
        hero = level.player
        log = self

        def land(ctx):
            health, hit_time = hero.health, hero.hit_time
            landed = log._original(ctx)
            if ctx.target is hero:
                kind = region = None
                if landed and ctx.contact is not None:
                    import body_regions
                    import defence_profile

                    spot = body_regions.hit_layers(hero, ctx.contact)
                    kind = "plate" if spot.piece else "skin"
                    name, side = defence_profile.SLOTS[spot.slot]
                    region = name + (f" {side}" if side else "")
                log.hits.append((ctx, landed, kind))
                log.regions.append((kind, region))
                log.wounds.append((kind, hero.health - health, hero.hit_time != hit_time))
            return landed

        def stop(sprite):
            if getattr(sprite, "attack_def", None) is attack("arrow"):
                log.stopped.append(sprite)
            return log._stop(sprite)

        # land, not apply: strike calls land itself, and apply goes through land.
        level.interaction_resolver.land = land
        ParticleEffect.stop = stop

    def remove(self):
        del self.level.interaction_resolver.land
        self._effect.stop = self._stop

    def arrows(self):
        return [(ctx, landed, kind) for ctx, landed, kind in self.hits if ctx.attack_def is attack("arrow")]


# --- scenes --------------------------------------------------------------------------------------

class KnockbackMass(Scene):
    NAME = "knockback_mass"
    WATCH = "a leap slam lands among a demon (400), a raccoon (80), a snake (20): lighter ones fly further"
    SECONDS = FAST_SECONDS = 2.0

    def setup(self, level):
        self.bodies = {"demon": spawn_at(level, "demon", -95, 0), "raccoon": spawn_at(level, "raccoon", 95, 0),
                       "tribey_snake": spawn_at(level, "tribey_snake", 0, 70)}
        self.moved = {}
        self.slammed = False

    def tick(self, level, dt):
        if not self.slammed and self.t > 0.6:
            before = {k: pygame.math.Vector2(e.hitbox.center) for k, e in self.bodies.items()}
            ChargedLeapSlamAbility("leap_slam", ability_data["leap_slam"])._resolve_landing_aoe(
                level.player, None, level.layout_manager.entity_quad_tree, {"charge_ratio": 1.0})
            self.moved = {k: before[k].distance_to(e.hitbox.center) for k, e in self.bodies.items()}
            self.slammed = True

    def decide(self, level):
        m = self.moved
        details = ", ".join(f"{k} moved {v:.0f} px" for k, v in m.items())
        ok = bool(m) and m["tribey_snake"] > m["raccoon"] > m["demon"]
        return ("pass" if ok else "fail"), details


class ArrowsStop(Scene):
    NAME = "arrows_stop"
    WATCH = "3 archers shoot the barb: every arrow that hits him stops there (none flies through)"
    SECONDS, FAST_SECONDS = 8.0, 6.0

    def setup(self, level):
        ring(level, ARCHER, 3, 180)
        self.log = HitLog(level)

    def decide(self, level):
        arrows = self.log.arrows()
        landed = sum(1 for _, ok, _ in arrows if ok)
        stopped = len(self.log.stopped)
        refused = len(arrows) - landed
        details = (f"{landed} arrows landed, {stopped} arrows stopped (each that lands must stop); "
                   f"{refused} refused by the hero (they fly on)")
        return ("pass" if landed and stopped == landed else "fail"), details

    def teardown(self, level):
        self.log.remove()


class PlateShove(Scene):
    NAME = "plate_shove"
    WATCH = "the same shove, bare then in full plate: plated he moves ~3/4 as far (worn weight 31)"
    SECONDS = FAST_SECONDS = 2.0

    def setup(self, level):
        self.results = []

    def _shove(self, level):
        hero = level.player
        start = pygame.math.Vector2(hero.hitbox.center)
        level.interaction_resolver.apply(InteractionContext(
            kind="impulse", source_kind="test_suite", source_team="enemy_1", target=hero,
            impulse_x=64.0, impulse_y=0.0, attack_def=attack("demon_claw")))
        moved = start.distance_to(hero.hitbox.center)
        hero.hitbox.center = (int(start.x), int(start.y))
        hero.plant_sprite_on_hitbox()
        hero.velocity.update(0, 0)
        return moved, knockback_scale(hero)

    def tick(self, level, dt):
        if not self.results and self.t > 0.3:
            self.results.append(self._shove(level))
            wear(level, FULL_PLATE)
        elif len(self.results) == 1 and self.t > 1.0:
            self.results.append(self._shove(level))

    def decide(self, level):
        if len(self.results) < 2:
            return "fail", "shoves did not run"
        (bare, s_bare), (plated, s_plate) = self.results
        ratio, expect = plated / max(bare, 1e-6), s_plate / s_bare
        details = (f"bare {bare:.1f} px, plated {plated:.1f} px: {ratio:.2f} (expected {expect:.2f}, "
                   f"gear {level.player.gear_weight:g})")
        return ("pass" if abs(ratio - expect) <= 0.08 else "fail"), details


class ArrowsWhereDrawn(Scene):
    NAME = "arrows_where_drawn"
    WATCH = "8 archers round the plated barb; dots where arrows land: GREY on plate, RED on skin (his bare head)"
    SECONDS, FAST_SECONDS = 14.0, 6.0

    def setup(self, level):
        wear(level, FULL_PLATE)
        ring(level, ARCHER, 8, 185)
        self.log = HitLog(level)

    def _counts(self, hits):
        plate = sum(1 for _, _, kind in hits if kind == "plate")
        skin = sum(1 for _, _, kind in hits if kind == "skin")
        return plate, skin

    def tick(self, level, dt):
        plate, skin = self._counts(self.log.arrows())
        self.lines = [f"arrows landed: {plate + skin}  plate {plate}  skin {skin}"]

    def decide(self, level):
        plate, skin = self._counts(self.log.arrows())
        where = {}
        for kind, region in self.log.regions:
            if kind == "skin":
                where[region] = where.get(region, 0) + 1
        skin_at = ", ".join(f"{r} {n}" for r, n in sorted(where.items())) or "none"
        return "probe", f"{plate + skin} arrows landed: plate {plate}, skin {skin} (skin at: {skin_at})"

    def teardown(self, level):
        self.log.remove()


class PointsVsCapsules(Scene):
    NAME = "points_vs_capsules"
    WATCH = "the same 8 archers: first half his hit body is his mesh (points), second half tubes (capsules)"
    SECONDS, FAST_SECONDS = 16.0, 8.0

    def setup(self, level):
        wear(level, FULL_PLATE)
        ring(level, ARCHER, 8, 185)
        self.log = HitLog(level)
        self.saved = player_module.MESH_HERO_HIT_BODY
        self.counts = {"points": 0, "capsules": 0}
        self.seen = 0
        self.half = (self.FAST_SECONDS if RUNTIME.fast_mode else self.SECONDS) / 2

    def tick(self, level, dt):
        mode = "points" if self.t < self.half else "capsules"
        player_module.MESH_HERO_HIT_BODY = mode
        landed = [ctx for ctx, ok, _ in self.log.arrows() if ok]
        self.counts[mode] += len(landed) - self.seen
        self.seen = len(landed)
        self.lines = [f"hit body now: {mode.upper()}",
                      f"arrows landed: points {self.counts['points']}  capsules {self.counts['capsules']}"]

    def decide(self, level):
        return "probe", f"arrows landed on points {self.counts['points']}, on capsules {self.counts['capsules']}"

    def teardown(self, level):
        player_module.MESH_HERO_HIT_BODY = self.saved
        self.log.remove()


class PlateStops(Scene):
    NAME = "plate_stops"
    WATCH = "plated barb: grey dots take no health and no flinch; red dots on the bare head do"
    SECONDS, FAST_SECONDS = 14.0, 8.0

    def setup(self, level):
        wear(level, FULL_PLATE)
        ring(level, ARCHER, 8, 185)
        self.log = HitLog(level)
        hero = level.player
        hero.health = hero.max_stats["health"]

    def tick(self, level, dt):
        plate = skin = hurt = 0
        for kind, delta, _flinched in self.log.wounds:
            if kind == "plate":
                plate += 1
            elif kind == "skin":
                skin += 1
                if delta < 0:
                    hurt += 1
        self.lines = [f"plate {plate} (no wound)   skin {skin} (hurt {hurt})   health {level.player.health:g}"]

    def decide(self, level):
        plate_bad = 0
        plate = skin = hurt = 0
        for kind, delta, flinched in self.log.wounds:
            if kind == "plate":
                plate += 1
                if delta != 0 or flinched:
                    plate_bad += 1
            elif kind == "skin":
                skin += 1
                if delta < 0:
                    hurt += 1
        details = f"plate {plate} (bad {plate_bad}), skin {skin} (hurt {hurt}), health {level.player.health:g}"
        ok = plate > 0 and hurt > 0 and plate_bad == 0
        return ("pass" if ok else "fail"), details

    def teardown(self, level):
        self.log.remove()


class Haste(Scene):
    """The one thing that grants haste. Hold a direction: faster until 8 s, then today's speed."""

    NAME = "haste"
    WATCH = "Hold a direction. He is faster until the line says the buff ended, then he is back to normal."
    SECONDS = 10.0
    FAST_SECONDS = 9.0

    def setup(self, level):
        hero = level.player
        self.base = hero.stats["speed"]
        self.saw_fast = False
        level.condition_clock.start(hero, "haste", pygame.time.get_ticks())

    def tick(self, level, dt):
        hero = level.player
        now = pygame.time.get_ticks()
        speed = speed_of(hero)
        if speed == self.base + 4:
            self.saw_fast = True
        inst = next(iter(hero.conditions.values()), None)
        if inst is None:
            left = "buff ended"
        else:
            left = f"haste {max(0.0, (inst.end_ms - now) / 1000.0):.1f}s left"
        self.lines = [f"speed {speed:g}   base {self.base:g}", left]

    def decide(self, level):
        hero = level.player
        speed = speed_of(hero)
        gone = condition("haste").id not in hero.conditions
        ok = self.saw_fast and gone and speed == self.base
        return ("pass" if ok else "fail"), (
            f"speed {speed:g} base {self.base:g} saw_fast {self.saw_fast} ended {gone}"
        )


def _warm_lines(hero):
    now = pygame.time.get_ticks()
    return [f"health {hero.health:.0f}",
            f"skin {temperature.skin(hero, now):+.1f}  outer {temperature.outer(hero, now):+.1f}",
            f"red {getattr(hero, 'heat_shade', None) or '-'}  blue {getattr(hero, 'cold_shade', None) or '-'}"
            f"  speed {speed_of(hero):g}"]


class _Warm(Scene):
    """Temperature scenes: the level's air and sun, plate or naked, no health recovery. Probes:
    the lines are for watching (docs/damage/PLAN_temperature.md, feel targets)."""

    AIR = 0.0
    SUN = 0.0
    PLATE = True

    def setup(self, level):
        hero = level.player
        wear(level, FULL_PLATE if self.PLATE else ())
        now = pygame.time.get_ticks()
        temperature.set_air(level, self.AIR, now, [hero])
        temperature.set_sun(level, self.SUN, now, [hero])
        self.recovery = hero.health_recovery
        hero.health_recovery = lambda: None
        self.start = self.low = hero.health
        self.red = self.blue = None

    def tick(self, level, dt):
        hero = level.player
        self.low = min(self.low, hero.health)
        self.red = getattr(hero, "heat_shade", None) or self.red
        self.blue = getattr(hero, "cold_shade", None) or self.blue
        self.lines = [f"lost {self.start - self.low:.0f}"] + _warm_lines(hero)

    def decide(self, level):
        now = pygame.time.get_ticks()
        hero = level.player
        return "probe", (f"lost {self.start - self.low:.0f} red {self.red or '-'} blue {self.blue or '-'} "
                         f"skin {temperature.skin(hero, now):+.1f} outer {temperature.outer(hero, now):+.1f}")

    def teardown(self, level):
        level.player.health_recovery = self.recovery


class Fire(_Warm):
    NAME = "fire"
    WATCH = "Full plate. A demon dog spits fire: the plate goes red, the skin warms slowly, the red fades."
    SECONDS = 12.0
    FAST_SECONDS = 10.0

    def setup(self, level):
        super().setup(level)
        spawn_at(level, "demon_dog", -220, 40)


class Ice(_Warm):
    NAME = "ice"
    WATCH = "Naked. The ghost holds you (no hits): mild blue, no health lost."
    PLATE = False
    SECONDS = 20.0
    FAST_SECONDS = 14.0

    def setup(self, level):
        super().setup(level)
        self.ghost = spawn_at(level, "ice_ghost", 120, 0)


class IceNaked(_Warm):
    NAME = "ice_naked"
    WATCH = "Naked, ice (air -30). Blue, then health falls from about 47 s (vitality 20)."
    AIR, SUN, PLATE = -30.0, 0.3, False
    SECONDS = 80.0
    FAST_SECONDS = 4.0


class Desert(_Warm):
    NAME = "desert"
    WATCH = "Full plate, desert, a slide every second: red, health falls from about 12 s."
    AIR, SUN = 10.0, 1.0
    SECONDS = 40.0
    FAST_SECONDS = 4.0

    def setup(self, level):
        super().setup(level)
        self.slides = 0

    def tick(self, level, dt):
        if self.t >= self.slides + 1:
            temperature.exert(level.player, 20, pygame.time.get_ticks())
            self.slides += 1
        super().tick(level, dt)
        self.lines.insert(0, f"slides {self.slides}")


def _heat_patch(level, dx, dy, w, h):
    """One heat area (the maps' own heat), drawn with the red debug outline."""
    from EffectArea import EffectArea
    from effect_cell_grid import EffectCellGrid
    from QuadTree import QuadTree, QuadTreeManager

    feet = level.player.hitbox.midbottom
    rect = pygame.Rect(int(feet[0] + dx), int(feet[1] + dy - h), w, h)
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    surf.fill((255, 255, 255, 255))
    area = EffectArea(rect, pygame.mask.from_surface(surf), {"heat": 100.0}, _id="validation_heat")
    layout = level.layout_manager
    if layout.effect_quad_trees is None:
        layout.effect_quad_trees = {}
    layout.effect_quad_trees["validation_heat"] = QuadTree(
        [area], depth=4, bounding_rect=rect.inflate(800, 800), manager=QuadTreeManager())
    layout.all_effect_areas = list(getattr(layout, "all_effect_areas", None) or []) + [area]
    layout.effect_cell_grid = EffectCellGrid.build(
        layout.all_effect_areas, layout.TILESIZE, layout.csv_layout_width, layout.csv_layout_height)
    layout.visible_sprites.floor_patches.append((rect, (230, 70, 10)))     # lava, on the floor
    return rect


class Lava(_Warm):
    NAME = "lava"
    WATCH = "Full plate. You start in the lava (orange). Walk out: the plate heats, then cools."
    SECONDS = 20.0
    FAST_SECONDS = 4.0

    def setup(self, level):
        super().setup(level)
        hero = level.player
        self.box = _heat_patch(level, 80, 20, 160, 120)
        self.home = hero.hitbox.midbottom
        hero.hitbox.midbottom = self.box.center     # start in it; then he is free to walk
        hero.plant_sprite_on_hitbox()

    def tick(self, level, dt):
        if RUNTIME.fast_mode and self.t >= 1.6:     # headless only: walk him out
            hero = level.player
            hero.hitbox.midbottom = self.home
            hero.plant_sprite_on_hitbox()
            hero.velocity.update(0, 0)
        super().tick(level, dt)

    def teardown(self, level):
        super().teardown(level)
        from effect_cell_grid import EffectCellGrid
        layout = level.layout_manager
        if layout.effect_quad_trees:
            layout.effect_quad_trees.pop("validation_heat", None)
        layout.all_effect_areas = [a for a in layout.all_effect_areas if getattr(a, "_id", None) != "validation_heat"]
        layout.effect_cell_grid = EffectCellGrid.build(
            layout.all_effect_areas, layout.TILESIZE, layout.csv_layout_width, layout.csv_layout_height)
        layout.visible_sprites.floor_patches.clear()


class WaterHole(Scene):
    """Still hole on the arena floor. Not in a full run; name it with --scenario water_hole."""

    NAME = "water_hole"
    WATCH = "1 flat    2 beach    3 cliff    4 sloped box    5 vertical box."
    SECONDS = 600.0
    FAST_SECONDS = 0.2
    GRASS = False
    HOUR = 14

    def setup(self, level):
        from water_hole import FloorHole

        hole = FloorHole()
        hero = level.player.hitbox.center
        hole.place(hero[0], hero[1] + 180)
        level.layout_manager.visible_sprites.water_hole = hole
        self.hole = hole

    def tick(self, level, dt):
        keys = level.input_manager
        if keys.is_key_just_pressed(pygame.K_1):
            self.hole.set_style("flat")
        elif keys.is_key_just_pressed(pygame.K_2):
            self.hole.set_style("pit")
        elif keys.is_key_just_pressed(pygame.K_3):
            self.hole.set_style("cliff")
        elif keys.is_key_just_pressed(pygame.K_4):
            self.hole.set_style("cube")
        elif keys.is_key_just_pressed(pygame.K_5):
            self.hole.set_style("shaft")
        label = {
            "flat": "flat cut",
            "pit": "beach, wade in",
            "cliff": "cliff, jump in",
            "cube": "isometric box, cliff into the pool",
            "shaft": "vertical box, 90° walls",
        }[self.hole.style]
        self.lines = [
            label,
            "water draw %0.2f ms" % self.hole.draw_ms,
        ]

    def decide(self, level):
        return "probe", self.hole.style

    def teardown(self, level):
        level.layout_manager.visible_sprites.water_hole = None


class CarryCube(Scene):
    """Space path functions: pick up, follow the head, throw right and left. Named only."""

    NAME = "carry_cube"
    WATCH = "Orange cube jumps onto his head, follows him 80 px, flies right, then left. Don't press keys."
    SECONDS = 5.0
    FAST_SECONDS = 5.0       # the steps need real time; do not shorten

    def setup(self, level):
        hero = level.player
        hero.direction.update(0, 0)
        hero.status = "right_idle"
        x, bottom = hero.hitbox.centerx + 30, hero.hitbox.bottom
        self.cube = carry.spawn_cube(level, (x, bottom))
        self.home = hero.hitbox.center
        self.r = {}
        self.step = 0

    def tick(self, level, dt):
        hero, cube, r = level.player, self.cube, self.r
        env = level.layout_manager.environment_interactables
        if self.step == 0 and self.t >= 0.2:
            from dialogue.focus import nearest_focus
            focus = nearest_focus(hero, env)
            r["focus is cube"] = focus is not None and focus.target is cube and focus.kind == "liftable"
            r["pickup"] = carry.pickup(hero, cube)
            r["left list"] = cube not in env
            self.step = 1
        elif self.step == 1 and self.t >= 0.5:
            hero.hitbox.center = (self.home[0] + 80, self.home[1])
            hero.plant_sprite_on_hitbox()
            self.step = 2
        elif self.step == 2 and self.t >= 0.9:
            hx, hy = carry.head_point(hero)
            cx, cy = cube.rect.midbottom
            r["follow err px"] = math.hypot(cx - hx, cy - hy)
            hero.status = "right_idle"
            self.x0 = cube.x
            r["throw right"] = carry.throw(hero)
            self.step = 3
        elif self.step == 3 and self.t >= 2.0:
            r["right px"] = cube.x - self.x0
            r["landed right"] = cube.state == "ground" and cube.height == 0 and cube in env
            r["pickup 2"] = carry.pickup(hero, cube)     # no range check in pickup, on purpose
            hero.status = "left_idle"
            self.x0 = cube.x
            r["throw left"] = carry.throw(hero)
            self.step = 4
        elif self.step == 4 and self.t >= 3.5:
            r["left px"] = self.x0 - cube.x
            r["landed left"] = cube.state == "ground" and cube.height == 0
            self.step = 5
        self.lines = [f"step {self.step}  state {cube.state}  height {cube.height:.0f}"]

    def decide(self, level):
        r = self.r
        ok = (self.step == 5
              and r["focus is cube"] and r["pickup"] and r["left list"]
              and r["follow err px"] <= 4
              and r["throw right"] and r["right px"] >= 100 and r["landed right"]
              and r["pickup 2"] and r["throw left"] and r["left px"] >= 100 and r["landed left"])
        return ("pass" if ok else "fail"), "; ".join(f"{k} {v:.1f}" if isinstance(v, float) else f"{k} {v}"
                                                     for k, v in r.items())

    def teardown(self, level):
        carry.forget(level, level.player, self.cube)
        level.player.hitbox.center = self.home
        level.player.plant_sprite_on_hitbox()


class SpellHurl(Scene):
    """begin_hurl: out of Space range but in hurl range; refused past 240 px. Named only."""

    NAME = "spell_hurl"
    WATCH = "Cube 160 px right floats up in front of his head, then flies right. Don't press keys."
    SECONDS = 3.0
    FAST_SECONDS = 3.0

    def setup(self, level):
        hero = level.player
        hero.direction.update(0, 0)
        hero.status = "right_idle"
        self.cube = carry.spawn_cube(level, (hero.hitbox.centerx + 160, hero.hitbox.bottom))
        self.far = carry.spawn_cube(level, (hero.hitbox.centerx, hero.hitbox.bottom + 300))
        self.r = {}
        self.step = 0

    def tick(self, level, dt):
        hero, cube, r = level.player, self.cube, self.r
        env = level.layout_manager.environment_interactables
        if self.step == 0 and self.t >= 0.2:
            from dialogue.focus import nearest_focus
            focus = nearest_focus(hero, env)
            r["not in space range"] = focus is None or focus.target is not cube
            r["far refused"] = carry.begin_hurl(hero, self.far) is False
            r["hurl"] = carry.begin_hurl(hero, cube)
            self.t_hurl = self.t
            self.step = 1
        elif self.step == 1 and self.t >= self.t_hurl + 0.33:
            cube.update(dt)   # this frame's step, before the sprite update
            if cube.hold_err is None:
                pass
            else:
                # Grade the moment the lerp finished. A long frame can launch before this
                # tick still sees state "held"; hold_err was taken while it was sitting there.
                if cube.state == "held":
                    px, py = carry.hold_point(hero)
                    cx, cy = cube.rect.midbottom
                    r["held"] = True
                    r["hold err px"] = math.hypot(cx - px, cy - py)
                else:
                    px, py = carry.hold_point(hero)
                    r["held"] = True
                    r["hold err px"] = cube.hold_err
                self.x0 = px
                self.step = 2
        elif self.step == 2 and self.t >= self.t_hurl + 1.6:
            cube.update(dt)
            r["flight px"] = cube.x - self.x0
            r["landed"] = cube.state == "ground" and cube.height == 0 and cube in env
            self.step = 3
        self.lines = [f"step {self.step}  state {cube.state}  height {cube.height:.0f}"]

    def decide(self, level):
        r = self.r
        ok = (self.step == 3 and r["not in space range"] and r["far refused"] and r["hurl"]
              and r["held"] and r["hold err px"] <= 8 and r["flight px"] >= 100 and r["landed"])
        return ("pass" if ok else "fail"), "; ".join(f"{k} {v:.1f}" if isinstance(v, float) else f"{k} {v}"
                                                     for k, v in r.items())

    def teardown(self, level):
        carry.forget(level, level.player, self.cube)
        carry.forget(level, level.player, self.far)


def lay_test_ground(level):
    """The footprints test ground (config/footprints.json test_ground): a cut of a real level under
    the hero, its material set, and a stone strip across it. Returns the world rect laid."""
    import footprints
    import test_ground

    cfg = surfaces.config()["test_ground"]
    hero = level.player.hitbox.center
    rect = test_ground.lay_cutout(level, cfg["source"], cfg["cut_center"], cfg["cut_size"], hero)
    surfaces.clear_surfaces()
    surfaces.set_surface(rect, cfg["material"])
    x0, x1 = cfg["stone_strip_dx"]
    surfaces.set_surface((hero[0] + x0, rect.top, x1 - x0, rect.height), "stone")
    return rect


_seen_presses = {}


def pressed_once(level, key):
    """`key` went down this frame, true once per frame: the level can tick a scene several times in one
    frame with the same input, and a toggle on is_key_just_pressed would flip back."""
    im = level.input_manager
    if not im.is_key_just_pressed(key) or _seen_presses.get(key) is im.events:
        return False
    _seen_presses[key] = im.events
    return True


# The crossfade's look (docs/PLAN_mesh_pose_step6.md step 3). The game's transition times are its table
# (Code/config/animation.json, docs/PLAN_transitions.md); these keys put one time over it for a look: B blend
# on / off; comma and full stop one length for every switch, stepping through BLEND_STEPS (ms; a tick is 33.3 ms).
BLEND_STEPS = (67, 133, 200, 267)
BLEND_KEYS = "B blend on/off   , . one length for every switch (over the game's table)"


def blend_keys(level):
    """The look's keys on the mesh hero's crossfade (above). Returns the line that says what is in use ("" for a
    hero that has no crossfade). blend_keys_off puts the game's table back."""
    skin = getattr(level.player, "mesh_skin", None)
    if skin is None or skin.skin.pack.skeleton is None or (skin.transitions is None and skin.blend is None):
        return ""
    look = getattr(skin, "_blend_look", None)
    if look is None:
        look = skin._blend_look = {"file": skin.blend, "on": True, "ms": None}      # ms None: the game's table
    if pressed_once(level, pygame.K_b):
        look["on"] = not look["on"]
    for key, by in ((pygame.K_COMMA, -1), (pygame.K_PERIOD, 1)):
        if pressed_once(level, key):
            now = look["ms"] if look["ms"] is not None else 133
            nearest = min(range(len(BLEND_STEPS)), key=lambda i: abs(BLEND_STEPS[i] - now))
            look["ms"] = BLEND_STEPS[max(0, min(len(BLEND_STEPS) - 1, nearest + by))]
    skin.blend = {} if not look["on"] else (None if look["ms"] is None else {"ms": look["ms"]})
    if not look["on"]:
        return "blend OFF   (B)"
    if look["ms"] is not None:
        return f"blend ON   {look['ms']} ms for every switch (keys)"
    last = skin.last_transition
    if not last:
        return "blend ON   the game's table"
    return f"blend ON   table   {last[0]} > {last[1]}: {last[5]} frames (row {last[3]})"


def blend_keys_off(level):
    """After a scene that took blend_keys: the hero's crossfade times are the game's table again."""
    skin = getattr(level.player, "mesh_skin", None)
    if skin is not None and hasattr(skin, "_blend_look"):
        skin.blend = skin._blend_look["file"]
        del skin._blend_look


def lay_snow_ground(level):
    """The deep-snow test ground (PLAN_deep_snow.md 1): the pre-cut snow level piece under the hero, its
    ground classes as a footprints mask. Returns (world rect, classes array, cell px)."""
    import numpy as np

    import test_ground

    cfg = surfaces.config()
    sg = cfg["snow_ground"]
    path = test_ground.pre_cut(sg["source"], sg["cut_center"], sg["cut_size"], sg["cut_file"])
    w, h = sg["cut_size"]
    rect = test_ground.lay_cutout(level, path, (w // 2, h // 2), (w, h), level.player.hitbox.center)
    rgb = np.asarray(pygame.surfarray.pixels3d(pygame.image.load(path))).swapaxes(0, 1).copy()
    classes = test_ground.classify_snow(rgb, cfg["classes"])
    surfaces.clear_surfaces()
    surfaces.set_surface_mask(rect, classes, test_ground.SNOW_CLASSES, cfg["classes"]["cell_px"])
    return rect, classes, cfg["classes"]["cell_px"]


def clear_of_sprites(level, rect, shape, cell):
    """(rows, cols) bool over a snow cut at `rect`: False where the hero would touch, or a capture around him
    would take in, another drawn sprite (the arena walls)."""
    import numpy as np

    hero, group = level.player, level.layout_manager.visible_sprites
    clear = np.ones(shape, bool)
    for sprite in group.sprites():
        if sprite is hero or sprite in group.ground_sprites or not hasattr(sprite, "rect"):
            continue
        near = sprite.rect.inflate(2 * hero.rect.width + 32, 2 * hero.rect.height + 32).move(-rect.left, -rect.top)
        clear[max(near.top // cell, 0):max(near.bottom // cell + 1, 0),
              max(near.left // cell, 0):max(near.right // cell + 1, 0)] = False
    return clear


def clear_test_ground(level):
    import footprints
    import test_ground

    test_ground.clear_cutout(level)
    footprints.reset()
    surfaces.reset()


def _blobs(on, min_size, centres=False):
    """Sizes of the 4-connected True regions of `on` (2D numpy bool) with at least `min_size` cells; with
    `centres`, (size, row, col) of each, the centre in `on`'s own indices."""
    import numpy as np

    ys, xs = np.nonzero(on)
    if ys.size == 0:
        return []
    y0, x0 = ys.min(), xs.min()
    sub = on[y0:ys.max() + 1, x0:xs.max() + 1].copy()
    h, w = sub.shape
    sizes = []
    for sy, sx in zip(*np.nonzero(sub)):
        if not sub[sy, sx]:
            continue
        sub[sy, sx] = False
        stack, n, ry, rx = [(sy, sx)], 0, 0.0, 0.0
        while stack:
            y, x = stack.pop()
            n += 1
            ry += y
            rx += x
            for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= ny < h and 0 <= nx < w and sub[ny, nx]:
                    sub[ny, nx] = False
                    stack.append((ny, nx))
        if n >= min_size:
            sizes.append((n, y0 + ry / n, x0 + rx / n) if centres else n)
    return sizes


class PrintsContact(Scene):
    """Footprints step 1: the hero's contact texture, shown raw (red) on the test ground."""

    NAME = "prints_contact"
    WATCH = "red under his feet: two soles standing, then they follow him right; none on the stone strip"
    SECONDS = 8.0
    FAST_SECONDS = 8.0
    GRASS = False

    def setup(self, level):
        import footprints

        self.error = ""
        self.cfg = surfaces.config()
        self.tests = self.cfg["tests"]
        self.standing = None
        self.samples = []          # (feet x, material, max, centroid x or None)
        self.next_read = self.tests["walk_read_every_s"]
        self.walking = False
        self.done_walking = False
        try:
            lay_test_ground(level)
        except FileNotFoundError as missing:
            self.error = f"art missing: {missing}"
            return
        self.hero = level.player
        self.home_x = level.player.hitbox.midbottom[0]
        surfaces.enabled = True
        footprints.debug_contact = True

    def _read(self):
        import numpy as np
        import footprints

        from Support import mesh_feet_world

        got = footprints.read_contact()
        if got is None:
            return None
        arr, (ox, oy), texel = got
        # The hero's feet as the pass saw them; when it skipped him (stone), where he stands.
        bodies = footprints.contact.bodies
        feet = bodies[0][1] if bodies else mesh_feet_world(self.hero)
        on = arr > self.tests["none_below"]
        cx = None
        if on.any():
            cols = np.nonzero(on)[1]
            cx = ox + (float(cols.mean()) + 0.5) * texel
        return arr, on, feet, cx

    def tick(self, level, dt):
        import footprints

        keys = level.input_manager.current_key_states
        if self.error:
            self.lines = [self.error]
            return
        if not getattr(level.layout_manager.visible_sprites.backend, "supports_prints", False):
            self.error = "no GPU print support (CPU backend: run windowed)"
            return
        if pressed_once(level, pygame.K_c):
            footprints.debug_contact = not footprints.debug_contact
        if self.standing is None and self.t >= self.tests["stand_read_s"]:
            got = self._read()
            self.standing = _blobs(got[1], self.tests["sole_min_texels"]) if got else []
            self.standing_raw = (int(got[1].sum()), float(got[0].max()), _blobs(got[1], 1)) if got else None
            self.walking = True
        hero = level.player
        dx = hero.hitbox.midbottom[0] - self.home_x
        if self.walking and not self.done_walking:
            keys[pygame.K_RIGHT] = dx < self.tests["walk_stop_dx"]
            self.done_walking = not keys[pygame.K_RIGHT]
            if self.t >= self.next_read:
                self.next_read = self.t + self.tests["walk_read_every_s"]
                got = self._read()
                if got is not None:
                    _, on, feet, cx = got
                    self.samples.append((feet[0], surfaces.material_at(*feet), bool(on.any()), cx))
        self.lines = [f"standing soles: {self.standing}", f"samples {len(self.samples)}  dx {dx:.0f}",
                      "C: contact view on/off"]

    def decide(self, level):
        level.input_manager.current_key_states[pygame.K_RIGHT] = False
        if self.error:
            return "fail", self.error
        tol = self.tests["follow_tol_px"]
        x0, x1 = self.cfg["test_ground"]["stone_strip_dx"]
        # On sand, reads with no contact are the run's flight phase (both feet up): only reads with
        # contact are judged, and there must be at least two.
        sand_ok = sand_n = stone_ok = stone_n = 0
        for fx, material, any_on, cx in self.samples:
            rel = fx - self.home_x
            if material == "stone" and x0 + tol <= rel <= x1 - tol:
                stone_n += 1
                stone_ok += not any_on
            elif material == "sand" and any_on:
                sand_n += 1
                sand_ok += cx is not None and abs(cx - fx) <= tol
        standing_ok = self.standing is not None and len(self.standing) == 2
        ok = standing_ok and sand_n >= 2 and sand_ok == sand_n and stone_n > 0 and stone_ok == stone_n
        skin = level.player.mesh_skin
        press = self.cfg["press_height_frac"] * skin.height_px
        return ("pass" if ok else "fail"), (
            f"standing soles {self.standing}; sand reads with contact that follow {sand_ok}/{sand_n}; stone empty {stone_ok}/{stone_n}; "
            f"hero height {skin.height_px:.0f} px, press {press:.1f} px; standing raw (on, max, blobs) "
            f"{getattr(self, 'standing_raw', None)}; samples {[(round(fx - self.home_x), m, a) for fx, m, a, _ in self.samples]}")

    def teardown(self, level):
        level.input_manager.current_key_states[pygame.K_RIGHT] = False
        clear_test_ground(level)


class PrintsGround(Scene):
    """Footprints step 0: the test ground. Laid, taken away, laid again."""

    NAME = "prints_ground"
    WATCH = "sand from the sunspine level under the hero; at half time it goes (black) and comes back"
    SECONDS = 6.0
    FAST_SECONDS = 1.0
    GRASS = False

    def setup(self, level):
        self.checks = {}
        self.error = ""
        self.relaid = False
        try:
            self.rect = lay_test_ground(level)
        except FileNotFoundError as missing:
            self.error = f"art missing: {missing}"
            return
        self.checks["laid"] = self._under_hero(level)

    def _under_hero(self, level):
        """A ground chunk under the hero's feet, opaque there."""
        group = level.layout_manager.visible_sprites
        x, y = level.player.hitbox.midbottom
        for surface, bounds in group.ground_chunks.values():
            if bounds.collidepoint(x, y):
                return surface.get_at((x - bounds.x, y - bounds.y)).a == 255
        if group.ground_surface is not None:
            return group.ground_surface.get_at((x - group.min_x, y - group.min_y)).a == 255
        return False

    def tick(self, level, dt):
        if self.error:
            self.lines = [self.error]
            return
        limit = self.FAST_SECONDS if RUNTIME.fast_mode else self.SECONDS
        if not self.relaid and self.t >= limit / 2:
            clear_test_ground(level)
            group = level.layout_manager.visible_sprites
            self.checks["cleared"] = not group.ground_chunks and group.ground_surface is None
            self.rect = lay_test_ground(level)
            self.checks["laid again"] = self._under_hero(level)
            self.relaid = True
        x, y = level.player.hitbox.midbottom
        self.lines = [f"ground {self.rect.width}x{self.rect.height} at {self.rect.topleft}",
                      f"under the hero: {surfaces.material_at(x, y)}",
                      "  ".join(f"{k}: {'ok' if v else 'NO'}" for k, v in self.checks.items())]

    def decide(self, level):
        if self.error:
            return "fail", self.error
        failed = [k for k, v in self.checks.items() if not v]
        if not self.relaid:
            failed.append("never relaid")
        return ("fail" if failed else "pass"), ("failed: " + ", ".join(failed)) if failed else \
            f"laid, cleared, laid again ({self.rect.width}x{self.rect.height})"

    def teardown(self, level):
        clear_test_ground(level)


class PrintsWalk(Scene):
    """Footprints step 2: first visible prints. Method A without fill, drawn by the overlay."""

    NAME = "prints_walk"
    WATCH = "he walks right over the sand: prints stay behind him, darker inside, lit edges; none on the stone"
    SECONDS = 9.0
    FAST_SECONDS = 9.0
    GRASS = False

    def setup(self, level):
        self.error = ""
        self.result = None
        self.phase = "walk"
        self.cfg = surfaces.config()
        self.tests = self.cfg["tests"]
        try:
            lay_test_ground(level)
        except FileNotFoundError as missing:
            self.error = f"art missing: {missing}"
            return
        hero = level.player
        self.ax, self.ay = hero.hitbox.midbottom
        hero.hitbox.midbottom = (self.ax + self.tests["walk_start_dx"], self.ay)
        hero.plant_sprite_on_hitbox()
        surfaces.enabled = True

    def tick(self, level, dt):
        import footprints

        keys = level.input_manager.current_key_states
        if self.error:
            self.lines = [self.error]
            return
        group = level.layout_manager.visible_sprites
        if not getattr(group.backend, "supports_prints", False):
            self.error = "no GPU print support (CPU backend: run windowed)"
            return
        if pressed_once(level, pygame.K_c):
            footprints.debug_contact = not footprints.debug_contact
        dx = level.player.hitbox.midbottom[0] - self.ax
        end = self.tests["walk_start_dx"] + self.tests["walk_px"]
        if self.phase == "walk":
            keys[pygame.K_RIGHT] = dx < end
            if not keys[pygame.K_RIGHT]:
                self.phase, self.stopped_at = "stopped", self.t
        elif self.phase == "stopped" and self.t - self.stopped_at >= self.tests["capture_after_s"]:
            # Twice the reach of a print (path band + rim), so the far rows show unprinted ground.
            band = 2 * (self.tests["follow_tol_px"] + 2 * self.cfg["rim_blur_px"])
            x0 = self.ax + self.tests["walk_start_dx"] - band - group.offset.x
            x1 = self.ax + end + band - group.offset.x
            y0 = self.ay - band - group.offset.y
            win_w, win_h = group.backend.get_size()
            rect = pygame.Rect(int(x0), int(y0), int(x1 - x0), int(2 * band)).clip((0, 0, win_w, win_h))
            footprints.capture_request = tuple(rect)
            self.capture_rect = rect
            self.phase = "capturing"
        elif self.phase == "capturing" and footprints.capture_result is not None:
            self.result = self._measure(level, footprints.capture_result, footprints.read_model())
            footprints.capture_result = None
            self.phase = "done"
        self.lines = [f"phase {self.phase}  dx {dx:.0f}", "C: contact view on/off"]
        if self.result:
            self.lines.append(self.result["text"])

    def _measure(self, level, capture, got):
        import numpy as np

        before, after, (offx, offy) = capture
        arr, texel = got
        n = arr.shape[0]
        mats = self.cfg["materials"]
        tol = self.tests["follow_tol_px"]
        thr = self.tests["none_below"] * mats["sand"]["thickness_px"]
        x0s, x1s = self.cfg["test_ground"]["stone_strip_dx"]

        def crop(wx0, wx1, wy0, wy1):
            xs = np.arange(int(wx0 // texel), int(wx1 // texel))
            ys = np.arange(int(wy0 // texel), int(wy1 // texel))
            return arr[np.ix_(ys % n, xs % n)], xs, ys

        start = self.ax + self.tests["walk_start_dx"]
        sand, xs, ys = crop(start - tol, self.ax + x0s - tol, self.ay - tol, self.ay + tol)
        # A print is a mark reaching half the deepest print (the "deep" rule below); the swing foot's
        # shallow grazes between steps (0.3-2.7 px vs 6-8 px, 2026-12-03) are not prints.
        core = max(thr, 0.5 * float(sand.max())) if sand.size else thr
        prints = _blobs(sand > core, self.tests["sole_min_texels"], centres=True)
        centres = sorted(float((xs[0] + c) * texel) for _, _, c in prints)
        gaps = np.diff(centres) if len(centres) > 1 else np.array([])
        skin = level.player.mesh_skin
        walk = skin.clip_for("move")                  # the clip his walk plays (his weapon's style may give another)
        lo, hi = skin.skin.pack.ranges[walk]
        step = (hi - lo + 1) * skin.stride_px[walk] / 2.0
        median_gap = float(np.median(gaps)) if gaps.size else 0.0
        spacing_ok = gaps.size > 0 and abs(median_gap - step) <= self.tests["spacing_tol"] * step
        stone, _, _ = crop(self.ax + x0s + tol, self.ax + self.tests["walk_start_dx"] + self.tests["walk_px"],
                           self.ay - tol, self.ay + tol)
        stone_ok = float(stone.max()) == 0.0 if stone.size else False

        # Screen pixels: world texel of each, its depth, before/after luminance.
        r = self.capture_rect
        sx = np.arange(r.width) + r.x
        sy = np.arange(r.height) + r.y
        wx = ((sx + offx) // texel).astype(int)
        wy = ((sy + offy) // texel).astype(int)
        depth = arr[np.ix_(wy % n, wx % n)]
        lum_b = before[..., :3].astype(np.int32).sum(axis=2)
        lum_a = after[..., :3].astype(np.int32).sum(axis=2)
        deep = depth > 0.5 * float(sand.max()) if sand.size and sand.max() > 0 else np.zeros_like(depth, bool)
        darker = deep.any() and float(lum_a[deep].mean()) < float(lum_b[deep].mean())
        far = np.abs((sy + offy) - self.ay)[:, None] > tol + 2 * self.cfg["rim_blur_px"] + 2 * texel
        far = np.broadcast_to(far, depth.shape)
        diff = np.abs(after[..., :3].astype(np.int32) - before[..., :3].astype(np.int32)).max(axis=2)
        same_far = far.any() and int(diff[far].max()) == 0
        brighter = int((lum_a > lum_b).sum())
        ok = len(prints) >= 2 and spacing_ok and stone_ok and darker and same_far and brighter > 0
        dump = os.environ.get("PRCH_PRINTS_DUMP")
        if dump:                                       # for looking: before, after, depth, 3x
            os.makedirs(dump, exist_ok=True)
            big = lambda a: np.repeat(np.repeat(a, 3, axis=0), 3, axis=1)  # noqa: E731
            for name, img in (("before", before[..., :3]), ("after", after[..., :3])):
                pygame.image.save(pygame.surfarray.make_surface(big(img).swapaxes(0, 1)),
                                  os.path.join(dump, f"walk_{name}.png"))
            np.save(os.path.join(dump, "walk_sand_depth.npy"), sand)
            np.save(os.path.join(dump, "walk_sand_origin.npy"), np.array([xs[0], ys[0], texel, self.ax, self.ay]))
            # A close look: 4x around the deepest print, before | after.
            iy, ix = np.unravel_index(int(np.argmax(depth)), depth.shape)
            ya, xa = max(0, iy - 25), max(0, ix - 90)
            pair = np.concatenate([before[ya:ya + 50, xa:xa + 180, :3], after[ya:ya + 50, xa:xa + 180, :3]], axis=0)
            pygame.image.save(pygame.surfarray.make_surface(np.repeat(np.repeat(pair, 4, 0), 4, 1).swapaxes(0, 1)),
                              os.path.join(dump, "walk_closeup.png"))
            top = float(depth.max()) or 1.0
            grey = (np.clip(depth / top, 0, 1) * 255).astype(np.uint8)
            pygame.image.save(pygame.surfarray.make_surface(big(np.dstack([grey] * 3)).swapaxes(0, 1)),
                              os.path.join(dump, "walk_depth.png"))
        text = (f"prints {len(prints)}, median gap {median_gap:.1f} px vs step {step:.1f}; stone max "
                f"{float(stone.max()) if stone.size else -1:.2f}; deep mean lum {float(lum_b[deep].mean()) if deep.any() else -1:.0f}"
                f" -> {float(lum_a[deep].mean()) if deep.any() else -1:.0f}; far pixels max diff "
                f"{int(diff[far].max()) if far.any() else -1}; brighter px {brighter}; max depth {float(sand.max()) if sand.size else 0:.2f}")
        return {"ok": ok, "text": text}

    def decide(self, level):
        level.input_manager.current_key_states[pygame.K_RIGHT] = False
        if self.error:
            return "fail", self.error
        if self.result is None:
            return "fail", f"never measured (phase {self.phase})"
        return ("pass" if self.result["ok"] else "fail"), self.result["text"]

    def teardown(self, level):
        level.input_manager.current_key_states[pygame.K_RIGHT] = False
        clear_test_ground(level)


def _strike(level, target, name, team="enemy_1"):
    """One hit of attack `name` on `target`; the health it cost."""
    before = target.health
    level.interaction_resolver.apply(InteractionContext(
        kind="damage", source_kind="combat_validation", source_team=team, target=target,
        attack_type="magic", attack_def=attack(name)))
    return before - target.health


class Holy(Scene):
    """A sun bolt every 2 s on a demon and on the barb in full plate: holy goes through plate, and a
    demon takes it times 2, the living times 0.5."""

    NAME = "holy"
    WATCH = "A sun bolt every 2 s on the demon and on you in plate: the demon loses far more."
    SECONDS = 10.0
    FAST_SECONDS = 4.5

    def setup(self, level):
        wear(level, FULL_PLATE)
        self.demon = spawn_at(level, "demon", 420, 0)
        self.demon.health = 5000
        self.demon_lost = self.hero_lost = 0
        self.bolts = 0

    def tick(self, level, dt):
        if self.t >= 2.0 * self.bolts:
            self.demon_lost += _strike(level, self.demon, "sun_bolt", team="player")
            self.hero_lost += _strike(level, level.player, "sun_bolt")
            self.bolts += 1
        self.lines = [f"bolts {self.bolts}", f"demon lost {self.demon_lost:g}", f"you lost {self.hero_lost:g}"]

    def decide(self, level):
        return "probe", f"bolts {self.bolts} demon lost {self.demon_lost:g} you lost {self.hero_lost:g}"


def _venom_lines(hero):
    rows = []
    for name, held in sorted((getattr(hero, "venoms", None) or {}).items()):
        defn = venom_module.VENOMS[name]
        t = held.paid_ms - held.start_ms
        edge, phase = 0.0, len(defn.phases)
        for i, (ms, _dps, _debuffs) in enumerate(defn.phases):
            if t < edge + ms:
                phase = i
                break
            edge += ms
        left = max(0.0, (defn.length_ms - t) / 1000.0)
        rows.append(f"{name}: phase {phase + 1}/{len(defn.phases)} strength {held.strength:.2f} {left:.0f}s left")
    return rows or ["no venom"]


class Venom(Scene):
    """Plate, a snake bites and darts fly: no venom. Then naked with a belt holding the antivenom
    (snake class): the bites and darts take, the lines show each venom; 1 drinks the potion."""

    NAME = "venom"
    WATCH = "Plate: no venom. Then naked: snake and frog venom run. Press 1: the antivenom cuts the snake's, not the frog's."
    SECONDS = 40.0
    FAST_SECONDS = 8.0

    def setup(self, level):
        hero = level.player
        self.recovery = hero.health_recovery
        hero.health_recovery = lambda: None
        venom_module.forget(hero)
        wear(level, FULL_PLATE)
        self.snake = spawn_at(level, "tribey_snake", 50, 0)
        self.half = (self.FAST_SECONDS if RUNTIME.fast_mode else self.SECONDS) * 0.3
        self.naked = False
        self.darts = 0
        self.plate_venom = None
        self.drunk = False
        self.start = hero.health

    def tick(self, level, dt):
        hero = level.player
        if not self.naked and self.t >= self.half:
            self.plate_venom = sorted(getattr(hero, "venoms", None) or {})
            self.naked = True
            wear(level, ("simple_belt",))
            potion = level.item_spawner.create_item(copy.deepcopy(level.item_spawner.item_mapping["antivenom"]), [0, 0])
            slot = hero.inventory.slots[hero.inventory.belt_start_index]
            slot.item, slot.quantity = potion, 3
        if self.t >= 3.0 * (self.darts + 1):
            _strike(level, hero, "blowgun_dart")
            self.darts += 1
        if RUNTIME.fast_mode and self.naked and not self.drunk and self.t >= self.half + 3.0:
            hero.inventory.use_belt_slot(0)          # headless drinks it; the window leaves it to you
            self.drunk = True
        self.lines = [("naked + belt (1: antivenom)" if self.naked else "full plate"),
                      f"health {hero.health:.0f} (lost {self.start - hero.health:.0f})  speed {speed_of(hero):g}"]
        self.lines += _venom_lines(hero)

    def decide(self, level):
        hero = level.player
        slot = hero.inventory.slots[hero.inventory.belt_start_index]
        return "probe", (f"plate venom {self.plate_venom or 'none'}; now " + "; ".join(_venom_lines(hero))
                         + f"; lost {self.start - hero.health:.0f}; potions left {slot.quantity}")

    def teardown(self, level):
        hero = level.player
        hero.health_recovery = self.recovery
        venom_module.forget(hero)


class SwordSwing(Scene):
    """PLAN_weapons.md step 3: the sword worn in his right hand slot, slashing in the four facings."""

    NAME = "sword_swing"
    WATCH = ("the barb holds the sword in a closed hand and slashes twice each facing down, left, up, right; "
             "the swing hits with his mesh and the blade")
    SECONDS = FAST_SECONDS = 9.0
    SWORD, PIECE = "barb_weapons_sword", "weapons/sword"
    FACINGS = ("down", "left", "up", "right")
    SWINGS = 8

    def setup(self, level):
        wear(level, [self.SWORD])
        self.swings, self.attack_frames, self.next_at = 0, 0, 0.5
        self.blade_frames = self.picture_frames = 0      # swing shape: his mesh with the blade / the old picture

    def tick(self, level, dt):
        hero = level.player
        skin = getattr(hero, "mesh_skin", None)
        if self.swings < self.SWINGS and self.t >= self.next_at and not hero.attacking:
            hero.status = self.FACINGS[self.swings * len(self.FACINGS) // self.SWINGS]
            if hero.action_controller.try_use_slot(hero, "weapon"):
                self.swings += 1
            self.next_at = self.t + 1.0
        if skin is not None and skin.skin.action == skin.clip_for("attack"):
            self.attack_frames += 1
            attack = getattr(level, "current_attack", None)
            body = hero.hit_shape()
            swing = attack.hit_shape() if attack is not None else None
            if attack is not None and swing is None:
                self.picture_frames += 1
            elif swing is not None and body is not None and swing.mask.count() > body.mask.count():
                self.blade_frames += 1                   # the blade reaches past his body (not when it is in front)
        closed = skin is not None and skin.pose().key[2] == self.PIECE       # his pose holds the weapon's grip
        self.lines = [f"weapon {hero.weapon}   swing {self.swings}/{self.SWINGS}   facing {str(hero.status).split('_')[0]}",
                      f"hand {'closed' if closed else 'OPEN'}", blend_keys(level), BLEND_KEYS]

    def on_hold(self, level, dt):
        self.lines = [blend_keys(level), BLEND_KEYS, "the hero is yours: arrows walk, double-tap runs, space swings"]

    def teardown(self, level):
        blend_keys_off(level)

    def decide(self, level):
        hero = level.player
        skin = getattr(hero, "mesh_skin", None)
        if skin is None:
            return "fail", "no mesh hero"
        held = self.PIECE in skin.pieces
        closed = skin.pose().key[2] == self.PIECE
        not_body = self.PIECE in skin.held
        ok = (held and closed and not_body and hero.weapon == "sword" and self.swings == self.SWINGS
              and self.attack_frames and self.blade_frames and not self.picture_frames)
        return ("pass" if ok else "fail"), (f"held {held}, hand closed {closed}, out of his hurtbox {not_body}, "
                                            f"weapon {hero.weapon}, swings {self.swings}, attack frames {self.attack_frames}, "
                                            f"swing = mesh + blade {self.blade_frames}, old picture {self.picture_frames}")


class StuckArrows(Scene):
    """Archers round the barb in half plate (chest, legs) over the loincloth; head and arms bare.
    Arrows that go in stay; plate glances. Walk and turn: they move with him, the ones behind hide."""

    NAME = "stuck_arrows"
    WATCH = "Arrows stay in skin and cloth, none on the plate. Walk and turn: they move with you; ones behind hide."
    SECONDS = 30.0
    FAST_SECONDS = 8.0

    def setup(self, level):
        hero = level.player
        wear(level, ("barb_fullplate_chest", "barb_fullplate_pants_l", "barb_fullplate_pants_r",
                     "barb_loincloth_loincloth"))
        hero.health = 100000
        stuck_arrows.forget(hero)
        ring(level, ARCHER, 6, 185)
        self.log = HitLog(level)
        self.shown = 0

    def tick(self, level, dt):
        hero = level.player
        hero.health = max(hero.health, 50000)
        self.shown = len(stuck_arrows.placed(hero, pygame.time.get_ticks()))
        kept = len(getattr(hero, "stuck_arrows", None) or [])
        self.lines = [f"arrows landed {len(self.log.arrows())}   stuck {kept}   drawn now {self.shown}"]

    def decide(self, level):
        hero = level.player
        kept = len(getattr(hero, "stuck_arrows", None) or [])
        on = sorted({kind for _ctx, landed, kind in self.log.arrows() if landed and kind})
        return "probe", f"landed {len(self.log.arrows())} on {on}, stuck {kept}, drawn {self.shown}"

    def teardown(self, level):
        self.log.remove()
        stuck_arrows.forget(level.player)


class Wave(Scene):
    """Stay in the arena. Ctrl+E builds a wave, Spawn puts it in a corner, then you fight."""

    NAME = "wave"
    WATCH = "Ctrl+E builds a wave. Spawn, then fight. It stays until you close the window."
    SECONDS = None
    FAST_SECONDS = 0.0
    _ROWS = ("type", "count", "corner", "add", "groups", "health", "spawn", "clear")
    _CORNERS = ("NW", "NE", "SW", "SE")
    _STEP = 48

    def setup(self, level):
        hero = level.player
        self.open = False
        self.row = 0
        self.types = sorted(monster_data)
        self.type_i = self.types.index("demon_dog") if "demon_dog" in self.types else 0
        self.count = 1
        self.corner_i = 0
        self.groups = []
        self.cap = max(100, int(hero.stats.get("health", hero.health)))
        self.health = self.cap
        self.tile = TILESIZE
        self.box = level._benchmark_arena_tile_bounds()[:4]
        level.wave_menu_open = False
        self.lines = self._text(level)

    def tick(self, level, dt):
        keys = level.input_manager
        ctrl = keys.is_key_pressed(pygame.K_LCTRL) or keys.is_key_pressed(pygame.K_RCTRL)
        if ctrl and keys.is_key_just_pressed(pygame.K_e):
            self.open = not self.open
        elif self.open and keys.is_key_just_pressed(pygame.K_ESCAPE):
            self.open = False
        elif self.open:
            self._keys(level, keys)
        level.wave_menu_open = self.open
        self.lines = self._text(level)

    def _keys(self, level, keys):
        if keys.is_key_just_pressed(pygame.K_UP):
            self.row = (self.row - 1) % len(self._ROWS)
        elif keys.is_key_just_pressed(pygame.K_DOWN):
            self.row = (self.row + 1) % len(self._ROWS)
        elif keys.is_key_just_pressed(pygame.K_LEFT):
            self._change(level, -1)
        elif keys.is_key_just_pressed(pygame.K_RIGHT):
            self._change(level, 1)
        elif keys.is_key_just_pressed(pygame.K_RETURN):
            self._act(level)

    def _change(self, level, step):
        row = self._ROWS[self.row]
        if row == "type":
            self.type_i = (self.type_i + step) % len(self.types)
        elif row == "count":
            self.count = min(20, max(1, self.count + step))
        elif row == "corner":
            self.corner_i = (self.corner_i + step) % len(self._CORNERS)
        elif row == "health":
            self.health = min(self.cap, max(100, self.health + step * 100))
            self._apply_health(level)

    def _act(self, level):
        row = self._ROWS[self.row]
        if row == "add":
            self.groups.append((self.count, self.types[self.type_i], self._CORNERS[self.corner_i]))
        elif row == "groups" and self.groups:
            self.groups.pop()
        elif row == "spawn":
            self._spawn(level)
            self.open = False
        elif row == "clear":
            remove_enemies(level)

    def _apply_health(self, level):
        hero = level.player
        hero.stats["health"] = self.health
        hero.health = self.health

    def _corner_feet(self, corner, index):
        """Feet of one body, inside the open floor, stepped toward the middle."""
        min_tx, max_tx, min_ty, max_ty = self.box
        tile = self.tile
        col, row = index % 5, index // 5
        spot = {
            "NW": (min_tx + 1, min_ty + 1, 1, 1),
            "NE": (max_tx - 1, min_ty + 1, -1, 1),
            "SW": (min_tx + 1, max_ty - 1, 1, -1),
            "SE": (max_tx - 1, max_ty - 1, -1, -1),
        }[corner]
        tx, ty, sx, sy = spot
        x = (tx + 0.5) * tile + sx * col * self._STEP
        y = (ty + 0.5) * tile + sy * row * self._STEP
        return x, y

    def _spawn(self, level):
        px, py = level.player.hitbox.midbottom
        for count, name, corner in self.groups:
            for i in range(count):
                x, y = self._corner_feet(corner, i)
                spawn_at(level, name, x - px, y - py)

    def _text(self, level):
        alive = len(getattr(level.spawner, "enemies", ()) or ())
        if not self.open:
            return [f"Ctrl+E    health {level.player.health:.0f}    alive {alive}"]
        rows = []
        shown = {
            "type": self.types[self.type_i],
            "count": str(self.count),
            "corner": self._CORNERS[self.corner_i],
            "add": "",
            "groups": "enter drops the last",
            "health": f"{self.health:.0f}",
            "spawn": "",
            "clear": "",
        }
        for i, name in enumerate(self._ROWS):
            mark = ">" if i == self.row else " "
            rows.append(f"{mark} {name}  {shown[name]}".rstrip())
        if not self.groups:
            rows.append("  (no groups yet)")
        for count, name, corner in self.groups:
            rows.append(f"  {count}  {name}  {corner}")
        rows.append(f"alive {alive}    arrows change    enter acts    esc closes")
        return rows

    def decide(self, level):
        return "probe", f"groups {len(self.groups)} health {self.health:.0f}"

    def teardown(self, level):
        level.wave_menu_open = False


class HeartScene(Scene):
    """Stronghold's heart (docs/game_modes/PLAN_step6_modes.md 3): the enemy of the shortest reach finds it,
    walks to it, strikes it until it falls. The hero stands further off, so the heart is the nearest body."""

    NAME = "heart"
    WATCH = "an ice ghost (reach 50) walks to the red crystal and strikes it until it falls; the crystal never moves"
    SECONDS = FAST_SECONDS = 25.0
    HEALTH = 150              # the scene's heart: low, so it falls within the scene
    HEART_DX = 300            # the heart from the hero's feet, px
    GHOST_DX = 200            # the ghost from the heart, px

    def setup(self, level):
        from heart import Heart

        cx, cy = level.player.hitbox.midbottom
        self.heart = Heart(level, (cx + self.HEART_DX, cy), self.HEALTH)
        self.start = self.heart.rect.topleft
        self.ghost = spawn_at(level, "ice_ghost", self.HEART_DX + self.GHOST_DX, 0)
        self.ghost.layout_callback_update_quad_tree(
            HashableRect(self.ghost.rect, self.ghost.id, self.ghost.direction, self.ghost.sprite_type,
                         self.ghost.mask, owner=self.ghost), alive=True, remove_existing=False)
        self.ghost.move_not_called_before = False
        self.reach = monster_data["ice_ghost"]["combat_config"]["melee_attack_radius"]
        self.found = self.reached = False
        self.moved = 0.0
        self.fell_at = None

    def tick(self, level, dt):
        heart, ghost = self.heart, self.ghost
        if ghost.alive() and getattr(ghost, "_aggro_target_cache", None) is heart:
            self.found = True
        if ghost.alive():
            d = pygame.math.Vector2(ghost.rect.center).distance_to(heart.centre)
            self.reached = self.reached or d <= self.reach
        self.moved = max(self.moved, math.hypot(heart.rect.x - self.start[0], heart.rect.y - self.start[1]))
        if heart.is_dead and self.fell_at is None:
            self.fell_at = self.t
        self.lines = [f"heart {max(0.0, heart.health):.0f}/{heart.max_health:.0f}   found {self.found}   "
                      f"reached {self.reached}   moved {self.moved:.0f} px"]

    def decide(self, level):
        heart = self.heart
        tree = level.layout_manager.entity_quad_tree
        in_tree = any(h._id == heart.id for h in tree.hit(HashableRect(heart.rect.inflate(40, 40), -1)))
        gone = heart.is_dead and not heart.alive() and not in_tree
        ok = self.found and self.reached and gone and self.moved == 0
        fell = f"{self.fell_at:.1f} s" if self.fell_at is not None else "no"
        return ("pass" if ok else "fail"), (f"found {self.found}, reached {self.reached}, fell {fell}, "
                                            f"out of tree and groups {gone}, moved {self.moved:.0f} px")

    def teardown(self, level):
        self.heart.remove()


class _IceFogDebugDraw:
    """Yellow circle + last wrap chord over the arena (like the toy playground diagram)."""

    def __init__(self, ordeal):
        self.ordeal = ordeal
        self.last_chord = None

    def draw(self, camera):
        c = self.ordeal.circle
        pad = 12
        size = int(c.r * 2) + pad * 2
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        mid = size // 2
        pygame.draw.circle(surf, (255, 220, 60), (mid, mid), int(c.r), 2)
        pygame.draw.circle(surf, (255, 220, 60), (mid, mid), 3)
        if self.last_chord is not None:
            (fx, fy), (tx, ty) = self.last_chord
            pygame.draw.line(
                surf,
                (120, 200, 255),
                (int(fx - c.cx + mid), int(fy - c.cy + mid)),
                (int(tx - c.cx + mid), int(ty - c.cy + mid)),
                2,
            )
        ox = c.cx - mid - camera.offset.x
        oy = c.cy - mid - camera.offset.y
        camera.backend.blit(surf, (ox, oy), cache_key=id(surf))


class IceFog(Scene):
    """Wrap fog circle + fluid fog + snow/wind + one ice ghost. Named: --scenario ice_fog."""

    NAME = "ice_fog"
    WATCH = "big yellow circle + fluid fog: walk out to wrap. one ice ghost attacks. wind whisper."
    SECONDS = 600.0
    FAST_SECONDS = 0.8
    GRASS = False
    HOUR = 14
    # The fixtures use r=120; scene play needs at least 2x that.
    CIRCLE_RADIUS = 240.0
    FIXTURE = "ordeal_wrap.json"
    CONFIG_CHANGES = {}         # fields laid over the fixture's
    GHOST = True

    def __init__(self):
        super().__init__()
        self.region = None
        self.ordeal = None
        self.debug = None
        self.ghost = None
        self.wraps = 0
        self.seen = {}              # event type -> count
        self._fast_pushed = False

    def setup(self, level):
        import json
        from pathlib import Path

        from ice_fog.config import ordeal_config_from_dict
        from ice_fog.geometry import FogCircle
        from ice_fog.runtime import FogRegion
        from Settings import DEBUG_PIN_WIND_DIRECTION, DEBUG_PIN_WIND_INTENSITY

        hero = level.player.hitbox.center
        fixture = (
            Path(__file__).resolve().parents[1]
            / "tests"
            / "fixtures"
            / "ice_fog"
            / self.FIXTURE
        )
        data = json.loads(fixture.read_text(encoding="utf-8"))
        data.update(self.CONFIG_CHANGES)
        r = max(float(data["circle"]["r"]), float(self.CIRCLE_RADIUS))
        cfg = ordeal_config_from_dict(data, circle=FogCircle(float(hero[0]), float(hero[1]), r))
        self.region = FogRegion(level, cfg)
        # The level ticks and draws it, as it does a region of a real layout.
        self._level_regions = getattr(level, "fog_regions", [])
        level.fog_regions = [self.region]
        from ice_fog.level_regions import install_aggro_veto
        install_aggro_veto(level)
        self.ordeal = self.region.ordeal
        self.debug = _IceFogDebugDraw(self.ordeal)
        level.ice_fog = self.ordeal
        level.layout_manager.visible_sprites.ice_fog_debug = self.debug

        weather = level.weather
        weather.set_climate("snowy_cold")
        weather.force_weather("snow", intensity=2, duration_s=60 * 60)
        weather.wind_direction = float(DEBUG_PIN_WIND_DIRECTION)
        weather.wind_intensity = float(DEBUG_PIN_WIND_INTENSITY)
        self._wind_dir = float(DEBUG_PIN_WIND_DIRECTION)
        self._wind_intensity = float(DEBUG_PIN_WIND_INTENSITY)

        # Ghost just outside the east rim — walks in and attacks.
        if self.GHOST:
            self.ghost = spawn_at(level, "ice_ghost", int(r + 40), 0)

        # Start tangled at center (whisper fires once, fog fills).
        self.region.tick(pygame.time.get_ticks())

    def tick(self, level, dt):
        from Settings import DEBUG_PIN_WIND_DIRECTION, DEBUG_PIN_WIND_INTENSITY

        weather = level.weather
        weather.wind_direction = getattr(self, "_wind_dir", DEBUG_PIN_WIND_DIRECTION)
        weather.wind_intensity = getattr(self, "_wind_intensity", DEBUG_PIN_WIND_INTENSITY)

        if self.region is None:
            return
        if RUNTIME.fast_mode:
            self._fast_script(level)
        self.seen = self.region.counts          # the level ticks the region (level.fog_regions)
        self.wraps = self.region.teleports
        if self.debug is not None:
            self.debug.last_chord = self.region.last_chord

        self.lines = [
            f"tangled={int(bool(self.ordeal.tangled))} wraps={self.wraps} r={int(self.ordeal.circle.r)}",
            f"snow={weather.weather_type}/{weather.weather_intensity} "
            f"wind={weather.wind_intensity:.1f}",
        ]

    def _fast_script(self, level):
        """Headless only: put him past the east rim once."""
        if self._fast_pushed:
            return
        self._fast_pushed = True
        hero = level.player
        c = self.ordeal.circle
        hero.hitbox.center = (int(c.cx + c.r + 40), int(c.cy))
        hero.velocity.update(0, 0)
        hero.direction.update(0, 0)
        hero.plant_sprite_on_hitbox()

    def decide(self, level):
        if RUNTIME.fast_mode:
            ok = self.wraps >= 1
            return ("pass" if ok else "fail"), f"wraps={self.wraps}"
        return "probe", f"wraps={self.wraps}"

    def teardown(self, level):
        level.layout_manager.visible_sprites.ice_fog_debug = None
        if getattr(level, "ice_fog", None) is self.ordeal:
            level.ice_fog = None
        if self.region is not None:
            self.region.close()
            level.fog_regions = self._level_regions
        weather = getattr(level, "weather", None)
        if weather is not None:
            weather.force_weather("clear", duration_s=1.0)
        self.region = None
        self.ordeal = None
        self.debug = None
        self.ghost = None


class IceFogEscape(IceFog):
    """The fog puzzle, right answer. The wind blows the way of the next right step (N, E, N in
    ordeal_puzzle.json). Window: he plays it. Headless: the script walks SCRIPT, one exit from the
    centre at a time. Named: --scenario ice_fog_escape."""

    NAME = "ice_fog_escape"
    WATCH = ("fog puzzle: walk out the way the wind blows, three times (N, E, N). the wind turns on a "
             "right step; a wrong one closes the white in. the last right step lets him out.")
    FAST_SECONDS = 3.0
    FIXTURE = "ordeal_puzzle.json"
    GHOST = False
    SCRIPT = ("N", "E", "N")
    _HEADINGS = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}

    def __init__(self):
        super().__init__()
        self._script_at = 0             # the next SCRIPT entry
        self._script_centred = False    # he was put at the centre for it
        self._last_exit_ms = None
        self._wraps_at_escape = None
        self._wraps_seen = 0
        self._white_at_jumps = None     # the least white-out seen on a frame after a wrap

    def _fast_script(self, level):
        """One walked exit per two cooldowns, so every exit counts: centre, then past the rim."""
        if self._script_at >= len(self.SCRIPT):
            return
        now = pygame.time.get_ticks()
        pace = 2 * self.region.config.cooldown_ms
        if self._last_exit_ms is not None and now - self._last_exit_ms < pace:
            return
        hero = level.player
        c = self.ordeal.circle
        dx, dy = self._HEADINGS[self.SCRIPT[self._script_at]]
        if not self._script_centred:
            hero.hitbox.center = (int(c.cx), int(c.cy))
            self._script_centred = True
        else:
            hero.hitbox.center = (int(c.cx + dx * (c.r + 40)), int(c.cy + dy * (c.r + 40)))
            self._script_centred = False
            self._script_at += 1
            self._last_exit_ms = now
        hero.velocity.update(0, 0)
        hero.direction.update(dx, dy)       # a walked exit, this way
        hero.plant_sprite_on_hitbox()

    def tick(self, level, dt):
        super().tick(level, dt)
        if self.ordeal is None:
            return
        if self.seen.get("escaped") and self._wraps_at_escape is None:
            self._wraps_at_escape = self.wraps
        if self.wraps != self._wraps_seen:
            self._wraps_seen = self.wraps
            white = self.region.whiteout
            self._white_at_jumps = white if self._white_at_jumps is None else min(self._white_at_jumps, white)
        steps = ",".join(self.ordeal.path.steps) or "-"
        self.lines.append(f"steps={steps} next={self.ordeal.next_step()} "
                          f"resets={self.seen.get('sequence_reset', 0)} escaped={self.seen.get('escaped', 0)}")

    def _facts(self, level):
        c = self.ordeal.circle
        hx, hy = level.player.hitbox.center
        return {
            "escaped": self.seen.get("escaped", 0),
            "resets": self.seen.get("sequence_reset", 0),
            "wraps": self.wraps,
            "wraps after escape": (self.wraps - self._wraps_at_escape) if self._wraps_at_escape is not None else None,
            "tangled": bool(self.ordeal.tangled),
            "outside": c.distance(hx, hy) > c.r,
            "white at jumps": self._white_at_jumps,
            "white now": round(self.region.whiteout, 2),
        }

    def decide(self, level):
        facts = self._facts(level)
        details = "; ".join(f"{k} {v}" for k, v in facts.items())
        if not RUNTIME.fast_mode:
            return "probe", details
        ok = (facts["escaped"] == 1 and facts["resets"] == 0 and facts["wraps"] == len(self.SCRIPT) - 1
              and facts["wraps after escape"] == 0 and not facts["tangled"] and facts["outside"]
              and facts["white at jumps"] == 1.0 and facts["white now"] == 0.0)
        return ("pass" if ok else "fail"), details


class IceFogWrong(IceFogEscape):
    """The fog puzzle, wrong answer: N is right, S is not (E was next). He stays trapped.
    Named: --scenario ice_fog_wrong."""

    NAME = "ice_fog_wrong"
    WATCH = "fog puzzle, wrong way: the white closes in, the wind goes back to the first way, he stays trapped."
    FAST_SECONDS = 2.5
    SCRIPT = ("N", "S")

    def decide(self, level):
        facts = self._facts(level)
        details = "; ".join(f"{k} {v}" for k, v in facts.items())
        if not RUNTIME.fast_mode:
            return "probe", details
        ok = (facts["resets"] >= 1 and facts["escaped"] == 0 and facts["wraps"] >= 1
              and facts["tangled"] and not facts["outside"] and facts["white at jumps"] == 1.0)
        return ("pass" if ok else "fail"), details


class IceFogGhosts(IceFog):
    """The fog's own ghosts and an enemy outside it. Two ice ghosts belong to the fog: they spawn inside
    when he is trapped and are held inside the ring. One ice ghost stands outside the ring: while he is
    trapped it has lost track of him. Named: --scenario ice_fog_ghosts."""

    NAME = "ice_fog_ghosts"
    WATCH = ("two fog ghosts come at him and stay inside the yellow ring; the ghost outside the ring "
             "stands, it has lost him")
    SECONDS = 60.0
    FAST_SECONDS = 5.0
    CONFIG_CHANGES = {"ghosts": [{"type": "ice_ghost", "count": 2}]}
    GHOST = False

    def __init__(self):
        super().__init__()
        self.outsider = None
        self.ghost_far = 0.0            # the farthest a fog ghost was from the centre, px
        self.ghost_chased = False       # a fog ghost had him as its target
        self.outsider_chased = False    # the outsider had him as its target

    def setup(self, level):
        super().setup(level)
        r = self.ordeal.circle.r
        self.outsider = spawn_at(level, "ice_ghost", int(r + 150), 0)

    def _fast_script(self, level):
        return                          # he stands at the centre, trapped

    def tick(self, level, dt):
        super().tick(level, dt)
        if self.region is None:
            return
        hero = level.player
        circle = self.ordeal.circle
        for ghost in self.region.ghosts:
            self.ghost_far = max(self.ghost_far, circle.distance(*ghost.hitbox.center))
            if getattr(ghost, "_aggro_target_cache", None) is hero:
                self.ghost_chased = True
        if self.outsider is not None and getattr(self.outsider, "_aggro_target_cache", None) is hero:
            self.outsider_chased = True
        self.lines.append(f"fog ghosts {len(self.region.ghosts)} farthest {self.ghost_far:.0f} of r {circle.r:.0f}  "
                          f"ghost chased him {self.ghost_chased}  outsider chased him {self.outsider_chased}")

    def decide(self, level):
        circle = self.ordeal.circle
        outsider_out = self.outsider is not None and not circle.is_inside(*self.outsider.hitbox.center)
        details = (f"fog ghosts {len(self.region.ghosts)}; farthest {self.ghost_far:.0f} of r {circle.r:.0f}; "
                   f"a ghost chased him {self.ghost_chased}; outsider chased him {self.outsider_chased}; "
                   f"outsider still outside {outsider_out}; trapped {self.ordeal.tangled}")
        if not RUNTIME.fast_mode:
            return "probe", details
        ok = (len(self.region.ghosts) == 2 and self.ghost_far < circle.r and self.ghost_chased
              and not self.outsider_chased and outsider_out and self.ordeal.tangled)
        return ("pass" if ok else "fail"), details


class MeshWounds(Scene):
    """Wounds on the mesh hero (docs/PLAN_mesh_pose_step3.md): in full plate with the sword he walks down; the
    arm that holds the sword breaks (it hangs, no swing), then each leg (locked, slower), and the breaks bleed.
    The limbs are named by role; the pose he is drawn and hit with carries them."""

    NAME = "mesh_wounds"
    WATCH = ("full plate and sword, walking down: the sword arm hangs with the sword (no swing), one leg locks "
             "and he slows, then the other, slower again")
    SECONDS = 9.0
    FAST_SECONDS = 4.0
    SWORD, PIECE = "barb_weapons_sword", "weapons/sword"

    def setup(self, level):
        import wounds
        wear(level, FULL_PLATE + (self.SWORD,))
        hero = level.player
        hero.wounds.heal_all()
        self.recovery = hero.health_recovery
        hero.health_recovery = lambda: None          # regen is 1 hp a frame: it would hide the bleed
        hero.health = hero.stats["health"]
        self.start_health = hero.health
        self.limb_hp = wounds.LIMB_HP
        self.seen = {}
        level.input_manager.current_key_states[pygame.K_DOWN] = True

    def tick(self, level, dt):
        hero = level.player
        hurt = hero.wounds
        limit = self.FAST_SECONDS if RUNTIME.fast_mode else self.SECONDS
        now = pygame.time.get_ticks()
        arm = hero.weapon_arm()
        if self.t >= limit * 0.08 and "arm" not in self.seen:
            hurt.hit(arm, self.limb_hp, now)
            swung = hero.action_controller.try_use_slot(hero, "weapon")
            self.seen["arm"] = (arm, hurt.can_swing(arm), bool(swung), hurt.speed_factor())
        if self.t >= limit * 0.35 and "one" not in self.seen:
            hurt.hit("leg_r", self.limb_hp, now)
            self.seen["one"] = hurt.speed_factor()
        if self.t >= limit * 0.65 and "two" not in self.seen:
            hurt.hit("leg_l", self.limb_hp, now)
            self.seen["two"] = hurt.speed_factor()
        self.lines = [f"broken {' '.join(sorted(hurt.broken)) or 'none'}   weapon arm {arm}",
                      f"speed x{hurt.speed_factor():.2f}   swing {'yes' if hurt.can_swing(arm) else 'no'}"
                      f"   health {hero.health:.0f}"]

    def decide(self, level):
        hero = level.player
        skin = getattr(hero, "mesh_skin", None)
        if skin is None:
            return "fail", "no mesh hero"
        key = skin.pose().key
        lost = self.start_health - hero.health
        arm = self.seen.get("arm")
        ok = (arm == ("arm_r", False, False, 1.0) and self.seen.get("one") == 0.6 and self.seen.get("two") == 0.35
              and key[2] == self.PIECE and key[3] == ("arm_r", "leg_r", "leg_l") and lost > 0)
        return ("pass" if ok else "fail"), (
            f"arm (which, can swing, swung, speed) {arm}, one leg x{self.seen.get('one')}, two x{self.seen.get('two')}, "
            f"pose holds {key[2]} with broken {key[3]}, health lost {lost:.0f}")

    def teardown(self, level):
        hero = level.player
        hero.health_recovery = self.recovery
        hero.wounds.heal_all()
        level.input_manager.current_key_states[pygame.K_DOWN] = False


SCENARIOS = (KnockbackMass, ArrowsStop, PlateShove, ArrowsWhereDrawn, PointsVsCapsules, PlateStops,
             Haste, Fire, Ice, IceNaked, Desert, Lava, Holy, Venom, StuckArrows, SwordSwing, MeshWounds)
class PrintsMaterials(Scene):
    """Footprints: one walk over strips of deep sand, sand, hard sand and stone (test_ground.material_strips).
    Only thickness differs between the sands, so print depth must follow it."""

    NAME = "prints_materials"
    WATCH = "he walks right over deep sand, sand, hard sand, then stone: prints get shallower, none on stone"
    SECONDS = 14.0
    FAST_SECONDS = 14.0
    GRASS = False

    def setup(self, level):
        self.error = ""
        self.text = ""
        self.done = False
        cfg = surfaces.config()
        self.tg, self.tests = cfg["test_ground"], cfg["tests"]
        try:
            rect = lay_test_ground(level)
        except FileNotFoundError as missing:
            self.error = f"art missing: {missing}"
            return
        hero = level.player
        self.ax, self.ay = hero.hitbox.midbottom
        surfaces.clear_surfaces()
        surfaces.set_surface(rect, self.tg["material"])
        for name, x0, x1 in self.tg["material_strips"]:
            surfaces.set_surface((self.ax + x0, rect.top, x1 - x0, rect.height), name)
        hero.hitbox.midbottom = (self.ax + self.tg["strips_walk"][0], self.ay)
        hero.plant_sprite_on_hitbox()
        surfaces.enabled = True

    def tick(self, level, dt):
        import footprints

        keys = level.input_manager.current_key_states
        if self.error:
            self.lines = [self.error]
            return
        dx = level.player.hitbox.midbottom[0] - self.ax
        keys[pygame.K_RIGHT] = not self.done and dx < self.tg["strips_walk"][1]
        if not self.done and not keys[pygame.K_RIGHT]:
            self.done = True
            self.text = self._measure(footprints.read_model())
        self.lines = [f"dx {dx:.0f}"] + ([self.text] if self.text else [])

    def _measure(self, got):
        import numpy as np

        if got is None:
            self.error = "no model (CPU backend: run windowed)"
            return self.error
        arr, texel = got
        n = arr.shape[0]
        tol = self.tests["follow_tol_px"]
        ys = np.arange(int((self.ay - tol) // texel), int((self.ay + tol) // texel)) % n
        self.depths = {}
        for name, x0, x1 in self.tg["material_strips"]:
            # skip the first and last step's worth so a print never straddles two strips
            xs = np.arange(int((self.ax + x0 + tol) // texel), int((self.ax + x1 - tol) // texel)) % n
            self.depths[name] = float(arr[np.ix_(ys, xs)].max())
        return "max depth px: " + ", ".join(f"{k} {v:.2f}" for k, v in self.depths.items())

    def decide(self, level):
        level.input_manager.current_key_states[pygame.K_RIGHT] = False
        if self.error:
            return "fail", self.error
        if not self.done:
            return "fail", "walk did not finish"
        d = self.depths
        ok = d["deep_sand"] > d["sand"] > d["hard_sand"] > 0 and d["stone"] == 0
        return ("pass" if ok else "fail"), self.text

    def teardown(self, level):
        level.input_manager.current_key_states[pygame.K_RIGHT] = False
        clear_test_ground(level)


class PrintsMoves(Scene):
    """Footprints step 3: sub-steps, airborne, sprites, teleport. Four rows on the sand (dx, dy from the
    hero's start anchor); every move between rows is over teleport_px so it leaves nothing."""

    NAME = "prints_moves"
    WATCH = ("top row: a shove slides him (one groove); middle: a teleport (nothing between); bottom: a "
             "leap (nothing along the arc); top right: a sprite monster walks (alternating prints)")
    SECONDS = 16.0
    FAST_SECONDS = 16.0
    GRASS = False
    X0 = -550                                   # every row starts here (sand; stone is at +150)
    ROWS = {"slide": -250, "teleport": 0, "leap": 250}
    MONSTER = ("raccoon", -250, 120, -250)       # name, x from, x to, row
    TELEPORT_DX = 250
    MONSTER_PX_S = 60.0
    LEAP_CHARGE = 0.25

    def setup(self, level):
        self.error, self.notes, self.checks = "", [], {}
        self.cfg = surfaces.config()
        self.tests = self.cfg["tests"]
        try:
            lay_test_ground(level)
        except FileNotFoundError as missing:
            self.error = f"art missing: {missing}"
            return
        self.ax, self.ay = level.player.hitbox.midbottom
        self.phase, self.t0 = "slide", None
        self.monster = None
        self._put(level, self.X0, self.ROWS["slide"])
        surfaces.enabled = True

    def _put(self, level, dx, dy):
        hero = level.player
        hero.hitbox.midbottom = (int(self.ax + dx), int(self.ay + dy))
        hero.plant_sprite_on_hitbox()
        hero.velocity.update(0, 0)

    def _feet_x(self, level):
        from Support import mesh_feet_world

        return mesh_feet_world(level.player)[0]

    def tick(self, level, dt):
        if self.error:
            self.lines = [self.error]
            return
        if self.t0 is None:
            self.t0 = self.t
        since = self.t - self.t0
        hero = level.player
        if self.phase == "slide":
            if since >= 0.4 and "reach" not in self.checks:
                # how far his standing soles reach left and right of his feet point (world px)
                import numpy as np

                import footprints

                arr, (ox, _), texel = footprints.read_contact()
                cols = np.nonzero(arr.max(axis=0) > 0)[0]
                fx = self._feet_x(level)
                self.checks["reach"] = ((ox + cols.min() * texel - fx, ox + (cols.max() + 1) * texel - fx)
                                        if cols.size else (0, 0))
            elif since >= 0.5 and "slide_from" not in self.checks:
                self.checks["slide_from"] = self._feet_x(level)
                level.interaction_resolver.apply(InteractionContext(
                    kind="impulse", source_kind="test_suite", source_team="enemy_1", target=hero,
                    impulse_x=64.0, impulse_y=0.0, attack_def=attack("demon_claw")))
            elif since >= 2.0:
                self.checks["slide_to"] = self._feet_x(level)
                self._put(level, self.X0, self.ROWS["teleport"])
                self.phase, self.t0 = "teleport", self.t
        elif self.phase == "teleport":
            if since >= 0.5 and "tele_from" not in self.checks:
                self.checks["tele_from"] = self._feet_x(level)
                self._put(level, self.X0 + self.TELEPORT_DX, self.ROWS["teleport"])
                self.checks["tele_to"] = self._feet_x(level)
            elif since >= 1.0:
                self._put(level, self.X0, self.ROWS["leap"])
                self.phase, self.t0 = "leap", self.t
        elif self.phase == "leap":
            leap = hero.action_controller.evasion_abilities.get("leap_slam")
            if leap is None:
                self.error = "the hero has no leap_slam"
                return
            if since >= 0.5 and "leap_from" not in self.checks:
                self.checks["leap_from"] = self._feet_x(level)
                leap._launch(hero, hero.action_controller._context(), "right", self.LEAP_CHARGE)
                self.checks["airborne_seen"] = False
            elif "leap_from" in self.checks and "leap_to" not in self.checks:
                self.checks["airborne_seen"] |= hero.airborne
                if getattr(hero, "_leap_runtime", None) is None:
                    self.checks["leap_to"] = self._feet_x(level)
                    self.t_land = self.t
            elif "leap_to" in self.checks and self.t - self.t_land >= 0.5:
                name, x0, _, row = self.MONSTER
                self.monster = spawn_at(level, name, x0 - (hero.hitbox.midbottom[0] - self.ax),
                                        self.ay + row - hero.hitbox.midbottom[1])
                self.phase, self.t0 = "monster", self.t
        elif self.phase == "monster":
            name, x0, x1, row = self.MONSTER
            x = min(x1, x0 + self.MONSTER_PX_S * since)
            self.monster.hitbox.midbottom = (int(self.ax + x), int(self.ay + row))
            self.monster.plant_sprite_on_hitbox()
            if x >= x1 and "done" not in self.checks:
                self.checks["done"] = True
                self._measure(level)
        self.lines = [f"phase {self.phase}"] + self.notes

    def _band(self, arr, texel, row, wx0, wx1):
        """Model columns' max over the row's band (world x from wx0 to wx1)."""
        import numpy as np

        n = arr.shape[0]
        tol = self.tests["follow_tol_px"]
        y = self.ay + row
        ys = np.arange(int((y - tol) // texel), int((y + tol) // texel)) % n
        xs = np.arange(int(wx0 // texel), int(wx1 // texel)) % n
        return arr[np.ix_(ys, xs)]

    def _measure(self, level):
        import numpy as np

        import footprints

        got = footprints.read_model()
        if got is None:
            self.error = "no model (CPU backend: run windowed)"
            return
        arr, texel = got
        thr = self.tests["none_below"] * self.cfg["materials"]["sand"]["thickness_px"]
        foot = self.cfg["sprite"]["foot_len"] * level.player.mesh_skin.height_px
        c = self.checks
        # slide: from the start to where his final stance begins (the gap between two standing feet is
        # not a gap in the groove), no run of empty columns over groove_gap_texels
        cols = self._band(arr, texel, self.ROWS["slide"], c["slide_from"],
                          c["slide_to"] + c["reach"][0]).max(axis=0) > thr
        gap, run = 0, 0
        for on in cols:
            run = 0 if on else run + 1
            gap = max(gap, run)
        slide_ok = c["slide_to"] - c["slide_from"] > self.cfg["substep_above_px"] and gap <= self.tests["groove_gap_texels"]
        self.notes.append(f"stance reach {c['reach'][0]:.0f}..{c['reach'][1]:.0f} px; slide {c['slide_to'] - c['slide_from']} px, longest gap {gap} texels")
        # teleport: nothing between the two spots (a foot length off each)
        lo, hi = c["reach"]                   # standing soles, from the feet point
        between = self._band(arr, texel, self.ROWS["teleport"], c["tele_from"] + hi + texel, c["tele_to"] + lo - texel)
        tele_ok = between.size > 0 and float(between.max()) <= thr
        self.notes.append(f"teleport {c['tele_to'] - c['tele_from']} px, between max {float(between.max()):.2f}")
        # leap: nothing along the arc beyond leap_exclusion_foot_lengths of take-off and landing
        ex = self.tests["leap_exclusion_foot_lengths"] * foot
        arc = self._band(arr, texel, self.ROWS["leap"], c["leap_from"] + hi + ex, c["leap_to"] + lo - ex)
        leap_ok = arc.size > 0 and float(arc.max()) <= thr and c["airborne_seen"]
        self.notes.append(f"leap {c['leap_to'] - c['leap_from']} px, arc max "
                          f"{float(arc.max()) if arc.size else -1:.2f}, airborne seen {c['airborne_seen']}")
        # sprite monster: alternating prints, spacing stride x body height
        name, x0, x1, row = self.MONSTER
        band = self._band(arr, texel, row, self.ax + x0, self.ax + x1)
        blobs = _blobs(band > thr, 1, centres=True)
        xs = sorted((cc * texel, r) for _, r, cc in blobs)
        gaps = np.diff([x for x, _ in xs]) if len(xs) > 1 else np.array([])
        stride = self.cfg["sprite"]["stride"] * self.monster.image.get_bounding_rect().height
        sides = [r for _, r in xs]
        alternate = len(sides) > 2 and all((a - b) * (b - c2) < 0 for a, b, c2 in zip(sides, sides[1:], sides[2:]))
        med = float(np.median(gaps)) if gaps.size else 0.0
        sprite_ok = len(xs) >= 3 and abs(med - stride) <= self.tests["spacing_tol"] * stride and alternate
        self.notes.append(f"{name} prints {len(xs)}, median gap {med:.1f} vs stride {stride:.1f}, alternate {alternate}")
        self.ok = {"slide": slide_ok, "teleport": tele_ok, "leap": leap_ok, "sprite": sprite_ok}
        dump = os.environ.get("PRCH_PRINTS_DUMP")
        if dump:                                       # each row's band from X0 - 100 to +150 (stone), for looking
            os.makedirs(dump, exist_ok=True)
            for key, row in list(self.ROWS.items()) + [("monster", row)]:
                np.save(os.path.join(dump, f"moves_{key}.npy"),
                        self._band(arr, texel, row, self.ax + self.X0 - 100, self.ax + 150))
            np.save(os.path.join(dump, "moves_checks.npy"),
                    np.array([self.ax, self.ay, texel, self.X0 - 100] + [float(c.get(k, 0)) for k in (
                        "slide_from", "slide_to", "tele_from", "tele_to", "leap_from", "leap_to")]))

    def decide(self, level):
        if self.error:
            return "fail", self.error
        if "done" not in self.checks:
            return "fail", f"never finished (phase {self.phase})"
        bad = [k for k, v in self.ok.items() if not v]
        return ("fail" if bad else "pass"), ("failed: " + ", ".join(bad) + "; " if bad else "") + "; ".join(self.notes)

    def teardown(self, level):
        remove_enemies(level)
        clear_test_ground(level)


class PrintsLand(Scene):
    """Footprints addendum: a leap slam's landing leaves a crater with a raised ring of sand; none on stone.
    Two leaps from the hero's start anchor: a full-charge one onto sand (over the stone strip), a short one
    onto the stone strip."""

    NAME = "prints_land"
    WATCH = "top: a full leap lands on sand (a crater, a lit ring of sand around it); bottom: a leap onto stone (nothing)"
    SECONDS = 12.0
    FAST_SECONDS = 12.0
    GRASS = False
    LEAPS = (("sand", -560, -150, 1.0), ("stone", -100, 150, 0.3))   # name, dx, row, charge

    def setup(self, level):
        self.error, self.notes, self.res = "", [], {}
        self.cfg = surfaces.config()
        self.tests = self.cfg["tests"]
        try:
            lay_test_ground(level)
        except FileNotFoundError as missing:
            self.error = f"art missing: {missing}"
            return
        self.ax, self.ay = level.player.hitbox.midbottom
        self.i, self.step, self.t0 = 0, "place", self.t
        surfaces.enabled = True

    def _put(self, level, dx, dy):
        hero = level.player
        hero.hitbox.midbottom = (int(self.ax + dx), int(self.ay + dy))
        hero.plant_sprite_on_hitbox()
        hero.velocity.update(0, 0)

    def tick(self, level, dt):
        import footprints
        from Support import mesh_feet_world

        if self.error or self.i >= len(self.LEAPS):
            self.lines = [self.error] if self.error else self.notes
            return
        hero = level.player
        name, dx, row, charge = self.LEAPS[self.i]
        since = self.t - self.t0
        leap = hero.action_controller.evasion_abilities.get("leap_slam")
        if leap is None:
            self.error = "the hero has no leap_slam"
            return
        if self.step == "place":
            self._put(level, dx, row)
            self.step, self.t0 = "stand", self.t
        elif self.step == "stand" and since >= 0.5:
            self.take_off = mesh_feet_world(hero)
            leap._launch(hero, hero.action_controller._context(), "right", charge)
            self.step, self.t0 = "air", self.t
        elif self.step == "air" and getattr(hero, "_leap_runtime", None) is None:
            self.land = mesh_feet_world(hero)
            self.step, self.t0 = "settle", self.t
        elif self.step == "settle" and since >= 0.5:
            c = leap.config
            blast = c["min_impact_radius"] + (c["max_impact_radius"] - c["min_impact_radius"]) * charge
            self.radius = blast * self.cfg["crater"]["radius_frac"]
            reach = self.radius * (1 + self.cfg["crater"]["ring_width_frac"]) + 3 * self.cfg["rim_blur_px"]
            group = level.layout_manager.visible_sprites
            x0, y0 = self.land[0] - reach - group.offset.x, self.land[1] - reach - group.offset.y
            win_w, win_h = group.backend.get_size()
            self.capture_rect = pygame.Rect(int(x0), int(y0), int(2 * reach), int(2 * reach)).clip((0, 0, win_w, win_h))
            footprints.capture_request = tuple(self.capture_rect)
            self.step = "capture"
        elif self.step == "capture" and footprints.capture_result is not None:
            self._measure(name, charge, footprints.capture_result)
            footprints.capture_result = None
            self.i += 1
            self.step, self.t0 = "place", self.t
        self.lines = [f"leap {self.i + 1}/{len(self.LEAPS)} {name}: {self.step}"] + self.notes

    def _measure(self, name, charge, capture):
        import numpy as np

        import footprints

        dent, texel = footprints.read_model()
        ring, _ = footprints.read_model(ring=True)
        n = dent.shape[0]
        before, after, (offx, offy) = capture
        r = self.capture_rect
        sx, sy = np.arange(r.width) + r.x, np.arange(r.height) + r.y
        wx, wy = sx + offx, sy + offy
        d = dent[np.ix_((wy // texel).astype(int) % n, (wx // texel).astype(int) % n)]
        g = ring[np.ix_((wy // texel).astype(int) % n, (wx // texel).astype(int) % n)]
        # ground distance of each pixel from the landing, in crater radii
        sin_elev = surfaces.sin_elev()
        gr = np.hypot((wx - self.land[0])[None, :], ((wy - self.land[1]) / sin_elev)[:, None]) / self.radius
        lum_b = before[..., :3].astype(np.int32).sum(axis=2)
        lum_a = after[..., :3].astype(np.int32).sum(axis=2)
        diff = np.abs(after[..., :3].astype(np.int32) - before[..., :3].astype(np.int32)).max(axis=2)
        w = self.cfg["crater"]["ring_width_frac"]
        # past the ring plus the overlay's rim reach (screen px, so / sin elev in ground y)
        far = gr > 1 + w + (self.cfg["rim_blur_px"] + 2 * texel) / sin_elev / self.radius
        res = {"crater max": float(d[gr < 1].max()) if (gr < 1).any() else 0.0,
               "ring max": float(g.max()), "far diff": int(diff[far].max()) if far.any() else -1}
        # along the arc: the row between take-off (plus his standing reach, a crater radius) and the crater ring
        tol = self.tests["follow_tol_px"]
        ys = np.arange(int((self.land[1] - tol) // texel), int((self.land[1] + tol) // texel)) % n
        xs = np.arange(int((self.take_off[0] + 30) // texel),
                       int((self.land[0] - self.radius * (1 + w) - 30) // texel)) % n
        arc = dent[np.ix_(ys, xs)]
        res["arc max"] = float(arc.max()) if arc.size else -1.0
        if name == "stone":
            ok = res["crater max"] == 0.0 and res["ring max"] == 0.0 and res["far diff"] == 0
        else:
            th = self.cfg["materials"]["sand"]["thickness_px"]
            deep = d > 0.5 * res["crater max"]
            up = (g > 0.5 * res["ring max"]) & (d == 0)
            res["crater lum"] = (float(lum_b[deep].mean()), float(lum_a[deep].mean())) if deep.any() else (0, 0)
            # a bump: its side toward the light gets brighter, the far side darker
            res["ring lit px"] = int((lum_a[up] > lum_b[up]).sum())
            res["ring shaded px"] = int((lum_a[up] < lum_b[up]).sum())
            ok = (res["crater max"] >= 0.9 * th * charge
                  and res["ring max"] > 0 and res["crater lum"][1] < res["crater lum"][0]
                  and res["ring lit px"] > 0 and res["ring shaded px"] > 0 and res["far diff"] == 0
                  and res["arc max"] <= self.tests["none_below"] * th)
        self.res[name] = ok
        self.notes.append(f"{name}: " + ", ".join(
            f"{k} {v:.2f}" if isinstance(v, float) else
            (f"{k} {v[0]:.0f}->{v[1]:.0f}" if isinstance(v, tuple) else f"{k} {v}") for k, v in res.items()))
        dump = os.environ.get("PRCH_PRINTS_DUMP")
        if dump:
            os.makedirs(dump, exist_ok=True)
            pair = np.concatenate([before[..., :3], after[..., :3]], axis=1)
            pygame.image.save(pygame.surfarray.make_surface(np.repeat(np.repeat(pair, 3, 0), 3, 1).swapaxes(0, 1)),
                              os.path.join(dump, f"land_{name}.png"))

    def decide(self, level):
        if self.error:
            return "fail", self.error
        if len(self.res) < len(self.LEAPS):
            return "fail", f"only {len(self.res)} leaps measured; " + "; ".join(self.notes)
        bad = [k for k, v in self.res.items() if not v]
        return ("fail" if bad else "pass"), ("failed: " + ", ".join(bad) + "; " if bad else "") + "; ".join(self.notes)

    def teardown(self, level):
        clear_test_ground(level)


class SnowClasses(Scene):
    """Deep snow step 0: the snow cut and its ground classes (snow, deep snow, cliff, water). T: tint on/off.
    Douglas judges the look; the numbers say how the rule split the cut."""

    NAME = "snow_classes"
    WATCH = ("the snow level piece; T shows the classes: green deep snow, yellow snow, purple cliff, red water. "
             "He stands on a floe")
    SECONDS = 4.0
    FAST_SECONDS = 4.0
    GRASS = False
    TINT = {1: (240, 200, 60), 2: (60, 220, 90), 3: (160, 90, 230), 4: (230, 60, 60)}
    TINT_ALPHA = 110

    def setup(self, level):
        import numpy as np

        import footprints
        import test_ground

        self.error, self.text = "", ""
        try:
            self.rect, self.classes, self.cell = lay_snow_ground(level)
        except FileNotFoundError as missing:
            self.error = f"art missing: {missing}"
            return
        cls = self.classes
        rgba = np.zeros(cls.shape + (4,), np.uint8)
        for k, col in self.TINT.items():
            rgba[cls == k] = col + (self.TINT_ALPHA,)
        big = np.repeat(np.repeat(rgba, self.cell, 0), self.cell, 1)
        surf = pygame.Surface((big.shape[1], big.shape[0]), pygame.SRCALPHA)
        pygame.surfarray.pixels3d(surf)[:] = big[..., :3].swapaxes(0, 1)
        pygame.surfarray.pixels_alpha(surf)[:] = big[..., 3].swapaxes(0, 1)
        self.tint = (surf, self.rect.topleft)
        footprints.debug_layer = self.tint
        # stand him on the largest deep-snow patch
        from scipy import ndimage as nd

        lab, n = nd.label(cls == 2)
        if n:
            sizes = nd.sum(cls == 2, lab, range(1, n + 1))
            r, c = nd.center_of_mass(lab == 1 + int(np.argmax(sizes)))
            hero = level.player
            hero.hitbox.midbottom = (int(self.rect.left + (c + 0.5) * self.cell),
                                     int(self.rect.top + (r + 0.5) * self.cell))
            hero.plant_sprite_on_hitbox()
        surfaces.enabled = True
        names = ("none",) + test_ground.SNOW_CLASSES
        shares = {names[k]: float((cls == k).mean()) for k in range(1, 5)}
        smallest = {}
        for k in range(1, 5):
            lab, n = nd.label(cls == k)
            smallest[names[k]] = int(nd.sum(cls == k, lab, range(1, n + 1)).min()) if n else 0
        _, water_regions = nd.label(cls == 4)
        self.numbers = {"shares": shares, "smallest patch (cells)": smallest, "water regions": water_regions}
        self.text = ("shares " + ", ".join(f"{k} {100 * v:.0f}%" for k, v in shares.items())
                     + f"; water regions {water_regions}; smallest patch (cells) "
                     + ", ".join(f"{k} {v}" for k, v in smallest.items()))
        dump = os.environ.get("PRCH_PRINTS_DUMP")
        if dump:
            os.makedirs(dump, exist_ok=True)
            pygame.image.save(surf, os.path.join(dump, "snow_classes_tint.png"))

    def tick(self, level, dt):
        if self.error:
            self.lines = [self.error]
            return
        self.on_hold(level, dt)
        self.lines = ["T: classes on/off (green deep snow, yellow snow, purple cliff, red water)", self.text]

    def on_hold(self, level, dt):
        import footprints

        if not self.error and pressed_once(level, pygame.K_t):
            footprints.debug_layer = None if footprints.debug_layer else self.tint

    def decide(self, level):
        if self.error:
            return "fail", self.error
        # every class present; the rule's own floor (min_region_cells) holds after the majority pass

        floor = surfaces.config()["classes"]["min_region_cells"]
        ok = all(v > 0 for v in self.numbers["shares"].values())
        small = [k for k, v in self.numbers["smallest patch (cells)"].items() if 0 < v < floor]
        return ("pass" if ok and not small else "fail"), self.text + (f"; under {floor} cells: {small}" if small else "")

    def teardown(self, level):
        clear_test_ground(level)


class SnowSink(Scene):
    """Deep snow step 1: sinking. He stands on deep snow, snow and water in turn (teleports); each time the
    screen is read just before and just after the bodies in one frame, so the difference is him (shadows are
    drawn before). His drawn top and bottom rows are measured against his hit shape (swing_shape, which
    follows the sink), taken in the tick that asks: the level draws before it updates, so that is the pose
    drawn. Their offsets on snow and deep snow must match stone's (no sink: laid over the middle of the water,
    which is deep since PLAN_swimming.md): the top within 1 px, the bottom within 2 (sunk, picture and hit shape
    are cut at the same snow line; with no sink the bottom is his sole, where the hit shape hangs 1-2 px below
    the picture, by idle frame). Then he walks the deep snow for a look. R: trench option on/off."""

    NAME = "snow_sink"
    WATCH = ("he stands on deep snow (shins under the snow, a band above the cut), snow (ankles), stone laid on "
             "the water (no change); then walks deep snow. R: trench on/off")
    SECONDS = 16.0
    FAST_SECONDS = 6.0
    GRASS = False
    SPOTS = (("deep_snow", 2), ("snow", 1), ("stone", 4))    # stone: laid over the middle of the water (no sink)

    def setup(self, level):
        import numpy as np
        from scipy import ndimage as nd


        self.error, self.results, self.text = "", {}, ""
        self.trench_saved = surfaces.config()["sink_trench"]
        try:
            self.rect, cls, cell = lay_snow_ground(level)
        except FileNotFoundError as missing:
            self.error = f"art missing: {missing}"
            return
        clear = clear_of_sprites(level, self.rect, cls.shape, cell)
        self.points = {}
        for name, k in self.SPOTS:                    # the cell deepest inside its class
            dist = nd.distance_transform_edt((cls == k) & clear)
            r, c = np.unravel_index(int(np.argmax(dist)), dist.shape)
            self.points[name] = (int(self.rect.left + (c + 0.5) * cell), int(self.rect.top + (r + 0.5) * cell),
                                 float(dist[r, c] * cell))
        x, y, _ = self.points["stone"]
        surfaces.set_surface((x - 100, y - 100, 200, 200), "stone")
        self.queue = [name for name, _ in self.SPOTS]
        self.phase = "move"
        surfaces.enabled = True

    def _spot(self, level, name):
        hero = level.player
        x, y, _ = self.points[name]
        hero.hitbox.midbottom = (x, y)
        hero.plant_sprite_on_hitbox()
        hero.velocity.update(0, 0)
        hero.direction.update(0, 0)

    def tick(self, level, dt):
        import footprints

        if self.error:
            self.lines = [self.error]
            return
        group = level.layout_manager.visible_sprites
        if not getattr(group.backend, "supports_prints", False):
            self.error = "no GPU print support (CPU backend: run windowed)"
            return
        self.on_hold(level, dt)
        hero = level.player
        keys = level.input_manager.current_key_states
        if self.phase == "move":
            if self.queue:
                self.name = self.queue.pop(0)
                self._spot(level, self.name)
                self.phase = "settle"
            else:
                self._spot(level, "deep_snow")
                self.walk_from, self.phase = hero.hitbox.midbottom[0], "walk"
        elif self.phase == "settle":
            if abs(sinking.sink_px(hero) - sinking.goal(hero)) < 1e-6 and hero.mesh_skin is not None:
                box = hero.hit_rect or hero.rect
                win_w, win_h = group.backend.get_size()
                rect = box.inflate(16, 16).move(-group.offset.x, -group.offset.y).clip((0, 0, win_w, win_h))
                self.capture_rect = rect
                import mesh_points
                from Support import mesh_ground_feet

                skin = hero.mesh_skin                 # his top unsunk: the same frame's outline at the ground feet
                cloud = mesh_points.worn_cloud(skin.skin.pack, [(n, p.pack) for n, p in skin.pieces.items()])
                whole = cloud.outline(skin.pose(), skin.yaw_deg(), hero._mesh_scale(skin))
                top0 = int(mesh_ground_feet(hero)[1]) + whole.dy + min(r.top for r in whole.mask.get_bounding_rects())
                self.state = (sinking.sink_px(hero), sinking.goal(hero), hero.swing_shape(),   # what this frame draws
                              mesh_ground_feet(hero)[1], skin.skin.frame_index, top0)
                footprints.capture_bodies_request = tuple(rect)
                self.phase = "capture"
        elif self.phase == "capture" and footprints.capture_bodies_result is not None:
            bare, drawn, offset = footprints.capture_bodies_result
            footprints.capture_bodies_result = None
            self.results[self.name] = self._measure((drawn, offset), (bare, offset))
            if not self.queue:
                self.text = self._summary()
            self.phase = "move"
        elif self.phase == "walk":
            x = hero.hitbox.midbottom[0]
            keys[pygame.K_RIGHT] = x - self.walk_from < self.points["deep_snow"][2]
        self.lines = [f"{self.phase} {getattr(self, 'name', '')}  sink {sinking.sink_px(hero):.1f} px  "
                      f"trench {'on' if surfaces.config()['sink_trench'] else 'off'} (R)", self.text]

    def on_hold(self, level, dt):
        if not self.error and pressed_once(level, pygame.K_r):
            cfg = surfaces.config()
            cfg["sink_trench"] = not cfg["sink_trench"]

    def _measure(self, drawn, bare):
        """Top / bottom rows of what was drawn of him minus his hit shape's, in px; and how much of each lies
        outside the other."""
        import numpy as np

        (a, (ox, oy)), (b, _) = drawn, bare
        sink, goal, shape, feet_y, frame, top0 = self.state
        him = np.any(a[..., :3] != b[..., :3], axis=2)
        rows, cols = np.nonzero(him)
        if not len(rows):
            return {"sink": sink, "goal": goal, "error": "nothing drawn"}
        # world px of each drawn pixel
        wy = rows + self.capture_rect.y + oy
        wx = cols + self.capture_rect.x + ox
        hit = np.zeros((shape.rect.h, shape.rect.w), bool)
        hy, hx = np.nonzero(pygame.surfarray.array2d(shape.mask.to_surface(setcolor=(255, 255, 255, 255),
                                                                           unsetcolor=(0, 0, 0, 0))).T)
        hit[hy, hx] = True
        iy, ix = (wy - shape.rect.y).astype(int), (wx - shape.rect.x).astype(int)
        inside = (iy >= 0) & (iy < hit.shape[0]) & (ix >= 0) & (ix < hit.shape[1])
        on_hit = np.zeros(len(wy), bool)
        on_hit[inside] = hit[iy[inside], ix[inside]]
        hit_rows = np.nonzero(hit.any(axis=1))[0] + shape.rect.y
        dump = os.environ.get("PRCH_PRINTS_DUMP")
        if dump:                                      # drawn, bare, and him (white) over his hit shape (blue)
            os.makedirs(dump, exist_ok=True)
            view = np.zeros(a.shape[:2] + (3,), np.uint8)
            sy = np.arange(a.shape[0])[:, None] + int(self.capture_rect.y + oy) - shape.rect.y
            sx = np.arange(a.shape[1])[None, :] + int(self.capture_rect.x + ox) - shape.rect.x
            ok = (sy >= 0) & (sy < hit.shape[0]) & (sx >= 0) & (sx < hit.shape[1])
            view[..., 2] = np.where(ok, hit[np.clip(sy, 0, hit.shape[0] - 1), np.clip(sx, 0, hit.shape[1] - 1)], 0) * 160
            view[him] = (255, 255, 255)
            for tag, img in (("drawn", a[..., :3]), ("bare", b[..., :3]), ("him", view)):
                pygame.image.save(pygame.surfarray.make_surface(np.ascontiguousarray(img.swapaxes(0, 1))),
                                  os.path.join(dump, f"snow_sink_{self.name}_{tag}.png"))
        return {"sink": sink, "goal": goal, "frame": frame, "top_moved": int(wy.min() - top0),
                "top_from_feet": int(wy.min() - feet_y), "bottom_from_feet": int(wy.max() - feet_y),
                "top": int(wy.min() - hit_rows.min()), "bottom": int(wy.max() - hit_rows.max()),
                "drawn_off_hit": float(1.0 - on_hit.mean()), "drawn_px": int(len(wy)),
                "drawn_top": int(wy.min()), "drawn_bottom": int(wy.max()),
                "hit_top": int(hit_rows.min()), "hit_bottom": int(hit_rows.max())}

    def _summary(self):
        parts = []
        for name, r in self.results.items():
            if "error" in r:
                parts.append(f"{name}: {r['error']}")
                continue
            parts.append(f"{name}: sink {r['sink']:.1f} (goal {r['goal']:.1f}), frame {r['frame']}, from ground feet "
                         f"top {r['top_from_feet']:+d} bottom {r['bottom_from_feet']:+d}; drawn-hit top {r['top']:+d} "
                         f"bottom {r['bottom']:+d}, drawn off hit {100 * r['drawn_off_hit']:.1f}%, top moved "
                         f"{r['top_moved']:+d}")
        return "; ".join(parts)

    def decide(self, level):
        if self.error:
            return "fail", self.error
        if len(self.results) < len(self.SPOTS) or any("error" in r for r in self.results.values()):
            return "fail", "not all spots measured: " + self._summary()
        from Settings import VIEW_ELEVATION_DEG

        h = level.player.mesh_skin.height_px
        mats = surfaces.config()["materials"]
        dry = self.results["stone"]
        bad = []
        for name, _ in self.SPOTS:
            r = self.results[name]
            want = mats[name].get("sink_frac", 0.0) * h
            if abs(r["sink"] - want) > 1e-3:
                bad.append(f"{name} sink {r['sink']:.2f} != {want:.2f}")
            for edge, slack in (("top", 1), ("bottom", 2)):
                if abs(r[edge] - dry[edge]) > slack:
                    bad.append(f"{name} {edge} {r[edge]:+d} vs stone {dry[edge]:+d}")
            # his top moves down by sink x cos(elev) from this frame's unsunk outline
            want_shift = r["sink"] * math.cos(math.radians(VIEW_ELEVATION_DEG))
            if abs(r["top_moved"] - want_shift) > 1:
                bad.append(f"{name} top moved {r['top_moved']:+d}, want {want_shift:+.1f}")
        return ("fail" if bad else "pass"), self._summary() + (" | " + "; ".join(bad) if bad else "")

    def teardown(self, level):
        surfaces.config()["sink_trench"] = self.trench_saved
        clear_test_ground(level)


class SnowWalk(Scene):
    """Deep snow step 2: slower. He walks right on deep snow, snow and water (the cell deepest inside each,
    put back to its start when he nears the edge), walking and running, with and without the sub-pixel
    carry (Settings.SUBPIXEL_CARRY). Speed = mean px per frame once the velocity is within
    tests.speed_ramp_within of its target, over tests.speed_frames frames. With the carry it must be within
    spacing_tol of base x speed_mul; without it, what rounding gives is recorded. Also: print depth on each
    class (deep > snow > water), and the sink never changes faster than sink_rate_px_s."""

    NAME = "snow_walk"
    WATCH = "he walks then runs right on deep snow, snow and water, with the sub-pixel carry on then off"
    SECONDS = 50.0
    FAST_SECONDS = 50.0
    GRASS = False
    CLASSES = (("deep_snow", 2), ("snow", 1), ("water", 4))

    def setup(self, level):
        import numpy as np
        from scipy import ndimage as nd

        import Settings

        self.error, self.rows, self.text = "", [], ""
        self.carry_saved = Settings.SUBPIXEL_CARRY
        self.cfg = surfaces.config()
        try:
            self.rect, cls, cell = lay_snow_ground(level)
        except FileNotFoundError as missing:
            self.error = f"art missing: {missing}"
            return
        clear = clear_of_sprites(level, self.rect, cls.shape, cell)
        self.points = {}
        for name, k in self.CLASSES:
            dist = nd.distance_transform_edt((cls == k) & clear)
            r, c = np.unravel_index(int(np.argmax(dist)), dist.shape)
            # start left of the centre so he walks right through the widest part
            room = float(dist[r, c] * cell)
            self.points[name] = (int(self.rect.left + (c + 0.5) * cell - room / 2),
                                 int(self.rect.top + (r + 0.5) * cell), room)
        self.queue = [(carry, gait, name) for carry in (True, False) for gait in ("walk", "run")
                      for name, _ in self.CLASSES]
        self.segment = None
        self.depth = {}
        self.sink_over = 0.0
        self.last = None
        surfaces.enabled = True

    def _start(self, level):
        import Settings

        self.segment = self.queue.pop(0)
        carry, gait, name = self.segment
        Settings.SUBPIXEL_CARRY = carry
        x, y, _ = self.points[name]
        hero = level.player
        hero.hitbox.midbottom = (x, y)
        hero.plant_sprite_on_hitbox()
        hero.velocity.update(0, 0)
        hero.direction.update(0, 0)
        self.steps, self.last, self.jumped = [], None, 2

    def tick(self, level, dt):
        from conditions import speed_of

        if self.error:
            self.lines = [self.error]
            return
        if not getattr(level.layout_manager.visible_sprites.backend, "supports_prints", False):
            self.error = "no GPU print support (CPU backend: run windowed)"
            return
        hero = level.player
        keys = level.input_manager.current_key_states
        if self.segment is None:
            if not self.queue:
                keys[pygame.K_RIGHT] = False
                self.lines = [self.text]
                return
            self._start(level)
        carry, gait, name = self.segment
        x0, y0, room = self.points[name]
        x = hero.hitbox.midbottom[0]
        feet = hero.hitbox.midbottom
        # the sink never eases faster than sink_rate (a teleport snaps: left out). The change this tick sees may
        # be the last frame's update, eased over its dt: the larger of the two is allowed.
        if self.last is not None and not self.jumped:     # a jump snaps: this tick and the next left out
            step_dt = max(dt, getattr(self, "last_dt", dt))
            self.sink_over = max(self.sink_over, abs(sinking.sink_px(hero) - self.last[2]) - self.cfg["sink_rate_px_s"] * step_dt)
        self.last_dt = dt
        target = speed_of(hero) * (1.0 if gait == "run" else WALK_SPEED_FACTOR)
        if self.last is not None and 0 <= x - self.last[0] < 50:
            ramped = abs(target - hero.velocity.x) <= self.cfg["tests"]["speed_ramp_within"] * target
            if ramped and sinking.speed_mul(hero) == self.last[3]:
                self.steps.append(x - self.last[0])
        self.last = (feet[0], feet[1], sinking.sink_px(hero), sinking.speed_mul(hero))
        self.jumped = max(self.jumped - 1, 0)
        keys[pygame.K_RIGHT] = True
        if gait == "run":
            hero.running = True
        if x > x0 + room - 30:                       # near the edge: back to the start, still walking
            hero.hitbox.midbottom = (x0, y0)
            hero.plant_sprite_on_hitbox()
            self.jumped = 2
        if len(self.steps) >= self.cfg["tests"]["speed_frames"]:
            base = hero.stats["speed"] * (1.0 if gait == "run" else WALK_SPEED_FACTOR)
            mul = self.cfg["materials"][name].get("speed_mul", 1.0)
            self.rows.append({"carry": carry, "gait": gait, "name": name, "want": base * mul,
                              "got": sum(self.steps) / len(self.steps), "mul": sinking.speed_mul(hero)})
            if carry and gait == "walk":
                from Support import mesh_ground_feet

                gx, gy = mesh_ground_feet(hero)               # prints are at the ground feet, not the hitbox
                self.depth[name] = self._depth(x0 + gx - hero.hitbox.midbottom[0],
                                               y0 + gy - hero.hitbox.midbottom[1], room)
            self.segment = None
            keys[pygame.K_RIGHT] = False
            hero.running = False
            self.text = self._summary()
        self.lines = [f"carry {'on' if carry else 'off'}  {gait}  {name}  speed x{sinking.speed_mul(hero):.2f}  "
                      f"sink {sinking.sink_px(hero):.1f}", self.text]

    def _depth(self, x0, y0, room):
        """Deepest print along his path on this class: the walk's box at his ground feet (x0, y0), his
        stance reach above them."""
        import footprints

        got = footprints.read_model()
        if got is None:
            return 0.0
        arr, texel = got
        n = arr.shape[0]
        xs = (range(int(x0) // texel, int(x0 + room) // texel))
        ys = (range(int(y0 - 30) // texel, int(y0 + 4) // texel))
        return float(max(arr[y % n, x % n] for y in ys for x in xs))

    def _summary(self):
        parts = [f"{'carry' if r['carry'] else 'no carry'} {r['gait']} {r['name']}: {r['got']:.2f} px/frame "
                 f"(want {r['want']:.2f})" for r in self.rows]
        if self.depth:
            parts.append("print depth " + ", ".join(f"{k} {v:.1f}" for k, v in self.depth.items()))
        parts.append(f"sink over rate {self.sink_over:.3f} px")
        return "; ".join(parts)

    def decide(self, level):
        if self.error:
            return "fail", self.error
        if self.queue or self.segment is not None:
            return "fail", "not finished: " + self._summary()
        tol = self.cfg["tests"]["spacing_tol"]
        bad = [f"{r['gait']} {r['name']} {r['got']:.2f} vs {r['want']:.2f}" for r in self.rows
               if r["carry"] and abs(r["got"] - r["want"]) > tol * r["want"]]
        d = self.depth
        if not d.get("deep_snow", 0) > d.get("snow", 0) > d.get("water", 0) - 1e-9:
            bad.append("print depth not deep > snow > water")
        if self.sink_over > 1e-6:
            bad.append(f"sink eased {self.sink_over:.3f} px past sink_rate")
        return ("fail" if bad else "pass"), self._summary() + (" | " + "; ".join(bad) if bad else "")

    def teardown(self, level):
        import Settings

        Settings.SUBPIXEL_CARRY = self.carry_saved
        level.player.running = False
        clear_test_ground(level)


class SnowLand(Scene):
    """Deep snow steps 3-4: landing burial and spray. A full leap slam onto the middle of a deep-snow floe, a
    short one onto water. Floe: on the landing frame his sink = max(walking, landing_sink_frac x height x
    charge); a hole that deep in the crater; he climbs back to the walking sink in climb_out_s x charge
    (summed frame dt, within 2 frames) at climb_speed_mul of his ground speed; spray_count x charge grains
    alive from the landing frame, all gone after spray_life_s (within 2 frames), drawn (a bodies capture a few
    frames in: pixels outside his hit shape). Water: no burial, no crater, no spray; he lands at its walking
    (swim) sink (PLAN_swimming.md)."""

    NAME = "snow_land"
    WATCH = ("a full leap onto deep snow: snow sprays up, he is buried to the waist, then climbs out; a short "
             "leap onto water: nothing")
    SECONDS = 16.0
    FAST_SECONDS = 16.0
    GRASS = False
    LEAPS = (("deep_snow", 2, 1.0), ("water", 4, 0.3))      # class, class index, charge

    def setup(self, level):
        import numpy as np
        from scipy import ndimage as nd


        self.error, self.res, self.text = "", {}, ""
        self.cfg = surfaces.config()
        try:
            self.rect, cls, cell = lay_snow_ground(level)
        except FileNotFoundError as missing:
            self.error = f"art missing: {missing}"
            return
        clear = clear_of_sprites(level, self.rect, cls.shape, cell)
        self.targets = {}
        for name, k, _ in self.LEAPS:
            dist = nd.distance_transform_edt((cls == k) & clear)
            r, c = np.unravel_index(int(np.argmax(dist)), dist.shape)
            self.targets[name] = (self.rect.left + (c + 0.5) * cell, self.rect.top + (r + 0.5) * cell)
        self.i, self.step, self.t0 = 0, "place", self.t
        surfaces.enabled = True

    def tick(self, level, dt):
        import footprints
        from conditions import speed_of
        from Support import mesh_ground_feet

        if self.error or self.i >= len(self.LEAPS):
            self.lines = [self.error] if self.error else [self.text]
            return
        hero = level.player
        leap = hero.action_controller.evasion_abilities.get("leap_slam")
        if leap is None:
            self.error = "the hero has no leap_slam"
            return
        name, _, charge = self.LEAPS[self.i]
        since = self.t - self.t0
        if self.step not in ("place", "stand", "air"):
            self._track_spray(level, dt)
        if self.step == "place":                    # take off so his ground feet land on the target
            gx, gy = mesh_ground_feet(hero)
            off = (gx - hero.hitbox.midbottom[0], gy - hero.hitbox.midbottom[1])
            dx, dy = leap._leap_delta("right", leap._leap_distance("right", charge))
            tx, ty = self.targets[name]
            hero.hitbox.midbottom = (int(round(tx - off[0] - dx)), int(round(ty - off[1] - dy)))
            hero.plant_sprite_on_hitbox()
            hero.velocity.update(0, 0)
            self.step, self.t0 = "stand", self.t
        elif self.step == "stand" and since >= 0.5:
            leap._launch(hero, hero.action_controller._context(), "right", charge)
            self.r = {"charge": charge, "climb_dt": 0.0, "climb_frames": 0, "mul_climb": None,
                      "spray_n": 0, "spray_dt": 0.0, "spray_frames": 0, "spray_px": 0, "since_land": 0}
            self.step = "air"
        elif self.step == "air" and (sinking.climbing(hero) or hero._leap_runtime is None):
            # this tick shows the landing frame's update: the climb starts on it (deep snow), or the leap
            # has ended (no burial)
            self.r.update(land_sink=sinking.sink_px(hero), walk=sinking.goal(hero),
                          climbing=sinking.climbing(hero), feet=mesh_ground_feet(hero),
                          height=hero.mesh_skin.height_px, spray_n=len(self._grains(level)))
            self.step, self.t0 = ("climb" if sinking.climbing(hero) else "settle"), self.t
            if sinking.climbing(hero):
                self.r["mul_climb"] = sinking.speed_mul(hero)
        elif self.step == "climb":
            if sinking.climbing(hero) or self._grains(level):
                self.r["climb_dt"] += dt
                self.r["climb_frames"] += 1
            else:
                self.step, self.t0 = "settle", self.t
        elif self.step == "settle" and since >= 0.3:
            r = self.r
            r["sink_after"], r["goal_after"], r["mul_after"] = sinking.sink_px(hero), sinking.goal(hero), sinking.speed_mul(hero)
            got = footprints.read_model()
            if got is not None:
                import numpy as np

                arr, texel = got
                n = arr.shape[0]
                fx, fy = r["feet"]
                hole = self.cfg["hole_radius_frac"] * r["height"]
                xs = np.arange(int((fx - hole) // texel), int((fx + hole) // texel) + 1) % n
                ys = np.arange(int((fy - hole) // texel), int((fy + hole) // texel) + 1) % n
                r["hole_depth"] = float(arr[np.ix_(ys, xs)].max())
            self.res[name] = r
            self.text = self._summary()
            self.i += 1
            self.step, self.t0 = "place", self.t
        self.lines = [f"leap {self.i + 1}/{len(self.LEAPS)} {name}: {self.step}  sink {sinking.sink_px(hero):.1f}  "
                      f"speed x{sinking.speed_mul(hero):.2f}", self.text]

    @staticmethod
    def _grains(level):
        import spray

        return [s for s in level.layout_manager.visible_sprites if isinstance(s, spray.SprayParticle)]

    def _track_spray(self, level, dt):
        """After the landing: how long the grains live; a bodies capture 3 frames in (they are drawn)."""
        import footprints

        r, hero = self.r, level.player
        r["since_land"] += 1
        if self._grains(level):
            r["spray_dt"] += dt
            r["spray_frames"] += 1
            r["spray_max_dt"] = max(r.get("spray_max_dt", 0.0), dt)
        if r["since_land"] == 3 and r["spray_n"]:
            group = level.layout_manager.visible_sprites
            reach = int(self.cfg["crater"]["radius_frac"] * 120 * 2 + r["height"])
            fx, fy = r["feet"]
            win_w, win_h = group.backend.get_size()
            rect = pygame.Rect(int(fx - reach - group.offset.x), int(fy - 2 * reach - group.offset.y),
                               2 * reach, 3 * reach).clip((0, 0, win_w, win_h))
            self.spray_rect, self.spray_shape = rect, hero.swing_shape()
            footprints.capture_bodies_request = tuple(rect)
        if footprints.capture_bodies_result is not None and getattr(self, "spray_rect", None) is not None:
            import numpy as np

            before, after, (ox, oy) = footprints.capture_bodies_result
            footprints.capture_bodies_result = None
            b, a = before[..., :3].astype(int), after[..., :3].astype(int)
            # spray whitens: drawn pixels no channel of which got darker (the magenta walls darken green)
            white = np.any(a != b, axis=2) & np.all(a >= b, axis=2)
            shape = self.spray_shape
            him = np.zeros_like(white)
            if shape is not None:                 # his hit shape, 2 px wider, on the capture's pixels
                hit = pygame.surfarray.array_alpha(shape.mask.to_surface(setcolor=(255, 255, 255, 255),
                                                                         unsetcolor=(0, 0, 0, 0))).T > 0
                from scipy import ndimage as nd

                hit = nd.binary_dilation(hit, iterations=2)
                ys = np.arange(white.shape[0])[:, None] + int(self.spray_rect.y + oy) - shape.rect.y
                xs = np.arange(white.shape[1])[None, :] + int(self.spray_rect.x + ox) - shape.rect.x
                ok = (ys >= 0) & (ys < hit.shape[0]) & (xs >= 0) & (xs < hit.shape[1])
                him = ok & hit[np.clip(ys, 0, hit.shape[0] - 1), np.clip(xs, 0, hit.shape[1] - 1)]
            r["spray_px"] = int((white & ~him).sum())
            dump = os.environ.get("PRCH_PRINTS_DUMP")
            if dump:
                os.makedirs(dump, exist_ok=True)
                pygame.image.save(pygame.surfarray.make_surface(np.ascontiguousarray(a.swapaxes(0, 1)).astype(np.uint8)),
                                  os.path.join(dump, "snow_land_spray.png"))
            self.spray_rect = None

    def _summary(self):
        parts = []
        for name, r in self.res.items():
            parts.append(f"{name} (charge {r['charge']}): landing sink {r['land_sink']:.1f} (walking {r['walk']:.1f}), "
                         f"climb {r['climb_frames']} frames {r['climb_dt']:.2f} s, speed x{r['mul_climb'] or 0:.2f} "
                         f"climbing / x{r['mul_after']:.2f} after, sink after {r['sink_after']:.1f}, "
                         f"hole depth {r.get('hole_depth', 0):.1f}; spray {r['spray_n']} grains, gone after "
                         f"{r['spray_frames']} frames {r['spray_dt']:.2f} s (longest frame {r.get('spray_max_dt', 0):.3f} s), "
                         f"drawn {r['spray_px']} px off him")
        return "; ".join(parts)

    def decide(self, level):
        if self.error:
            return "fail", self.error
        if len(self.res) < len(self.LEAPS):
            return "fail", "not finished: " + self._summary()
        c = self.cfg
        bad = []
        d = self.res["deep_snow"]
        want = max(d["walk"], c["materials"]["deep_snow"]["landing_sink_frac"] * d["height"] * d["charge"])
        if abs(d["land_sink"] - want) > 1e-3:
            bad.append(f"landing sink {d['land_sink']:.2f} != {want:.2f}")
        dur = c["climb_out_s"] * d["charge"]
        frame = d["climb_dt"] / max(d["climb_frames"], 1)
        if abs(d["climb_dt"] - dur) > 2 * frame:
            bad.append(f"climb {d['climb_dt']:.2f} s, want {dur:.2f}")
        if d["mul_climb"] is None or abs(d["mul_climb"] - d["mul_after"] * c["climb_speed_mul"]) > 1e-3:
            bad.append(f"climb speed x{d['mul_climb']} vs after x{d['mul_after']:.2f} x {c['climb_speed_mul']}")
        if abs(d["sink_after"] - d["goal_after"]) > 1e-3:
            bad.append(f"sink after the climb {d['sink_after']:.2f} != walking {d['goal_after']:.2f}")
        if d.get("hole_depth", 0) < 0.9 * want:
            bad.append(f"hole depth {d.get('hole_depth', 0):.1f} < 0.9 x {want:.1f}")
        want_n = int(round(c["spray_count"] * d["charge"]))
        if d["spray_n"] != want_n:
            bad.append(f"spray {d['spray_n']} grains, want {want_n}")
        if abs(d["spray_dt"] - c["spray_life_s"]) > 2 * frame:
            bad.append(f"spray gone after {d['spray_dt']:.2f} s, want {c['spray_life_s']}")
        if d["spray_px"] <= 0:
            bad.append("spray not drawn")
        w = self.res["water"]
        if w["climbing"] or abs(w["land_sink"] - w["walk"]) > 1e-3 or w.get("hole_depth", 0) != 0 or w["spray_n"]:
            bad.append(f"water: sink {w['land_sink']:.1f}, climbing {w['climbing']}, depth {w.get('hole_depth', 0):.1f}, "
                       f"spray {w['spray_n']}")
        return ("fail" if bad else "pass"), self._summary() + (" | " + "; ".join(bad) if bad else "")

    def teardown(self, level):
        clear_test_ground(level)


class SnowMonsters(Scene):
    """Deep snow step 5: sprite monsters. A monster that sinks (monster_data "sinks": warrior_03) and one that
    does not (ice_ghost), one at a time. Standing (its AI held) on deep snow and on water: the screen is read
    just before and just after the bodies, so the difference is it; against the frame it shows in the tick
    that asks, its top must be sink x cos(elev) px lower, nothing drawn under its ground point
    (Support.ground_feet), and what is drawn must sit on its hit shape as it does on water. Then each walks at
    the hero along the class: mean px per frame once its velocity is within tests.speed_ramp_within of its
    target, over tests.speed_frames frames, within tests.spacing_tol of speed x the class's speed_mul (the
    one that does not sink: x1). The cut's deep snow is too narrow to walk (56 px), so for the walks the whole
    cut is laid as the class."""

    NAME = "snow_monsters"
    WATCH = ("a sword warrior stands in deep snow to the shins, on stone not at all; an ice ghost on deep snow "
             "is not cut; then the warrior wades slowly at you through deep snow, the ghost flies at full speed")
    SECONDS = 40.0
    FAST_SECONDS = 40.0
    GRASS = False
    SINKER, FLOATER = "warrior_03", "ice_ghost"
    # stone: laid over the middle of the water, the no-sink reference (water is deep since PLAN_swimming.md)
    SPOTS = (("deep_snow", 2), ("stone", 4))
    CASES = ((SINKER, "deep_snow"), (SINKER, "stone"), (FLOATER, "deep_snow"))
    SETTLE_FRAMES = 4           # frames it stands before the read (its first update snaps the sink)
    TURN_BACK_PX = 130          # this close to the hero it is put back to the start (before it strikes)
    HERO_ASIDE_PX = 260         # where the hero waits while it stands: left of it, on screen
    RUN_INSET_PX = 300          # the walk: from this far inside the cut's left edge to the hero this far inside its right

    def setup(self, level):
        import numpy as np
        from scipy import ndimage as nd

        self.error, self.stand, self.runs, self.text = "", {}, {}, ""
        self.cfg = surfaces.config()
        try:
            self.rect, cls, cell = lay_snow_ground(level)
        except FileNotFoundError as missing:
            self.error = f"art missing: {missing}"
            return
        clear = clear_of_sprites(level, self.rect, cls.shape, cell)
        self.points = {}
        for name, k in self.SPOTS:                    # the cell deepest inside its class
            dist = nd.distance_transform_edt((cls == k) & clear)
            r, c = np.unravel_index(int(np.argmax(dist)), dist.shape)
            self.points[name] = (int(self.rect.left + (c + 0.5) * cell), int(self.rect.top + (r + 0.5) * cell),
                                 float(dist[r, c] * cell))
        x, y, _ = self.points["stone"]
        surfaces.set_surface((x - 100, y - 100, 200, 200), "stone")
        self.queue = [("stand",) + case for case in self.CASES] + [("run",) + case for case in self.CASES]
        self.case, self.phase, self.monster = None, "next", None
        surfaces.enabled = True

    def _put(self, body, x, y):
        body.hitbox.midbottom = (int(x), int(y))
        body.plant_sprite_on_hitbox()
        body.velocity.update(0, 0)
        body.direction.update(0, 0)

    def _spawn(self, level, name, x, y, held):
        remove_enemies(level)
        hero = level.player
        hx, hy = hero.hitbox.midbottom
        monster = spawn_at(level, name, x - hx, y - hy)
        if held:
            monster.combat_update = lambda *a, **k: None     # no AI: it stands
        return monster

    def tick(self, level, dt):
        import footprints
        import hit_core
        from Support import ground_feet

        if self.error:
            self.lines = [self.error]
            return
        group = level.layout_manager.visible_sprites
        if not getattr(group.backend, "supports_prints", False):
            self.error = "no GPU print support (CPU backend: run windowed)"
            return
        hero = level.player
        if self.phase == "next":
            if not self.queue:
                remove_enemies(level)
                self.monster = None
                self.lines = [self.text]
                return
            self.case = self.queue.pop(0)
            kind, name, cls = self.case
            x, y, room = self.points[cls]
            if kind == "stand":                       # the hero waits beside it, clear of the read
                self._put(hero, x - self.HERO_ASIDE_PX, y)
                self.monster = self._spawn(level, name, x, y, held=True)
                self.frames, self.phase = 0, "settle"
            else:                                     # the whole cut is this class: it walks across, at the hero
                surfaces.clear_surfaces()
                surfaces.set_surface(self.rect, cls)
                y = self.rect.centery
                self.start = (self.rect.left + self.RUN_INSET_PX, y)
                self._put(hero, self.rect.right - self.RUN_INSET_PX, y)
                self.monster = self._spawn(level, name, self.start[0], y, held=False)
                self.steps, self.last, self.passes, self.phase = [], None, 0, "run"
        elif self.phase == "settle":
            self.frames += 1
            m = self.monster
            if self.frames >= self.SETTLE_FRAMES and abs(sinking.sink_px(m) - sinking.goal(m)) < 1e-6:
                win_w, win_h = group.backend.get_size()
                rect = m.rect.inflate(16, 16).move(-group.offset.x, -group.offset.y).clip((0, 0, win_w, win_h))
                self.capture_rect = rect
                figure = m.image.get_bounding_rect()   # this frame's figure, where an unsunk body is drawn
                self.state = {"sink": sinking.sink_px(m), "state": m.ground_state is not None,
                              "cut": sinking.sprite_cut(m), "shape": hit_core.shape_of(m),
                              "ground_y": ground_feet(m)[1], "top0": m.rect.top + figure.top,
                              "bottom0": m.rect.top + figure.bottom - 1, "figure_h": figure.height}
                footprints.capture_bodies_request = tuple(rect)
                self.phase = "capture"
        elif self.phase == "capture" and footprints.capture_bodies_result is not None:
            bare, drawn, offset = footprints.capture_bodies_result
            footprints.capture_bodies_result = None
            self.stand[self.case[1:]] = self._measure(drawn, bare, offset)
            self.text = self._summary()
            self.phase = "next"
        elif self.phase == "run":
            self._run(level)
        kind, name, cls = self.case
        m = self.monster
        self.lines = [f"{kind} {name} on {cls}  sink {sinking.sink_px(m):.1f}  speed x{sinking.speed_mul(m):.2f}",
                      self.text]

    def _run(self, level):
        import conditions

        kind, name, cls = self.case
        m, hero = self.monster, level.player
        x, y = m.hitbox.midbottom
        if self.last is not None and math.hypot(x - self.last[0], y - self.last[1]) < 50:
            target = m.speed * conditions.ground_speed_mul(m)
            ramped = abs(target - m.velocity.length()) <= self.cfg["tests"]["speed_ramp_within"] * target
            if m.status == "move" and ramped and surfaces.material_at(x, y) == cls:
                self.steps.append(math.hypot(x - self.last[0], y - self.last[1]))
        self.last = (x, y)
        if hero.hitbox.midbottom[0] - x < self.TURN_BACK_PX:
            self._put(m, *self.start)
            self.last = None
            self.passes += 1
        if len(self.steps) >= self.cfg["tests"]["speed_frames"]:
            mul = self.cfg["materials"][cls].get("speed_mul", 1.0) if m.sinks else 1.0
            self.runs[(name, cls)] = {"got": sum(self.steps) / len(self.steps), "want": m.speed * mul,
                                      "mul": sinking.speed_mul(m), "sink": sinking.sink_px(m),
                                      "passes": self.passes}
            self.text = self._summary()
            self.phase = "next"

    def _measure(self, drawn, bare, offset):
        """Rows of what was drawn of it against the frame it showed and against its hit shape."""
        import numpy as np

        s = self.state
        him = np.any(drawn[..., :3] != bare[..., :3], axis=2)
        rows, cols = np.nonzero(him)
        if not len(rows):
            return dict(s, error="nothing drawn")
        wy = rows + self.capture_rect.y + offset[1]
        wx = cols + self.capture_rect.x + offset[0]
        shape = s["shape"]
        hit = np.zeros((shape.rect.h, shape.rect.w), bool)
        hy, hx = np.nonzero(pygame.surfarray.array2d(shape.mask.to_surface(setcolor=(255, 255, 255, 255),
                                                                           unsetcolor=(0, 0, 0, 0))).T)
        hit[hy, hx] = True
        iy, ix = (wy - shape.rect.y).astype(int), (wx - shape.rect.x).astype(int)
        inside = (iy >= 0) & (iy < hit.shape[0]) & (ix >= 0) & (ix < hit.shape[1])
        on_hit = np.zeros(len(wy), bool)
        on_hit[inside] = hit[iy[inside], ix[inside]]
        hit_rows = np.nonzero(hit.any(axis=1))[0] + shape.rect.y
        dump = os.environ.get("PRCH_PRINTS_DUMP")
        if dump:                                      # drawn, and it (white) over its hit shape (blue)
            os.makedirs(dump, exist_ok=True)
            view = np.zeros(drawn.shape[:2] + (3,), np.uint8)
            sy = np.arange(drawn.shape[0])[:, None] + int(self.capture_rect.y + offset[1]) - shape.rect.y
            sx = np.arange(drawn.shape[1])[None, :] + int(self.capture_rect.x + offset[0]) - shape.rect.x
            ok = (sy >= 0) & (sy < hit.shape[0]) & (sx >= 0) & (sx < hit.shape[1])
            view[..., 2] = np.where(ok, hit[np.clip(sy, 0, hit.shape[0] - 1), np.clip(sx, 0, hit.shape[1] - 1)], 0) * 160
            view[him] = (255, 255, 255)
            tag = "_".join(self.case[1:])
            for kind, img in (("drawn", drawn[..., :3]), ("him", view)):
                pygame.image.save(pygame.surfarray.make_surface(np.ascontiguousarray(img.swapaxes(0, 1))),
                                  os.path.join(dump, f"snow_monsters_{tag}_{kind}.png"))
        return {"sink": s["sink"], "state": s["state"], "cut": s["cut"], "figure_h": s["figure_h"],
                "top_moved": int(wy.min() - s["top0"]), "bottom_moved": int(wy.max() - s["bottom0"]),
                "under_ground": int((wy >= s["ground_y"]).sum()), "bottom_to_ground": int(wy.max() - s["ground_y"]),
                "top": int(wy.min() - hit_rows.min()), "bottom": int(wy.max() - hit_rows.max()),
                "drawn_off_hit": float(1.0 - on_hit.mean()), "drawn_px": int(len(wy))}

    def _summary(self):
        parts = []
        for (name, cls), r in self.stand.items():
            if "error" in r:
                parts.append(f"{name} on {cls}: {r['error']}")
                continue
            parts.append(f"{name} on {cls}: sink {r['sink']:.1f} (figure {r['figure_h']} px, cut {r['cut']}), top "
                         f"moved {r['top_moved']:+d}, bottom moved {r['bottom_moved']:+d}, {r['under_ground']} px under "
                         f"the ground point, drawn-hit top {r['top']:+d} bottom {r['bottom']:+d}, off hit "
                         f"{100 * r['drawn_off_hit']:.1f}%")
        for (name, cls), r in self.runs.items():
            parts.append(f"{name} walks {cls}: {r['got']:.2f} px/frame (want {r['want']:.2f}), speed x{r['mul']:.2f}, "
                         f"sink {r['sink']:.1f}")
        return "; ".join(parts)

    def decide(self, level):
        if self.error:
            return "fail", self.error
        if self.queue or self.phase != "next" or any("error" in r for r in self.stand.values()):
            return "fail", "not finished: " + self._summary()
        from Settings import VIEW_ELEVATION_DEG

        mats, tol = self.cfg["materials"], self.cfg["tests"]["spacing_tol"]
        cos = math.cos(math.radians(VIEW_ELEVATION_DEG))
        bad = []
        dry = self.stand[(self.SINKER, "stone")]
        for (name, cls), r in self.stand.items():
            frac = mats[cls].get("sink_frac", 0.0) if name == self.SINKER else 0.0
            want = frac * r["figure_h"]                # px down the screen: sink_frac of its figure
            if abs(r["sink"] * cos - want) > 1:
                bad.append(f"{name} {cls} sink x cos {r['sink'] * cos:.1f}, want {want:.1f}")
            if abs(r["top_moved"] - r["sink"] * cos) > 1:
                bad.append(f"{name} {cls} top moved {r['top_moved']:+d}, want {r['sink'] * cos:+.1f}")
            if frac > 0 and (r["under_ground"] or abs(r["bottom_to_ground"] + 1) > 1):
                bad.append(f"{name} {cls} not cut at the ground: {r['under_ground']} px under, lowest row "
                           f"{r['bottom_to_ground']:+d} from it")
            if frac == 0 and abs(r["bottom_moved"]) > 1:
                bad.append(f"{name} {cls} bottom moved {r['bottom_moved']:+d}")
            if name == self.SINKER:
                for edge in ("top", "bottom"):
                    if abs(r[edge] - dry[edge]) > 1:
                        bad.append(f"{name} {cls} drawn-hit {edge} {r[edge]:+d} vs stone {dry[edge]:+d}")
            if name == self.FLOATER and r["state"]:
                bad.append(f"{name} has a ground state")
        for (name, cls), r in self.runs.items():
            if abs(r["got"] - r["want"]) > tol * r["want"]:
                bad.append(f"{name} walks {cls} {r['got']:.2f} vs {r['want']:.2f}")
        return ("fail" if bad else "pass"), self._summary() + (" | " + "; ".join(bad) if bad else "")

    def teardown(self, level):
        remove_enemies(level)
        clear_test_ground(level)


class ArmedReel(Scene):
    """The sword clips in the barb's pack, shown one after another for a look (PLAN_armed_in_game.md step 3):
    full plate and the sword, each `sword_1h_*` clip from the front and from his right side, then the switches
    idle -> walk -> run -> walk -> idle, then today's six clips. Nothing in the game plays the sword clips yet:
    while the scene runs it sets his clip and frame itself, in place of PlayerMesh.update."""

    NAME = "armed_reel"
    WATCH = "each sword clip, front then right side; then the switches; then today's six"   # short: it must fit
    SWORD, PIECE = "barb_weapons_sword", "weapons/sword"
    STYLE = "sword_1h_"
    BIG = 3.0                       # the look only: his drawn size during the scene
    FRONT, SIDE = 90.0, 0.0         # screen headings: towards the camera; to the right (his right side to the camera)
    LOOPS = {"idle": 1, "move": 3, "run": 4}                 # times a loop is shown; every other clip plays once
    ORDER = ("idle", "move", "run", "jump", "cast", "hit", "step_fwd", "step_back", "step_left", "step_right",
             "backstep")
    SIX = ("idle", "move", "run", "attack", "cast", "jump")
    SWITCHES = (("idle", 1.5), ("move", 2.0), ("run", 2.0), ("move", 2.0), ("idle", 1.5))
    FAST = 6.0                      # headless: this many times the pace

    def _plan(self, ranges, fps):
        """[(label, clip, heading, frames to show)]: whole plays of each clip, then the switches by time."""
        plan = []
        for heading, view in ((self.FRONT, "front"), (self.SIDE, "right side")):
            for short in self.ORDER:
                clip = self.STYLE + short
                if clip in ranges:
                    n = ranges[clip][1] - ranges[clip][0] + 1
                    plan.append((f"{clip}   ({view})", clip, heading, n * self.LOOPS.get(short, 1)))
        for short, seconds in self.SWITCHES:
            if self.STYLE + short in ranges:
                plan.append((f"switch: {self.STYLE + short}", self.STYLE + short, self.FRONT, int(seconds * fps)))
        for clip in self.SIX:
            if clip in ranges:
                n = ranges[clip][1] - ranges[clip][0] + 1
                plan.append((f"today's {clip}   (front)", clip, self.FRONT, n * self.LOOPS.get(clip, 1)))
        return plan

    def setup(self, level):
        wear(level, FULL_PLATE + (self.SWORD,))
        hero = level.player
        self.skin = skin = getattr(hero, "mesh_skin", None)
        self.plan, self.at, self.frame, self.last_shown = [], 0, 0.0, False
        self.shown, self.outside, self.missing = {}, 0, []
        if skin is None:
            return
        pack = skin.skin.pack
        self.fps = float(pack.fps)
        self.missing = [self.STYLE + c for c in self.ORDER if self.STYLE + c not in pack.ranges]
        self.plan = self._plan(pack.ranges, self.fps)
        total = sum(n for *_, n in self.plan) / self.fps
        ticks = 2 * len(self.plan) / 30.0                    # each part: a tick on its last frame, a tick to move on
        type(self).SECONDS, type(self).FAST_SECONDS = total + ticks + 1.0, total / self.FAST + ticks + 1.0
        self.height_px, skin.height_px = skin.height_px, skin.height_px * self.BIG
        skin.update = self._pose_him                         # in place of PlayerMesh.update, until teardown

    def _pose_him(self, player, dt=None):
        """Called by Player.update: the reel's clip and frame, not the one his state would pick."""
        if self.at >= len(self.plan):
            return
        _, clip, heading, _ = self.plan[self.at]
        m = self.skin.skin
        m.set_action(clip)
        lo, hi = m.pack.ranges[clip]
        m.frame = float(int(self.frame) % (hi - lo + 1))
        self.skin.facing_deg = heading
        self.skin.broken = ()
        self.skin._blend = None                              # the reel shows each clip's own frames
        self.outside += not (lo <= m.frame_index <= hi)
        self.shown[clip] = max(self.shown.get(clip, 0), int(m.frame) + 1)

    def tick(self, level, dt):
        hero = level.player
        hero.direction.update(0, 0)
        if self.at < len(self.plan):
            label, clip, _, frames = self.plan[self.at]
            if self.last_shown:                              # its last frame was on screen: the next part
                self.at, self.frame, self.last_shown = self.at + 1, 0.0, False
                return
            step = dt * self.fps * (self.FAST if RUNTIME.fast_mode else 1.0)
            self.frame = min(self.frame + step, frames - 1.0)    # never past the part's last frame, at any pace
            self.last_shown = self.frame >= frames - 1.0
            lo, hi = self.skin.skin.pack.ranges[clip]
            self.lines = [f"{self.at + 1}/{len(self.plan)}   {label}",
                          f"frame {int(self.frame) % (hi - lo + 1) + 1} of {hi - lo + 1}"]

    def decide(self, level):
        if self.skin is None:
            return "fail", "no mesh hero"
        ranges = self.skin.skin.pack.ranges
        want = {clip for _, clip, _, _ in self.plan}
        short = sorted(c for c in want if self.shown.get(c, 0) < ranges[c][1] - ranges[c][0] + 1)
        held = self.PIECE in self.skin.pieces
        ok = held and not self.missing and not short and not self.outside and self.at >= len(self.plan)
        return ("pass" if ok else "fail"), (
            f"sword held {held}; {len(want)} clips shown to their last frame"
            + (f", not to the end: {short}" if short else "")
            + (f"; not in the pack: {self.missing}" if self.missing else "")
            + f"; frames shown outside their clip {self.outside}; reel parts {self.at}/{len(self.plan)}")

    def teardown(self, level):
        if self.skin is not None:
            self.skin.__dict__.pop("update", None)           # PlayerMesh.update again
            self.skin.height_px = self.height_px


class ArmedPlay(Scene):
    """The game plays the sword clips (PLAN_armed_in_game.md step 4): full plate and the sword, and the hero's own
    update picks every clip. He stands, walks, runs, leaps (a full charge) and casts: each shows the clip his
    weapon's style gives that state (clips.json "sets"); the swing shows today's attack. Game size, game speeds."""

    NAME = "armed_play"
    WATCH = "sword in hand: he stands, walks, runs, leaps, casts with the sword clips; the swing is today's"
    SWORD, PIECE = "barb_weapons_sword", "weapons/sword"
    # (what he does, seconds or None: until it is over, the state it shows)
    STEPS = (("stand", 3.0, "idle"), ("walk right", 3.0, "move"), ("run right", 2.0, "run"),
             ("walk left", 3.0, "move"), ("run left", 2.0, "run"), ("stand", 1.5, "idle"),
             ("leap right", None, "jump"), ("stand", 1.5, "idle"), ("leap left", None, "jump"), ("stand", 1.5, "idle"),
             ("cast", 1.0, "cast"), ("cast", 1.0, "cast"), ("swing", 1.0, "attack"), ("swing", 1.0, "attack"),
             ("stand", 2.0, "idle"))
    LEAP_SECONDS = 2.5              # room in the scene's length for one charged leap (charge, flight)
    KEYS = {"right": pygame.K_RIGHT, "left": pygame.K_LEFT}

    def setup(self, level):
        wear(level, FULL_PLATE + (self.SWORD,))
        self.skin = getattr(level.player, "mesh_skin", None)
        total = sum(sec or self.LEAP_SECONDS for _, sec, _ in self.STEPS) + 1.0
        type(self).SECONDS = type(self).FAST_SECONDS = total     # game time: the same length headless
        self.at, self.t0, self.begun = 0, 0.0, False
        self.shown = {}             # step -> ticks its state's clip was on screen
        self.seen, self.outside, self.updated = set(), 0, False
        self.error = ""

    def tick(self, level, dt):
        hero, skin = level.player, self.skin
        keys = level.input_manager.current_key_states
        for key in self.KEYS.values():
            keys[key] = False
        hero.running = False
        if skin is None or self.error:
            return
        m = skin.skin
        lo, hi = m.pack.ranges[m.action]
        if self.updated:                                         # his own update has run with the sword on
            self.seen.add(m.action)
            self.outside += not (lo <= m.frame_index <= hi)
        self.updated = True
        blend = blend_keys(level)
        if self.at >= len(self.STEPS):
            self.lines = [f"done   {m.action}", blend, BLEND_KEYS]
            return
        what, seconds, role = self.STEPS[self.at]
        act, _, way = what.partition(" ")
        since = self.t - self.t0
        self.shown[self.at] = self.shown.get(self.at, 0) + (m.action == skin.clip_for(role))
        over = seconds is not None and since >= seconds
        if act in ("walk", "run"):
            keys[self.KEYS[way]] = not over
            hero.running = act == "run" and not over
        elif act == "leap":
            leap = hero.action_controller.evasion_abilities.get("leap_slam")
            if leap is None:
                self.error = "the hero has no leap_slam"
                return
            if not self.begun:                                   # hold the charge: it launches itself when full
                hero.direction.update(0, 0)
                self.begun = leap.on_press(hero, hero.action_controller._context(), direction=way)
            else:
                over = hero._charge_runtime is None and hero._leap_runtime is None
        elif act in ("cast", "swing") and not self.begun and not hero.attacking:
            hero.status = "down"
            self.begun = hero.action_controller.try_use_slot(hero, "magic" if act == "cast" else "weapon")
        self.lines = [f"{self.at + 1}/{len(self.STEPS)}   {what}", f"clip {m.action}   frame {int(m.frame) + 1} of {hi - lo + 1}",
                      blend, BLEND_KEYS]
        if over:
            self.at, self.t0, self.begun = self.at + 1, self.t, False

    def decide(self, level):
        if self.skin is None:
            return "fail", "no mesh hero"
        if self.error:
            return "fail", self.error
        skin = self.skin
        held = self.PIECE in skin.pieces
        want = {skin.clip_for(role) for _, _, role in self.STEPS}
        never = [f"{i + 1} {self.STEPS[i][0]}" for i in range(len(self.STEPS)) if not self.shown.get(i)]
        ok = (held and skin.style() == "sword_1h" and self.at >= len(self.STEPS) and not never
              and self.seen == want and not self.outside)
        return ("pass" if ok else "fail"), (
            f"sword held {held}, style {skin.style()}; steps {self.at}/{len(self.STEPS)}"
            + (f", their clip never shown: {never}" if never else ", each showed its clip")
            + f"; clips shown {sorted(self.seen)}"
            + (f", expected {sorted(want)}" if self.seen != want else "")
            + f"; frames outside their clip {self.outside}")

    def on_hold(self, level, dt):
        m = self.skin.skin if self.skin is not None else None
        self.lines = ([f"clip {m.action}   frame {int(m.frame) + 1}"] if m is not None else []) + [
            blend_keys(level), BLEND_KEYS,
            "the hero is yours: arrows walk, double-tap runs, space swings, ctrl casts, hold C leaps"]

    def teardown(self, level):
        keys = level.input_manager.current_key_states
        for key in self.KEYS.values():
            keys[key] = False
        level.player.running = False
        blend_keys_off(level)


class BlendLook(Scene):
    """The crossfade for a look (docs/PLAN_mesh_pose_step6.md step 3): full plate and the sword, three times his
    size, seen from his right side, in place. One pass: stand, walk, run, walk, stand, swing, stand, cast, stand.
    The passes alternate blend OFF and blend ON; the mode is the first line. S: slow motion. Comma / full stop:
    the blend's length (blend_keys). His clip, frame and blend are PlayerMesh.update's own, fed a stand-in for
    the player's state at the game's walking and running speeds; only his size and his place are the scene's."""

    NAME = "blend_look"
    WATCH = "the same switches, passes alternate BLEND OFF / BLEND ON (first line). S slow motion"
    SWORD, PIECE = "barb_weapons_sword", "weapons/sword"
    BIG = 3.0                       # the look only: his drawn size during the scene (as armed_reel)
    SIDE = 0.0                      # screen heading: to the right, his sword side to the camera
    SLOW = 0.25                     # S: this share of the game's pace
    # (what he does, seconds): one pass
    PASS = (("stand", 1.2), ("walk", 1.5), ("run", 1.5), ("walk", 1.0), ("stand", 1.0), ("swing", 0.9),
            ("stand", 0.8), ("cast", 0.9), ("stand", 0.8))
    PASSES = 6
    SECONDS = FAST_SECONDS = PASSES * sum(sec for _, sec in PASS)

    def setup(self, level):
        from types import SimpleNamespace
        wear(level, FULL_PLATE + (self.SWORD,))
        hero = level.player
        self.skin = skin = getattr(hero, "mesh_skin", None)
        self.clock, self.slow, self.swings = 0.0, False, 0
        self.switches = {False: 0, True: 0}          # blend off / on: switches of clip seen
        self.blended = {False: 0, True: 0}           # ticks a blend was running
        self.state = SimpleNamespace(attacking=False, attack_time=None, attack_kind="attack", attack_cooldown=400,
                                     weapon="sword", distance_moved=0.0, running=False, status="right",
                                     direction=pygame.math.Vector2(), wounds=None)
        self.speed = float(hero.stats["speed"])       # px a tick at the game's run; a walk is WALK_SPEED_FACTOR of it
        if skin is None:
            return
        self.file_blend = skin.blend                  # None: the game's table
        self.height_px, skin.height_px = skin.height_px, skin.height_px * self.BIG
        self.real_update = type(skin).update
        skin.update = self._drive                     # in place of the call from Player.update, until teardown

    def _now(self):
        """(pass number, what he does, seconds into it) at the scene's own clock."""
        length = sum(sec for _, sec in self.PASS)
        n, t = divmod(self.clock, length)
        for what, sec in self.PASS:
            if t < sec:
                return int(n), what, t
            t -= sec
        return int(n), self.PASS[-1][0], 0.0

    def _drive(self, player, dt=None):
        """Called by Player.update: PlayerMesh.update on the scene's stand-in state, at the scene's pace."""
        skin, st = self.skin, self.state
        dt = (dt if dt and dt > 0 else 1.0 / 30.0) * (self.SLOW if self.slow else 1.0)
        n, what, t = self._now()
        on = n % 2 == 1                               # passes: OFF, ON, OFF, ON ...
        look = getattr(skin, "_blend_look", None)
        if look is not None:
            look["on"] = on
        own = look is not None and look["ms"] is not None        # a length from the keys, over the table
        skin.blend = ({"ms": look["ms"]} if own else self.file_blend) if on else {}
        acting = what in ("swing", "cast")
        if acting and not st.attacking and t < 0.1:
            self.swings += 1
            st.attacking, st.attack_time, st.attack_kind = True, self.swings, "cast" if what == "cast" else "attack"
        if st.attacking and (not acting or t >= 0.5):                # the sword's 500 ms
            st.attacking = False
        moving = what in ("walk", "run")
        st.running = what == "run"
        pace = self.speed * (1.0 if st.running else WALK_SPEED_FACTOR) * (dt * 30.0)
        st.distance_moved = pace if moving else 0.0
        st.direction.update(1 if moving else 0, 0)
        st.status = "right_attack" if st.attacking else ("right" if moving else "right_idle")
        before = skin.skin.action
        self.real_update(skin, st, dt)
        skin.facing_deg = self.SIDE
        self.switches[on] += skin.skin.action != before
        self.blended[on] += skin.blend_now() is not None
        self.clock += dt

    def tick(self, level, dt):
        level.player.direction.update(0, 0)
        if self.skin is None:
            return
        if pressed_once(level, pygame.K_s):
            self.slow = not self.slow
        lengths = blend_keys(level)
        n, what, _ = self._now()
        on = n % 2 == 1
        m = self.skin.skin
        mode = (f">>>  BLEND ON   {lengths.split('ON', 1)[-1].strip()}  <<<" if on else ">>>  BLEND OFF  (today's snap)  <<<")
        self.lines = [mode, f"pass {n + 1}   {what}   clip {m.action}   frame {int(m.frame) + 1}",
                      f"S slow motion: {'ON' if self.slow else 'off'}   , . one length for every switch"]

    on_hold = tick

    def decide(self, level):
        if self.skin is None:
            return "fail", "no mesh hero"
        off, on = self.switches[False], self.switches[True]
        ok = (self.PIECE in self.skin.pieces and off > 0 and on > 0 and self.blended[False] == 0
              and self.blended[True] > 0)
        return ("pass" if ok else "fail"), (
            f"switches of clip with the blend off {off}, on {on}; ticks a blend ran: off {self.blended[False]}, "
            f"on {self.blended[True]}")

    def teardown(self, level):
        if self.skin is not None:
            self.skin.__dict__.pop("update", None)           # PlayerMesh.update again
            self.skin.height_px = self.height_px
            self.skin.blend = self.file_blend
            self.skin._blend = None
        blend_keys_off(level)
        if self.skin is not None:
            self.skin.blend = self.file_blend


# --- swimming (Code/PLAN_swimming.md) ----------------------------------------------------------------

SWIM_CELL_PX = 4            # the water hole as ground: one class per 4 px (footprints mask_px)
SWIM_SHALLOW_PX = 40        # the beach: water this close to its edge is shallow (PLAN_swimming.md values)
_ARROWS = (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT)


def lay_water_hole(level, style, radius, below):
    """A water hole (water_hole.py) `below` px under the hero's feet, drawn, and laid as ground
    (water_hole.ground_classes: shallow, deep, cliff). Returns it."""
    from water_hole import GROUND_NAMES, FloorHole, ground_classes

    slab = (int(2 * radius + 80), int(2 * radius + 80))
    hole = FloorHole(radius, slab)
    hole.style = style
    fx, fy = level.player.hitbox.midbottom
    hole.place(fx, fy + below)
    level.layout_manager.visible_sprites.water_hole = hole
    classes = ground_classes(hole.layout, slab[0], slab[1], SWIM_CELL_PX, SWIM_SHALLOW_PX)
    surfaces.clear_surfaces()
    surfaces.set_surface_mask(hole.world_rect(), classes, GROUND_NAMES, SWIM_CELL_PX)
    surfaces.enabled = True
    return hole


def put_feet(level, x, y):
    """The hero's ground feet (Support.ground_feet) at world (x, y), standing."""
    from Support import ground_feet

    hero = level.player
    for _ in range(2):                          # the feet follow the frame's mask: twice settles it
        gx, gy = ground_feet(hero)
        hero.hitbox.x += int(round(x - gx))
        hero.hitbox.y += int(round(y - gy))
        hero.plant_sprite_on_hitbox()
    hero.velocity.update(0, 0)
    hero.direction.update(0, 0)


def hold_keys(level, *down):
    keys = level.input_manager.current_key_states
    for key in _ARROWS + (pygame.K_SPACE, pygame.K_c):
        keys[key] = key in down


def feet_kind(level):
    import swimming
    from Support import ground_feet

    return swimming.kind_at(*ground_feet(level.player))


def face(level, deg):
    """Point the mesh hero (screen degrees, y down): V looks this way."""
    level.player.mesh_skin.facing_deg = float(deg)


def clear_water(level):
    import footprints
    import swimming

    hero = level.player
    hold_keys(level)
    hero.running = False
    hero._dive_runtime = hero._climb_out_runtime = None
    level.layout_manager.visible_sprites.water_hole = None
    footprints.reset()
    surfaces.reset()
    swimming.update(hero)


def _grains(level):
    import spray

    return [s for s in level.layout_manager.visible_sprites if isinstance(s, spray.SprayParticle)]


class _Steps(Scene):
    """A scene run as named steps: tick_<step>(level, dt, since) returns the next step's name or None (stay)."""

    FIRST = ""

    def setup(self, level):
        self.step, self.t0, self.r, self.error = self.FIRST, 0.0, {}, ""

    def tick(self, level, dt):
        if self.error or self.step == "done":
            self.lines = [self.error or self.text()]
            return
        nxt = getattr(self, "tick_" + self.step)(level, dt, self.t - self.t0)
        if nxt is not None:
            self.step, self.t0 = nxt, self.t
        self.lines = [f"{self.step}  {self.status(level)}", self.text()]

    def status(self, level):
        hero = level.player
        return (f"{feet_kind(level)}  sink {sinking.sink_px(hero):.1f}  swimming {hero.swimming}  "
                f"stamina {hero.stamina:.0f}")

    def text(self):
        return "; ".join(f"{k} {v:.2f}" if isinstance(v, float) else f"{k} {v}" for k, v in self.r.items())

    def finished(self):
        if self.error:
            return "fail", self.error
        if self.step != "done":
            return "fail", f"not finished ({self.step}): " + self.text()
        return None


class RunStamina(_Steps):
    """Swimming step 1: running pays stamina.RUN_COST_PER_S, walking nothing. He walks right 1 s, then runs
    right 1 s, from a full bar. Spent while running (paid, plus the part of a point owed) = cost x running
    time, within 10 %."""

    NAME = "run_stamina"
    WATCH = "he walks right, then runs right: the stamina bar falls only while he runs"
    SECONDS = 4.0
    FAST_SECONDS = 4.0
    GRASS = False
    FIRST = "walk"

    def setup(self, level):
        super().setup(level)
        import stamina

        hero = level.player
        hero.stamina = self.full = stamina.max_stamina(hero.stats)
        hero._stamina_owed = 0.0
        self.run_s = 0.0

    def tick_walk(self, level, dt, since):
        hold_keys(level, pygame.K_RIGHT)
        level.player.running = False
        if since >= 1.0:
            self.r["walk spent"] = self.full - level.player.stamina
            self.r["run start"] = level.player.stamina
            return "run"

    def tick_run(self, level, dt, since):
        hero = level.player
        hold_keys(level, pygame.K_RIGHT)
        hero.running = True
        if hero.distance_moved > 0:
            self.run_s += dt
        if since >= 1.0:
            hold_keys(level)
            hero.running = False
            self.r["run s"] = self.run_s
            self.r["run spent"] = self.r["run start"] - hero.stamina + hero._stamina_owed
            return "done"

    def decide(self, level):
        import stamina

        done = self.finished()
        if done:
            return done
        want = stamina.RUN_COST_PER_S * self.r["run s"]
        bad = []
        if self.r["walk spent"] != 0:
            bad.append(f"walking spent {self.r['walk spent']:.2f}")
        if abs(self.r["run spent"] - want) > 0.1 * want:
            bad.append(f"running spent {self.r['run spent']:.2f}, want {want:.2f}")
        return ("fail" if bad else "pass"), self.text() + (" | " + "; ".join(bad) if bad else "")

    def teardown(self, level):
        hold_keys(level)
        level.player.running = False


class WaterWade(_Steps):
    """Swimming step 2: depth. The beach hole (pit): he stands in its shallow band, then in the deep middle:
    sink = sink_frac x height (shallow 0.35, deep 0.70) and speed_mul as footprints.json says. Then he walks
    in from the ground above the hole: down the slope, through the shallows into the deep, never dropped
    under (no entry: a beach is walked into)."""

    NAME = "water_wade"
    WATCH = ("beach: knee deep in the shallows, shoulder deep in the middle; then he walks in from the top, "
             "deeper step by step, no splash")
    SECONDS = 14.0
    FAST_SECONDS = 14.0
    GRASS = False
    HOUR = 14
    FIRST = "shallow"
    RADIUS = 260

    def setup(self, level):
        super().setup(level)
        ry = self.RADIUS * math.sin(math.radians(45))
        self.hole = lay_water_hole(level, "pit", self.RADIUS, ry + 80)
        w = self.hole.layout.water
        # the shallow band's middle at the water's left end: the band is SWIM_SHALLOW_PX across his feet there
        self.spots = {"shallow": self.hole.to_world(w.cx - w.rx + SWIM_SHALLOW_PX / 2, w.cy),
                      "deep": self.hole.to_world(w.cx, w.cy)}
        o = self.hole.layout.opening
        self.top = self.hole.to_world(o.cx, o.cy - o.ry - 30)
        self.placed = False

    def _stand(self, level, name, since, nxt):
        hero = level.player
        if not self.placed:
            put_feet(level, *self.spots[name])
            self.placed = True
            return None
        if since >= 1.5 and abs(sinking.sink_px(hero) - sinking.goal(hero)) < 1e-6:
            self.r[name] = {"kind": feet_kind(level), "sink": round(sinking.sink_px(hero), 3),
                            "speed_mul": round(sinking.speed_mul(hero), 3)}
            self.placed = False
            return nxt

    def tick_shallow(self, level, dt, since):
        return self._stand(level, "shallow", since, "deep")

    def tick_deep(self, level, dt, since):
        return self._stand(level, "deep", since, "walk_in")

    def tick_walk_in(self, level, dt, since):
        hero = level.player
        if not self.placed:
            put_feet(level, *self.top)
            self.placed, self.kinds, self.most = True, [], 0.0
            return None
        hold_keys(level, pygame.K_DOWN)
        kind = feet_kind(level)
        if not self.kinds or self.kinds[-1] != kind:
            self.kinds.append(kind)
        self.most = max(self.most, sinking.sink_px(hero))
        if kind == "deep" and len(self.kinds) > 1 or since >= 8.0:
            hold_keys(level)
            self.r["walked"] = " > ".join(self.kinds)
            self.r["deepest sink"] = self.most
            return "done"

    def decide(self, level):
        done = self.finished()
        if done:
            return done
        h = level.player.mesh_skin.height_px
        mats = surfaces.config()["materials"]
        bad = []
        for name, mat in (("shallow", "shallow_water"), ("deep", "water")):
            r = self.r[name]
            if r["kind"] != name:
                bad.append(f"{name} spot is {r['kind']}")
            if abs(r["sink"] - mats[mat]["sink_frac"] * h) > 1e-2:
                bad.append(f"{name} sink {r['sink']}, want {mats[mat]['sink_frac'] * h:.2f}")
            if abs(r["speed_mul"] - mats[mat]["speed_mul"]) > 1e-3:
                bad.append(f"{name} speed x{r['speed_mul']}, want x{mats[mat]['speed_mul']}")
        if self.r["walked"] != "land > shallow > deep":
            bad.append(f"walked {self.r['walked']}")
        if self.r["deepest sink"] > mats["water"]["sink_frac"] * h + 1e-2:
            bad.append(f"went under walking in: sink {self.r['deepest sink']:.1f}")
        return ("fail" if bad else "pass"), self.text() + (" | " + "; ".join(bad) if bad else "")

    def teardown(self, level):
        clear_water(level)


class WaterSwim(_Steps):
    """Swimming step 3: in the beach hole's deep middle he swims: `swimming`, a cold-water temperature source
    (water, swimming.WATER_K), the tread clip standing. Space and C do nothing (no attack, slide or leap).
    Swimming fast (running) pays stamina.SWIM_FAST_COST_PER_S x swim time (paid plus owed, within 10 %), swim_fast
    clip. Then he swims up out over the beach: not swimming, the water source gone."""

    NAME = "water_swim"
    WATCH = ("he treads water; Space and C do nothing; he swims fast right (bar falls), then swims up and "
             "walks out onto the beach")
    SECONDS = 14.0
    FAST_SECONDS = 14.0
    GRASS = False
    HOUR = 14
    FIRST = "tread"
    RADIUS = 260

    def setup(self, level):
        super().setup(level)
        import stamina

        ry = self.RADIUS * math.sin(math.radians(45))
        self.hole = lay_water_hole(level, "pit", self.RADIUS, ry + 80)
        w = self.hole.layout.water
        put_feet(level, *self.hole.to_world(w.cx - 110, w.cy))
        hero = level.player
        hero.stamina = stamina.max_stamina(hero.stats)
        hero._stamina_owed = 0.0
        self.swim_s = 0.0

    def _clip(self, level, want):
        import player_mesh

        skin = level.player.mesh_skin.skin
        return skin.action, player_mesh.clip_in(skin.pack.ranges, want)

    def tick_tread(self, level, dt, since):
        if since >= 1.5:
            hero = level.player
            state = temperature._state(hero)
            self.r["swimming"] = hero.swimming
            self.r["water source"] = state is not None and "water" in state.sources
            self.r["tread clip"] = "%s (want %s)" % self._clip(level, "tread")
            self.attacked = False
            return "attack"

    def tick_attack(self, level, dt, since):
        hero = level.player
        hold_keys(level, pygame.K_SPACE, pygame.K_c)
        self.attacked = self.attacked or hero.attacking or hero._dash_runtime is not None \
            or hero._leap_runtime is not None or hero._charge_runtime is not None
        if since >= 0.5:
            hold_keys(level)
            self.r["attacked"] = self.attacked
            self.r["fast start"] = hero.stamina
            return "fast"

    def tick_fast(self, level, dt, since):
        hero = level.player
        hold_keys(level, pygame.K_RIGHT)
        hero.running = True
        if hero.distance_moved > 0 and hero.swimming:
            self.swim_s += dt
            if "fast clip" not in self.r and since > 0.3:
                self.r["fast clip"] = "%s (want %s)" % self._clip(level, "swim_fast")
        if since >= 1.2 or not hero.swimming:
            hold_keys(level)
            hero.running = False
            self.r["swim s"] = self.swim_s
            self.r["fast spent"] = self.r["fast start"] - hero.stamina + hero._stamina_owed
            return "out"

    def tick_out(self, level, dt, since):
        hold_keys(level, pygame.K_UP)
        if feet_kind(level) == "land" and since > 0.3 or since >= 8.0:
            hold_keys(level)
            hero = level.player
            state = temperature._state(hero)
            self.r["out on"] = feet_kind(level)
            self.r["swimming after"] = hero.swimming
            self.r["water source after"] = state is not None and "water" in state.sources
            return "done"

    def decide(self, level):
        import stamina

        done = self.finished()
        if done:
            return done
        r, bad = self.r, []
        if not r["swimming"] or not r["water source"]:
            bad.append("not swimming / no water source in the deep")
        got, want = r["tread clip"].split(" (want ")
        if got != want.rstrip(")"):
            bad.append("tread clip " + r["tread clip"])
        if r["attacked"]:
            bad.append("attacked or evaded while swimming")
        if "fast clip" not in r or r["fast clip"].split(" (want ")[0] != r["fast clip"].split(" (want ")[1].rstrip(")"):
            bad.append("swim fast clip " + r.get("fast clip", "never seen"))
        want_spent = stamina.SWIM_FAST_COST_PER_S * r["swim s"]
        if abs(r["fast spent"] - want_spent) > 0.1 * want_spent:
            bad.append(f"swim fast spent {r['fast spent']:.2f}, want {want_spent:.2f}")
        if r["out on"] != "land" or r["swimming after"] or r["water source after"]:
            bad.append("did not get out onto the beach clean")
        return ("fail" if bad else "pass"), self.text() + (" | " + "; ".join(bad) if bad else "")

    def teardown(self, level):
        clear_water(level)


class WaterEdges(_Steps):
    """Swimming step 4: edges. A low edge (flat hole: deep water to the rim): he walks off the ground into it and
    drops in (under to ENTRY_DEPTH_FRAC x height, a splash of spray_count grains); swimming up at the rim he
    stays in the water; V (facing it) climbs out onto the ground, at the walking sink after CLIMB_OUT_S, not
    swimming. A cliff (cliff hole): walking down at its face he never steps onto it; from the water at its
    foot, swimming up never reaches it, and V does nothing."""

    NAME = "water_edges"
    WATCH = ("low edge: he walks off into the water with a splash, can't swim out, V climbs out. Cliff: he "
             "can't walk onto the face; in the water below it he can't swim onto it, V does nothing")
    SECONDS = 22.0
    FAST_SECONDS = 22.0
    GRASS = False
    HOUR = 14
    FIRST = "walk_off"
    RADIUS = 200

    def setup(self, level):
        super().setup(level)
        self.hole = lay_water_hole(level, "flat", self.RADIUS, self.RADIUS + 80)
        o = self.hole.layout.opening
        put_feet(level, *self.hole.to_world(o.cx, o.cy - o.ry - 40))
        self.most, self.kinds, self.splash = 0.0, set(), None

    def tick_walk_off(self, level, dt, since):
        hero = level.player
        hold_keys(level, pygame.K_DOWN)
        self.most = max(self.most, sinking.sink_px(hero))
        if hero.swimming and self.splash is None:         # the frame he went in: the splash was just thrown
            self.splash = len(_grains(level))
        if hero.swimming and not sinking.climbing(hero) or since >= 6.0:
            hold_keys(level)
            self.r["dropped in"] = hero.swimming
            self.r["under"] = self.most / hero.mesh_skin.height_px
            self.r["splash"] = self.splash or 0
            return "swim_up"

    def tick_swim_up(self, level, dt, since):
        hold_keys(level, pygame.K_UP)
        self.kinds.add(feet_kind(level))
        if since >= 2.0:
            hold_keys(level)
            self.r["swam onto"] = "/".join(sorted(self.kinds))
            face(level, 270)
            import swimming

            self.r["V climbs"] = swimming.try_v(level.player)
            return "climbing"

    def tick_climbing(self, level, dt, since):
        import swimming

        hero = level.player
        if since >= swimming.CLIMB_OUT_S + 0.3:
            self.r["out on"] = feet_kind(level)
            self.r["swimming after"] = hero.swimming
            self.r["sink after"] = sinking.sink_px(hero) - sinking.goal(hero)
            ry = self.RADIUS * math.sin(math.radians(45))
            self.hole = lay_water_hole(level, "cliff", self.RADIUS, ry + 60)     # below where he climbed out
            o = self.hole.layout.opening
            put_feet(level, *self.hole.to_world(o.cx, o.cy - o.ry - 30))
            self.kinds = set()
            return "at_face"

    def tick_at_face(self, level, dt, since):
        hold_keys(level, pygame.K_DOWN)
        self.kinds.add(feet_kind(level))
        if since >= 2.0:
            hold_keys(level)
            self.r["walked at the face onto"] = "/".join(sorted(self.kinds))
            lay = self.hole.layout
            put_feet(level, *self.hole.to_world(lay.water.cx, lay.water.cy))
            self.kinds = set()
            return "under_face"

    def tick_under_face(self, level, dt, since):
        if since < 1.5:
            return None
        hold_keys(level, pygame.K_UP)
        self.kinds.add(feet_kind(level))
        if since >= 3.5:
            hold_keys(level)
            import swimming

            self.r["swam at the face onto"] = "/".join(sorted(self.kinds))
            face(level, 270)
            self.r["V at the face"] = swimming.try_v(level.player)
            return "done"

    def decide(self, level):
        import swimming

        done = self.finished()
        if done:
            return done
        r, bad = self.r, []
        if not r["dropped in"] or abs(r["under"] - swimming.ENTRY_DEPTH_FRAC) > 1e-3:
            bad.append(f"drop in: swimming {r['dropped in']}, under {r['under']:.3f} x height")
        if r["splash"] != surfaces.config()["spray_count"]:
            bad.append(f"splash {r['splash']} grains")
        if r["swam onto"] != "deep":
            bad.append(f"swam onto {r['swam onto']}")
        if not r["V climbs"] or r["out on"] != "land" or r["swimming after"] or abs(r["sink after"]) > 1e-3:
            bad.append("V did not climb out clean")
        if "cliff" in r["walked at the face onto"]:
            bad.append("walked onto the cliff face")
        if r["swam at the face onto"] != "deep":
            bad.append(f"swam at the face onto {r['swam at the face onto']}")
        if r["V at the face"]:
            bad.append("V climbed a cliff")
        return ("fail" if bad else "pass"), self.text() + (" | " + "; ".join(bad) if bad else "")

    def teardown(self, level):
        clear_water(level)


class WaterDive(_Steps):
    """Swimming step 5: the dive. The cliff hole: he walks down to the face (stopped), V dives: airborne, then
    on the landing frame under to ENTRY_DEPTH_FRAC x height in the deep water at its foot, a splash of
    spray_count grains, back up to the swim sink over ENTRY_S (summed frame dt, within 2 frames), swimming."""

    NAME = "water_dive"
    WATCH = "he walks to the cliff edge, V: dives out and down into the water with a splash, comes up, treads water"
    SECONDS = 10.0
    FAST_SECONDS = 10.0
    GRASS = False
    HOUR = 14
    FIRST = "to_edge"
    RADIUS = 200

    def setup(self, level):
        super().setup(level)
        ry = self.RADIUS * math.sin(math.radians(45))
        self.hole = lay_water_hole(level, "cliff", self.RADIUS, ry + 60)
        o = self.hole.layout.opening
        put_feet(level, *self.hole.to_world(o.cx, o.cy - o.ry - 30))
        self.air, self.entry_s, self.frames = False, 0.0, 0

    def tick_to_edge(self, level, dt, since):
        import swimming

        hold_keys(level, pygame.K_DOWN)
        if since >= 1.5:
            hold_keys(level)
            face(level, 90)
            self.r["at"] = feet_kind(level)
            self.r["V dives"] = swimming.try_v(level.player)
            return "air" if self.r["V dives"] else "done"

    def tick_air(self, level, dt, since):
        hero = level.player
        self.air = self.air or hero.airborne
        if hero._dive_runtime is None:
            self.r["airborne"] = self.air
            self.r["landing sink"] = sinking.sink_px(hero) / hero.mesh_skin.height_px
            self.r["splash"] = len(_grains(level))
            return "entry"
        if since >= 3.0:
            self.error = "the dive never landed"

    def tick_entry(self, level, dt, since):
        hero = level.player
        if sinking.climbing(hero):
            self.entry_s += dt
            self.frames += 1
            return None
        self.r["entry s"] = self.entry_s
        self.r["frame s"] = self.entry_s / max(self.frames, 1)
        self.r["sink after"] = sinking.sink_px(hero) / hero.mesh_skin.height_px
        self.r["swimming"] = hero.swimming
        self.r["in"] = feet_kind(level)
        return "done"

    def decide(self, level):
        import swimming

        done = self.finished()
        if done:
            return done
        r, bad = self.r, []
        if not r["V dives"]:
            return "fail", "V did not dive: " + self.text()
        if not r["airborne"]:
            bad.append("never airborne")
        if abs(r["landing sink"] - swimming.ENTRY_DEPTH_FRAC) > 1e-3:
            bad.append(f"landing sink {r['landing sink']:.3f} x height")
        if r["splash"] != surfaces.config()["spray_count"]:
            bad.append(f"splash {r['splash']} grains")
        if abs(r["entry s"] - swimming.ENTRY_S) > 2 * r["frame s"]:
            bad.append(f"came up in {r['entry s']:.2f} s, want {swimming.ENTRY_S}")
        if abs(r["sink after"] - surfaces.config()["materials"]["water"]["sink_frac"]) > 1e-3:
            bad.append(f"sink after {r['sink after']:.3f} x height")
        if not r["swimming"] or r["in"] != "deep":
            bad.append("not swimming in deep water")
        return ("fail" if bad else "pass"), self.text() + (" | " + "; ".join(bad) if bad else "")

    def teardown(self, level):
        clear_water(level)


class WaterFloe(_Steps):
    """Swimming step 6: the ice level (the bitter_floe snow cut, PLAN_deep_snow.md 1), air -30. A dive: snow
    with a cliff ahead and deep water past it (found on the classes, then asked of swimming.try_v): V dives,
    he lands swimming in deep water, the water source at the air's -30. A low edge: deep water with snow 2-5
    cells ahead and no cliff between: V climbs out onto the snow, not swimming."""

    NAME = "water_floe"
    WATCH = "ice level: he dives off a floe's cliff into the sea, then climbs out at a low snow edge"
    SECONDS = 16.0
    FAST_SECONDS = 16.0
    GRASS = False
    FIRST = "dive"
    AIR = -30.0
    _DIRS = ((1, 0, 0.0), (0, 1, 90.0), (-1, 0, 180.0), (0, -1, 270.0))    # (dc, dr, screen degrees)

    def setup(self, level):
        super().setup(level)
        try:
            self.rect, self.cls, self.cell = lay_snow_ground(level)
        except FileNotFoundError as missing:
            self.error = f"art missing: {missing}"
            return
        surfaces.enabled = True
        self.air_saved = getattr(level, "air", 0.0)
        temperature.set_air(level, self.AIR, pygame.time.get_ticks(), [level.player])
        clear = clear_of_sprites(level, self.rect, self.cls.shape, self.cell)
        self.dives = self._dive_spots(clear)
        self.edges = self._edge_spots(clear)
        self.r["dive spots"], self.r["low edges"] = len(self.dives), len(self.edges)
        self.placed = False

    def _world(self, r, c):
        return self.rect.left + (c + 0.5) * self.cell, self.rect.top + (r + 0.5) * self.cell

    def _dive_spots(self, clear):
        """(row, col, degrees): land, cliff within 6 cells ahead, deep water past it, the landing 6 cells in."""
        import numpy as np

        cls = self.cls
        rows, cols = cls.shape
        land = ((cls == 1) | (cls == 2)) & clear
        out = []
        for r, c in zip(*np.nonzero(land)):
            for dc, dr, deg in self._DIRS:
                ahead = [cls[r + dr * k, c + dc * k] if 0 <= r + dr * k < rows and 0 <= c + dc * k < cols else 0
                         for k in range(1, 101)]
                first = next((k for k, v in enumerate(ahead) if v not in (1, 2)), None)
                if first is None or first >= 6 or ahead[first] != 3:
                    continue
                water = next((k for k, v in enumerate(ahead) if v == 4), None)
                if water is None or water + 6 >= len(ahead) or any(v != 4 for v in ahead[water:water + 7]):
                    continue
                out.append((int(r), int(c), deg))
        return out[:: max(len(out) // 40, 1)]

    def _edge_spots(self, clear):
        """(row, col, degrees): deep water, snow 2-5 cells ahead with nothing but water before it, snow 4 more."""
        import numpy as np

        cls = self.cls
        rows, cols = cls.shape
        out = []
        for r, c in zip(*np.nonzero((cls == 4) & clear)):
            for dc, dr, deg in self._DIRS:
                ahead = [cls[r + dr * k, c + dc * k] if 0 <= r + dr * k < rows and 0 <= c + dc * k < cols else 0
                         for k in range(1, 11)]
                first = next((k for k, v in enumerate(ahead) if v != 4), None)
                if first is None or not 2 <= first <= 4 or any(v not in (1, 2) for v in ahead[first:first + 5]):
                    continue
                out.append((int(r), int(c), deg))
        return out[:: max(len(out) // 40, 1)]

    def tick_dive(self, level, dt, since):
        import swimming

        hero = level.player
        if not self.dives:
            self.error = "no dive spot in the cut: " + self.text()
            return None
        if not self.placed:
            r, c, deg = self.dives[0]
            put_feet(level, *self._world(r, c))
            face(level, deg)
            self.placed, self.deg = True, deg
            return None
        if since < 0.4:
            return None
        face(level, self.deg)
        if swimming.try_v(hero):
            self.r["dive tries"] = self.r.get("dive tries", 0) + 1
            self.placed = False
            return "dive_air"
        self.r["dive tries"] = self.r.get("dive tries", 0) + 1
        self.dives.pop(0)
        self.placed = False
        if not self.dives:
            self.error = "V never dived: " + self.text()

    def tick_dive_air(self, level, dt, since):
        hero = level.player
        if hero._dive_runtime is None and not sinking.climbing(hero) and since > 0.2:
            state = temperature._state(hero)
            self.r["landed in"] = feet_kind(level)
            self.r["swimming"] = hero.swimming
            src = state.sources.get("water") if state is not None else None
            self.r["water T"] = src[1] if src else None
            return "climb"
        if since >= 4.0:
            self.error = "the dive never came up: " + self.text()

    def tick_climb(self, level, dt, since):
        import swimming

        hero = level.player
        if not self.edges:
            self.error = "no low edge in the cut: " + self.text()
            return None
        if not self.placed:
            r, c, deg = self.edges[0]
            put_feet(level, *self._world(r, c))
            self.placed, self.deg = True, deg
            return None
        if since < 1.5:
            return None
        face(level, self.deg)
        ok = hero.swimming and swimming.try_v(hero)
        self.r["climb tries"] = self.r.get("climb tries", 0) + 1
        self.placed = False
        if ok:
            return "climbing"
        self.edges.pop(0)
        if not self.edges:
            self.error = "V never climbed out: " + self.text()

    def tick_climbing(self, level, dt, since):
        import swimming

        if since >= swimming.CLIMB_OUT_S + 0.3:
            self.r["out on"] = feet_kind(level)
            self.r["swimming after"] = level.player.swimming
            return "done"

    def decide(self, level):
        done = self.finished()
        if done:
            return done
        r, bad = self.r, []
        if r["landed in"] != "deep" or not r["swimming"]:
            bad.append("the dive did not end swimming in deep water")
        if r["water T"] != self.AIR:
            bad.append(f"water source at {r['water T']}, want {self.AIR}")
        if r["out on"] != "land" or r["swimming after"]:
            bad.append("did not climb out onto the snow")
        return ("fail" if bad else "pass"), self.text() + (" | " + "; ".join(bad) if bad else "")

    def teardown(self, level):
        clear_water(level)
        temperature.set_air(level, getattr(self, "air_saved", 0.0), pygame.time.get_ticks(), [level.player])
        clear_test_ground(level)


# Named only. A full combat run does not dig a hole or open the fog circle.
EXTRA_SCENARIOS = (WaterHole, CarryCube, SpellHurl, PrintsGround, PrintsContact, PrintsWalk, PrintsMaterials,
                   PrintsMoves, PrintsLand, SnowClasses, SnowSink, SnowWalk, SnowLand, SnowMonsters, Wave, IceFog,
                   IceFogEscape, IceFogWrong, IceFogGhosts, ArmedReel, ArmedPlay, BlendLook, RunStamina, WaterWade,
                   WaterSwim, WaterEdges, WaterDive, WaterFloe, HeartScene)


# --- conditions ------------------------------------------------------------------------------------

def apply_scene_conditions(level, scene):
    """Turn the scene's GRASS and HOUR into level state. The only place that does this."""
    layout = level.layout_manager
    saved = {"daytime_layout": layout.daytime_layout}
    hour = getattr(scene, "HOUR", None)
    if hour is None:
        level.weather.pinned_hour = None
    else:
        level.weather.pinned_hour = hour
        level.weather.current_time = float(hour)
        layout.daytime_layout = True
        if layout.lighting is None:
            from Lighting import LightingManager
            layout.lighting = LightingManager()
    if getattr(scene, "GRASS", None) is False:
        layout.grass_manager.grass_tiles.clear()
        level.benchmark_runtime.grass_benchmark_enabled = False
    return saved


def clear_scene_conditions(level, saved):
    level.weather.pinned_hour = None
    if saved is not None:
        level.layout_manager.daytime_layout = saved["daytime_layout"]


# --- the driver ----------------------------------------------------------------------------------

class TestSuiteDriver:
    """Level4 calls tick(level, dt) every frame; True when every scene is done."""

    def __init__(self):
        requested = [n for n in RUNTIME.scenario_filter if n and n.lower() != "all"]
        classes = list(SCENARIOS)
        if requested:
            classes += [cls for cls in EXTRA_SCENARIOS if cls.NAME in requested]
        self.queue = [cls for cls in classes if RUNTIME.wants_scenario(cls.NAME)]
        self.total = len(self.queue)
        self.scene = None
        self.state = "start"
        self.hold_left = 0.0
        self.started_ms = 0.0
        self.anchor = None
        self.status = ""
        self.details = ""
        self._saved_conditions = None
        contact_debug.ENABLED = True
        contact_debug.KEEP_MS = 4000

    def _overlay(self, phase, extra=()):
        index = self.total - len(self.queue)
        lines = ["TEST SUITE", f"{index}/{self.total}  {self.scene.NAME}", self.scene.WATCH,
                 f"t = {self.scene.t:4.1f} s"]
        lines += list(self.scene.lines) + list(extra)
        RUNTIME.set_overlay(lines, phase)

    def _reset_hero(self, level):
        hero = level.player
        if self.anchor is None:
            self.anchor = hero.hitbox.center
        hero.hitbox.center = self.anchor
        hero.plant_sprite_on_hitbox()
        hero.velocity.update(0, 0)
        hero.direction.update(0, 0)
        wear(level, ())
        hero.wounds.heal_all()
        now = pygame.time.get_ticks()           # a fresh temperature at mild air, no sun
        level.air = level.sun = 0.0
        temperature.forget(hero, now)
        temperature.join(hero, level, now)
        hero.heat_shade = hero.cold_shade = hero.heat_piece = None
        hero.heat_on_skin = False
        clock = getattr(level, "condition_clock", None)
        if clock is not None:
            for name in ("chilled", "hot_shell", "burning"):
                clock.cure(hero, name)

    def tick(self, level, dt):
        dt = max(0.0, float(dt or 0.0))
        if dt > 1.0:
            dt /= 1000.0                     # some callers pass milliseconds
        if self.state == "start":
            if not self.queue:
                return True
            self.scene = self.queue.pop(0)()
            remove_enemies(level)
            self._reset_hero(level)
            self._saved_conditions = apply_scene_conditions(level, self.scene)
            self.scene.setup(level)
            self.started_ms = time.perf_counter()
            self.state = "run"
        if self.state == "run":
            self.scene.t += dt
            self.scene.tick(level, dt)
            limit = self.scene.FAST_SECONDS if RUNTIME.fast_mode else self.scene.SECONDS
            self._overlay("RUNNING")
            if limit is not None and self.scene.t >= limit:
                self.status, self.details = self.scene.decide(level)
                RUNTIME.record(self.scene.NAME, self.status != "fail", self.details,
                               ms=(time.perf_counter() - self.started_ms) * 1000.0, status=self.status)
                self.hold_left = RUNTIME.hold_seconds
                self.state = "hold"
        if self.state == "hold":
            self.scene.on_hold(level, dt)
            self._overlay(self.status.upper(), [f"{self.status.upper()}: {self.details}"])
            self.hold_left -= dt
            if self.hold_left <= 0:
                clear_scene_conditions(level, self._saved_conditions)
                self._saved_conditions = None
                self.scene.teardown(level)
                remove_enemies(level)
                self.state = "start"
        return False
