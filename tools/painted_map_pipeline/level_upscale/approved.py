"""APPROVED PLAN, THIS PC: turn the user's approval (the review page's Export main) into the paste plan.
    python -X utf8 -I approved.py <work folder> <pass-1 map PNG>
Reads <work>/review/publish/whole_map/polygons.json (outlines in the shrunk map's px; multiplied by REVIEW_SCALE) and
<work>/plan.json (the refine tiles that exist). Each approved outline goes to the existing refine tile that holds it with
the most room; an outline that no tile holds REVIEW_EDGE px inside is listed under "new_tiles" and its tile is cut from
pass 1 into <work>/tiles_new/ (it needs one more pod run of prompts + refine, see RUNBOOK.md, before it can be pasted).
Writes <work>/plan_approved.json. Nothing here chooses objects: only the exported file does."""
import json, os, sys
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import TILE, REVIEW_SCALE, REVIEW_EDGE, load_level

Image.MAX_IMAGE_PIXELS = None
MAP_W, MAP_H = load_level()["map_px"]
work, pass1 = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
old = json.load(open(os.path.join(work, "plan.json")))
doc = json.load(open(os.path.join(work, "review", "publish", "whole_map", "polygons.json")))
tiles = [{"name": t["name"], "x": t["x"], "y": t["y"], "objects": []} for t in old["tiles"]]
new = []
for p in doc["polygons"]:
    pts = [[x * REVIEW_SCALE, y * REVIEW_SCALE] for x, y in p["points"]]
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    box = [min(xs), min(ys), max(xs), max(ys)]
    obj = {"label": p.get("class"), "box": [round(v) for v in box], "outline": [[round(x, 1), round(y, 1)] for x, y in pts],
           "drawn_by_hand": bool(p.get("drawn"))}
    room = lambda t: min(box[0] - t["x"], box[1] - t["y"], t["x"] + TILE - box[2], t["y"] + TILE - box[3])
    best = max(tiles, key=room)
    if room(best) >= REVIEW_EDGE:
        best["objects"].append(obj)
    else:
        x = min(max(round((box[0] + box[2]) / 2 - TILE / 2), 0), MAP_W - TILE)
        y = min(max(round((box[1] + box[3]) / 2 - TILE / 2), 0), MAP_H - TILE)
        new.append({"name": f"n{len(new):03d}", "x": x, "y": y, "objects": [obj]})
used = [t for t in tiles if t["objects"]]
json.dump({"pass1": old["pass1"], "tiles": used, "new_tiles": new}, open(os.path.join(work, "plan_approved.json"), "w"), indent=1)
if new:
    os.makedirs(os.path.join(work, "tiles_new"), exist_ok=True)
    full = Image.open(pass1).convert("RGB"); assert full.size == (MAP_W, MAP_H), full.size
    for t in new:
        full.crop((t["x"], t["y"], t["x"] + TILE, t["y"] + TILE)).save(os.path.join(work, "tiles_new", t["name"] + ".png"))
n = sum(len(t["objects"]) for t in used)
print(f"approved outlines: {len(doc['polygons'])}; pasted from existing refine tiles: {n} (in {len(used)} tiles); "
      f"need a new refine tile first: {len(new)} {[t['objects'][0]['label'] for t in new]}"
      + (f" -> cut into {os.path.join(work, 'tiles_new')}" if new else ""))
