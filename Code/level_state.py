"""Level state: what a level holds that differs from its map, as plain data, and back
(docs/game_modes/PLAN_game_modes.md 5.5). Level4.write_state / Level4.read_state call these; the server's
headless level has the same two.

A record is JSON-able (no pygame objects) and holds, first version:
- enemies: every living enemy (id, type, where its feet are, health, and for one spawned in play the
  config it was spawned from), and the map's placed enemies that are dead. A living enemy comes back
  idle where it stood with the health it had.
- spawn_areas: per map spawn area (by its map object id) the time left on its spawn timer and on its
  scale timer, and its spawn number (a time-scaled area doubles it).
- chests: the map chests that are open. Opening a chest spills its loot on the ground; what was not
  taken lies there as ground items.
- items: the map's items that are gone, and every other item on the ground (where, with its data):
  dropped in play, spilled from a chest, and the floor items (Level4._lay_floor_items), which a level
  lays only when it has no record.
- explored: the minimap's explored cells (Minimap.explored_record), when the level has a minimap (not
  on the server); the fog does not start black again when he comes back.
Not in this version: bases, units, resources, neutral characters, flyers, traps.

Every object saved has a lasting id: "map:<object id>" for one from the map (the map's own Tiled
object id), "floor:<n>" for the n-th floor item, "run:<n>" for one made in play (from the level's
RunIds; the next number is kept in the record). Timers are kept as time left, so a level you are not
in is frozen.

The record names the version of its level (level_version: a hash of the map file and the level's entry
in the world file). A record of another version is dropped and logged and the level stays as built;
an id or type the game no longer has is dropped and logged.
"""
import copy
import hashlib
import json
import logging
import os

VERSION = 1

MAP = "map:"
FLOOR = "floor:"
RUN = "run:"

_log = logging.getLogger(__name__)


def map_state_id(object_id):
    """The lasting id of a map object, from its Tiled object id; None when it has none."""
    return None if object_id is None else f"{MAP}{object_id}"


class RunIds:
    """Ids for objects made in play: "run:1", "run:2", ..."""

    def __init__(self, start=1):
        self.n = int(start)

    def next(self):
        out = f"{RUN}{self.n}"
        self.n += 1
        return out

    def at_least(self, n):
        self.n = max(self.n, int(n))


def level_version(map_path, world_entry=None):
    """A hash of the map file and the level's entry in the world file (None: in no world file)."""
    h = hashlib.sha256()
    with open(map_path, "rb") as fh:
        h.update(fh.read())
    h.update(b"\0")
    h.update(json.dumps(world_entry, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    return h.hexdigest()


# --- write ------------------------------------------------------------------------------------------

def write(level):
    """The level's state as plain data."""
    spawner = level.spawner
    lm = level.layout_manager
    living = [_enemy_row(e) for e in _living_enemies(spawner)]
    living_ids = {row["id"] for row in living}
    map_enemies = [map_state_id(cfg.get("_map_object_id")) for cfg in getattr(lm, "placed_enemy_spawns", [])]
    dead_map = sorted({i for i in map_enemies if i is not None and i not in living_ids})
    areas = {}
    for area in spawner.spawn_areas:
        object_id = area["object_info"].get("object_id")
        if object_id is not None:
            areas[str(object_id)] = _area_row(area)
    opened = sorted(c.state_id for c in _chests(lm) if c.opened and c.state_id is not None)
    ground, here = [], set()
    for visual in _ground_items(lm):
        item = visual.item
        if item.state_id is None:
            item.state_id = level.run_ids.next()
        here.add(item.state_id)
        if not item.state_id.startswith(MAP):
            row = _item_row(item, level.item_spawner)
            if row is not None:
                ground.append(row)
    gone = sorted(set(getattr(lm, "map_item_ids", ())) - here)
    record = {
        "version": VERSION,
        "level_version": level.state_version(),
        "next_run_id": level.run_ids.n,
        "enemies": {"living": sorted(living, key=lambda r: r["id"]), "dead_map": dead_map},
        "spawn_areas": areas,
        "chests": {"opened": opened},
        "items": {"gone_map": gone, "ground": sorted(ground, key=lambda r: r["id"])},
    }
    minimap = getattr(level, "minimap", None)
    explored = minimap.explored_record() if minimap is not None else None
    if explored is not None:
        record["explored"] = explored
    return record


def _living_enemies(spawner):
    return [e for e in spawner.enemies
            if not getattr(e, "is_dead", False) and e.alive() and getattr(e, "state_id", None)]


def _enemy_row(enemy):
    from land_edge import feet_point
    x, y = feet_point(enemy)
    row = {"id": enemy.state_id, "type": enemy.monster_name, "feet": [float(x), float(y)],
           "health": enemy.health}
    if not enemy.state_id.startswith(MAP):
        row["config"] = _plain(getattr(enemy, "state_config", {}) or {}, enemy.state_id)
    return row


def _area_row(area):
    from Spawner import SPAWN_SCALE_PERIOD_S
    config = area["config"]
    frequency = config.get("frequency")
    timer_left = max(0.0, float(frequency) - area["spawn_timer"]) if _number(frequency) else 0.0
    row = {"timer_left_s": timer_left,
           "scale_left_s": max(0.0, SPAWN_SCALE_PERIOD_S - area["spawn_scale_timer"])}
    if _number(config.get("spawn_number")):
        row["spawn_number"] = config["spawn_number"]
    return row


def _item_row(item, item_spawner):
    row = {"id": item.state_id, "item_id": item.item_id, "pos": [float(item.pos[0]), float(item.pos[1])],
           "durability": item.durability}
    base = (getattr(item_spawner, "item_mapping", None) or {}).get(item.item_id) or {}
    if item.effect != base.get("effect"):
        row["effect"] = item.effect
    try:
        json.dumps(row)
    except (TypeError, ValueError):
        _log.warning("level state: item %s (%r) is not plain data, not saved", item.state_id, item.item_id)
        return None
    return row


def _plain(data, owner):
    """`data` if it is JSON-able, else only its JSON-able keys (the rest logged)."""
    out = {}
    for key, value in data.items():
        try:
            json.dumps(value)
        except (TypeError, ValueError):
            _log.warning("level state: %s: %r is not plain data, not saved", owner, key)
            continue
        out[key] = copy.deepcopy(value)
    return out


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _chests(lm):
    from InteractableChest import InteractableChest
    return [s for s in lm.visible_sprites if isinstance(s, InteractableChest)]


def _ground_items(lm):
    from ItemVisual import ItemVisual
    return [s for s in lm.visible_sprites if isinstance(s, ItemVisual) and s.alive()]


# --- read -------------------------------------------------------------------------------------------

def read(level, record):
    """Put `record` onto `level`, built a moment ago. False when the record is dropped (not a record of
    this format, or of another version of the level): the level stays as built."""
    if not isinstance(record, dict) or record.get("version") != VERSION:
        _log.warning("level state: not a level record of version %s, dropped", VERSION)
        return False
    if record.get("level_version") != level.state_version():
        _log.warning("level state: %s has changed since it was saved; its saved state dropped",
                     level.layouts_dir)
        return False
    level.run_ids.at_least(record.get("next_run_id", 1))
    _read_enemies(level, record.get("enemies") or {})
    _read_areas(level.spawner, record.get("spawn_areas") or {})
    _read_chests(level, record.get("chests") or {})
    _read_items(level, record.get("items") or {})
    minimap = getattr(level, "minimap", None)
    if minimap is not None and record.get("explored"):
        minimap.set_explored(record["explored"])
    return True


def _read_enemies(level, data):
    from Settings import TILESIZE, monster_data
    from land_edge import place_feet
    spawner = level.spawner
    built = {e.state_id: e for e in _living_enemies(spawner)}
    for state_id in data.get("dead_map", []):
        enemy = built.pop(state_id, None)
        if enemy is not None:
            _remove_enemy(spawner, enemy)
    for row in data.get("living", []):
        state_id, feet = row.get("id"), row.get("feet")
        enemy = built.get(state_id)
        if enemy is None:
            if not state_id or str(state_id).startswith(MAP):
                _log.warning("level state: no enemy %r in the map any more, dropped", state_id)
                continue
            if row.get("type") not in monster_data:
                _log.warning("level state: no enemy type %r any more, %s dropped", row.get("type"), state_id)
                continue
            config = dict(row.get("config") or {})
            config.update(type=row["type"], _state_id=state_id, pos=(feet[0] / TILESIZE, feet[1] / TILESIZE))
            enemy = spawner.spawn_enemy(config)
            if enemy is None or getattr(enemy, "state_id", None) != state_id:
                _log.warning("level state: enemy %s (%r) could not be spawned, dropped", state_id, row["type"])
                continue
        place_feet(enemy, feet)
        enemy.health = row.get("health", enemy.health)


def _remove_enemy(spawner, enemy):
    """Out of the level without dying in it: no loot, no experience, no death effects."""
    import pygame
    import stuck_arrows
    import temperature
    import venom
    from hashRect import HashableRect
    temperature.forget(enemy, pygame.time.get_ticks())
    venom.forget(enemy)
    stuck_arrows.forget(enemy)
    leave_tree = getattr(enemy, "layout_callback_update_quad_tree", None)
    if callable(leave_tree):
        leave_tree(HashableRect(enemy.rect, enemy.id), alive=False, remove_existing=True)
    enemy.kill()
    if enemy in spawner.enemies:
        spawner.enemies.remove(enemy)


def _read_areas(spawner, data):
    from Spawner import SPAWN_SCALE_PERIOD_S
    areas = {str(a["object_info"].get("object_id")): a for a in spawner.spawn_areas}
    for object_id, row in data.items():
        area = areas.get(object_id)
        if area is None:
            _log.warning("level state: no spawn area %s in the map any more, dropped", object_id)
            continue
        config = area["config"]
        frequency = config.get("frequency")
        if _number(frequency):
            area["spawn_timer"] = max(0.0, float(frequency) - row.get("timer_left_s", frequency))
        area["spawn_scale_timer"] = max(0.0, SPAWN_SCALE_PERIOD_S - row.get("scale_left_s", SPAWN_SCALE_PERIOD_S))
        if "spawn_number" in row:
            config["spawn_number"] = row["spawn_number"]


def _read_chests(level, data):
    chests = {c.state_id: c for c in _chests(level.layout_manager) if c.state_id is not None}
    for state_id in data.get("opened", []):
        chest = chests.get(state_id)
        if chest is None:
            _log.warning("level state: no chest %r in the map any more, dropped", state_id)
            continue
        level.show_loot_container_opened(chest)


def _read_items(level, data):
    lm, spawner = level.layout_manager, level.item_spawner
    gone = set(data.get("gone_map", []))
    for visual in _ground_items(lm):
        state_id = visual.item.state_id or ""
        # A map item picked up; a floor item this build laid (the record says which are still there).
        if state_id in gone or state_id.startswith(FLOOR):
            spawner.remove_item(visual.item)
            visual.kill()
    mapping = getattr(spawner, "item_mapping", None) or {}
    for row in data.get("ground", []):
        base = mapping.get(row.get("item_id"))
        if base is None:
            _log.warning("level state: no item %r any more, %s dropped", row.get("item_id"), row.get("id"))
            continue
        config = copy.deepcopy(base)
        if "effect" in row:
            config["effect"] = copy.deepcopy(row["effect"])
        item = spawner.create_item(config, list(row["pos"]))
        item.durability = row.get("durability")
        item.state_id = row["id"]
        lm.add_item_visual(item)
