"""LEONARDO, THIS PC: the level's original picture, whole, one Leonardo Pro Upscaler Creative call (creativity low).
    python -X utf8 -I leonardo.py <out folder>
Input size and factor from the repo's flux_upscale.leonardo_input: the largest input whose output stays under Leonardo's
105 MP cap (07/02: 3648 x 2000 -> 3456 x 1888, x4 -> 13824 x 7552). Key from env LEONARDO_API_KEY. ~$2.80 a call.
Writes <out>/input_shrunk_<w>x<h>.png, leo_job.json, leo_x4_raw.<ext>, OVERVIEW_10pct.png. Refuses if leo_x4_raw exists."""
import glob, json, os, sys, time
from pathlib import Path
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
from config import load_level  # noqa: E402
from tools.painted_map_pipeline import leonardo_api as L  # noqa: E402
from tools.painted_map_pipeline.world_levels.flux_upscale import leonardo_input  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
LV = load_level()
O = Path(sys.argv[1]); O.mkdir(parents=True, exist_ok=True)
if glob.glob(str(O / "leo_x4_raw.*")):
    raise SystemExit(f"already done: {O} has leo_x4_raw (delete it to pay for a new call)")
src = Image.open(LV["original"]).convert("RGB")
F, (W, H) = leonardo_input(src.size)
print("original", src.size, "-> input", (W, H), "x", F, "->", (W * F, H * F), flush=True)
CFG = {"base_url": "https://cloud.leonardo.ai/api/rest/v2", "upload_base_url": "https://cloud.leonardo.ai/api/rest/v1"}
p_in = O / f"input_shrunk_{W}x{H}.png"
src.resize((W, H), Image.LANCZOS).save(p_in)
key = L._api_key(CFG)
img_id = L.upload_init_image(p_in, CFG)
body = {"model": "aurora-upscaler-creative", "public": False,
        "parameters": {"width": W, "height": H, "upscale_factor": F, "creativity": "low",
                       "guidances": {"image_reference": [{"image": {"id": img_id, "type": "UPLOADED"}}]}}}
res = L._request_json("POST", "https://cloud.leonardo.ai/api/rest/v2/generations", key, body)
gid = L._extract_generation_id(res)
print("job", gid, "" if gid else json.dumps(res)[:1500], flush=True)
(O / "leo_job.json").write_text(json.dumps({"request": body, "create_response": res, "generation_id": gid}, indent=1))
if not gid:
    raise SystemExit("no job")
t0 = time.time()
while time.time() - t0 < 3000:
    g = L._request_json("GET", f"https://cloud.leonardo.ai/api/rest/v1/generations/{gid}", key, None)["generations_by_pk"]
    urls = [v["url"] for im in g.get("generated_images", []) for v in im.get("generated_image_variation_generics", []) if v.get("url")]
    if urls:
        break
    if g.get("status") == "FAILED" or any(v.get("status") == "FAILED" for im in g.get("generated_images", []) for v in im.get("generated_image_variation_generics", [])):
        (O / "leo_failed.json").write_text(json.dumps(g, indent=1, default=str))
        raise SystemExit("FAILED")
    time.sleep(10)
else:
    raise SystemExit("no result after 50 min; job id in leo_job.json")
print("done after", round(time.time() - t0), "s", flush=True)
out = O / ("leo_x4_raw." + urls[0].split("?")[0].rsplit(".", 1)[-1])
L.download_url(urls[0], out, timeout=1200)
im = Image.open(out)
print("returned", im.size, "expected", (W * F, H * F), flush=True)
im.convert("RGB").resize((im.width // 10, im.height // 10), Image.LANCZOS).save(O / "OVERVIEW_10pct.png")
print("LEO_DONE", out, flush=True)
