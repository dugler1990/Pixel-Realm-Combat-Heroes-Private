"""REVIEW, THIS PC: the detector's finds on your review page, whole map on one screen, for you to confirm.
    python -X utf8 -I review.py <work folder> [--open]
Needs <work>/review/whole_map.png (pass 1 shrunk by REVIEW_SCALE, made on the pod) and <work>/finds.json.
Pre-fills the page's "main" list with one outline per find: an ellipse in the find's box + MASK_MARGIN, exactly the area
the paste replaces (once; delete <work>/review/cache to start again). With --open it starts the page (sam3local-review-page,
used unchanged) on REVIEW_PORT and the settings panel (review_panel.py) on PANEL_PORT. On the page, main tab: click a
wrong object to take it out, Ctrl + click to fix a shape, New object to draw a missing one, then Export main.
The exported <work>/review/publish/whole_map/polygons.json is the approval read by approved.py.
The manifest also lists a tiny "_reload" chunk: the panel uses it to make the page re-read its saved state after a rerun."""
import json, os, subprocess, sys
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import REVIEW_SCALE, REVIEW_PORT, PANEL_PORT, SAM_REVIEW_DIR, SAM_REVIEW_COMMIT, load_level, setting
from tiling import review_item

Image.MAX_IMAGE_PIXELS = None
LV = load_level()
work = os.path.abspath(sys.argv[1])
here = os.path.dirname(os.path.abspath(__file__))
head = subprocess.run(["git", "-C", SAM_REVIEW_DIR, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
if head != SAM_REVIEW_COMMIT:
    print(f"WARNING: review page is at {head or '?'}, this was built against {SAM_REVIEW_COMMIT}")
rev = os.path.join(work, "review")
img = os.path.join(rev, "whole_map.png")
W, H = LV["map_px"]
assert Image.open(img).size == (W // REVIEW_SCALE, H // REVIEW_SCALE), f"{img} is not pass 1 shrunk by {REVIEW_SCALE}"
helper = os.path.join(rev, "_reload.png")
if not os.path.exists(helper):
    Image.new("RGB", (64, 64), "black").save(helper)
items = [review_item(o, REVIEW_SCALE, (W, H), setting(LV, o["label"], "pad")) for o in json.load(open(os.path.join(work, "finds.json")))["objects"]]
json.dump({"chunks": [{"chunk_id": "whole_map", "image": img}, {"chunk_id": "_reload", "image": helper}]},
          open(os.path.join(rev, "manifest.json"), "w"), indent=1)
json.dump({"prompts": LV["review_keywords"]}, open(os.path.join(rev, "prompts.json"), "w"), indent=1)
json.dump(items, open(os.path.join(rev, "finds.json"), "w"), indent=1)
py = os.path.join(SAM_REVIEW_DIR, ".venv", "Scripts", "python.exe")
subprocess.run([py, os.path.join(here, "review_prefill.py"), rev], cwd=SAM_REVIEW_DIR, check=True)
cmd = [py, os.path.join(SAM_REVIEW_DIR, "scripts", "review_page.py"), "--manifest", os.path.join(rev, "manifest.json"),
       "--prompts", os.path.join(rev, "prompts.json"), "--cache", os.path.join(rev, "cache"),
       "--publish", os.path.join(rev, "publish"), "--port", str(REVIEW_PORT)]
print("Review page command (run from", SAM_REVIEW_DIR + "):\n  " + " ".join(f'"{c}"' if " " in c else c for c in cmd))
if "--open" in sys.argv:
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    subprocess.Popen(cmd, cwd=SAM_REVIEW_DIR, creationflags=flags)
    subprocess.Popen([sys.executable, "-X", "utf8", os.path.join(here, "review_panel.py"), work], creationflags=flags, env=os.environ)
    print(f"review page: http://127.0.0.1:{REVIEW_PORT}/  (can take a few minutes to answer)")
    print(f"settings panel (rerun Qwen per keyword): http://127.0.0.1:{PANEL_PORT}/")
