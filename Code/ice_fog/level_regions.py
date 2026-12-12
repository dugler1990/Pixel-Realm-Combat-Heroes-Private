"""The fog regions of a layout: `Code/config/fog_regions/<layout folder name>.json`.

    {"regions": [ {"circle": {"cx": 0, "cy": 0, "r": 0}, ...region config fields... } ]}

Circle in world px. Fields: Code/NOTES_ice_fog_test_plan.md, "Region config". A side file, not a
Tiled layer: the painted maps are generated, and a hand-made layer would not survive that. Not in
the layout folder: most painted layout folders are not in git.

The level calls rebuild() at the end of start_map, and tick() then draw() every unpaused frame.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable, Iterable, List, Optional

from ice_fog.config import FogOrdealConfig, ordeal_config_from_dict
from ice_fog.runtime import FogRegion

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config" / "fog_regions"


def config_path(layout_dir, config_dir=None) -> Optional[Path]:
    """Where the regions of this layout are written. None: no layout."""
    if not layout_dir:
        return None
    name = Path(str(layout_dir).rstrip("/\\")).name
    return Path(config_dir or CONFIG_DIR) / f"{name}.json"


def load_region_configs(layout_dir, config_dir=None) -> List[FogOrdealConfig]:
    """The layout's region configs. No file: no regions."""
    path = config_path(layout_dir, config_dir)
    if path is None or not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [ordeal_config_from_dict(entry) for entry in data.get("regions") or []]


def hero_walkable(level) -> Optional[Callable[[float, float], bool]]:
    """walkable(x, y) from the layout's walk grid for the hero's footprint (built here if the layout
    did not). None: no grid."""
    cache = getattr(getattr(level, "layout_manager", None), "walk_grid_cache", None)
    hitbox = getattr(getattr(level, "player", None), "hitbox", None)
    if cache is None or hitbox is None:
        return None
    cache.prewarm_at_load([(hitbox.width, hitbox.height)])
    grid = cache.get(hitbox.width, hitbox.height)
    if grid is None:
        return None
    return lambda x, y: grid.is_walkable(*grid.world_to_cell(x, y))


def rebuild(level, layout_dir, old: Iterable[FogRegion] = (), config_dir=None) -> List[FogRegion]:
    """Close the regions of the layout that is going, build those of the layout that is here."""
    for region in old or ():
        region.close()
    install_aggro_veto(level)
    configs = load_region_configs(layout_dir, config_dir)
    if not configs:
        return []
    walkable = hero_walkable(level)
    return [FogRegion(level, config, walkable=walkable) for config in configs]


def install_aggro_veto(level) -> None:
    """Once per level: the resolver asks the level's fog regions before an enemy chases anyone."""
    resolver = getattr(level, "interaction_resolver", None)
    vetoes = getattr(resolver, "aggro_vetoes", None)
    if vetoes is None or getattr(level, "_fog_aggro_veto", None) in vetoes:
        return

    def veto(source, target):
        return any(region.hides(source, target) for region in getattr(level, "fog_regions", None) or ())

    level._fog_aggro_veto = veto
    vetoes.append(veto)


def tick(regions: Iterable[FogRegion], now_ms: int) -> None:
    for region in regions or ():
        region.tick(now_ms)


def draw(regions: Iterable[FogRegion], backend) -> None:
    """Screen overlays of the regions (the white-out). Over the world, under the UI."""
    for region in regions or ():
        region.draw(backend)
