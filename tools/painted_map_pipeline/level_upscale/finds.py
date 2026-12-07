"""FINDS (this PC or pod; no GPU): the detector's boxes -> one list of objects for the review.
    python -X utf8 -I finds.py <out finds.json> <detect json> [<detect json> ...]
Boxes over a keyword's max_box are dropped, boxes found twice (view overlaps) merged (tiling.finds, 07/02's rule)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import load_level
from tiling import finds

LV = load_level()
n, objects = finds(LV, [json.load(open(f)) for f in sys.argv[2:]])
json.dump({"objects": objects}, open(sys.argv[1], "w"), indent=1)
count = {l: sum(o["label"] == l for o in objects) for l in LV["objects"]}
print(n, "boxes ->", len(objects), "objects", count, "->", sys.argv[1])
