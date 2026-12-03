"""REVIEW, THIS PC: put the detector's finds on the user's review page, whole map on one screen, for the user to confirm.
    python -X utf8 -I review.py <pass-1 map PNG> <work folder> [--open]
Reads <work>/plan.json. Writes <work>/review/whole_map.png (pass 1 shrunk by REVIEW_SCALE), a one-chunk manifest, and
pre-fills the page's "main" list with one outline per find: an ellipse in the find's box + MASK_MARGIN, exactly the area
the paste replaces. With --open it starts the page (sam3local-review-page, used unchanged). On the page, main tab:
click a wrong object to take it out, Ctrl + click to fix a shape, New object to draw a missing one, then Export main.
The exported <work>/review/publish/whole_map/polygons.json is the approval read by approved.py."""
import json, math, os, subprocess, sys
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import MASK_MARGIN, REVIEW_SCALE, REVIEW_PORT, SAM_REVIEW_DIR, SAM_REVIEW_COMMIT, load_level

Image.MAX_IMAGE_PIXELS = None
LV = load_level()
MAP_W, MAP_H = LV["map_px"]
pass1, work = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
head = subprocess.run(["git", "-C", SAM_REVIEW_DIR, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
if head != SAM_REVIEW_COMMIT:
    print(f"WARNING: review page is at {head or '?'}, this was built against {SAM_REVIEW_COMMIT}")
rev = os.path.join(work, "review"); os.makedirs(rev, exist_ok=True)
img = os.path.join(rev, "whole_map.png")
if not os.path.exists(img):
    full = Image.open(pass1).convert("RGB"); assert full.size == (MAP_W, MAP_H), full.size
    full.resize((MAP_W // REVIEW_SCALE, MAP_H // REVIEW_SCALE), Image.LANCZOS).save(img)
items = []
for t in json.load(open(os.path.join(work, "plan.json")))["tiles"]:
    for o in t["objects"]:
        x1, y1, x2, y2 = o["box"]
        cx, cy, rx, ry = (x1 + x2) / 2, (y1 + y2) / 2, (x2 - x1) / 2 + MASK_MARGIN, (y2 - y1) / 2 + MASK_MARGIN
        pts = [[round((cx + rx * math.cos(2 * math.pi * k / 40)) / REVIEW_SCALE, 1),
                round((cy + ry * math.sin(2 * math.pi * k / 40)) / REVIEW_SCALE, 1)] for k in range(40)]
        items.append({"class": o["label"], "prompt": o["label"], "collision": "solid", "confidence": 1.0, "points": pts})
json.dump({"chunks": [{"chunk_id": "whole_map", "image": img}]}, open(os.path.join(rev, "manifest.json"), "w"), indent=1)
json.dump({"prompts": LV["review_keywords"]}, open(os.path.join(rev, "prompts.json"), "w"), indent=1)
json.dump(items, open(os.path.join(rev, "finds.json"), "w"), indent=1)
py = os.path.join(SAM_REVIEW_DIR, ".venv", "Scripts", "python.exe")
here = os.path.dirname(os.path.abspath(__file__))
subprocess.run([py, os.path.join(here, "review_prefill.py"), rev], cwd=SAM_REVIEW_DIR, check=True)
cmd = [py, os.path.join(SAM_REVIEW_DIR, "scripts", "review_page.py"), "--manifest", os.path.join(rev, "manifest.json"),
       "--prompts", os.path.join(rev, "prompts.json"), "--cache", os.path.join(rev, "cache"),
       "--publish", os.path.join(rev, "publish"), "--port", str(REVIEW_PORT)]
print("Review page command (run from", SAM_REVIEW_DIR + "):\n  " + " ".join(f'"{c}"' if " " in c else c for c in cmd))
if "--open" in sys.argv:
    subprocess.Popen(cmd, cwd=SAM_REVIEW_DIR, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
    print(f"starting: http://127.0.0.1:{REVIEW_PORT}/  (can take a few minutes to answer)")
