"""Level upscale: the process settings (one place, the values used on 07/02) and the level's own settings.

The level is a JSON file in levels/ (see RUNBOOK.md). Which one: env LEVEL (a path), else level.json next to this
file (that is how the pod gets it: the runbook uploads the level file as /workspace/lu/level.json)."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))

# ---- pass 1 (tiles_run.py), as run on 07/02 (FLUX_JASPERAI_HANDOFF/README.md) ----
TILE, OVERLAP = 1408, 256            # tile size; overlap (stride 1152, last row/column flush with the edge)
P1_STRENGTH, P1_STEPS = 0.6, 28      # jasperai ControlNet strength, steps; from noise, empty prompt
# ---- objects ----
DETECT_SCALE = 2                     # detection image = pass 1 shrunk by this factor (Lanczos, JPEG q90); 07/02 ran at 2
DETECT_JPEG_QUALITY = 90
MIN_BOX = 100                        # boxes with a side under this many map px are dropped
MAX_BOX = 900                        # boxes with a side over this many map px are dropped (step2_plan.py on 07/02)
MASK_MARGIN, MASK_FEATHER = 20, 12   # px added around each box; Gaussian blur of the mask edge
EDGE_MARGIN = 128                    # an object must sit at least this far inside its refine tile
REVIEW_EDGE = 64                     # an approved outline must sit this far inside its refine tile
# Regenerate = "B2" (approved 2026-12-02): img2img of the pass-1 tile, held by the jasperai ControlNet on that same tile.
DENOISE, CN_STRENGTH = 0.7, 0.5
STEPS, GUIDANCE, SEED, SAMPLER, SCHEDULER = 28, 3.5, 5227, "euler", "simple"
# ---- review page (the user's, used unchanged) ----
SAM_REVIEW_DIR = "C:/Users/Douglas/sam3local-review-page"
SAM_REVIEW_COMMIT = "b590d40"        # the commit the 07/02 review ran on (branch feat/review-page)
REVIEW_SCALE, REVIEW_PORT = 4, 8771  # the whole map is shown shrunk by this factor
# ---- pod ----
POD_DIR = "/workspace/lu"
QWEN = "/workspace/hf/Qwen2.5-VL-7B-Instruct"
COMFY_PORTS = (8188, 8189)           # one ComfyUI per GPU


def level_path():
    return os.environ.get("LEVEL") or os.path.join(HERE, "level.json")


def load_level(path=None):
    """The level file, checked: every field the scripts read is there and nothing is left as TODO."""
    p = path or level_path()
    lv = json.load(open(p, encoding="utf-8-sig"))   # -sig: Notepad / PowerShell may save a BOM
    need = ["slug", "title", "original", "map_px", "objects", "checklist", "prompt", "review_keywords"]
    missing = [k for k in need if k not in lv]
    todo = [k for k in need if k in lv and "TODO" in json.dumps(lv[k])]
    if missing or todo or not lv["objects"]:
        raise SystemExit(f"level file {p} not finished: missing {missing}, TODO in {todo}")
    lv["_path"] = os.path.abspath(p)
    return lv


def starts(total, tile=TILE, overlap=OVERLAP):
    """Tile start positions along one axis: stride tile - overlap, last tile flush with the edge."""
    s = list(range(0, max(total - tile, 0) + 1, tile - overlap))
    if s[-1] + tile < total:
        s.append(total - tile)
    return s


def tile_names(w, h):
    """Every tile of the pass-1 grid in row-major order: (name, x, y), name rJJcII."""
    return [(f"r{j:02d}c{i:02d}", x, y) for j, y in enumerate(starts(h)) for i, x in enumerate(starts(w))]


def build_prompt(lv, yes):
    """Prompt of a refine tile: head + the phrases of the checklist items answered yes + tail."""
    pr = lv["prompt"]
    ph = [p for k, _, p in lv["checklist"] if k in yes] or [pr["fallback"]]
    return pr["head"] + pr["land"] + "; ".join(ph) + "." + pr["tail"]


def keep_label(lab, yes, confusable):
    """The detector's label for a box, given the tile's yes/no gate answers; None = drop the box.
    A box is kept if its tile said yes to its type, or to a type it is known to be confused with (level file
    "confusable"); then it takes the first type of that group the tile said yes to."""
    group = next((g for g in confusable if lab in g), [lab])
    if not any(yes.get(g) for g in group):
        return None
    return lab if yes.get(lab) else next(g for g in group if yes.get(g))
