"""RESULT TAB DATA, THIS PC (used by review_panel.py): what the review page's Result tab shows and changes.
- view(work): every redrawn item with its outline (review px), versions, choice and picture URLs.
- images(work, pass1): per item, a picture of its area for pass 1 and for each version, full map resolution, alpha =
  the item's paste mask (outline, feathered as paste.py does), so the page lays it over its quarter-size map exactly
  where paste puts it. Written once into <work>/result_img/ (WebP); new versions get theirs after each import.
- choose(work, ids, choice): choice "pass1" | "new" (latest version) | "<run>:<tile>" | "next" (pass 1 -> each version
  -> pass 1); saved in choices.json, which paste.py reads."""
import json, os
import numpy as np
from PIL import Image
from config import MASK_FEATHER, REVIEW_SCALE, load_level
from runs import jload, jsave, choice_of
from paste import tile_mask, redraw_at_map_size

Image.MAX_IMAGE_PIXELS = None
PAD = 3 * MASK_FEATHER   # picture margin around an outline: the blurred edge fits inside it


def item_box(it, map_w, map_h):
    if it.get("outline"):
        xs, ys = [p[0] for p in it["outline"]], [p[1] for p in it["outline"]]
        b = [min(xs), min(ys), max(xs), max(ys)]
    else:
        b = it["box"]
    return [max(int(b[0]) - PAD, 0), max(int(b[1]) - PAD, 0), min(int(b[2]) + PAD + 1, map_w), min(int(b[3]) + PAD + 1, map_h)]


def img_name(item_id, key):
    return f"{item_id}__{key.replace(':', '_')}.webp"


def images(work, pass1, log=print):
    """Missing pictures only. pass 1 is opened once (large) if any pass-1 picture is missing."""
    res = jload(os.path.join(work, "results.json"), {"items": [], "tiles": {}})
    out = os.path.join(work, "result_img"); os.makedirs(out, exist_ok=True)
    map_w, map_h = load_level()["map_px"]
    todo = [(it, k) for it in res["items"] for k in ["pass1"] + it["versions"] if not os.path.exists(os.path.join(out, img_name(it["id"], k)))]
    if not todo:
        return 0
    todo.sort(key=lambda x: x[1])   # one redraw tile after another
    full = np.asarray(Image.open(pass1).convert("RGB")) if any(k == "pass1" for _, k in todo) else None
    redraws = {}
    for n, (it, key) in enumerate(todo):
        b = item_box(it, map_w, map_h)
        box_tile = {"x": b[0], "y": b[1], "w": b[2] - b[0], "h": b[3] - b[1]}
        a = tile_mask(box_tile, [it])[..., 0]
        if key == "pass1":
            rgb = full[b[1]:b[3], b[0]:b[2]]
        else:
            t = res["tiles"][key]
            if key not in redraws:
                redraws = {key: redraw_at_map_size(work, t)}   # one tile at a time in memory
            r = redraws[key]
            rgb = np.zeros((b[3] - b[1], b[2] - b[0], 3), np.float32)
            x0, y0, x1, y1 = max(b[0], t["x"]), max(b[1], t["y"]), min(b[2], t["x"] + t["w"]), min(b[3], t["y"] + t["h"])
            rgb[y0 - b[1]:y1 - b[1], x0 - b[0]:x1 - b[0]] = r[y0 - t["y"]:y1 - t["y"], x0 - t["x"]:x1 - t["x"]]
            inside = np.zeros_like(a); inside[y0 - b[1]:y1 - b[1], x0 - b[0]:x1 - b[0]] = 1
            a = a * inside
        im = np.dstack([np.clip(rgb, 0, 255).round().astype(np.uint8), (a * 255).round().astype(np.uint8)])
        Image.fromarray(im, "RGBA").save(os.path.join(out, img_name(it["id"], key)), quality=90)
        if n % 20 == 0:
            log(f"result pictures {n + 1}/{len(todo)}")
    log(f"result pictures done: {len(todo)}")
    return len(todo)


def view(work):
    lv = load_level()
    map_w, map_h = lv["map_px"]
    res = jload(os.path.join(work, "results.json"), {"items": [], "tiles": {}})
    choices = jload(os.path.join(work, "choices.json"), {})
    colour = lambda lab: "#%02x%02x%02x" % tuple(lv["objects"].get(lab, {}).get("colour", [255, 255, 255]))
    items = []
    for it in res["items"]:
        b = item_box(it, map_w, map_h)
        pts = it["outline"] if it.get("outline") else [[it["box"][0], it["box"][1]], [it["box"][2], it["box"][1]], [it["box"][2], it["box"][3]], [it["box"][0], it["box"][3]]]
        items.append({"id": it["id"], "label": it["label"], "color": colour(it["label"]),
                      "points": [[x / REVIEW_SCALE, y / REVIEW_SCALE] for x, y in pts],
                      "bounds": [[b[1] / REVIEW_SCALE, b[0] / REVIEW_SCALE], [b[3] / REVIEW_SCALE, b[2] / REVIEW_SCALE]],
                      "versions": [{"key": k, "run": res["tiles"][k]["run"], "recipe": res["tiles"][k]["recipe"],
                                    "draw_scale": res["tiles"][k]["draw_scale"]} for k in it["versions"]],
                      "choice": choice_of(it, choices),
                      "img": {k: "/img/" + img_name(it["id"], k) for k in ["pass1"] + it["versions"]}})
    return {"items": items, "ready": all(os.path.exists(os.path.join(work, "result_img", u[5:])) for i in items for u in i["img"].values())}


def choose(work, ids, choice):
    res = jload(os.path.join(work, "results.json"), {"items": [], "tiles": {}})
    choices = jload(os.path.join(work, "choices.json"), {})
    for it in res["items"]:
        if it["id"] not in ids:
            continue
        if choice == "next":
            seq = ["pass1"] + it["versions"]
            choices[it["id"]] = seq[(seq.index(choice_of(it, choices)) + 1) % len(seq)]
        elif choice == "new":
            choices[it["id"]] = it["versions"][-1]
        elif choice == "pass1" or choice in it["versions"]:
            choices[it["id"]] = choice
    jsave(os.path.join(work, "choices.json"), choices)
    return view(work)
