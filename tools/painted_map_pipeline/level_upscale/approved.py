"""APPROVED PLAN, ON THE POD (or this PC; PIL only): your approval (the review page's Export main) -> refine tiles.
    python3 approved.py <polygons.json from Export main> <pass-1 map PNG> <work folder>
Each approved outline (review image px x REVIEW_SCALE = map px) is an object. Objects that fit a TILE tile are grouped
into TILE tiles (07/02's grouping, the outline already holds the paste margin); an object too big for one gets a large
refine tile of its own (tiling.large_tile), cut twice: full size (<name>.png, the "bigger" way) and shrunk to TILE
(<name>s.png, the "shrink" way). Writes <work>/plan_approved.json and the tiles into <work>/tiles/.
Nothing here chooses objects: only the exported file does."""
import json, os, sys
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import REVIEW_SCALE, load_level
from tiling import group, fits, large_tile, cut

Image.MAX_IMAGE_PIXELS = None
MAP_W, MAP_H = load_level()["map_px"]
export, pass1, work = sys.argv[1], os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3])
objs = []
for p in json.load(open(export))["polygons"]:
    pts = [[x * REVIEW_SCALE, y * REVIEW_SCALE] for x, y in p["points"]]
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    objs.append({"label": p.get("class"), "box": [round(min(xs)), round(min(ys)), round(max(xs)), round(max(ys))],
                 "outline": [[round(x, 1), round(y, 1)] for x, y in pts], "drawn_by_hand": bool(p.get("drawn"))})
objs.sort(key=lambda o: (o["box"][1], o["box"][0]))
small = [o for o in objs if fits(o["box"])]
tiles = group(small, MAP_W, MAP_H, pad=0)
tiles += [large_tile(f"L{k:03d}", o, MAP_W, MAP_H) for k, o in enumerate(o for o in objs if not fits(o["box"]))]
full = Image.open(pass1).convert("RGB"); assert full.size == (MAP_W, MAP_H), full.size
cut(full, tiles, os.path.join(work, "tiles"))
json.dump({"pass1": pass1, "tiles": tiles}, open(os.path.join(work, "plan_approved.json"), "w"), indent=1)
big = [t for t in tiles if t.get("large")]
print(f"approved objects: {len(objs)} -> {len(tiles) - len(big)} refine tiles + {len(big)} large "
      f"{[(t['objects'][0]['label'], t['w'], t['h']) for t in big]}")
print("APPROVED_DONE", flush=True)
