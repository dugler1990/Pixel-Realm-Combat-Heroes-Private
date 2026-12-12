"""FogRegion: the ordeal's events applied to a level (hero moved, whisper pushed, fog on and off)."""

import json
import sys
from pathlib import Path

import pygame

REPO_ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = REPO_ROOT / "Code"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "ice_fog"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from ice_fog.config import ordeal_config_from_dict
from ice_fog.fluid_fog import FOG_GROUND_GAIN
from ice_fog.runtime import FogRegion


class _Hero:
    def __init__(self, x, y):
        self.hitbox = pygame.Rect(0, 0, 20, 20)
        self.hitbox.center = (x, y)
        self.velocity = pygame.math.Vector2(0, 0)
        self.direction = pygame.math.Vector2(1, 0)
        self.planted = 0

    def plant_sprite_on_hitbox(self):
        self.planted += 1


class _Dialogue:
    def __init__(self):
        self.lines = []

    def push_whisper_line(self, line_id, now_ms):
        self.lines.append(line_id)


class _Fluid:
    def __init__(self):
        self.ground_gain = 1.0
        self.splats = 0

    def queue_splat(self, world_pos, *, amount=1.0, radius_px=48.0, rise=0.35):
        self.splats += 1


class _Level:
    def __init__(self, x=200, y=200):
        self.player = _Hero(x, y)
        self.dialogue = _Dialogue()
        self.fluid_smoke = _Fluid()


def _region(name="ordeal_wrap.json", walkable=None, **changes):
    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    data.update(changes)
    level = _Level()
    return level, FogRegion(level, ordeal_config_from_dict(data), walkable=walkable)


def test_wrap_moves_the_hero_and_whispers_once():
    level, region = _region()
    region.tick(0)                                    # trapped at the centre
    level.player.hitbox.center = (400, 200)           # walks out east
    level.player.velocity.update(3, 0)
    region.tick(1000)
    hero = level.player
    assert hero.hitbox.centerx < 200                  # west side
    assert region.ordeal.circle.is_inside(*hero.hitbox.center)
    assert (hero.velocity.length(), hero.direction.length()) == (0, 0)
    assert hero.planted == 1
    assert region.teleports == 1
    assert region.last_chord[0] == (400, 200)
    for t in (2000, 3000):
        region.tick(t)
    assert level.dialogue.lines == ["fog_enter"]


def test_cooldown_also_moves_the_hero_back_in():
    level, region = _region()
    region.tick(0)
    level.player.hitbox.center = (400, 200)
    region.tick(1000)
    level.player.hitbox.center = (400, 200)           # out again 100 ms later
    region.tick(1100)
    assert region.ordeal.circle.is_inside(*level.player.hitbox.center)
    assert region.teleports == 1


def test_landing_is_pulled_in_until_he_can_stand():
    # Nothing west of x = 150 is walkable.
    level, region = _region(walkable=lambda x, y: x >= 150)
    region.tick(0)
    level.player.hitbox.center = (400, 200)
    region.tick(1000)
    assert 150 <= level.player.hitbox.centerx < 158   # first inset step (8) that is walkable


def test_thrown_hero_is_no_sequence_step():
    level, region = _region("ordeal_sequence.json")
    region.tick(0)
    level.player.hitbox.center = (200, -50)
    level.player.direction.update(0, 0)               # no input: knocked out
    events = region.tick(1000)
    assert "teleported" in [e["type"] for e in events]
    assert "sequence_step" not in [e["type"] for e in events]


def test_fog_takes_the_fluid_and_gives_it_back():
    level, region = _region()
    region.tick(0)
    assert level.fluid_smoke.ground_gain == FOG_GROUND_GAIN
    assert level.fluid_smoke.splats > 0
    region.close()
    assert level.fluid_smoke.ground_gain == 1.0


def test_fog_clears_after_an_escape_unless_told_to_stay():
    for stay, want in ((False, 1.0), (True, FOG_GROUND_GAIN)):
        level, region = _region(release_after_wraps=1, fog_after_escape=stay)
        region.tick(0)
        level.player.hitbox.center = (400, 200)
        events = region.tick(1000)
        assert any(e["type"] == "escaped" for e in events)
        region.tick(1100)
        assert level.fluid_smoke.ground_gain == want, stay


# --- the puzzle (docs/PLAN_ice_fog.md step 4) ---

from ice_fog.runtime import WIND_TOWARD


class _Weather:
    def __init__(self):
        self.wind_direction = 33.0
        self.wind_intensity = 1.5


def _puzzle():
    level, region = _region("ordeal_puzzle.json")
    level.weather = _Weather()
    return level, region


def _walk_out(level, region, heading, now_ms):
    """From the centre, walk out of the circle one way. Returns the tick's event types."""
    dx, dy = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}[heading]
    level.player.hitbox.center = (200, 200)
    level.player.direction.update(dx, dy)
    region.tick(now_ms)
    level.player.hitbox.center = (200 + dx * 140, 200 + dy * 140)
    level.player.direction.update(dx, dy)
    return [e["type"] for e in region.tick(now_ms + 500)]


def test_wind_points_to_the_next_right_step_and_is_given_back():
    level, region = _puzzle()
    region.tick(0)
    assert level.weather.wind_direction == WIND_TOWARD["N"]
    assert level.weather.wind_intensity == 8.0
    _walk_out(level, region, "N", 1000)
    assert level.weather.wind_direction == WIND_TOWARD["E"]
    _walk_out(level, region, "E", 2000)
    assert level.weather.wind_direction == WIND_TOWARD["N"]
    types = _walk_out(level, region, "N", 3000)
    assert "escaped" in types and "teleported" not in types
    assert (level.weather.wind_direction, level.weather.wind_intensity) == (33.0, 1.5)
    assert level.dialogue.lines == ["fog_enter", "fog_step", "fog_step", "fog_escape"]
    assert region.teleports == 2
    assert not region.ordeal.circle.is_inside(*level.player.hitbox.center)


def test_wrong_step_turns_the_wind_back_to_the_first():
    level, region = _puzzle()
    region.tick(0)
    _walk_out(level, region, "N", 1000)
    types = _walk_out(level, region, "S", 2000)              # wrong: E was next
    assert "sequence_reset" in types and "escaped" not in types
    assert level.weather.wind_direction == WIND_TOWARD["N"]
    assert level.dialogue.lines[-1] == "fog_reset"
    assert region.ordeal.tangled


def test_hints_then_release_if_he_never_solves_it():
    level, region = _puzzle()
    region.tick(0)
    for i in range(10):
        types = _walk_out(level, region, "S", 1000 * (i + 1))   # always wrong
    assert "fog_hint_wind" in level.dialogue.lines
    assert "fog_hint_follow" in level.dialogue.lines
    assert "escaped" in types
    assert not region.ordeal.tangled
    assert level.weather.wind_direction == 33.0


def test_close_gives_the_wind_back():
    level, region = _puzzle()
    region.tick(0)
    region.close()
    assert (level.weather.wind_direction, level.weather.wind_intensity) == (33.0, 1.5)


def test_fog_wind_scale_from_the_config():
    level, region = _puzzle()
    region.tick(0)
    assert level.fluid_smoke.wind_scale == 0.10


# --- the white-out over the jump (docs/PLAN_ice_fog.md step 5) ---


class _Backend:
    def __init__(self):
        self.fills = []

    def fill(self, color, rect=None, flags=0):
        self.fills.append(color)


def test_no_whiteout_unless_the_config_asks():
    level, region = _region()
    region.tick(0)
    level.player.hitbox.center = (310, 200)            # 110 of r 120 from the centre
    region.tick(100)
    assert region.whiteout == 0.0
    backend = _Backend()
    region.draw(backend)
    assert backend.fills == []


def test_whiteout_grows_toward_the_ring_and_is_full_on_both_ends_of_a_jump():
    # r 120, inset 8: none inside 0.5 r = 60, full from 112.
    level, region = _region(whiteout_from_frac=0.5, whiteout_fade_ms=600)
    hero = level.player
    region.tick(0)
    assert region.whiteout == 0.0                      # at the centre
    hero.hitbox.center = (260, 200)
    region.tick(100)
    assert region.whiteout == 0.0                      # at 60
    hero.hitbox.center = (286, 200)
    region.tick(200)
    assert region.whiteout == 0.5                      # at 86, halfway
    hero.hitbox.center = (313, 200)
    region.tick(300)
    assert region.whiteout == 1.0                      # at 113, just inside the ring
    hero.hitbox.center = (330, 200)                    # out: the jump
    region.tick(1000)
    assert region.teleports == 1
    assert region.whiteout == 1.0                      # landed at 112 on the far side
    backend = _Backend()
    region.draw(backend)
    assert backend.fills == [(255, 255, 255, 255)]


def test_whiteout_clears_over_the_fade_once_he_is_free():
    level, region = _region(whiteout_from_frac=0.5, whiteout_fade_ms=600, release_after_wraps=1)
    region.tick(0)
    level.player.hitbox.center = (330, 200)
    events = region.tick(1000)                         # wraps, and that frees him
    assert any(e["type"] == "escaped" for e in events)
    assert region.whiteout == 1.0                      # no pop on the frame he is freed
    region.tick(1300)
    assert region.whiteout == 0.5
    region.tick(1700)
    assert region.whiteout == 0.0


# --- fog thins with each right step; splats where the camera looks ---


def test_fog_thins_with_each_right_step_and_comes_back_on_a_reset():
    level, region = _region("ordeal_puzzle.json", fog_thin_per_step=0.25)
    level.weather = _Weather()
    full = region.drip.amount
    region.tick(0)
    assert region.fog_thickness() == 1.0
    _walk_out(level, region, "N", 1000)
    assert region.fog_thickness() == 0.75
    assert region.drip.amount == full * 0.75
    _walk_out(level, region, "S", 2000)                   # wrong: back to full
    assert region.fog_thickness() == 1.0
    assert region.drip.amount == full


def test_thickness_stays_full_without_the_option():
    level, region = _puzzle()
    region.tick(0)
    _walk_out(level, region, "N", 1000)
    assert region.fog_thickness() == 1.0


def test_splats_land_inside_the_view_and_the_circle():
    from ice_fog.fluid_fog import random_point_in_view
    from ice_fog.geometry import FogCircle

    circle = FogCircle(0, 0, 1000)
    view = (200, -100, 300, 200)
    for _ in range(200):
        pos = random_point_in_view(circle, view)
        assert pos is not None
        assert 200 <= pos[0] <= 500 and -100 <= pos[1] <= 100
        assert circle.distance(*pos) < 1000
    assert random_point_in_view(circle, (5000, 5000, 10, 10)) is None   # view outside the fog


# --- the fog's own ghosts; enemies outside lose track of him (docs/PLAN_ice_fog.md step 7) ---


class _Enemy:
    _ids = 0

    def __init__(self, x=0, y=0):
        _Enemy._ids += 1
        self.id = _Enemy._ids
        self.hitbox = pygame.Rect(0, 0, 20, 20)
        self.hitbox.center = (x, y)
        self.rect = self.hitbox
        self.alive_flag = True
        self._aggro_target_cache = "someone"

    def plant_sprite_on_hitbox(self):
        pass

    def alive(self):
        return self.alive_flag

    def kill(self):
        self.alive_flag = False


class _Spawner:
    def __init__(self):
        self.enemies = []

    def spawn_enemy(self, config, pos=None):
        enemy = _Enemy()
        enemy.type = config["type"]
        self.enemies.append(enemy)
        return enemy


def _ghost_region(**changes):
    level, region = _region(ghosts=[{"type": "ice_ghost", "count": 3}], **changes)
    level.spawner = _Spawner()
    return level, region


def test_ghosts_spawn_inside_when_he_is_trapped_and_go_when_he_is_free():
    level, region = _ghost_region(release_after_wraps=1)
    outsider = _Enemy(600, 600)
    level.spawner.enemies.append(outsider)
    region.tick(0)
    assert len(region.ghosts) == 3
    assert all(region.ordeal.circle.is_inside(*g.hitbox.center) for g in region.ghosts)
    assert all(g.fog_region is region for g in region.ghosts)
    assert outsider._aggro_target_cache is None             # chooses again: he is hidden
    ghosts = list(region.ghosts)
    level.player.hitbox.center = (400, 200)                  # out: wraps, and that frees him
    region.tick(1000)
    assert region.ghosts == []
    assert not any(g.alive() for g in ghosts)


def test_a_ghost_that_leaves_the_ring_is_put_back_inside():
    level, region = _ghost_region()
    region.tick(0)
    ghost = region.ghosts[0]
    ghost.hitbox.center = (500, 200)                         # 300 east of the centre, r 120
    region.tick(100)
    circle = region.ordeal.circle
    assert circle.is_inside(*ghost.hitbox.center)
    assert circle.distance(*ghost.hitbox.center) > circle.r - 10


def test_who_may_chase_whom():
    level, region = _ghost_region()
    hero = level.player
    outsider = _Enemy(600, 600)
    insider = _Enemy(220, 200)
    region.tick(0)                                           # trapped
    ghost = region.ghosts[0]
    assert region.hides(outsider, hero)                      # outside: lost track of him
    assert not region.hides(insider, hero)                   # inside with him: sees him
    assert not region.hides(ghost, hero)
    stranger = _Enemy(700, 700)
    assert region.hides(ghost, stranger)                     # ghosts chase nothing outside
    region.ordeal.complete_escape()
    assert not region.hides(outsider, hero)                  # free: everyone sees him again


def test_the_level_veto_asks_every_region(tmp_path):
    from ice_fog import level_regions

    class _Resolver:
        aggro_vetoes = []

    level, region = _ghost_region()
    level.interaction_resolver = _Resolver()
    level.fog_regions = [region]
    level_regions.install_aggro_veto(level)
    level_regions.install_aggro_veto(level)                  # once only
    assert len(level.interaction_resolver.aggro_vetoes) == 1
    veto = level.interaction_resolver.aggro_vetoes[0]
    region.tick(0)
    assert veto(_Enemy(600, 600), level.player)
    assert not veto(_Enemy(210, 200), level.player)


# --- he dies while trapped ---


def test_death_lets_him_go_untrapped_and_the_fog_can_take_him_again():
    level, region = _ghost_region()
    level.weather = _Weather()
    region.tick(0)
    assert region.ordeal.tangled and len(region.ghosts) == 3
    level.player.hitbox.center = (300, 200)
    region.tick(500)
    level.player_dead = True
    events = region.tick(1000)
    assert [e["type"] for e in events] == ["dropped"]
    assert not region.ordeal.tangled and not region.ordeal.released
    assert region.ghosts == []
    level.player_dead = False
    level.player.hitbox.center = (900, 900)                  # back at a spawn point, outside
    assert region.tick(1500) == []
    assert level.player.hitbox.center == (900, 900)          # not wrapped back into the fog
    level.player.hitbox.center = (200, 200)                  # walks in again: trapped again
    assert "entered" in [e["type"] for e in region.tick(2000)]


def test_fog_look_from_the_config_and_given_back():
    level, region = _region(fog_rgb=[0.9, 0.9, 0.95], fog_alpha_cap=0.9, fog_gain=3.0)
    fluid = level.fluid_smoke
    fluid.cool_rgb = fluid.warm_rgb = (0.1, 0.1, 0.1)
    fluid.ground_alpha_cap = 0.5
    region.tick(0)
    assert fluid.cool_rgb == (0.9, 0.9, 0.95) and fluid.warm_rgb == (0.9, 0.9, 0.95)
    assert fluid.ground_alpha_cap == 0.9 and fluid.ground_gain == 3.0
    region.close()
    assert fluid.cool_rgb == (0.1, 0.1, 0.1) and fluid.ground_alpha_cap == 0.5
