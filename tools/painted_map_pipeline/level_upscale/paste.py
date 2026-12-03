"""PASTE, THIS PC: paste the regenerated objects into pass 1.
    python -X utf8 -I paste.py <work folder> <pass-1 map PNG> <out name without extension> [plan file, default plan_approved.json]
With plan_approved.json (from approved.py) the mask of each object is the outline the user approved, as exported. With
the detector's plan.json it is an ellipse in the box + MASK_MARGIN. Either way the edge is blurred MASK_FEATHER and
result = pass1 * (1 - mask) + regenerated * mask. Tiles from "tiles" and, once refined, "new_tiles" (<work>/refined/).
Everything outside the masks is pass 1, pixel for pixel (asserted per tile). Writes <out>.png, <out>_q95.jpg and
<out>_BEFORE_AFTER_<tile>.jpg per tile."""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import TILE, MASK_MARGIN, MASK_FEATHER

Image.MAX_IMAGE_PIXELS = None
work, pass1, outname = sys.argv[1], sys.argv[2], sys.argv[3]
plan = json.load(open(os.path.join(work, sys.argv[4] if len(sys.argv) > 4 else "plan_approved.json")))
os.makedirs(os.path.dirname(os.path.abspath(outname)), exist_ok=True)
full = np.asarray(Image.open(pass1).convert("RGB")).copy()
touched, done, missing = 0, 0, []
alltiles = plan["tiles"] + plan.get("new_tiles", [])
for t in alltiles:
    p = os.path.join(work, "refined", t["name"] + ".png")
    if not os.path.exists(p):
        missing.append(t["name"]); continue
    ref = np.asarray(Image.open(p).convert("RGB"), np.float32)
    m = Image.new("L", (TILE, TILE), 0); d = ImageDraw.Draw(m)
    for o in t["objects"]:
        if o.get("outline"):
            d.polygon([(x - t["x"], y - t["y"]) for x, y in o["outline"]], fill=255)
            continue
        b = o["box"]
        d.ellipse([b[0] - t["x"] - MASK_MARGIN, b[1] - t["y"] - MASK_MARGIN, b[2] - t["x"] + MASK_MARGIN, b[3] - t["y"] + MASK_MARGIN], fill=255)
    a = (np.asarray(m.filter(ImageFilter.GaussianBlur(MASK_FEATHER)), np.float32) / 255)[..., None]
    reg = full[t["y"]:t["y"] + TILE, t["x"]:t["x"] + TILE]
    before = reg.copy()
    reg[:] = np.clip(reg.astype(np.float32) * (1 - a) + ref * a, 0, 255).round().astype(np.uint8)
    assert (reg[a[..., 0] == 0] == before[a[..., 0] == 0]).all()
    touched += int((a[..., 0] > 0).sum()); done += 1
    s = Image.new("RGB", (2 * TILE + 16, TILE), "black"); s.paste(Image.fromarray(before), (0, 0)); s.paste(Image.fromarray(reg), (TILE + 16, 0))
    s.save(f"{outname}_BEFORE_AFTER_{t['name']}.jpg", quality=92)
im = Image.fromarray(full)
im.save(outname + ".png"); im.save(outname + "_q95.jpg", quality=95)
print(f"tiles pasted {done} of {len(alltiles)}; missing {missing}; pixels inside masks {touched} "
      f"({100 * touched / full.shape[0] / full.shape[1]:.2f} % of the map); everything else identical to pass 1 (asserted per tile)")
if missing:
    print("WARNING: missing tiles were NOT pasted (refine them first, see RUNBOOK.md)")
