"""fog_regions.json in a layout folder -> the level's FogRegions."""

import json
import sys
from pathlib import Path

import pygame
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = REPO_ROOT / "Code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from ice_fog import level_regions
from ice_fog.fluid_fog import FOG_GROUND_GAIN


class _Hero:
    def __init__(self):
        self.hitbox = pygame.Rect(0, 0, 20, 20)
        self.velocity = pygame.math.Vector2(0, 0)
        self.direction = pygame.math.Vector2(1, 0)

    def plant_sprite_on_hitbox(self):
        pass


class _Fluid:
    ground_gain = 1.0

    def queue_splat(self, world_pos, **kwargs):
        pass


class _Level:
    def __init__(self):
        self.player = _Hero()
        self.fluid_smoke = _Fluid()


LAYOUT = "some_layout"


def _write(config_dir, regions, layout=LAYOUT):
    (config_dir / f"{layout}.json").write_text(json.dumps({"regions": regions}), encoding="utf-8")


def test_no_file_means_no_regions(tmp_path):
    assert level_regions.load_region_configs("../levels/x/" + LAYOUT, tmp_path) == []
    assert level_regions.load_region_configs("", tmp_path) == []
    assert level_regions.rebuild(_Level(), LAYOUT, config_dir=tmp_path) == []


def test_file_is_named_after_the_layout_folder(tmp_path):
    for layout_dir in ("../levels/Frostreach/" + LAYOUT, "C:\\levels\\" + LAYOUT + "\\", LAYOUT):
        assert level_regions.config_path(layout_dir, tmp_path) == tmp_path / f"{LAYOUT}.json"


def test_the_07_02_region_loads_with_its_lines():
    (config,) = level_regions.load_region_configs("../levels/Frostreach/frostreach_07_02_refined")
    assert (config.circle.cx, config.circle.cy, config.circle.r) == (14200, 4800, 1000)
    from ice_fog.whisper import load_wind_whispers

    lines = load_wind_whispers()
    used = [config.whisper_on_enter, config.whisper_on_step, config.whisper_on_reset,
            config.whisper_on_escape] + [hint.line for hint in config.hints]
    assert [line for line in used if line not in lines] == []


def test_region_circle_and_fields_come_from_the_file(tmp_path):
    _write(tmp_path, [{"circle": {"cx": 900, "cy": 700, "r": 300}, "trap_radius": 120, "retrap": True}])
    (region,) = level_regions.rebuild(_Level(), LAYOUT, config_dir=tmp_path)
    circle = region.ordeal.circle
    assert (circle.cx, circle.cy, circle.r) == (900, 700, 300)
    assert region.config.trap_radius == 120
    assert region.config.retrap is True


def test_a_region_without_a_circle_is_an_error(tmp_path):
    _write(tmp_path, [{"retrap": True}])
    with pytest.raises(ValueError):
        level_regions.load_region_configs(LAYOUT, tmp_path)


def test_layout_change_closes_the_old_regions(tmp_path):
    level = _Level()
    _write(tmp_path, [{"circle": {"cx": 0, "cy": 0, "r": 300}}])
    regions = level_regions.rebuild(level, LAYOUT, config_dir=tmp_path)
    level_regions.tick(regions, 0)                       # hero at 0, 0: trapped, fog on
    assert regions[0].ordeal.tangled
    assert level.fluid_smoke.ground_gain == FOG_GROUND_GAIN
    assert level_regions.rebuild(level, "other_layout", regions, config_dir=tmp_path) == []
    assert level.fluid_smoke.ground_gain == 1.0          # the fluid has its own look back


def test_tick_wraps_the_hero_in_a_file_region(tmp_path):
    level = _Level()
    _write(tmp_path, [{"circle": {"cx": 0, "cy": 0, "r": 300}}])
    regions = level_regions.rebuild(level, LAYOUT, config_dir=tmp_path)
    level_regions.tick(regions, 0)
    level.player.hitbox.center = (340, 0)
    level_regions.tick(regions, 1000)
    assert regions[0].teleports == 1
    assert level.player.hitbox.centerx < 0
