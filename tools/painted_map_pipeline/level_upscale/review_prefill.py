"""Helper for review.py (run with the review page's own python, from its folder): creates the page's saved state for
the whole-map chunk exactly as the page would on first open, then fills its "main" list with the finds. Uses the page's
code unchanged (note: calls its ReviewSession._load_or_create_state); writes only under <review folder>/cache."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd() / "scripts"))
import _bootstrap  # noqa: F401
from PIL import Image
from sam3_local.config_loader import load_inference_config, load_prompts_config
from sam3_local.review_filter import shoelace_area
from sam3_local.review_session import ReviewSession
from sam3_local.review_state import atomic_write_json, review_path

Image.MAX_IMAGE_PIXELS = None
rev = Path(sys.argv[1])
image_path = rev / "whole_map.png"
session = ReviewSession(config=load_inference_config(), prompts=load_prompts_config(rev / "prompts.json")["prompts"],
                        cache_root=rev / "cache", publish_root=rev / "publish", auto_open=False, pick_keywords=True)
with Image.open(image_path) as src:
    image = src.convert("RGB")
state = session._load_or_create_state("whole_map", image_path, image)
if state.get("main"):
    print("main already has", len(state["main"]), "objects: left as it is (delete review/cache to start again)")
else:
    main = []
    for n, it in enumerate(json.load(open(rev / "finds.json")), 1):
        main.append({**it, "area": shoelace_area(it["points"]), "main_id": f"M{n:04d}"})
    state["main"], state["main_next"] = main, len(main) + 1
    atomic_write_json(review_path(session.cache_root, "whole_map"), state)
    print("main pre-filled with", len(main), "finds")
