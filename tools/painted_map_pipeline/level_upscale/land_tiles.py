"""LAND TILES, THIS PC: which pass-1 tiles touch land -> keep.json (pass 1 draws only those; the rest are the input).
    python -X utf8 -I land_tiles.py <out keep.json>
From the level file: "land_keep" (a ready list, 07/02) or "landmass_polygon" (map px), tested with the app's own grid
clip (make_grid_plan.clip_to_rect, the test that drops cells with no land). Also writes <out>_overview.png: the original
stretched small, tiles drawn green, skipped red: look at it, no painted land may sit in a red tile."""
import json, os, shutil, sys
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
from config import TILE, OVERLAP, load_level, tile_names  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
LV = load_level()
W, H = LV["map_px"]
out = sys.argv[1]
if LV.get("land_keep"):
    shutil.copy(os.path.join(os.path.dirname(LV["_path"]), LV["land_keep"]), out)
    keep = json.load(open(out))["keep"]
else:
    from tools.painted_map_pipeline.world_levels.make_grid_plan import clip_to_rect
    poly = json.load(open(LV["landmass_polygon"]))["polygon"]
    keep = [n for n, x, y in tile_names(W, H) if clip_to_rect(poly, x, y, x + TILE, y + TILE)]
    json.dump({"tile": TILE, "overlap": OVERLAP, "keep": keep}, open(out, "w"))
k = 10
ov = Image.open(LV["original"]).convert("RGB").resize((W // k, H // k), Image.LANCZOS); d = ImageDraw.Draw(ov)
for n, x, y in sorted(tile_names(W, H), key=lambda a: a[0] in keep):   # skipped first, land tiles drawn over them
    d.rectangle([x / k, y / k, (x + TILE) / k, (y + TILE) / k], outline=(0, 255, 0) if n in keep else (255, 0, 0), width=1)
ov.save(os.path.splitext(out)[0] + "_overview.png")
print(len(keep), "of", len(tile_names(W, H)), "tiles touch land ->", out)
