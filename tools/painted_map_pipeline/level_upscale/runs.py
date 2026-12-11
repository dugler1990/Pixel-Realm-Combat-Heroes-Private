"""RUNS, RESULTS, CHOICES (this PC; no GPU). See PLAN_result_tab.md.
- A run = one trip to the pod: work/<level>/runs/NNN/ holds items.json (what was sent), then plan.json, tiles/,
  prompts.json, refined/ (what came back).
- results.json (work folder): every item ever redrawn and its versions; runs only add to it.
    {"items": [{"id", "label", "outline" | "box", "versions": ["<run>:<tile>", ...]}],
     "tiles": {"<run>:<tile>": {"run", "name", "x", "y", "w", "h", "dw", "dh", "recipe", "draw_scale", "file"}}}
- choices.json (work folder): {"<item id>": "pass1" | "<run>:<tile>"}; an item not listed uses its latest version.

    python -X utf8 -I runs.py export <work>                          the review page's export -> a new run's items.json
    python -X utf8 -I runs.py import <work> <run>                    a fetched run (refined/ + plan.json) -> results.json
    python -X utf8 -I runs.py legacy <work> <run> <plan> <refined>   an older plan file + its refined folder -> a run"""
import json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import REVIEW_SCALE, TILE, load_level, setting


def jload(p, default):
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else default


def jsave(p, data):
    tmp = p + ".tmp"; json.dump(data, open(tmp, "w", encoding="utf-8"), indent=1); os.replace(tmp, p)


def runs_dir(work):
    return os.path.join(work, "runs")


def new_run(work):
    """The next run's folder (001, 002, ...), created."""
    os.makedirs(runs_dir(work), exist_ok=True)
    n = max([int(d) for d in os.listdir(runs_dir(work)) if d.isdigit()] or [0]) + 1
    path = os.path.join(runs_dir(work), f"{n:03d}"); os.makedirs(path); return path


def item_from_polygon(p, lv, recipe=None, draw_scale=None, k=0):
    """A review-page polygon (main tab export: review px) -> an item (map px) with its keyword's recipe and draw scale.
    Its id is the page's main_id (M0001...); an older export without one: P<k>."""
    lab = p.get("class")
    return {"id": p.get("main_id") or f"P{k:04d}", "label": lab, "outline": [[x * REVIEW_SCALE, y * REVIEW_SCALE] for x, y in p["points"]],
            "recipe": recipe or setting(lv, lab, "recipe"), "draw_scale": draw_scale or setting(lv, lab, "draw_scale"),
            "drawn_by_hand": bool(p.get("drawn"))}


def export_run(work, lv):
    """Everything in the review page's last Export main -> a new run's items.json. Returns the run folder."""
    exp = jload(os.path.join(work, "review", "publish", "whole_map", "polygons.json"), None)
    if exp is None:
        raise SystemExit("no export yet: press Export main on the review page")
    run = new_run(work)
    jsave(os.path.join(run, "items.json"), {"items": [item_from_polygon(p, lv, k=k) for k, p in enumerate(exp["polygons"])]})
    return run


def import_run(work, run):
    """A run's plan.json + refined/ -> results.json: new items appended, each drawn tile a new version of its items."""
    rd = os.path.join(runs_dir(work), run)
    plan = jload(os.path.join(rd, "plan.json"), None)
    res = jload(os.path.join(work, "results.json"), {"items": [], "tiles": {}})
    by_id = {it["id"]: it for it in res["items"]}
    added = missing = 0
    for t in plan["tiles"]:
        f = os.path.join(rd, "refined", t["name"] + ".png")
        if not os.path.exists(f):
            missing += 1; continue
        key = f"{run}:{t['name']}"
        res["tiles"][key] = {"run": run, "name": t["name"], "x": t["x"], "y": t["y"], "w": t["w"], "h": t["h"],
                             "dw": t.get("dw", t["w"]), "dh": t.get("dh", t["h"]), "recipe": t.get("recipe", "b2"),
                             "draw_scale": t.get("draw_scale", 1), "file": os.path.relpath(f, work).replace("\\", "/")}
        for o in t["objects"]:
            it = by_id.get(o["id"])
            if it is None:
                it = {"id": o["id"], "label": o["label"], "versions": []}
                it.update({"outline": o["outline"]} if o.get("outline") else {"box": o["box"]})
                res["items"].append(it); by_id[o["id"]] = it
            if key not in it["versions"]:
                it["versions"].append(key); added += 1
    jsave(os.path.join(work, "results.json"), res)
    print(f"IMPORT_DONE run {run}: {added} versions, {missing} tiles missing; {len(res['items'])} items in results")
    return res


def legacy_run(work, run, plan_file, refined):
    """An older plan (07/02's or the first Sunspine plan_approved.json: no ids, recipes or draw scales) and its refined
    folder -> run <run>: ids <run>-<tile>-<k>, recipe b2, draw scale 1; then imported."""
    rd = os.path.join(runs_dir(work), run); os.makedirs(rd, exist_ok=True)
    plan = json.load(open(plan_file))
    for t in plan["tiles"]:
        t.setdefault("recipe", "b2"); t.setdefault("draw_scale", 1); t.setdefault("w", TILE); t.setdefault("h", TILE)
        for k, o in enumerate(t["objects"]):
            o.setdefault("id", f"{run}-{t['name']}-{k}")
    jsave(os.path.join(rd, "plan.json"), plan)
    if os.path.exists(os.path.join(rd, "refined")):
        shutil.rmtree(os.path.join(rd, "refined"))
    shutil.copytree(refined, os.path.join(rd, "refined"))
    return import_run(work, run)


def choice_of(item, choices):
    """The version an item uses: its choice, else its latest version; "pass1" = not redrawn."""
    c = choices.get(item["id"])
    return c if c == "pass1" or c in item["versions"] else item["versions"][-1]


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "export":
        print("RUN", os.path.basename(export_run(a[1], load_level())))
    elif a[0] == "import":
        import_run(a[1], a[2])
    elif a[0] == "legacy":
        legacy_run(a[1], a[2], a[3], a[4])
    else:
        raise SystemExit(__doc__)
