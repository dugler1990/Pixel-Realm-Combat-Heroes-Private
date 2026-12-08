"""PASS 1, ON THE POD (comfy venv): Flux.1-dev + jasperai Upscaler ControlNet, tile by tile; one process per GPU.

    python3 tiles_run.py draw  <name> <input image> <keep.json | all> <part i> <of n> <ComfyUI port>
    python3 tiles_run.py blend <name> <input image> <keep.json | all>

Map size from the level file (config.load_level). Same method and numbers as 07/02 (FLUX_JASPERAI_HANDOFF/tiles_run.py):
1. The input is stretched (Lanczos) to the map size. That stretch is the size change; the model redraws.
2. Cut into TILE x TILE pieces overlapping by OVERLAP (last row/column flush with the edge).
3. Each piece: control image = the piece, from noise, P1_STRENGTH, P1_STEPS, guidance 3.5, empty prompt, euler/simple,
   seed 5227. draw: part i of n takes every n-th tile to draw (row-major), through its own ComfyUI (one per GPU) with its
   own input file name and output prefix, so two parts never touch each other's files.
4. blend: tiles not in keep.json (no land) are copied from the stretched input; then all pieces are blended with linear
   ramps across the overlaps -> /workspace/tile/out/<name>.png. Refuses if a land piece is missing.
Pieces in /workspace/tile/pieces/<name>/ are reused: a crashed draw resumes where it stopped."""
import json, os, sys, time, urllib.request
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import TILE as T, OVERLAP as OV, P1_STRENGTH, P1_STEPS, load_level, starts, tile_names

Image.MAX_IMAGE_PIXELS = None
mode, name, src, keep_arg = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
W, H = load_level()["map_px"]
ALL = tile_names(W, H)
KEEP = {n for n, _, _ in ALL} if keep_arg == "all" else set(json.load(open(keep_arg))["keep"])
INPUT = Path("/workspace/comfy/input"); OUTDIR = Path("/workspace/comfy/output")
PIECES = Path("/workspace/tile/pieces") / name; PIECES.mkdir(parents=True, exist_ok=True)
OUT = Path("/workspace/tile/out"); OUT.mkdir(parents=True, exist_ok=True)


def graph(img, prefix):
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux1-dev.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": "clip_l.safetensors", "clip_name2": "t5xxl_fp16.safetensors", "type": "flux"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "4": {"class_type": "LoadImage", "inputs": {"image": img}},
        "5": {"class_type": "ControlNetLoader", "inputs": {"control_net_name": "jasperai_flux1dev_upscaler.safetensors"}},
        "8": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": ""}},
        "7": {"class_type": "FluxGuidance", "inputs": {"conditioning": ["8", 0], "guidance": 3.5}},
        "9": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["8", 0]}},
        "6": {"class_type": "ControlNetApplyAdvanced", "inputs": {"positive": ["7", 0], "negative": ["9", 0], "control_net": ["5", 0],
                                                                  "image": ["4", 0], "strength": P1_STRENGTH, "start_percent": 0.0,
                                                                  "end_percent": 1.0, "vae": ["3", 0]}},
        "10": {"class_type": "EmptySD3LatentImage", "inputs": {"width": T, "height": T, "batch_size": 1}},
        "11": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "seed": 5227, "steps": P1_STEPS, "cfg": 1.0, "sampler_name": "euler",
                                                    "scheduler": "simple", "positive": ["6", 0], "negative": ["6", 1],
                                                    "latent_image": ["10", 0], "denoise": 1.0}},
        "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["3", 0]}},
        "13": {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["12", 0]}},
    }


def ramp(n, lo, hi):
    w = np.ones(n, np.float32)
    if lo:
        w[:lo] = np.linspace(0, 1, lo + 2)[1:-1]
    if hi:
        w[-hi:] = np.linspace(1, 0, hi + 2)[1:-1]
    return w


t0 = time.time()
big = Image.open(src).convert("RGB").resize((W, H), Image.LANCZOS)
if mode == "draw":
    i, n, port = int(sys.argv[5]), int(sys.argv[6]), int(sys.argv[7])
    api = f"http://127.0.0.1:{port}"

    def call(p, b=None):
        r = urllib.request.Request(api + p, data=json.dumps(b).encode() if b else None, headers={"Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(r, timeout=60).read())
    mine = [(nm, x, y) for k, (nm, x, y) in enumerate([a for a in ALL if a[0] in KEEP]) if k % n == i]
    for c, (nm, x, y) in enumerate(mine, 1):
        piece = PIECES / f"{nm}.png"
        if piece.exists():
            continue
        t = time.time()
        big.crop((x, y, x + T, y + T)).save(INPUT / f"_tile_in_p{i}.png")
        pid = call("/prompt", {"prompt": graph(f"_tile_in_p{i}.png", f"_tile_{name}_p{i}")})["prompt_id"]
        while pid not in (h := call(f"/history/{pid}")):
            time.sleep(1)
        if h[pid].get("status", {}).get("status_str") == "error":
            print("TILES_FAILED", name, nm, json.dumps(h[pid]["status"])[:2000], flush=True); raise SystemExit(1)
        f = [im for o in h[pid]["outputs"].values() for im in o.get("images", [])][0]
        im = Image.open(OUTDIR / f.get("subfolder", "") / f["filename"]).convert("RGB")
        assert im.size == (T, T), im.size
        im.save(str(piece) + ".tmp.png"); os.replace(str(piece) + ".tmp.png", piece)
        print(f"TILE part {i}: {c}/{len(mine)} {nm} {time.time() - t:.0f}s", flush=True)
    print("DRAW_DONE", name, "part", i, len(mine), "tiles", f"{time.time() - t0:.0f}s", flush=True)
elif mode == "blend":
    missing = [nm for nm, _, _ in ALL if nm in KEEP and not (PIECES / f"{nm}.png").exists()]
    if missing:
        raise SystemExit(f"BLEND_REFUSED: {len(missing)} land tiles not drawn: {missing[:10]}")
    xs, ys = starts(W), starts(H)
    acc = np.zeros((H, W, 3), np.float32); wsum = np.zeros((H, W, 1), np.float32)
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            piece = PIECES / f"r{j:02d}c{i:02d}.png"
            if not piece.exists():   # not in keep.json: touches no land
                big.crop((x, y, x + T, y + T)).save(piece)
            # overlap with the neighbour on each side (0 at the image edge)
            lo_x = xs[i - 1] + T - x if i else 0
            hi_x = x + T - xs[i + 1] if i + 1 < len(xs) else 0
            lo_y = ys[j - 1] + T - y if j else 0
            hi_y = y + T - ys[j + 1] if j + 1 < len(ys) else 0
            w = (ramp(T, lo_y, hi_y)[:, None] * ramp(T, lo_x, hi_x)[None, :])[..., None]
            acc[y:y + T, x:x + T] += np.asarray(Image.open(piece), np.float32) * w
            wsum[y:y + T, x:x + T] += w
    Image.fromarray(np.clip(acc / np.maximum(wsum, 1e-6), 0, 255).round().astype(np.uint8)).save(OUT / f"{name}.png")
    print("TILES_DONE", name, f"{time.time() - t0:.0f}s", len(xs) * len(ys), "tiles,", len(KEEP), "drawn", flush=True)
else:
    raise SystemExit("mode is draw or blend")
