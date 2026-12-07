"""CHECK, THIS PC (no pod): the repo copy reproduces the 07/02 run (level 15) exactly, from the files that run saved.
    <repo venv python> -X utf8 check_0702.py
Each line prints SAME or DIFF; the last line CHECK_PASSED or CHECK_FAILED. Writes into work/check_0702/ (~400 MB).
What it cannot check without a pod: the GPU steps themselves (pass 1, detection, prompts, regenerate); for those it
checks that the requests sent to ComfyUI and the prompts are identical to 07/02's."""
import ast, hashlib, json, os, shutil, subprocess, sys
import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
OLD = r"C:\Users\Douglas\Downloads\open_models_test_2026-11-30"
OR, HO = os.path.join(OLD, "object_refine"), os.path.join(OLD, "FLUX_JASPERAI_HANDOFF")
PASS1 = os.path.join(OLD, "upscale", "FULL_LEVEL_LEO104_PASS1", "9_full_level_leo104_flux_s0.6.png")
LEVEL15 = os.path.join(OLD, "upscale", "FULL_LEVEL_LEO104_REFINED", "full_level_objects_refined.png")
CK = os.path.join(HERE, "work", "check_0702"); os.makedirs(CK, exist_ok=True)
os.environ["LEVEL"] = os.path.join(HERE, "levels", "07_02.json")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
import config as new  # noqa: E402
import workflows  # noqa: E402
import runs  # noqa: E402
fails = []


def same(what, a, b):
    ok = a == b
    print("SAME" if ok else "DIFF", what, flush=True)
    if not ok:
        fails.append(what)


def run(script, *args):
    subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, script), *args], check=True, cwd=CK)


def md5(p): return hashlib.md5(open(p, "rb").read()).hexdigest()


def old_module(path, name):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def graph_fn(path, env):
    """The graph() function of an old script (the scripts run on import, so only that function is taken)."""
    tree = ast.parse(open(path, encoding="utf-8").read())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "graph")
    ns = dict(env); exec(compile(ast.Module([fn], []), path, "exec"), ns); return ns["graph"]


oc = old_module(os.path.join(OR, "config.py"), "old_config")
lv = new.load_level()
# 1. settings
same("map size", tuple(lv["map_px"]), (oc.MAP_W, oc.MAP_H))
same("object types + detector wording", {k: v["ask"] for k, v in lv["objects"].items()}, oc.OBJECTS)
same("object order", list(lv["objects"]), list(oc.OBJECTS))
same("gate questions", {k: v["gate"] for k, v in lv["objects"].items()}, oc.GATE)
same("checklist", [tuple(c) for c in lv["checklist"]], [tuple(c) for c in oc.CHECKLIST])
for k in ["TILE", "OVERLAP", "MIN_BOX", "MASK_MARGIN", "MASK_FEATHER", "EDGE_MARGIN", "REVIEW_SCALE", "REVIEW_PORT", "SAM_REVIEW_DIR"]:
    same(f"config {k}", getattr(new, k), getattr(oc, k))
b2 = new.RECIPES["b2"]
same("recipe b2 = 07/02's regenerate settings",
     (b2["denoise"], b2["cn_strength"], b2["steps"], b2["guidance"], b2["seed"], b2["sampler"], b2["scheduler"], new.DEFAULT_RECIPE),
     (oc.DENOISE, oc.CN_STRENGTH, oc.STEPS, oc.GUIDANCE, oc.SEED, oc.SAMPLER, oc.SCHEDULER, "b2"))
same("DETECT_SCALE = 2, as 07/02 actually ran (old config said 1; the uploaded image was half size)",
     (new.DETECT_SCALE, Image.open(os.path.join(OR, "work_level_half.jpg")).size), (2, (oc.MAP_W // 2, oc.MAP_H // 2)))
same("tile grid", new.tile_names(*lv["map_px"]), [(f"r{j:02d}c{i:02d}", x, y) for j, y in enumerate(oc.starts(oc.MAP_H)) for i, x in enumerate(oc.starts(oc.MAP_W))])
# 2. prompts from the checklist answers
op = json.load(open(os.path.join(OR, "work", "prompts.json")))
same(f"prompts ({len(op)} tiles)", {k: new.build_prompt(lv, v["yes"]) for k, v in op.items()}, {k: v["prompt"] for k, v in op.items()})
# 3. label rule (old: step1_detect_pod.py lines 73-82), every label x every gate answer
def old_rule(lab, yes):
    if lab == "igloo":
        return lab if yes["igloo"] else None
    if not (yes["cave entrance"] or yes["ice hole"]):
        return None
    return lab if yes[lab] else ("cave entrance" if yes["cave entrance"] else "ice hole")
combos = [dict(zip(oc.GATE, (a, b, c))) for a in (0, 1) for b in (0, 1) for c in (0, 1)]
same("detector label rule (24 cases)", [new.keep_label(l, y, lv["confusable"]) for l in oc.OBJECTS for y in combos],
     [old_rule(l, y) for l in oc.OBJECTS for y in combos])
# 4. requests sent to ComfyUI
g_old = graph_fn(os.path.join(HO, "tiles_run.py"), {"strength": 0.6, "T": 1408, "steps": 28})
g_new = graph_fn(os.path.join(HERE, "tiles_run.py"), {"P1_STRENGTH": new.P1_STRENGTH, "T": new.TILE, "P1_STEPS": new.P1_STEPS})
same("pass-1 ComfyUI request", g_new("a.png", "p"), g_old("a.png", "p"))
r_old = graph_fn(os.path.join(OR, "step4_refine_pod.py"), {k: getattr(oc, k) for k in ["DENOISE", "CN_STRENGTH", "STEPS", "GUIDANCE", "SEED", "SAMPLER", "SCHEDULER"]})
same("regenerate ComfyUI request (recipe b2)", workflows.graph("b2", "a.png", "p", "text"), r_old("a.png", "p", "text"))
# 5. Leonardo input size for the 07/02 original
from tools.painted_map_pipeline.world_levels.flux_upscale import leonardo_input  # noqa: E402
same("Leonardo input size", leonardo_input(Image.open(lv["original"]).size), (4, (3456, 1888)))
# 6. pass-1 split over 2 GPUs: every land tile drawn exactly once
keep = json.load(open(os.path.join(HERE, "levels", "07_02_keep.json")))["keep"]
land = [a for a in new.tile_names(*lv["map_px"]) if a[0] in keep]
parts = [n for i in (0, 1) for k, (n, _, _) in enumerate(land) if k % 2 == i]
same(f"2-GPU split covers the {len(keep)} land tiles once", sorted(parts), sorted(keep))
# 7. detection image + review image (07/02's detection image was made on this PC; on the pod a different Pillow may
#    give other JPEG bytes)
run("detect.py", "image", PASS1, os.path.join(CK, "detect_image.jpg"), os.path.join(CK, "review_image.png"))
same("detection image bytes", md5(os.path.join(CK, "detect_image.jpg")), md5(os.path.join(OR, "work_level_half.jpg")))
same("review image size", Image.open(os.path.join(CK, "review_image.png")).size, (oc.MAP_W // 4, oc.MAP_H // 4))
# 8. what detection looks at: 07/02 = the land tiles, sorted, all keywords asked together
same("detection jobs", [(v, l, n, x, y) for v, l, n, x, y in new.detect_jobs(lv, keep)],
     [(1408, list(oc.OBJECTS), n, x, y) for n, x, y in sorted(new.tile_names(*lv["map_px"])) if n in keep])
# 9. finds + refine tiles from the saved detections (07/02 grouped the detector's boxes)
import tiling  # noqa: E402
det = [json.load(open(os.path.join(OR, "work", f))) for f in ("detect_0.json", "detect_1.json")]
nb, merged = tiling.finds(lv, det)
po = json.load(open(os.path.join(OR, "work", "plan.json")))
tl = tiling.group(merged, *lv["map_px"], pad=new.MASK_MARGIN)
same(f"finds -> refine tiles ({len(po['tiles'])})", [{k: v for k, v in t.items() if k not in ("w", "h")} for t in tl], po["tiles"])
full = Image.open(PASS1).convert("RGB")
tiling.cut(full, tl, os.path.join(CK, "tiles_0702"))
same("refine tile pictures, pixel for pixel", all(np.array_equal(np.asarray(Image.open(os.path.join(CK, "tiles_0702", t["name"] + ".png"))),
                                                                  np.asarray(Image.open(os.path.join(OR, "work", "tiles", t["name"] + ".png"))))
                                                   for t in po["tiles"]), True)
# 10. the new approved plan (tiles planned from your approval) on 07/02's saved export
EXP = os.path.join(OR, "work", "review", "publish", "whole_map", "polygons.json")
AP = os.path.join(CK, "approved"); os.makedirs(AP, exist_ok=True)
json.dump({"items": [runs.item_from_polygon(p, lv, k=k) for k, p in enumerate(json.load(open(EXP))["polygons"])]}, open(os.path.join(AP, "items.json"), "w"))
run("approved.py", os.path.join(AP, "items.json"), PASS1, AP)
an = json.load(open(os.path.join(AP, "plan.json")))
objs = [(o, t) for t in an["tiles"] for o in t["objects"]]
same("approved plan: all 35 objects, each inside its tile by EDGE_MARGIN, none large",
     (len(objs), all(o["box"][0] - t["x"] >= new.EDGE_MARGIN and o["box"][1] - t["y"] >= new.EDGE_MARGIN and
                     t["x"] + t["w"] - o["box"][2] >= new.EDGE_MARGIN and t["y"] + t["h"] - o["box"][3] >= new.EDGE_MARGIN for o, t in objs),
      any(t.get("large") for t in an["tiles"])), (35, True, False))
same("approved tiles = crops of pass 1", all(np.array_equal(np.asarray(Image.open(os.path.join(AP, "tiles", t["name"] + ".png"))),
                                                             np.asarray(full.crop((t["x"], t["y"], t["x"] + t["w"], t["y"] + t["h"]))))
                                              for t in an["tiles"]), True)
# 11. large tiles (the pyramid of level 12: ~2135 x 1847 px)
pyr = {"label": "igloo", "box": [6280, 3001, 8415, 4848]}
lt = tiling.large_tile("L000", pyr, *lv["map_px"])
same("large tile holds the pyramid by EDGE_MARGIN, sides multiples of 64, inside the map",
     (not tiling.fits(pyr["box"]), lt["w"] % 64, lt["h"] % 64, pyr["box"][0] - lt["x"] >= 128, pyr["box"][1] - lt["y"] >= 128,
      lt["x"] + lt["w"] - pyr["box"][2] >= 128, lt["y"] + lt["h"] - pyr["box"][3] >= 128, lt["x"] >= 0, lt["y"] >= 0),
     (True, 0, 0, True, True, True, True, True, True))
same("large tile at draw scale 1: drawn size = map size", (lt["dw"], lt["dh"]), (lt["w"], lt["h"]))
# 11b. draw scale 2: a tile covers half a TILE of map, is drawn at TILE; a large one is drawn twice its map size
lt2 = tiling.large_tile("L000", pyr, *lv["map_px"], scale=2)
same("draw scale 2: normal tile side 704 map px; large tile drawn ~2x, multiples of 64, holds the pyramid",
     (tiling.side_for(2), lt2["dw"] % 64, lt2["dh"] % 64, abs(lt2["dw"] / lt2["w"] - 2) < 0.01, pyr["box"][0] >= lt2["x"],
      lt2["x"] + lt2["w"] >= pyr["box"][2]), (704, 0, 0, True, True, True))
# 12. paste with 07/02's saved approved plan and regenerated tiles (imported as a run, everything chosen) -> level 15
for f in ("results.json", "choices.json"):
    if os.path.exists(os.path.join(CK, f)):
        os.remove(os.path.join(CK, f))
runs.legacy_run(CK, "0702", os.path.join(OR, "work", "plan_approved.json"), os.path.join(OR, "work", "refined"))
run("paste.py", CK, PASS1, os.path.join(CK, "map"))
same("final map, pixel for pixel, = level 15's", np.array_equal(np.asarray(Image.open(os.path.join(CK, "map.png"))),
                                                               np.asarray(Image.open(LEVEL15))), True)
print("CHECK_PASSED" if not fails else f"CHECK_FAILED {fails}", flush=True)