"""A RUN'S TILES, ON THE POD (or this PC; PIL only): the items sent in a run -> refine tiles.
    python3 approved.py <run>/items.json <pass-1 map PNG> <run folder>
items.json (runs.py writes it): {"items": [{"id", "label", "outline" (map px), "recipe", "draw_scale"}, ...]}.
Items with the same recipe and draw scale are grouped into tiles (07/02's grouping; at draw scale s a tile covers
TILE / s map px and is drawn at TILE); an item too big for one gets a large tile of its own (tiling.large_tile).
Writes <run>/plan.json (tiles: name, x, y, w, h = map px; dw, dh = drawn px; recipe; draw_scale; objects) and the tiles,
already at their drawn size, into <run>/tiles/. Nothing here chooses items: only items.json does."""
import json, os, sys
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import TILE, load_level
from tiling import group, fits, large_tile, cut, side_for

Image.MAX_IMAGE_PIXELS = None


def plan_tiles(items, map_w, map_h):
    """Items -> tiles. Sorted top to bottom as 07/02; one (recipe, draw scale) after another in order of first use;
    names t000... and L000... over the whole run."""
    objs = []
    for it in items:
        xs, ys = [q[0] for q in it["outline"]], [q[1] for q in it["outline"]]
        objs.append({"id": it["id"], "label": it["label"], "box": [round(min(xs)), round(min(ys)), round(max(xs)), round(max(ys))],
                     "outline": [[round(x, 1), round(y, 1)] for x, y in it["outline"]], "recipe": it["recipe"],
                     "draw_scale": it["draw_scale"], "drawn_by_hand": bool(it.get("drawn_by_hand"))})
    objs.sort(key=lambda o: (o["box"][1], o["box"][0]))
    ways = list(dict.fromkeys((o["recipe"], o["draw_scale"]) for o in objs))
    small, large = [], []
    for recipe, s in ways:
        mine = [o for o in objs if (o["recipe"], o["draw_scale"]) == (recipe, s)]
        side = side_for(s)
        for t in group([o for o in mine if fits(o["box"], side=side)], map_w, map_h, pad=0, side=side):
            small.append({**t, "dw": TILE, "dh": TILE, "recipe": recipe, "draw_scale": s})
        for o in mine:
            if not fits(o["box"], side=side):
                large.append({**large_tile("L", o, map_w, map_h, scale=s), "recipe": recipe, "draw_scale": s})
    for k, t in enumerate(small):
        t["name"] = f"t{k:03d}"
    for k, t in enumerate(large):
        t["name"] = f"L{k:03d}"
    return small + large


if __name__ == "__main__":
    map_w, map_h = load_level()["map_px"]
    items_path, pass1, run = sys.argv[1], os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3])
    items = json.load(open(items_path))["items"]
    tiles = plan_tiles(items, map_w, map_h)
    full = Image.open(pass1).convert("RGB"); assert full.size == (map_w, map_h), full.size
    cut(full, tiles, os.path.join(run, "tiles"))
    json.dump({"pass1": pass1, "tiles": tiles}, open(os.path.join(run, "plan.json"), "w"), indent=1)
    big = [t for t in tiles if t.get("large")]
    print(f"items: {len(items)} -> {len(tiles) - len(big)} tiles + {len(big)} large "
          f"{[(t['objects'][0]['label'], t['dw'], t['dh']) for t in big]}")
    print("APPROVED_DONE", flush=True)
