"""REDRAW A RUN'S TILES, ON THE POD (comfy venv): every tile of <run>/plan.json with its own recipe (workflows.py),
split over the ComfyUI servers given (one per GPU, any count). Tiles are drawn at their file's size (a draw scale other
than 1 was applied when the tile was cut); the prompt is the tile's from <run>/prompts.json. Skips tiles already done.
    python3 refine.py <run folder> http://127.0.0.1:8188 [http://127.0.0.1:8189 ...]
Writes <run>/refined/<tile>.png; last line REFINE_DONE or REFINE_INCOMPLETE."""
import json, os, queue, shutil, sys, threading, time, urllib.request
from pathlib import Path
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from workflows import graph

INPUT, OUTDIR = Path("/workspace/comfy/input"), Path("/workspace/comfy/output")


def call(api, p, b=None):
    r = urllib.request.Request(api + p, data=json.dumps(b).encode() if b else None, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=60) as f:
        return json.loads(f.read())


if __name__ == "__main__":
    run, apis = Path(sys.argv[1]), sys.argv[2:]
    tiles, out = run / "tiles", run / "refined"
    plan = {t["name"]: t for t in json.load(open(run / "plan.json"))["tiles"]}
    prompts = json.load(open(run / "prompts.json"))
    out.mkdir(parents=True, exist_ok=True)
    jobs = queue.Queue()
    for name in sorted(plan):
        if not (out / f"{name}.png").exists():
            jobs.put(name)
    print("TODO", jobs.qsize(), "of", len(plan), flush=True)

    def worker(api):
        while True:
            try:
                name = jobs.get_nowait()
            except queue.Empty:
                return
            t = time.time()
            shutil.copy(tiles / f"{name}.png", INPUT / f"_refine_{run.name}_{name}.png")
            g = graph(plan[name].get("recipe", "b2"), f"_refine_{run.name}_{name}.png", f"refine/{run.name}_{name}", prompts[name]["prompt"])
            pid = call(api, "/prompt", {"prompt": g})["prompt_id"]
            while pid not in (h := call(api, f"/history/{pid}")):
                time.sleep(1)
            if h[pid].get("status", {}).get("status_str") == "error":
                print("FAILED", name, json.dumps(h[pid]["status"])[:1500], flush=True); continue
            f = [im for o in h[pid]["outputs"].values() for im in o.get("images", [])][0]
            im = Image.open(OUTDIR / f.get("subfolder", "") / f["filename"]).convert("RGB")
            want = Image.open(tiles / f"{name}.png").size   # the drawn size
            assert im.size == want, (im.size, want)
            im.save(out / f"{name}.png")
            print(f"DONE {name} {api} {time.time() - t:.0f}s", flush=True)

    th = [threading.Thread(target=worker, args=(a,)) for a in apis]
    [t.start() for t in th]; [t.join() for t in th]
    done = len([n for n in plan if (out / f"{n}.png").exists()])
    print("REFINE_DONE" if done >= len(plan) else "REFINE_INCOMPLETE", done, "of", len(plan), flush=True)
