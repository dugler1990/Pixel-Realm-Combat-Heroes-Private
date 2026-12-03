"""PASTE, THIS PC: the regenerated objects into pass 1.
    python -X utf8 -I paste.py <work folder> <pass-1 map PNG> <out name without extension> [plan file, default plan_approved.json]
Mask of each object: the outline you approved (or, in a detector plan without outlines, an ellipse in the box +
MASK_MARGIN); edge blurred MASK_FEATHER; result = pass1 * (1 - mask) + regenerated * mask. Everything outside the masks
is pass 1, pixel for pixel (asserted per tile). Writes <out>.png, <out>_q95.jpg and <out>_BEFORE_AFTER_<tile>.jpg.
Large tiles (objects bigger than a refine tile) were regenerated two ways; which one is pasted is the keyword's "large"
setting in the level file ("bigger" or "shrink"). Not set yet: paste writes <out>_LARGE_<tile>_bigger_vs_shrink.jpg for
you to compare and stops; set it, run again."""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import TILE, MASK_MARGIN, MASK_FEATHER, load_level

Image.MAX_IMAGE_PIXELS = None
LV = load_level()
work, pass1, outname = sys.argv[1], sys.argv[2], sys.argv[3]
plan = json.load(open(os.path.join(work, sys.argv[4] if len(sys.argv) > 4 else "plan_approved.json")))
os.makedirs(os.path.dirname(os.path.abspath(outname)), exist_ok=True)
R = os.path.join(work, "refined")
undecided = []
for t in plan["tiles"]:
    if t.get("large") and LV["objects"].get(t["objects"][0]["label"], {}).get("large") not in ("bigger", "shrink"):
        b = Image.open(os.path.join(R, t["name"] + ".png")).convert("RGB")
        s = Image.open(os.path.join(R, t["name"] + "s.png")).convert("RGB").resize(b.size, Image.LANCZOS)
        cmp = Image.new("RGB", (2 * b.width + 16, b.height), "black"); cmp.paste(b, (0, 0)); cmp.paste(s, (b.width + 16, 0))
        cmp.save(f"{outname}_LARGE_{t['name']}_bigger_vs_shrink.jpg", quality=92); undecided.append(t["objects"][0]["label"])
if undecided:
    raise SystemExit(f"set \"large\": \"bigger\" or \"shrink\" for {sorted(set(undecided))} in the level file "
                     f"(compare {outname}_LARGE_*_bigger_vs_shrink.jpg: left bigger, right shrink), then run paste again")
full = np.asarray(Image.open(pass1).convert("RGB")).copy()
touched, done, missing = 0, 0, []
for t in plan["tiles"]:
    w, h = t.get("w", TILE), t.get("h", TILE)
    way = LV["objects"].get(t["objects"][0]["label"], {}).get("large") if t.get("large") else None
    p = os.path.join(R, t["name"] + ("s" if way == "shrink" else "") + ".png")
    if not os.path.exists(p):
        missing.append(t["name"]); continue
    im = Image.open(p).convert("RGB")
    ref = np.asarray(im.resize((w, h), Image.LANCZOS) if im.size != (w, h) else im, np.float32)
    m = Image.new("L", (w, h), 0); d = ImageDraw.Draw(m)
    for o in t["objects"]:
        if o.get("outline"):
            d.polygon([(x - t["x"], y - t["y"]) for x, y in o["outline"]], fill=255)
            continue
        b = o["box"]
        d.ellipse([b[0] - t["x"] - MASK_MARGIN, b[1] - t["y"] - MASK_MARGIN, b[2] - t["x"] + MASK_MARGIN, b[3] - t["y"] + MASK_MARGIN], fill=255)
    a = (np.asarray(m.filter(ImageFilter.GaussianBlur(MASK_FEATHER)), np.float32) / 255)[..., None]
    reg = full[t["y"]:t["y"] + h, t["x"]:t["x"] + w]
    before = reg.copy()
    reg[:] = np.clip(reg.astype(np.float32) * (1 - a) + ref * a, 0, 255).round().astype(np.uint8)
    assert (reg[a[..., 0] == 0] == before[a[..., 0] == 0]).all()
    touched += int((a[..., 0] > 0).sum()); done += 1
    s = Image.new("RGB", (2 * w + 16, h), "black"); s.paste(Image.fromarray(before), (0, 0)); s.paste(Image.fromarray(reg), (w + 16, 0))
    s.save(f"{outname}_BEFORE_AFTER_{t['name']}.jpg", quality=92)
im = Image.fromarray(full)
im.save(outname + ".png"); im.save(outname + "_q95.jpg", quality=95)
print(f"tiles pasted {done} of {len(plan['tiles'])}; missing {missing}; pixels inside masks {touched} "
      f"({100 * touched / full.shape[0] / full.shape[1]:.2f} % of the map); everything else identical to pass 1 (asserted per tile)")
if missing:
    print("WARNING: missing tiles were NOT pasted")
