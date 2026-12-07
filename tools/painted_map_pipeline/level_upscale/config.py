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
# Per keyword (object type) in the level file, with these defaults; changed from the review's settings panel:
MIN_BOX = 100                        # "min_box": finds with a side under this many map px are dropped
MAX_BOX = None                       # "max_box": finds with a side over this are dropped; None = no limit (07/02: 900)
VIEW = 1408                          # "view": map px Qwen sees at once (07/02: 1408, the pass-1 tile)
MASK_MARGIN, MASK_FEATHER = 20, 12   # px added around each box; Gaussian blur of the mask edge
EDGE_MARGIN = 128                    # an object must sit at least this far inside its refine tile
REVIEW_EDGE = 64                     # 07/02 only: an approved outline had to sit this far inside an existing tile
LARGE_ROUND = 64                     # a large refine tile's drawn sides are rounded up to a multiple of this
# Redraw recipes: name -> the workflow (workflows.py, a ComfyUI graph) and its settings. Another model or other settings
# = another recipe here (+ its workflow); a keyword picks one with its "recipe" setting (default DEFAULT_RECIPE).
# "b2" (approved 2026-12-02): img2img of the pass-1 tile, held by the jasperai ControlNet on that same tile.
RECIPES = {
    "b2": {"workflow": "flux_jasperai_img2img", "denoise": 0.7, "cn_strength": 0.5, "steps": 28, "guidance": 3.5,
           "seed": 5227, "sampler": "euler", "scheduler": "simple"},
}
DEFAULT_RECIPE = "b2"
# Draw scale: how big an item is drawn compared with the map (keyword setting "draw_scale", default 1 = as 07/02).
# 2 = its area is cut at half a tile, enlarged to TILE, drawn, shrunk back at paste; below 1 = drawn smaller.
# ---- review page (the user's, used unchanged) ----
SAM_REVIEW_DIR = "C:/Users/Douglas/sam3local-review-page"
SAM_REVIEW_COMMIT = "7a7049e"        # branch feat/review-page; 07/02 ran on b590d40; adds main remove / bring back, Result tab, Publish menu picker
REVIEW_SCALE, REVIEW_PORT = 4, 8771  # the whole map is shown shrunk by this factor
PANEL_PORT = 8772                    # the settings panel beside the review page (review_panel.py)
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


def setting(lv, label, key):
    """A keyword's own setting, else the default above (min_box, max_box, view, join, pad, recipe, draw_scale).
    A label that is not a keyword of the level (e.g. "area", a hand-drawn area) has only the defaults."""
    return lv["objects"].get(label, {}).get(key, {"min_box": MIN_BOX, "max_box": MAX_BOX, "view": VIEW, "join": False, "pad": 0,
                                                  "recipe": DEFAULT_RECIPE, "draw_scale": 1}[key])


def view_grid(w, h, view):
    """Detection views of one size: (name, x, y). The 1408 view is the pass-1 grid itself (names rJJcII, as 07/02);
    other sizes overlap by the same share (256 / 1408) and are named v<size>_rJJcII."""
    if view == TILE:
        return tile_names(w, h)
    ov = round(OVERLAP * view / TILE)
    return [(f"v{view}_r{j:02d}c{i:02d}", x, y) for j, y in enumerate(starts(h, view, ov)) for i, x in enumerate(starts(w, view, ov))]


def detect_jobs(lv, keep, only=None):
    """What detection looks at, in order: (view, keywords asked together, view name, x, y). Keywords with the same view
    size are asked together (07/02: all three at 1408). A 1408 view is a pass-1 tile: looked at if it is in keep (touches
    land, as 07/02); a view of another size: if it overlaps a pass-1 tile in keep. keep None = every view."""
    only = list(lv["objects"]) if only is None else only
    bad = [k for k in only if k not in lv["objects"]]
    if bad:
        raise SystemExit(f"not keywords of this level: {bad}")
    w, h = lv["map_px"]
    land = None if keep is None else {nm: (x, y) for nm, x, y in tile_names(w, h) if nm in set(keep)}
    views = {}
    for lab in only:
        views.setdefault(setting(lv, lab, "view"), []).append(lab)
    jobs = []
    for view, labels in sorted(views.items()):
        for nm, x, y in sorted(view_grid(w, h, view)):
            if land is None or (nm in land if view == TILE else any(
                    x < lx + TILE and lx < x + view and y < ly + TILE and ly < y + view for lx, ly in land.values())):
                jobs.append((view, labels, nm, x, y))
    return jobs


def keep_label(lab, yes, confusable):
    """The detector's label for a box, given the tile's yes/no gate answers; None = drop the box.
    A box is kept if its tile said yes to its type, or to a type it is known to be confused with (level file
    "confusable"); then it takes the first type of that group the tile said yes to."""
    group = next((g for g in confusable if lab in g), [lab])
    if not any(yes.get(g) for g in group):
        return None
    return lab if yes.get(lab) else next(g for g in group if yes.get(g))
