"""PUBLISH, THIS PC: the finished map -> a playable level, with the player spawn.
    python -X utf8 -I publish.py <map PNG>
From the level file: slug, title, spawn [x, y] (map px), publish.repo (the checkout the game is played from) and
publish.slot (null = next free). A slug already in the game is refused (no level is ever replaced) unless
--replace is given. Same call as the level web app
(world_levels.review_web._publish_playable, template ice_wall_gate: a bare map, ground picture only). Then writes the
player spawn into the new map.tmx (the template has none) and checks it is on land (inside the landmass polygon, or
in a land tile of land_keep). Takes ~15 min for a full map. Changes Code/LevelSelection.py and Code/level_layouts.py
and adds the card in publish.repo; the level folder levels/Frostreach/<slug>/ is large: add it to .gitignore there."""
import json, os, re, sys
from pathlib import Path
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
from config import TILE, load_level, tile_names  # noqa: E402

LV = load_level()
png = Path(sys.argv[1]).resolve()
sx, sy = LV["spawn"] if isinstance(LV.get("spawn"), list) else (None, None)
if sx is None:
    raise SystemExit("level file: spawn [x, y] not set")
if LV.get("landmass_polygon"):
    from shapely.geometry import Point, Polygon
    on_land = Polygon(json.load(open(LV["landmass_polygon"]))["polygon"]).contains(Point(sx, sy))
else:
    keep = set(json.load(open(os.path.join(os.path.dirname(LV["_path"]), LV["land_keep"])))["keep"])
    on_land = any(n in keep and x <= sx < x + TILE and y <= sy < y + TILE for n, x, y in tile_names(*LV["map_px"]))
if not on_land:
    raise SystemExit(f"spawn {sx},{sy} is not on land: choose another in the level file")
repo = Path(LV["publish"]["repo"])
slot = LV["publish"].get("slot")
# Never replace a level by accident: a level of this slug already in the game -> stop, unless --replace is given.
already = (repo / "levels" / "Frostreach" / LV["slug"]).exists() or \
    f"# {LV['slug']}" in (repo / "Code" / "LevelSelection.py").read_text(encoding="utf-8")
if already and "--replace" not in sys.argv:
    raise SystemExit(f"level {LV['slug']} is already in the game (levels/Frostreach/{LV['slug']}): not replaced. Give the "
                     f"level file a new slug for a new level, or run publish.py <map> --replace to replace that one.")
from tools.painted_map_pipeline.world_levels.review_web import _publish_playable  # noqa: E402
res = _publish_playable(png, LV["slug"], LV["title"], tuple(slot) if slot else None, repo=repo)
print(json.dumps(res, indent=1, default=str))
tmx = repo / "levels" / "Frostreach" / LV["slug"] / "map.tmx"
text = tmx.read_text(encoding="utf-8")
if 'name="player_spawn"' not in text:
    lid = int(re.search(r'nextlayerid="(\d+)"', text).group(1)); oid = int(re.search(r'nextobjectid="(\d+)"', text).group(1))
    text = text.replace(f'nextlayerid="{lid}"', f'nextlayerid="{lid + 1}"', 1).replace(f'nextobjectid="{oid}"', f'nextobjectid="{oid + 1}"', 1)
    text = text.replace("</map>", f' <objectgroup id="{lid}" name="player_spawn">\n  <object id="{oid}" name="player_spawn" '
                                  f'x="{sx}" y="{sy}" width="16" height="16"/>\n </objectgroup>\n</map>', 1)
    tmx.write_text(text, encoding="utf-8")
    print("player_spawn written:", sx, sy)
print("PUBLISH_DONE level", res.get("level_number"), "slot", res.get("slot"), "->", tmx)
