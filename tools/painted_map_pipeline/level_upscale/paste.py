"""PASTE, THIS PC: the chosen redraws into pass 1.
    python -X utf8 -I paste.py <work folder> <pass-1 map PNG> <out name without extension>
Reads <work>/results.json and <work>/choices.json (runs.py): each item uses its chosen version (a redrawn tile), or
pass 1. Per redrawn tile, in results order: the tile is brought back to its map size (draw scale), the mask is the union
of the outlines of the items that chose it (an item without an outline: an ellipse in its box + MASK_MARGIN), edge
blurred MASK_FEATHER; result = pass1 * (1 - mask) + redraw * mask. Later tiles win where masks overlap. Everything
outside the masks is pass 1, pixel for pixel (asserted per tile). Writes <out>.png, <out>_q95.jpg and
<out>_BEFORE_AFTER_<run>_<tile>.jpg."""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import MASK_MARGIN, MASK_FEATHER
from runs import jload, choice_of

Image.MAX_IMAGE_PIXELS = None


def tile_mask(t, items):
    """The blurred mask (h x w x 1, 0..1) of these items' outlines inside tile t (map px)."""
    m = Image.new("L", (t["w"], t["h"]), 0); d = ImageDraw.Draw(m)
    for o in items:
        if o.get("outline"):
            d.polygon([(x - t["x"], y - t["y"]) for x, y in o["outline"]], fill=255)
            continue
        b = o["box"]
        d.ellipse([b[0] - t["x"] - MASK_MARGIN, b[1] - t["y"] - MASK_MARGIN, b[2] - t["x"] + MASK_MARGIN, b[3] - t["y"] + MASK_MARGIN], fill=255)
    return (np.asarray(m.filter(ImageFilter.GaussianBlur(MASK_FEATHER)), np.float32) / 255)[..., None]


def redraw_at_map_size(work, t):
    im = Image.open(os.path.join(work, t["file"])).convert("RGB")
    return np.asarray(im.resize((t["w"], t["h"]), Image.LANCZOS) if im.size != (t["w"], t["h"]) else im, np.float32)


if __name__ == "__main__":
    work, pass1, outname = sys.argv[1], sys.argv[2], sys.argv[3]
    res = jload(os.path.join(work, "results.json"), None)
    if res is None:
        raise SystemExit(f"no results.json in {work}: import a run first (runs.py import)")
    choices = jload(os.path.join(work, "choices.json"), {})
    os.makedirs(os.path.dirname(os.path.abspath(outname)), exist_ok=True)
    users = {}
    for it in res["items"]:
        c = choice_of(it, choices)
        if c != "pass1":
            users.setdefault(c, []).append(it)
    full = np.asarray(Image.open(pass1).convert("RGB")).copy()
    touched, done = 0, 0
    for key, t in res["tiles"].items():
        if key not in users:
            continue
        a = tile_mask(t, users[key])
        ref = redraw_at_map_size(work, t)
        reg = full[t["y"]:t["y"] + t["h"], t["x"]:t["x"] + t["w"]]
        before = reg.copy()
        reg[:] = np.clip(reg.astype(np.float32) * (1 - a) + ref * a, 0, 255).round().astype(np.uint8)
        assert (reg[a[..., 0] == 0] == before[a[..., 0] == 0]).all()
        touched += int((a[..., 0] > 0).sum()); done += 1
        s = Image.new("RGB", (2 * t["w"] + 16, t["h"]), "black"); s.paste(Image.fromarray(before), (0, 0)); s.paste(Image.fromarray(reg), (t["w"] + 16, 0))
        s.save(f"{outname}_BEFORE_AFTER_{t['run']}_{t['name']}.jpg", quality=92)
    im = Image.fromarray(full)
    im.save(outname + ".png"); im.save(outname + "_q95.jpg", quality=95)
    used = sum(len(v) for v in users.values())
    print(f"items redrawn in the map {used} of {len(res['items'])} (rest pass 1); tiles pasted {done}; pixels inside masks "
          f"{touched} ({100 * touched / full.shape[0] / full.shape[1]:.2f} % of the map); everything else identical to pass 1 "
          f"(asserted per tile)")
