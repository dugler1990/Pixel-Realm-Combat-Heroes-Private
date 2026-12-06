"""SETTINGS PANEL, THIS PC (started by review.py --open; needs the pod on and env POD, POD_KEY, LEVEL):
    python -X utf8 review_panel.py <work folder>          -> http://127.0.0.1:PANEL_PORT/
Per keyword (or all): what Qwen is asked, its yes/no gate question, min / max size of a find (map px; empty max = no
limit), view (map px Qwen sees at once). "Rerun Qwen" saves the settings into the level file, sends it to the pod,
reruns detection for that keyword only, one part per GPU, and replaces that keyword's finds on the review page; objects
you drew by hand and every other keyword's objects are kept. Then reload the review page. Each rerun is logged in
<work>/review/reruns.jsonl. The review page itself is not changed: the panel switches it to its "_reload" chunk,
rewrites the saved state, and switches it back, so the page re-reads it."""
import json, os, re, sys, threading, time, traceback, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import POD_DIR, REVIEW_PORT, REVIEW_SCALE, PANEL_PORT, MIN_BOX, MAX_BOX, VIEW, level_path, load_level, setting
from tiling import finds, review_item
import menu
import pod
import results_api
import runs
from config import RECIPES

WORK = os.path.abspath(sys.argv[1])
REV = os.path.join(WORK, "review")
STATE = os.path.join(REV, "cache", "whole_map", "review.json")
status = {"busy": False, "log": []}
lock = threading.Lock()


def say(line):
    status["log"].append(time.strftime("%H:%M:%S ") + line); print(line, flush=True)


def page(path):
    port = int(os.environ.get("REVIEW_PORT_OVERRIDE") or REVIEW_PORT)   # override: tests only
    urllib.request.urlopen(f"http://127.0.0.1:{port}/api/chunk/{path}", timeout=600).read()


def save_settings(changes):
    """changes: {keyword or "*": {field: value}}; written into the level file (other fields untouched)."""
    p = level_path()
    raw = json.load(open(p, encoding="utf-8-sig"))
    for kw, fields in changes.items():
        for k in (raw["objects"] if kw == "*" else [kw]):
            for f, v in fields.items():
                if f in ("ask", "gate") and v:
                    raw["objects"][k][f] = v
                elif f in ("min_box", "view", "pad") and v not in ("", None):
                    raw["objects"][k][f] = int(v)
                elif f == "max_box":
                    raw["objects"][k][f] = None if v in ("", None) else int(v)
                elif f == "join" and v is not None:
                    raw["objects"][k][f] = bool(v)
    json.dump(raw, open(p, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return load_level()


def replace_on_page(kw, new):
    """The keyword's finds on the review page -> new (hand-drawn ones and other keywords kept). Returns how many went."""
    page("_reload")                      # the page lets go of whole_map (its state is saved on every change)
    st = json.load(open(STATE, encoding="utf-8"))
    old = st.get("main", [])
    keep = [m for m in old if m.get("class") != kw or m.get("drawn")]
    nxt = int(st.get("main_next", len(old) + 1))
    for it in new:
        area = abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(it["points"], it["points"][1:] + it["points"][:1]))) / 2
        keep.append({**it, "area": area, "main_id": f"M{nxt:04d}"}); nxt += 1
    st["main"], st["main_next"] = keep, nxt
    tmp = STATE + ".panel.tmp"; json.dump(st, open(tmp, "w", encoding="utf-8")); os.replace(tmp, STATE)
    page("whole_map")                    # the page re-reads the state
    return sum(1 for m in old if m.get("class") == kw and not m.get("drawn"))


def rerun(kw, changes):
    try:
        lv = save_settings(changes)
        say(f"rerun {kw}: settings saved to {level_path()}")
        pod.put(level_path(), f"{POD_DIR}/level.json")
        tag = "".join(c if c.isalnum() else "_" for c in kw)
        g = int(re.findall(r"GPUS(\d+)ZZ", pod.run("echo GPUS$(nvidia-smi -L | wc -l)ZZ"))[-1])   # one part per GPU, any count
        outs = [f"{POD_DIR}/work/rerun_{tag}_{i}.json" for i in range(g)]
        logs = [f"{POD_DIR}/rerun_{tag}_{i}.log" for i in range(g)]
        pod.run(f"rm -f {POD_DIR}/work/rerun_{tag}_*.json {POD_DIR}/rerun_{tag}_*.log; cd /workspace && . vlm/bin/activate && "
                f"for i in $(seq 0 {g - 1}); do "
                f"(CUDA_VISIBLE_DEVICES=$i setsid nohup python3 -u {POD_DIR}/detect.py level {POD_DIR}/work/detect_image.jpg "
                f"{POD_DIR}/keep.json {POD_DIR}/work/rerun_{tag}_$i.json $i {g} '{kw}' > {POD_DIR}/rerun_{tag}_$i.log 2>&1 < /dev/null &); done")
        say(f"rerun {kw}: Qwen running on {g} GPU(s)")
        t0 = time.time()
        while True:
            time.sleep(15)
            o = pod.run(f"for f in {' '.join(logs)}; do tail -n1 $f; done")
            if o.count("DETECT_DONE") == g:
                break
            if "Error" in o or "Traceback" in o or time.time() - t0 > 3600:
                raise RuntimeError("detection failed on the pod: " + o[-500:])
        loc = []
        for i, o in enumerate(outs):
            loc.append(os.path.join(WORK, "rerun", f"{tag}_{i}.json")); pod.get(o, loc[-1])
        n, objs = finds(lv, [json.load(open(f)) for f in loc])
        new = [review_item(o, REVIEW_SCALE, lv["map_px"], setting(lv, o["label"], "pad")) for o in objs]
        gone = replace_on_page(kw, new)
        with open(os.path.join(REV, "reruns.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "keyword": kw, "settings": lv["objects"][kw],
                                "boxes": n, "finds": len(new), "replaced": gone}) + "\n")
        say(f"rerun {kw}: {len(new)} finds (were {gone}; drawn by hand kept). RELOAD THE REVIEW PAGE.")
    except BaseException as e:   # pod.py stops with SystemExit on a failed transfer
        traceback.print_exc(); say(f"rerun {kw} FAILED: {e!r}")
    finally:
        status["busy"] = False


POD_SCRIPTS = ["config.py", "tiling.py", "approved.py", "prompts.py", "refine.py", "workflows.py", "pod_objects.sh"]


def main_objects():
    """The review page's main objects (saved state), removed ones included: the outlines that can be sent."""
    return json.load(open(STATE, encoding="utf-8")).get("main", [])


def candidates():
    """Main objects (and areas drawn in the main state) that have no redraw yet."""
    done = {it["id"] for it in runs.jload(os.path.join(WORK, "results.json"), {"items": []})["items"]}
    lv = load_level()
    colour = lambda lab: "#%02x%02x%02x" % tuple(lv["objects"].get(lab, {}).get("colour", [255, 255, 255]))
    return [{"id": m["main_id"], "label": m.get("class"), "points": m["points"], "color": colour(m.get("class")),
             "removed": bool(m.get("removed"))} for m in main_objects() if m.get("main_id") and m["main_id"] not in done]


def redraw(ids, recipe, draw_scale):
    """A new run with these items (main objects / areas by main_id, or redrawn items again), sent to the pod, redrawn,
    fetched and imported; their new versions appear in the Result tab."""
    name = os.path.basename(WORK)
    try:
        lv = load_level()
        main = {m["main_id"]: m for m in main_objects() if m.get("main_id")}
        done = {it["id"]: it for it in runs.jload(os.path.join(WORK, "results.json"), {"items": []})["items"]}
        items = []
        for i in ids:
            if i in main:
                items.append(runs.item_from_polygon(main[i], lv, recipe or None, draw_scale or None))
            elif i in done and done[i].get("outline"):
                it = done[i]
                items.append({"id": i, "label": it["label"], "outline": it["outline"], "recipe": recipe or setting(lv, it["label"], "recipe"),
                              "draw_scale": draw_scale or setting(lv, it["label"], "draw_scale"), "drawn_by_hand": False})
        if not items:
            raise RuntimeError("nothing to send")
        run = runs.new_run(WORK); r = os.path.basename(run)
        runs.jsave(os.path.join(run, "items.json"), {"items": items})
        say(f"redraw run {r}: {len(items)} items; sending to the pod")
        if not os.environ.get("POD"):
            raise RuntimeError("no pod: start one, set POD / POD_KEY (and POD_DIRECT), restart the panel")
        if "COMFY_UP" not in pod.run("curl -s -m 5 127.0.0.1:8188/system_stats >/dev/null && echo COMFY_\"\"UP"):
            raise RuntimeError("ComfyUI is not running on the pod: run pod_setup.sh (RUNBOOK step 3)")
        here = os.path.dirname(os.path.abspath(__file__))
        for f in POD_SCRIPTS:
            pod.put(os.path.join(here, f), f"{POD_DIR}/{f}")
        pod.put(level_path(), f"{POD_DIR}/level.json")
        if "PASS1_HERE" not in pod.run(f"[ -f /workspace/tile/out/{name}.png ] && echo PASS1_\"\"HERE"):
            say(f"redraw run {r}: pass 1 is not on the pod; sending it (373 MB: seconds direct, ~45 min through the proxy)")
            pod.put(os.path.join(WORK, "pass1.png"), f"/workspace/tile/out/{name}.png")
        pod.put(os.path.join(run, "items.json"), f"{POD_DIR}/runs/{r}/items.json")
        pod.run(f"setsid nohup bash {POD_DIR}/pod_objects.sh {name} {r} > /dev/null 2>&1 < /dev/null &")
        t0 = time.time()
        while True:
            time.sleep(20)
            o = pod.run(f"tail -n2 {POD_DIR}/objects_{r}.log; tail -n1 {POD_DIR}/refine_{r}.log 2>/dev/null")
            if "OBJECTS_DONE" in o:
                break
            if "OBJECTS_FAILED" in o or time.time() - t0 > 4 * 3600:
                raise RuntimeError("the pod run failed: " + o[-500:])
            last = [l for l in o.strip().splitlines() if l.startswith(("DONE", "TODO", "items:"))]
            if last:
                say(f"redraw run {r}: {last[-1][:120]}")
        pod.get(f"{POD_DIR}/runs/{r}/refined.tar", os.path.join(run, "refined.tar"))
        import tarfile
        with tarfile.open(os.path.join(run, "refined.tar")) as tf:
            tf.extractall(run)
        runs.import_run(WORK, r)
        results_api.images(WORK, os.path.join(WORK, "pass1.png"), log=say)
        say(f"redraw run {r} done: reload the Result tab")
    except BaseException as e:
        traceback.print_exc(); say(f"redraw FAILED: {e!r}")
    finally:
        status["busy"] = False


def menu_view():
    """The game's level menu for the Publish picker: cells (taken: level number, name, picture; open), and a slug and
    card name not in the game yet to start from."""
    lv = load_level()
    repo = lv["publish"]["repo"]
    rows, cols = menu.grid(repo)
    slug, title = menu.suggest(repo, lv["slug"], lv["title"])
    return {"rows": rows, "cols": cols, "cells": menu.cells(repo), "slug": slug, "title": title,
            "repo": os.path.basename(os.path.normpath(repo)), "map": os.path.exists(os.path.join(WORK, "map.png"))}


def publish(slug, title, slot):
    import subprocess
    try:
        say(f"publish: making the playable level {slug} for menu row {slot[0] + 1}, column {slot[1] + 1} (~15 min)...")
        p = subprocess.run([sys.executable, "-X", "utf8", "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "publish.py"),
                            os.path.join(WORK, "map.png"), "--slug", slug, "--title", title, "--slot", f"{slot[0]},{slot[1]}"],
                           capture_output=True, text=True)
        if p.returncode:
            raise RuntimeError(p.stderr[-800:])
        say("publish: " + " | ".join(p.stdout.strip().splitlines()[-3:]))
    except BaseException as e:
        traceback.print_exc(); say(f"publish FAILED: {e!r}")
    finally:
        status["busy"] = False


def make_images():
    try:
        results_api.images(WORK, os.path.join(WORK, "pass1.png"), log=say)
    except BaseException as e:
        traceback.print_exc(); say(f"result pictures FAILED: {e!r}")


def accept():
    """Paste with the choices -> <work>/map.png (+ map_q95.jpg)."""
    import subprocess
    try:
        say("accept: pasting your choices into the map (a few minutes)...")
        p = subprocess.run([sys.executable, "-X", "utf8", "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "paste.py"),
                            WORK, os.path.join(WORK, "pass1.png"), os.path.join(WORK, "map")], capture_output=True, text=True)
        if p.returncode:
            raise RuntimeError(p.stderr[-800:])
        say("accept: " + p.stdout.strip().splitlines()[-1])
        say(f"accept: map written: {os.path.join(WORK, 'map.png')}")
    except BaseException as e:
        traceback.print_exc(); say(f"accept FAILED: {e!r}")
    finally:
        status["busy"] = False


HTML = """<!doctype html><meta charset=utf-8><title>Qwen settings</title>
<style>body{font:14px sans-serif;margin:16px}td,th{padding:3px 6px;vertical-align:top}input[type=text]{width:360px}
input[type=number]{width:80px}#log{white-space:pre;background:#eee;padding:8px;margin-top:12px}</style>
<h3>Qwen detection settings per keyword</h3>
<p>Sizes in map px. Max empty = no limit. View = how much map Qwen sees at once (bigger sees big objects whole).
Join = boxes of that keyword that touch or overlap become one find (a big object seen in pieces).
Pad = %% of the box's size added on each side of the outline (when Qwen's box cuts off part of the object).
Defaults: min %(MIN)s, max %(MAX)s, view %(VIEW)s, join off, pad 0. "Rerun Qwen" saves, reruns that keyword on the pod (~1-5 min), and
replaces its finds on the review page (hand-drawn kept). Then reload the review page.</p>
<table id=t><tr><th>keyword</th><th>asked to find / gate question</th><th>min</th><th>max</th><th>view</th><th>join</th><th>pad %%</th><th></th></tr></table>
<div id=log></div>
<script>
let lv;
async function load(){lv=await (await fetch('/api/level')).json();const t=document.getElementById('t');
 const rows=[['*',{ask:'',gate:'',min_box:'',max_box:'',view:''}]].concat(Object.entries(lv));
 for(const [k,o] of rows){const r=t.insertRow();const id=k.replace(/\\W/g,'_');
  r.innerHTML=`<td><b>${k=='*'?'all keywords':k}</b></td><td>${k=='*'?'(sizes and view only)':`<input type=text id=a_${id} value="${o.ask}"><br><input type=text id=g_${id} value="${o.gate}">`}</td>
  <td><input type=number id=n_${id} value="${o.min_box??''}"></td><td><input type=number id=x_${id} value="${o.max_box??''}"></td>
  <td><input type=number id=v_${id} value="${o.view??''}"></td><td>${k=='*'?'':`<input type=checkbox id=j_${id} ${o.join?'checked':''}>`}</td><td><input type=number id=p_${id} value="${o.pad??''}"></td><td>${k=='*'?`<button onclick="go('*')">Save for all</button>`:`<button onclick="go('${k}')">Rerun Qwen</button>`}</td>`;}}
async function go(k){const id=k.replace(/\\W/g,'_');const v=s=>document.getElementById(s+id)?.value;
 const ch={};ch[k]={min_box:v('n_'),max_box:v('x_'),view:v('v_'),pad:v('p_')};if(k!='*'){ch[k].ask=v('a_');ch[k].gate=v('g_');ch[k].join=document.getElementById('j_'+id).checked;}
 if(k=='*'){for(const f of ['min_box','view','pad'])if(ch[k][f]==='')delete ch[k][f];if(document.getElementById('x_'+id).value==='')delete ch[k].max_box;}
 const r=await (await fetch('/api/'+(k=='*'?'save':'rerun'),{method:'POST',body:JSON.stringify({keyword:k,changes:ch})})).json();
 if(r.error)alert(r.error);if(k=='*')location.reload();}
setInterval(async()=>{const s=await (await fetch('/api/status')).json();document.getElementById('log').textContent=(s.busy?'RUNNING...\\n':'')+s.log.slice(-15).join('\\n')},2000);
load();
</script>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        return

    def send(self, data, ctype="application/json", cache="no-store"):
        b = data if isinstance(data, bytes) else data.encode() if isinstance(data, str) else json.dumps(data).encode()
        self.send_response(200); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b)))
        self.send_header("Access-Control-Allow-Origin", "*")   # the review page (another port) reads the results
        self.send_header("Cache-Control", cache); self.end_headers(); self.wfile.write(b)

    def do_OPTIONS(self):
        self.send_response(204); self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST"); self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        if self.path == "/api/results":
            lv = load_level()
            return self.send({**results_api.view(WORK), "candidates": candidates(), "recipes": list(RECIPES),
                              "defaults": {k: {"recipe": setting(lv, k, "recipe"), "draw_scale": setting(lv, k, "draw_scale")} for k in lv["objects"]},
                              "pod": bool(os.environ.get("POD")), "busy": status["busy"]})
        if self.path.startswith("/img/"):
            f = os.path.join(WORK, "result_img", os.path.basename(self.path[5:]))
            if not os.path.exists(f):
                self.send_response(404); self.send_header("Access-Control-Allow-Origin", "*"); self.end_headers(); return
            return self.send(open(f, "rb").read(), "image/webp", "max-age=3600")   # a version's picture never changes
        if self.path == "/api/menu":
            return self.send(menu_view())
        m = re.fullmatch(r"/menu_img/(\d+)_(\d+)\.png(\?.*)?", self.path)
        if m:   # a menu card's picture, from the game repo (no-store: a publish changes it)
            f = os.path.join(load_level()["publish"]["repo"], "Graphics", "Level", f"{m.group(1)}_{m.group(2)}.png")
            if not os.path.exists(f):
                self.send_response(404); self.send_header("Access-Control-Allow-Origin", "*"); self.end_headers(); return
            return self.send(open(f, "rb").read(), "image/png")
        if self.path == "/api/level":
            lv = load_level()
            return self.send({k: {"ask": o["ask"], "gate": o["gate"], **{f: setting(lv, k, f) for f in ("min_box", "max_box", "view", "join", "pad")}}
                              for k, o in lv["objects"].items()})
        if self.path == "/api/status":
            return self.send(status)
        self.send(HTML % {"MIN": MIN_BOX, "MAX": MAX_BOX or "none", "VIEW": VIEW}, "text/html; charset=utf-8")

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        with lock:
            if self.path == "/api/choose":
                return self.send(results_api.choose(WORK, set(body["ids"]), body["choice"]))
            if status["busy"]:
                return self.send({"error": "the panel is busy (a rerun or accept is running)"})
            if self.path == "/api/accept":
                status["busy"] = True
                threading.Thread(target=accept, daemon=True).start()
                return self.send({"ok": True})
            if self.path == "/api/redraw":
                if body.get("recipe") and body["recipe"] not in RECIPES:
                    return self.send({"error": "unknown recipe"})
                ds = float(body["draw_scale"]) if body.get("draw_scale") not in (None, "") else None
                if ds is not None and not 0.25 <= ds <= 4:
                    return self.send({"error": "draw scale must be between 0.25 and 4"})
                status["busy"] = True
                threading.Thread(target=redraw, args=(list(body["ids"]), body.get("recipe") or None, ds), daemon=True).start()
                return self.send({"ok": True})
            if self.path == "/api/publish":
                lv = load_level()
                slug, title = str(body.get("slug") or "").strip(), str(body.get("title") or "").strip()
                slot = body.get("slot")
                slot = (int(slot[0]), int(slot[1])) if isinstance(slot, list) and len(slot) == 2 else None
                why = ("no map yet: press Accept first" if not os.path.exists(os.path.join(WORK, "map.png"))
                       else menu.problem(lv["publish"]["repo"], slug, title, slot))
                if why:
                    return self.send({"error": why})
                status["busy"] = True
                threading.Thread(target=publish, args=(slug, title, slot), daemon=True).start()
                return self.send({"ok": True})
            if self.path == "/api/save":
                save_settings(body["changes"]); say("settings saved for all keywords (no rerun)")
                return self.send({"ok": True})
            if self.path == "/api/rerun":
                if body["keyword"] not in load_level()["objects"]:
                    return self.send({"error": "unknown keyword"})
                status["busy"] = True
                threading.Thread(target=rerun, args=(body["keyword"], body["changes"]), daemon=True).start()
                return self.send({"ok": True})
        self.send({"error": "not found"})


if __name__ == "__main__":
    load_level()
    print(f"settings panel: http://127.0.0.1:{PANEL_PORT}/", flush=True)
    if os.path.exists(os.path.join(WORK, "results.json")):
        threading.Thread(target=make_images, daemon=True).start()   # the Result tab's pictures, missing ones only
    ThreadingHTTPServer(("127.0.0.1", PANEL_PORT), H).serve_forever()
