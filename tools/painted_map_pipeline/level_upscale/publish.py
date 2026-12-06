"""PUBLISH, THIS PC: the finished map -> a playable level, with the player spawn.
    python -X utf8 -I publish.py <map PNG> [--slug S] [--title T] [--slot ROW,COL] [--replace]
Slug, title and menu cell (0-based row,col) from the arguments, else the level file (slug, title, publish.slot; null =
first open cell). The Result tab's Publish picks them on a picture of the menu. Also from the level file: spawn [x, y]
(map px), publish.repo (the checkout the game is played from). Checked before anything is built (menu.py): a slug
already in the game or a taken cell is refused, so no level is ever replaced. --replace rebuilds the level of that slug
in its own cell (nothing else). Same call as the level web app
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


def arg(name):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else None


slug, title = arg("--slug") or LV["slug"], arg("--title") or LV["title"]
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
import menu  # noqa: E402
# Never replace a level by accident: a new slug and an open cell, checked before the ~15 min build.
if "--replace" in sys.argv:
    if not menu.slug_used(repo, slug):
        raise SystemExit(f"--replace: {slug} is not a level of the game")
    slot = None                                   # the level keeps its own cell
else:
    slot = arg("--slot") or LV["publish"].get("slot")
    slot = tuple(int(v) for v in slot.split(",")) if isinstance(slot, str) else tuple(slot) if slot else None
    if slot is None and not menu.slug_used(repo, slug):
        slot = (menu.open_cells(repo) or [None])[0]
        if slot is None:
            raise SystemExit("the level menu is full: free a cell in Code/LevelSelection.py first")
    why = menu.problem(repo, slug, title, slot)
    if why:
        raise SystemExit(f"not published: {why}")
from tools.painted_map_pipeline.world_levels.review_web import _publish_playable  # noqa: E402
res = _publish_playable(png, slug, title, slot, repo=repo)
print(json.dumps(res, indent=1, default=str))
tmx = repo / "levels" / "Frostreach" / slug / "map.tmx"
text = tmx.read_text(encoding="utf-8")
if 'name="player_spawn"' not in text:
    lid = int(re.search(r'nextlayerid="(\d+)"', text).group(1)); oid = int(re.search(r'nextobjectid="(\d+)"', text).group(1))
    text = text.replace(f'nextlayerid="{lid}"', f'nextlayerid="{lid + 1}"', 1).replace(f'nextobjectid="{oid}"', f'nextobjectid="{oid + 1}"', 1)
    text = text.replace("</map>", f' <objectgroup id="{lid}" name="player_spawn">\n  <object id="{oid}" name="player_spawn" '
                                  f'x="{sx}" y="{sy}" width="16" height="16"/>\n </objectgroup>\n</map>', 1)
    tmx.write_text(text, encoding="utf-8")
    print("player_spawn written:", sx, sy)
print("PUBLISH_DONE level", res.get("level_number"), "slot", res.get("slot"), "->", tmx)
