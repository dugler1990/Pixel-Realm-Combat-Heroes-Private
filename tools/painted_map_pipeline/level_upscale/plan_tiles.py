"""PLAN THE REFINE TILES (pod or this PC; needs only PIL): turn the detections into a work plan.
    python3 plan_tiles.py <pass-1 map PNG> <work folder> <detect json> [<detect json> ...]
1. Drops boxes with a side over MAX_BOX; merges boxes found twice (tile overlaps): boxes that overlap a lot, or whose
   centre lies in another, become one (union).
2. Groups objects into refine tiles: each TILE tile is centred on a group whose boxes fit EDGE_MARGIN inside it.
3. Cuts those tiles from pass 1 into <work>/tiles/, writes <work>/plan.json and <work>/OVERVIEW objects found.jpg
   (boxes in each object type's colour from the level file; refine tiles yellow)."""
import json, os, sys
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import TILE, EDGE_MARGIN, MASK_MARGIN, MAX_BOX, load_level

Image.MAX_IMAGE_PIXELS = None
LV = load_level()
MAP_W, MAP_H = LV["map_px"]
pass1, work = sys.argv[1], sys.argv[2]
os.makedirs(os.path.join(work, "tiles"), exist_ok=True)
boxes = []
for f in sys.argv[3:]:
    for name, items in sorted(json.load(open(f)).items()):
        boxes += [{"label": it["label"], "box": it["box"]} for it in items]
boxes = [b for b in boxes if max(b["box"][2] - b["box"][0], b["box"][3] - b["box"][1]) <= MAX_BOX]


def area(b): return max(0, b[2] - b[0]) * max(0, b[3] - b[1])
def inter(a, b): return area([max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])])
def inside(a, b): cx, cy = (a[0] + a[2]) / 2, (a[1] + a[3]) / 2; return b[0] <= cx <= b[2] and b[1] <= cy <= b[3]


merged = []
for b in sorted(boxes, key=lambda b: -area(b["box"])):
    for m in merged:
        i = inter(b["box"], m["box"])
        if i > 0.3 * min(area(b["box"]), area(m["box"])) or inside(b["box"], m["box"]):
            m["box"] = [min(m["box"][0], b["box"][0]), min(m["box"][1], b["box"][1]), max(m["box"][2], b["box"][2]), max(m["box"][3], b["box"][3])]
            break
    else:
        merged.append({"label": b["label"], "box": list(b["box"])})
merged.sort(key=lambda m: (m["box"][1], m["box"][0]))

inner = TILE - 2 * EDGE_MARGIN
todo, tiles = list(merged), []
while todo:
    g = [todo.pop(0)]
    u = list(g[0]["box"])
    grew = True
    while grew:
        grew = False
        for o in sorted(todo, key=lambda o: abs(o["box"][0] - u[0]) + abs(o["box"][1] - u[1])):
            n = [min(u[0], o["box"][0]), min(u[1], o["box"][1]), max(u[2], o["box"][2]), max(u[3], o["box"][3])]
            if n[2] - n[0] + 2 * MASK_MARGIN <= inner and n[3] - n[1] + 2 * MASK_MARGIN <= inner:
                g.append(o); todo.remove(o); u = n; grew = True
                break
    x = min(max(round((u[0] + u[2]) / 2 - TILE / 2), 0), MAP_W - TILE)
    y = min(max(round((u[1] + u[3]) / 2 - TILE / 2), 0), MAP_H - TILE)
    tiles.append({"name": f"t{len(tiles):03d}", "x": x, "y": y, "objects": g})

full = Image.open(pass1).convert("RGB")
assert full.size == (MAP_W, MAP_H), full.size
for t in tiles:
    full.crop((t["x"], t["y"], t["x"] + TILE, t["y"] + TILE)).save(os.path.join(work, "tiles", t["name"] + ".png"))
json.dump({"pass1": pass1, "tiles": tiles}, open(os.path.join(work, "plan.json"), "w"), indent=1)

k = 4
ov = full.resize((MAP_W // k, MAP_H // k), Image.BILINEAR); d = ImageDraw.Draw(ov)
COL = {lab: tuple(o["colour"]) for lab, o in LV["objects"].items()}
for t in tiles:
    d.rectangle([t["x"] / k, t["y"] / k, (t["x"] + TILE) / k, (t["y"] + TILE) / k], outline=(255, 255, 0), width=2)
    d.text((t["x"] / k + 4, t["y"] / k + 4), t["name"], fill=(255, 255, 0))
    for o in t["objects"]:
        d.rectangle([v / k for v in o["box"]], outline=COL[o["label"]], width=3)
ov.save(os.path.join(work, "OVERVIEW objects found.jpg"), quality=90)
n = {l: sum(o["label"] == l for t in tiles for o in t["objects"]) for l in COL}
print(len(boxes), "boxes ->", len(merged), "objects", n, "->", len(tiles), "refine tiles")
print("PLAN_DONE", flush=True)
