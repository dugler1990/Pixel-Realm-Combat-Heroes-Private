"""REGENERATE THE OBJECTS, ON THE POD (comfy venv): "B2" on every refine tile, split over the ComfyUI servers given
(one per GPU): img2img DENOISE of the pass-1 tile, jasperai ControlNet CN_STRENGTH on that same tile, the tile's prompt;
settings in config.py. Skips tiles already done (safe to re-run).
    python3 refine.py <tiles folder> <prompts.json> <out folder> http://127.0.0.1:8188 http://127.0.0.1:8189"""
import json, os, queue, shutil, sys, threading, time, urllib.request
from pathlib import Path
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import DENOISE, CN_STRENGTH, STEPS, GUIDANCE, SEED, SAMPLER, SCHEDULER, TILE

INPUT, OUTDIR = Path("/workspace/comfy/input"), Path("/workspace/comfy/output")


def call(api, p, b=None):
    r = urllib.request.Request(api + p, data=json.dumps(b).encode() if b else None, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=60) as f:
        return json.loads(f.read())


def graph(img, prefix, text):
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux1-dev.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": "clip_l.safetensors", "clip_name2": "t5xxl_fp16.safetensors", "type": "flux"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "4": {"class_type": "LoadImage", "inputs": {"image": img}},
        "5": {"class_type": "ControlNetLoader", "inputs": {"control_net_name": "jasperai_flux1dev_upscaler.safetensors"}},
        "8": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": text}},
        "7": {"class_type": "FluxGuidance", "inputs": {"conditioning": ["8", 0], "guidance": GUIDANCE}},
        "9": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["8", 0]}},
        "6": {"class_type": "ControlNetApplyAdvanced", "inputs": {"positive": ["7", 0], "negative": ["9", 0], "control_net": ["5", 0],
              "image": ["4", 0], "strength": CN_STRENGTH, "start_percent": 0.0, "end_percent": 1.0, "vae": ["3", 0]}},
        "10": {"class_type": "VAEEncode", "inputs": {"pixels": ["4", 0], "vae": ["3", 0]}},
        "11": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "seed": SEED, "steps": STEPS, "cfg": 1.0, "sampler_name": SAMPLER,
               "scheduler": SCHEDULER, "positive": ["6", 0], "negative": ["6", 1], "latent_image": ["10", 0], "denoise": DENOISE}},
        "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["3", 0]}},
        "13": {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["12", 0]}},
    }


if __name__ == "__main__":
    tiles, prompts, out, apis = Path(sys.argv[1]), json.load(open(sys.argv[2])), Path(sys.argv[3]), sys.argv[4:]
    out.mkdir(parents=True, exist_ok=True)
    jobs = queue.Queue()
    for name in sorted(prompts):
        if not (out / f"{name}.png").exists():
            jobs.put(name)
    print("TODO", jobs.qsize(), "of", len(prompts), flush=True)

    def worker(api):
        while True:
            try:
                name = jobs.get_nowait()
            except queue.Empty:
                return
            t = time.time()
            shutil.copy(tiles / f"{name}.png", INPUT / f"_refine_{name}.png")
            pid = call(api, "/prompt", {"prompt": graph(f"_refine_{name}.png", f"refine/{name}", prompts[name]["prompt"])})["prompt_id"]
            while pid not in (h := call(api, f"/history/{pid}")):
                time.sleep(1)
            if h[pid].get("status", {}).get("status_str") == "error":
                print("FAILED", name, json.dumps(h[pid]["status"])[:1500], flush=True); continue
            f = [im for o in h[pid]["outputs"].values() for im in o.get("images", [])][0]
            im = Image.open(OUTDIR / f.get("subfolder", "") / f["filename"]).convert("RGB")
            want = Image.open(tiles / f"{name}.png").size   # TILE, or a large tile's own size
            assert im.size == want, (im.size, want)
            im.save(out / f"{name}.png")
            print(f"DONE {name} {api} {time.time() - t:.0f}s", flush=True)

    th = [threading.Thread(target=worker, args=(a,)) for a in apis]
    [t.start() for t in th]; [t.join() for t in th]
    done = len(list(out.glob("*.png")))
    print("REFINE_DONE" if done >= len(prompts) else "REFINE_INCOMPLETE", done, "of", len(prompts), flush=True)
