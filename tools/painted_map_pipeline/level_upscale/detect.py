"""FIND OBJECTS, ON THE POD (vlm venv): Qwen2.5-VL-7B, greedy decoding (same image -> same boxes). One process per GPU.

    python3 detect.py image <pass-1 map PNG> <out detect image JPEG> <out review image PNG>
        detection image, made as on 07/02: pass 1 as JPEG q95, shrunk by DETECT_SCALE (Lanczos), JPEG q90 (the bytes
        depend on the Pillow version). Review image: pass 1 shrunk by REVIEW_SCALE (Lanczos), for the review page.
    python3 detect.py level <detect image> <keep.json | all> <out.json> <part i> <of n> [keyword,keyword,...]
        keywords (object types) with the same view size are asked together, as on 07/02; each view of the map that
        touches land: first their gate questions (yes/no each); no "yes" -> nothing. Then boxes; a box is kept by
        config.keep_label (its type, or a type it is confused with, said yes); boxes with a side under the keyword's
        min_box map px are dropped. Boxes in MAP px. Only the keywords listed, if given (a rerun from the review).
    python3 detect.py tiles <out.json> <tile image> [...]          test mode, every keyword: boxes in that image's px.
Wording, gate question, min_box and view come from the level file per keyword (config.setting gives the defaults).
(A per-box yes/no check on the crop was tried 2026-12-02: it rejected every real igloo. Dropped.)
Output: {"view name": [{"label": ..., "box": [x1, y1, x2, y2]}, ...]}"""
import io, json, os, re, sys
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import QWEN, DETECT_SCALE, DETECT_JPEG_QUALITY, REVIEW_SCALE, load_level, setting, detect_jobs, keep_label

Image.MAX_IMAGE_PIXELS = None   # a full level is ~300 MP
LV = load_level()
MAP_W, MAP_H = LV["map_px"]
if sys.argv[1] == "image":
    full = Image.open(sys.argv[2]).convert("RGB"); assert full.size == (MAP_W, MAP_H), full.size
    full.resize((MAP_W // REVIEW_SCALE, MAP_H // REVIEW_SCALE), Image.LANCZOS).save(sys.argv[4])
    buf = io.BytesIO(); full.save(buf, "JPEG", quality=95); del full   # 07/02: made from pass 1's q95 JPEG, as here
    Image.open(buf).convert("RGB").resize((MAP_W // DETECT_SCALE, MAP_H // DETECT_SCALE), Image.LANCZOS).save(
        sys.argv[3], quality=DETECT_JPEG_QUALITY)
    print("DETECT_IMAGE_DONE", sys.argv[3], sys.argv[4], flush=True); raise SystemExit(0)

import torch  # noqa: E402
from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration  # noqa: E402
SIDE = 1008  # every view is shown to the model at 1008 x 1008 (36 x 28 px patches)
model = Qwen2_5_VLForConditionalGeneration.from_pretrained(QWEN, torch_dtype=torch.bfloat16, device_map="cuda:0")
proc = AutoProcessor.from_pretrained(QWEN, min_pixels=256 * 28 * 28, max_pixels=1300 * 28 * 28)


def ask_text(labels):
    asks = [LV["objects"][k]["ask"] for k in labels]
    return ("Detect every " + ", every ".join(asks) + " in this image. Output a JSON list where each entry is "
            '{"bbox_2d": [x1, y1, x2, y2], "label": "<' + " | ".join(labels) + '>"}. Only list things that are clearly visible. '
            "If there are none, output [].")


def detect(tile, labels):
    """Boxes as fractions (0-1) of the view."""
    im = tile.convert("RGB").resize((SIDE, SIDE), Image.LANCZOS)
    msgs = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": ask_text(labels)}]}]
    text = proc.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    inp = proc(text=[text], images=[im], return_tensors="pt").to("cuda:0")
    h, w = int(inp["image_grid_thw"][0][1]) * 14, int(inp["image_grid_thw"][0][2]) * 14
    with torch.no_grad():
        ids = model.generate(**inp, max_new_tokens=700, do_sample=False)
    raw = proc.batch_decode(ids[:, inp["input_ids"].shape[1]:], skip_special_tokens=True)[0]
    m = re.search(r"\[.*\]", raw, re.S)
    try:
        items = json.loads(m.group(0)) if m else []
    except Exception:
        items = [{"bbox_2d": [float(v) for v in b], "label": l} for b, l in
                 ((re.findall(r"-?\d+\.?\d*", x[0])[:4], x[1]) for x in re.findall(r'"bbox_2d":\s*\[([^\]]*)\][^}]*?"label":\s*"([^"]*)"', raw))]
    out = []
    for it in items:
        b, lab = it.get("bbox_2d"), str(it.get("label", "")).strip().lower()
        if not b or len(b) != 4 or lab not in labels:
            continue
        x1, y1, x2, y2 = b[0] / w, b[1] / h, b[2] / w, b[3] / h
        if x2 > x1 and y2 > y1:
            out.append({"label": lab, "box": [max(0, x1), max(0, y1), min(1, x2), min(1, y2)]})
    return out


def ask_yes(im, q):
    msgs = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": q + " Answer only yes or no."}]}]
    text = proc.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    inp = proc(text=[text], images=[im], return_tensors="pt").to("cuda:0")
    with torch.no_grad():
        ids = model.generate(**inp, max_new_tokens=3, do_sample=False)
    return proc.batch_decode(ids[:, inp["input_ids"].shape[1]:], skip_special_tokens=True)[0].strip().lower().startswith("yes")


def checked(tile, labels, view):
    """Gate the view with the keywords' yes/no questions, then detect; boxes as fractions of the view."""
    im = tile.convert("RGB").resize((SIDE, SIDE), Image.LANCZOS)
    yes = {lab: ask_yes(im, LV["objects"][lab]["gate"]) for lab in labels}
    if not any(yes.values()):
        return []
    out = []
    for d in detect(tile, labels):
        x1, y1, x2, y2 = d["box"]
        lab = keep_label(d["label"], yes, LV.get("confusable", []))
        if lab and (x2 - x1) * view >= setting(LV, lab, "min_box") and (y2 - y1) * view >= setting(LV, lab, "min_box"):
            out.append({"label": lab, "box": d["box"]})
    return out


res = {}
if sys.argv[1] == "tiles":
    labels = list(LV["objects"])
    for f in sys.argv[3:]:
        t = Image.open(f)
        res[f] = [{"label": d["label"], "box": [round(d["box"][0] * t.width), round(d["box"][1] * t.height),
                                                 round(d["box"][2] * t.width), round(d["box"][3] * t.height)]} for d in checked(t, labels, t.width)]
        print(f, json.dumps(res[f]), flush=True)
    out = sys.argv[2]
else:
    level, keep_arg, out = Image.open(sys.argv[2]).convert("RGB"), sys.argv[3], sys.argv[4]
    i, n = int(sys.argv[5]), int(sys.argv[6])
    only = sys.argv[7].split(",") if len(sys.argv) > 7 else None
    s = DETECT_SCALE
    assert level.size == (MAP_W // s, MAP_H // s), level.size
    keep = None if keep_arg == "all" else json.load(open(keep_arg))["keep"]
    for k, (view, labels, nm, x, y) in enumerate(detect_jobs(LV, keep, only)):
        if k % n != i:
            continue
        t = level.crop((x // s, y // s, (x + view) // s, (y + view) // s))
        res[nm] = [{"label": d["label"], "box": [round(x + d["box"][0] * view), round(y + d["box"][1] * view),
                                                  round(x + d["box"][2] * view), round(y + d["box"][3] * view)]} for d in checked(t, labels, view)]
        print(nm, len(res[nm]), flush=True)
json.dump(res, open(out, "w"), indent=1)
print("DETECT_DONE", flush=True)
