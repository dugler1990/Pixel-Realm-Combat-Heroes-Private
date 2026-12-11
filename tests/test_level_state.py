"""Level state (Code/level_state.py, PLAN_game_modes.md 5.5): a level writes what differs from its map to
plain data, and a level built again reads it back.

Built headless the server's way (Server/headless_level.py) on level 6, the smallest level the headless
tests build. Level 6's map has spawn areas but no chest, map items or placed enemies, so this test adds
them to the map as it is loaded (never to the file), with Tiled object ids of their own; and floor items
for level 6 from a floor list in the test's folder.
"""

import copy
import json
import logging
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (REPO_ROOT / "Code", REPO_ROOT / "Server"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pygame  # noqa: E402
import pytest  # noqa: E402

pygame.init()
pygame.display.set_mode((1280, 720))

from headless_level import build_headless_level  # noqa: E402
import level_state  # noqa: E402
import tmx_layout_manager  # noqa: E402
from ItemVisual import ItemVisual  # noqa: E402
from InteractableChest import InteractableChest  # noqa: E402
from Level4_tmxdev import Level4  # noqa: E402
from land_edge import feet_point, place_feet  # noqa: E402

CHEST_ID, ITEM_A_ID, ITEM_B_ID, ENEMY_A_ID, ENEMY_B_ID = 9001, 9002, 9003, 9004, 9005
CHEST_LOOT = {"guaranteed_drops": [{"item_id": "frost_potion"}, {"item_id": "ice_shard"},
                                   {"item_id": "frozen_fish"}]}
FLOOR_IDS = ["antivenom", "snowflake_charm"]
MONSTER = "raccoon"


class _TestObjectGroup(list):
    """An object layer added to the loaded map (initialize_layout takes layers whose type name holds
    'ObjectGroup')."""

    def __init__(self, name, objects):
        super().__init__(objects)
        self.name = name
        self.visible = True


def _obj(object_id, tile, tmx, **properties):
    return SimpleNamespace(id=object_id, name=None, type=None, image=None, gid=0,
                           x=tile[0] * tmx.tilewidth, y=tile[1] * tmx.tileheight,
                           width=tmx.tilewidth, height=tmx.tileheight, properties=properties)


def _test_layers(tmx):
    enemy = json.dumps({"kind": "enemy", "type": MONSTER})
    return [
        _TestObjectGroup("Interactables", [
            _obj(CHEST_ID, (18, 25), tmx, interactable_type="chest", loot_json=json.dumps(CHEST_LOOT))]),
        _TestObjectGroup("test_items", [
            _obj(ITEM_A_ID, (17, 27), tmx, item_id="frost_potion"),
            _obj(ITEM_B_ID, (18, 27), tmx, item_id="arctic_feather")]),
        _TestObjectGroup("placed_entities", [
            _obj(ENEMY_A_ID, (22, 25), tmx, entity_spawn_config=enemy),
            _obj(ENEMY_B_ID, (23, 26), tmx, entity_spawn_config=enemy)]),
    ]


@pytest.fixture(autouse=True)
def _clean_software_display():
    # As test_headless_level: a clean software display before each real Level4 build.
    pygame.display.quit()
    pygame.display.init()
    pygame.display.set_mode((1280, 720))
    yield


@pytest.fixture
def build(monkeypatch, tmp_path):
    floor = tmp_path / "floor_items.json"
    floor.write_text(json.dumps({"6": FLOOR_IDS}), encoding="utf-8")
    monkeypatch.setattr(Level4, "FLOOR_ITEMS_PATH", str(floor))
    real_load = tmx_layout_manager.load_pygame

    def load(path):
        tmx = real_load(path)
        tmx.layers.extend(_test_layers(tmx))
        return tmx

    monkeypatch.setattr(tmx_layout_manager, "load_pygame", load)
    timings = []

    def _build():
        t0 = time.perf_counter()
        level = build_headless_level(level_number=6)   # is_server=True: the server's way
        timings.append(time.perf_counter() - t0)
        return level

    yield _build
    print(f"\n[level_state] level 6 builds: {', '.join(f'{t:.1f} s' for t in timings)}")


# --- helpers ---------------------------------------------------------------------------------------

def _enemies(level):
    return {e.state_id: e for e in level.spawner.enemies if not e.is_dead}


def _ground(level):
    return {v.item.state_id: v for v in level.layout_manager.visible_sprites
            if isinstance(v, ItemVisual) and v.alive()}


def _chests(level):
    return {s.state_id: s for s in level.layout_manager.visible_sprites if isinstance(s, InteractableChest)}


def _chest(level):
    """The chest this test adds (level 6's map has chests of its own too)."""
    return _chests(level)[f"map:{CHEST_ID}"]


def _area(level):
    """The first spawn area with a frequency (level 6's map has several)."""
    return next(a for a in level.spawner.spawn_areas if a["config"].get("frequency"))


def _spawn_as_an_area(level, area, tile):
    """An enemy spawned the way Spawner.handle_spawn_areas spawns one."""
    return level.spawner.spawn_enemy({
        "type": MONSTER, "pos": tile, "fire_projectile": level.fire_projectile, "special_attacks": None,
        "_spawn_source_object_id": area["object_info"]["object_id"],
        "spawn_team_id": area["config"].get("spawn_team_id"),
    })


def _pick_up(level, visual):
    """As Level4.handle_item_collection does when the hero walks over it."""
    assert level.player.pickup_item(visual.item)
    level.item_spawner.remove_item(visual.item)
    visual.kill()


def _play(level):
    """Play in level 6: returns what the test then expects to find."""
    area = _area(level)
    run = [_spawn_as_an_area(level, area, (20 + n, 24)) for n in range(3)]
    enemies = _enemies(level)

    # Ids: the map's own object ids for map objects, run-time ids for the rest.
    assert {f"map:{ENEMY_A_ID}", f"map:{ENEMY_B_ID}"} <= set(enemies)
    assert [e.state_id for e in run] == ["run:1", "run:2", "run:3"]
    chests = _chests(level)
    assert len(chests) > 1 and all(sid.startswith("map:") for sid in chests)
    ground = _ground(level)
    assert {f"map:{ITEM_A_ID}", f"map:{ITEM_B_ID}", "floor:0", "floor:1"} <= set(ground)
    assert level.layout_manager.map_item_ids == {f"map:{ITEM_A_ID}", f"map:{ITEM_B_ID}"}

    # Two killed: one the map placed, one an area spawned.
    for enemy in (enemies[f"map:{ENEMY_A_ID}"], run[0]):
        enemy.health = 0
        enemy.die()
    level.check_enemy_deaths()
    # One hurt and moved.
    run[1].health = 7
    place_feet(run[1], (feet_point(run[1])[0] + 333, feet_point(run[1])[1] + 111))

    # The chest opened and one thing of its loot taken; a map item and a floor item picked up.
    before = set(_ground(level))
    level._open_loot_container(_chest(level))
    spilled = sorted(set(_ground(level)) - before)
    assert len(spilled) == 3
    _pick_up(level, _ground(level)[spilled[0]])
    _pick_up(level, _ground(level)[f"map:{ITEM_A_ID}"])
    _pick_up(level, _ground(level)["floor:1"])

    # An item dropped in play, with data of its own.
    coin = copy.deepcopy(level.item_spawner.item_mapping["gold_coin"])
    coin["effect"] = {"gold": 37}
    dropped = level.item_spawner.create_item(coin, [4321.0, 3210.0])
    level.layout_manager.add_item_visual(dropped)

    # The area's timers part way.
    area["spawn_timer"] = area["config"]["frequency"] - 3.0
    area["spawn_scale_timer"] = 4.0
    return {"dead": {f"map:{ENEMY_A_ID}", run[0].state_id}, "hurt": run[1].state_id,
            "taken": {spilled[0], f"map:{ITEM_A_ID}", "floor:1"}, "left": set(spilled[1:]),
            "dropped": dropped.state_id, "area": area["object_info"]["object_id"]}


# --- tests -----------------------------------------------------------------------------------------

def test_a_level_written_and_built_again_is_as_it_was_left(build, caplog):
    level = build()
    expect = _play(level)
    record = json.loads(json.dumps(level.write_state()))     # plain data: JSON both ways
    living = {e.state_id: (feet_point(e), e.health) for e in _enemies(level).values()}
    ground = {sid: (list(v.item.pos), v.item.item_id, v.item.effect) for sid, v in _ground(level).items()}
    assert record["enemies"]["dead_map"] == [f"map:{ENEMY_A_ID}"]
    assert record["chests"]["opened"] == [f"map:{CHEST_ID}"]
    assert record["items"]["gone_map"] == [f"map:{ITEM_A_ID}"]
    assert record["spawn_areas"][str(expect["area"])]["timer_left_s"] == pytest.approx(3.0)
    del level

    again = build()
    # As built: the map's objects all back, nothing of the play.
    assert f"map:{ENEMY_A_ID}" in _enemies(again) and not _chest(again).opened
    assert {f"map:{ITEM_A_ID}", "floor:1"} <= set(_ground(again))

    # Another version of the level: dropped, logged, the level stays as built.
    other = dict(record, level_version="not this level")
    with caplog.at_level(logging.WARNING, logger="level_state"):
        assert again.read_state(other) is False
    assert "has changed since it was saved" in caplog.text
    assert f"map:{ENEMY_A_ID}" in _enemies(again) and not _chest(again).opened

    assert again.read_state(record) is True
    enemies = _enemies(again)
    # Killed enemies stay dead; the living are where they were with the health they had.
    assert set(enemies) == set(living) and not expect["dead"] & set(enemies)
    for sid, (feet, health) in living.items():
        assert feet_point(enemies[sid]) == pytest.approx(feet) and enemies[sid].health == health
    assert enemies[expect["hurt"]].health == 7
    assert enemies[expect["hurt"]].status == "idle"
    # The opened chest stays open, out of reach of Space; what was taken is gone, the rest lies there.
    chest = _chest(again)
    assert chest.opened and chest not in again.layout_manager.environment_interactables
    now = _ground(again)
    assert set(now) == set(ground)
    assert not expect["taken"] & set(now) and expect["left"] <= set(now)
    for sid, (pos, item_id, effect) in ground.items():
        assert (list(now[sid].item.pos), now[sid].item.item_id, now[sid].item.effect) == (pos, item_id, effect)
    assert now[expect["dropped"]].item.effect == {"gold": 37}
    # Timers go on with their time left.
    area = next(a for a in again.spawner.spawn_areas if a["object_info"]["object_id"] == expect["area"])
    assert area["config"]["frequency"] - area["spawn_timer"] == pytest.approx(3.0)
    # Written again at once: the same record (nothing lost or added by the trip).
    assert json.loads(json.dumps(again.write_state())) == record

    # The area's timer: away for as long as you like, the level is frozen; back, nothing comes before
    # its time left, and no killed enemy ever comes back (a new spawn is a new enemy, new id).
    reference = SimpleNamespace(rect=pygame.Rect(0, 0, 1, 1))
    oi = area["object_info"]
    reference.rect.center = (int(oi["rect_x_px"] + oi["rect_w_px"] / 2), int(oi["rect_y_px"] + oi["rect_h_px"] / 2))
    count = len(_enemies(again))
    again.spawner.handle_spawn_areas(reference, 2.9)
    assert len(_enemies(again)) == count
    again.spawner.handle_spawn_areas(reference, 0.2)          # its time comes: the area spawns as in play
    after = _enemies(again)
    assert len(after) > count
    assert not expect["dead"] & set(after)
    assert all(int(sid.split(":")[1]) >= record["next_run_id"] for sid in set(after) - set(living))


def test_unknown_ids_are_dropped_and_logged_never_a_crash(build, caplog):
    level = build()
    _spawn_as_an_area(level, _area(level), (20, 24))
    record = json.loads(json.dumps(level.write_state()))
    bad = copy.deepcopy(record)
    bad["enemies"]["living"].append({"id": "run:900", "type": "no_such_monster", "feet": [100.0, 100.0],
                                     "health": 5, "config": {}})
    bad["enemies"]["living"].append({"id": "map:777777", "type": MONSTER, "feet": [100.0, 100.0], "health": 5})
    bad["enemies"]["dead_map"].append("map:888888")
    bad["items"]["ground"].append({"id": "run:901", "item_id": "no_such_item", "pos": [1.0, 2.0],
                                   "durability": None})
    bad["chests"]["opened"].append("map:666666")
    bad["spawn_areas"]["424242"] = {"timer_left_s": 1.0, "scale_left_s": 1.0}
    del level

    again = build()
    with caplog.at_level(logging.WARNING, logger="level_state"):
        assert again.read_state(bad) is True
    for text in ("no enemy type 'no_such_monster'", "no enemy 'map:777777'", "no item 'no_such_item'",
                 "no chest 'map:666666'", "no spawn area 424242"):
        assert text in caplog.text
    assert json.loads(json.dumps(again.write_state())) == record
    assert again.read_state({"version": 99}) is False


def test_run_ids_and_map_ids():
    ids = level_state.RunIds()
    assert [ids.next(), ids.next()] == ["run:1", "run:2"]
    ids.at_least(10)
    assert ids.next() == "run:10"
    ids.at_least(3)
    assert ids.next() == "run:11"
    assert level_state.map_state_id(42) == "map:42" and level_state.map_state_id(None) is None


def test_level_version_is_the_map_and_its_world_entry(tmp_path):
    path = tmp_path / "map.tmx"
    path.write_bytes(b"<map/>")
    base = level_state.level_version(str(path), {"level_folder": "x"})
    assert base == level_state.level_version(str(path), {"level_folder": "x"})
    assert base != level_state.level_version(str(path), {"level_folder": "y"})
    assert base != level_state.level_version(str(path), None)
    path.write_bytes(b"<map />")
    assert base != level_state.level_version(str(path), {"level_folder": "x"})
