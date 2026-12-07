"""Helper for review.py (run with the review page's own python, from its folder): creates the page's saved state for
the whole-map chunk exactly as the page would on first open, then fills its "main" list with the finds. Uses the page's
code unchanged: the same create_review_state call as ReviewSession._load_or_create_state makes for a new chunk, without
importing ReviewSession (it pulls in torch and transformers, 2,839 files: 13 s warm, 4-8 min cold, for 0.07 s of work).
A state already saved is loaded as it is; the page merges new keyword slots into it on open. Writes only under
<review folder>/cache."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd() / "scripts"))
import _bootstrap  # noqa: F401
from PIL import Image
from sam3_local.config_loader import load_inference_config, load_prompts_config
from sam3_local.review_state import atomic_write_json, create_review_state, load_json, review_path


def shoelace_area(points):
    """Polygon area, copied from sam3_local.review_filter.shoelace_area (that module imports cv2)."""
    if len(points) < 3:
        return 0.0
    total = 0.0
    for index, (x1, y1) in enumerate(points):
        x2, y2 = points[(index + 1) % len(points)]
        total += float(x1) * float(y2) - float(x2) * float(y1)
    return abs(total) / 2.0


Image.MAX_IMAGE_PIXELS = None
rev = Path(sys.argv[1])
image_path = rev / "whole_map.png"
cache_root = (rev / "cache").resolve()
with Image.open(image_path) as src:
    size = src.size
state = load_json(review_path(cache_root, "whole_map"))
if state is None:
    state = create_review_state(chunk_id="whole_map", image_path=image_path, image_size=size,
                                prompts=load_prompts_config(rev / "prompts.json")["prompts"],
                                config=load_inference_config(), defaults=load_json(cache_root / "review_defaults.json", {}))
if state.get("main"):
    print("main already has", len(state["main"]), "objects: left as it is (delete review/cache to start again)")
else:
    main = []
    for n, it in enumerate(json.load(open(rev / "finds.json")), 1):
        main.append({**it, "area": shoelace_area(it["points"]), "main_id": f"M{n:04d}"})
    state["main"], state["main_next"] = main, len(main) + 1
    atomic_write_json(review_path(cache_root, "whole_map"), state)
    print("main pre-filled with", len(main), "finds")
