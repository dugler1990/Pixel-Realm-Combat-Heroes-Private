"""Shared, pure (PIL only): merging finds, grouping objects into refine tiles, large refine tiles.
The merge and grouping rules are 07/02's (step2_plan.py), unchanged."""
import os
from PIL import Image
from config import TILE, EDGE_MARGIN, MASK_MARGIN, LARGE_ROUND, setting


def area(b): return max(0, b[2] - b[0]) * max(0, b[3] - b[1])
def inter(a, b): return area([max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])])
def inside(a, b): cx, cy = (a[0] + a[2]) / 2, (a[1] + a[3]) / 2; return b[0] <= cx <= b[2] and b[1] <= cy <= b[3]


def finds(lv, detections):
    """All detect jsons -> one list of objects: boxes over the keyword's max_box dropped, then boxes found twice
    (tile overlaps) merged: overlapping a lot, or centre inside another -> one box (union)."""
    boxes = [{"label": it["label"], "box": it["box"]} for d in detections for _, items in sorted(d.items()) for it in items]
    boxes = [b for b in boxes if setting(lv, b["label"], "max_box") is None
             or max(b["box"][2] - b["box"][0], b["box"][3] - b["box"][1]) <= setting(lv, b["label"], "max_box")]
    merged = []
    for b in sorted(boxes, key=lambda b: -area(b["box"])):
        for m in merged:
            i = inter(b["box"], m["box"])
            if i > 0.3 * min(area(b["box"]), area(m["box"])) or inside(b["box"], m["box"]):
                m["box"] = [min(m["box"][0], b["box"][0]), min(m["box"][1], b["box"][1]), max(m["box"][2], b["box"][2]), max(m["box"][3], b["box"][3])]
                break
        else:
            merged.append({"label": b["label"], "box": list(b["box"])})
    # keywords with "join": boxes of that keyword that touch or overlap at all -> one box (a big object seen in pieces)
    joined = True
    while joined:
        joined = False
        for a in merged:
            for b in merged:
                if a is not b and a["label"] == b["label"] and setting(lv, a["label"], "join") and \
                        a["box"][0] <= b["box"][2] and b["box"][0] <= a["box"][2] and a["box"][1] <= b["box"][3] and b["box"][1] <= a["box"][3]:
                    a["box"] = [min(a["box"][0], b["box"][0]), min(a["box"][1], b["box"][1]), max(a["box"][2], b["box"][2]), max(a["box"][3], b["box"][3])]
                    merged.remove(b); joined = True
                    break
            if joined:
                break
    merged.sort(key=lambda m: (m["box"][1], m["box"][0]))
    return len(boxes), merged


def group(objects, map_w, map_h, pad):
    """Objects -> refine tiles (TILE x TILE): each tile centred on a group whose boxes (+ pad each side) fit EDGE_MARGIN
    inside it. pad = MASK_MARGIN for detector boxes (07/02), 0 for approved outlines (they include the margin)."""
    inner = TILE - 2 * EDGE_MARGIN
    todo, tiles = list(objects), []
    while todo:
        g = [todo.pop(0)]
        u = list(g[0]["box"])
        grew = True
        while grew:
            grew = False
            for o in sorted(todo, key=lambda o: abs(o["box"][0] - u[0]) + abs(o["box"][1] - u[1])):
                n = [min(u[0], o["box"][0]), min(u[1], o["box"][1]), max(u[2], o["box"][2]), max(u[3], o["box"][3])]
                if n[2] - n[0] + 2 * pad <= inner and n[3] - n[1] + 2 * pad <= inner:
                    g.append(o); todo.remove(o); u = n; grew = True
                    break
        x = min(max(round((u[0] + u[2]) / 2 - TILE / 2), 0), map_w - TILE)
        y = min(max(round((u[1] + u[3]) / 2 - TILE / 2), 0), map_h - TILE)
        tiles.append({"name": f"t{len(tiles):03d}", "x": x, "y": y, "w": TILE, "h": TILE, "objects": g})
    return tiles


def fits(box, pad=0):
    return max(box[2] - box[0], box[3] - box[1]) + 2 * pad <= TILE - 2 * EDGE_MARGIN


def large_tile(name, obj, map_w, map_h):
    """A refine tile of its own for an object too big for a TILE tile: the box + EDGE_MARGIN each side, sides rounded
    up to LARGE_ROUND, centred on the object, inside the map."""
    b = obj["box"]
    w = min(-(-(b[2] - b[0] + 2 * EDGE_MARGIN) // LARGE_ROUND) * LARGE_ROUND, map_w // LARGE_ROUND * LARGE_ROUND)
    h = min(-(-(b[3] - b[1] + 2 * EDGE_MARGIN) // LARGE_ROUND) * LARGE_ROUND, map_h // LARGE_ROUND * LARGE_ROUND)
    x = min(max(round((b[0] + b[2]) / 2 - w / 2), 0), map_w - w)
    y = min(max(round((b[1] + b[3]) / 2 - h / 2), 0), map_h - h)
    return {"name": name, "x": x, "y": y, "w": w, "h": h, "large": True, "objects": [obj]}


def shrink_size(w, h):
    """Size a large tile is shrunk to for the "shrink" way: longer side TILE, sides multiples of 16 (Flux)."""
    s = TILE / max(w, h)
    return max(16, round(w * s / 16) * 16), max(16, round(h * s / 16) * 16)


def review_item(obj, scale, map_wh=None, pad=0):
    """A find as the review page's "main" object: the box + MASK_MARGIN as a rectangle (the tightest outline that holds
    the whole box; the area the paste replaces), in the review image's px (map px / scale); kept inside the map if
    map_wh is given. pad: the keyword's "pad" setting, % of the box's width / height added on each side (Qwen's box
    can be short of the object)."""
    x1, y1, x2, y2 = obj["box"]
    px, py = (x2 - x1) * pad / 100, (y2 - y1) * pad / 100
    x1, y1, x2, y2 = x1 - px, y1 - py, x2 + px, y2 + py
    W, H = map_wh or (float("inf"), float("inf"))
    l, t, r, b = max(x1 - MASK_MARGIN, 0), max(y1 - MASK_MARGIN, 0), min(x2 + MASK_MARGIN, W), min(y2 + MASK_MARGIN, H)
    pts = [[round(x / scale, 1), round(y / scale, 1)] for x, y in ((l, t), (r, t), (r, b), (l, b))]
    return {"class": obj["label"], "prompt": obj["label"], "collision": "solid", "confidence": 1.0, "points": pts}


def cut(full, tiles, folder):
    """Cut each tile from pass 1 into folder/<name>.png; a large tile also as <name>s.png, shrunk (the "shrink" way)."""
    os.makedirs(folder, exist_ok=True)
    for t in tiles:
        im = full.crop((t["x"], t["y"], t["x"] + t["w"], t["y"] + t["h"]))
        im.save(os.path.join(folder, t["name"] + ".png"))
        if t.get("large"):
            im.resize(shrink_size(t["w"], t["h"]), Image.LANCZOS).save(os.path.join(folder, t["name"] + "s.png"))
