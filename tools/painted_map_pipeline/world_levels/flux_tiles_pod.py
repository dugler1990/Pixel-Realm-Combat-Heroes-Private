"""ON THE POD (ComfyUI on 127.0.0.1:8188): Flux.1-dev + jasperai Upscaler ControlNet, tile by tile.

    python flux_tiles_pod.py <launch.json>

From the handoff's ``tiles_run.py`` (FLUX_JASPERAI_HANDOFF, reviewed 2026-12-01; PLAN_leo_cells.md,
"Whole-map Flux upscale on the pod"), with its review fixes. The launch file names the job folder,
the input, the final size W x H and the settings; ``only`` limits the run to some tiles (a test tile).

1. Each tile's control image is the input stretched (Lanczos) to W x H, cut at that tile: computed
   per tile with ``resize(box=...)``, so the full stretch is never held and a test tile gets the same
   control image as that tile of the full run (within 2/255 of cutting a full stretch, at a few pixels).
2. Tiles are ``tile`` px, overlapping by ``overlap``; the last row and column sit flush with the edge.
3. Each tile: the tested graph (from noise, strength, steps, guidance, empty prompt, euler/simple).
4. Tiles are blended with linear ramps across the overlaps. A full run writes ``out.png`` (exactly
   W x H); a run of some tiles writes ``area_<launch>.png`` and ``area_<launch>.json`` (its box).

Pieces are kept in ``<job>/pieces/``: the job folder is named by a hash of the input and settings,
so a resume, or a full run after a test tile, reuses only pieces of the same input and settings.
Prints ``TILE i/N rRRcCC <s>s`` per tile, then ``TILES_DONE`` or ``TILES_FAILED <reason>``.
Importable without side effects: the computer side uses ``starts`` and ``ramp`` from here.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None


def starts(total: int, tile: int, overlap: int) -> list[int]:
    """Left (or top) edges of the tiles along one axis; the last one flush with the edge."""
    if total < tile:
        raise ValueError(f"{total} px is smaller than one {tile} px tile")
    stride = tile - overlap
    edges = list(range(0, total - tile + 1, stride))
    if edges[-1] + tile < total:
        edges.append(total - tile)
    return edges


def ramp(n: int, lo: int, hi: int) -> np.ndarray:
    """Weights along one tile edge: rising over ``lo`` px, falling over ``hi`` px, never 0."""
    w = np.ones(n, np.float32)
    if lo:
        w[:lo] = np.linspace(0, 1, lo + 2)[1:-1]
    if hi:
        w[-hi:] = np.minimum(w[-hi:], np.linspace(1, 0, hi + 2)[1:-1])
    return w


def tile_weight(xs: list[int], ys: list[int], i: int, j: int, tile: int) -> np.ndarray:
    """The blend weight of tile (row j, column i): ramps over its overlap with each neighbour."""
    x, y = xs[i], ys[j]
    lo_x = xs[i - 1] + tile - x if i else 0
    hi_x = x + tile - xs[i + 1] if i + 1 < len(xs) else 0
    lo_y = ys[j - 1] + tile - y if j else 0
    hi_y = y + tile - ys[j + 1] if j + 1 < len(ys) else 0
    return (ramp(tile, lo_y, hi_y)[:, None] * ramp(tile, lo_x, hi_x)[None, :])[..., None]


def control_tile(source: Image.Image, width: int, height: int, x: int, y: int, tile: int) -> Image.Image:
    """The tile of ``source`` stretched to ``width`` x ``height`` at (x, y), without the full stretch."""
    sx, sy = source.width / width, source.height / height
    return source.resize((tile, tile), Image.LANCZOS, box=(x * sx, y * sy, (x + tile) * sx, (y + tile) * sy))


def graph(image: str, prefix: str, s: dict, seed: int) -> dict:
    tile = int(s["tile"])
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux1-dev.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": "clip_l.safetensors",
                                                         "clip_name2": "t5xxl_fp16.safetensors", "type": "flux"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "4": {"class_type": "LoadImage", "inputs": {"image": image}},
        "5": {"class_type": "ControlNetLoader", "inputs": {"control_net_name": "jasperai_flux1dev_upscaler.safetensors"}},
        "8": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": ""}},
        "7": {"class_type": "FluxGuidance", "inputs": {"conditioning": ["8", 0], "guidance": float(s["guidance"])}},
        "9": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["8", 0]}},
        "6": {"class_type": "ControlNetApplyAdvanced", "inputs": {
            "positive": ["7", 0], "negative": ["9", 0], "control_net": ["5", 0], "image": ["4", 0],
            "strength": float(s["strength"]), "start_percent": 0.0, "end_percent": 1.0, "vae": ["3", 0]}},
        "10": {"class_type": "EmptySD3LatentImage", "inputs": {"width": tile, "height": tile, "batch_size": 1}},
        "11": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "seed": int(seed), "steps": int(s["steps"]), "cfg": 1.0, "sampler_name": "euler",
            "scheduler": "simple", "positive": ["6", 0], "negative": ["6", 1], "latent_image": ["10", 0],
            "denoise": 1.0}},
        "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["3", 0]}},
        "13": {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["12", 0]}},
    }


def tile_seed(s: dict, row: int, col: int) -> int:
    return int(s["seed"]) + (row * 1000 + col if s.get("seed_per_tile") else 0)


class Failed(RuntimeError):
    pass


def _call(api: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(api + path, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read())


def draw_tile(api: str, comfy: Path, control: Image.Image, tag: str, s: dict, seed: int, timeout: float) -> Image.Image:
    """One tile through ComfyUI. Refuses a stuck queue, an error, no image, or a wrong size."""
    name = f"_flux_{tag}.png"  # one input file per tile and job: two runs never share it
    control.save(comfy / "input" / name)
    prompt_id = _call(api, "/prompt", {"prompt": graph(name, f"_flux_{tag}", s, seed)})["prompt_id"]
    deadline = time.time() + timeout
    while True:
        history = _call(api, f"/history/{prompt_id}")
        if prompt_id in history:
            break
        if time.time() > deadline:
            _call(api, "/interrupt", {})
            raise Failed(f"tile {tag}: no result after {timeout:.0f} s")
        time.sleep(1)
    entry = history[prompt_id]
    status = entry.get("status", {})
    if status.get("status_str") == "error":
        raise Failed(f"tile {tag}: ComfyUI error {json.dumps(status)[:1500]}")
    images = [im for out in entry.get("outputs", {}).values() for im in out.get("images", [])]
    if not images:
        raise Failed(f"tile {tag}: ComfyUI returned no image ({json.dumps(status)[:500]})")
    found = images[0]
    with Image.open(comfy / "output" / found.get("subfolder", "") / found["filename"]) as opened:
        picture = opened.convert("RGB")
    tile = int(s["tile"])
    if picture.size != (tile, tile):
        raise Failed(f"tile {tag}: ComfyUI returned {picture.size[0]}x{picture.size[1]}, expected {tile}x{tile}")
    return picture


def run(launch: dict) -> None:
    job = Path(launch["job"])
    s = launch["settings"]
    width, height, tile, overlap = int(launch["width"]), int(launch["height"]), int(s["tile"]), int(s["overlap"])
    xs, ys = starts(width, tile, overlap), starts(height, tile, overlap)
    wanted = [(j, i) for j in range(len(ys)) for i in range(len(xs))]
    only = launch.get("only")
    if only:
        wanted = [(int(r), int(c)) for r, c in only]
        for r, c in wanted:
            if not (0 <= r < len(ys) and 0 <= c < len(xs)):
                raise Failed(f"tile r{r}c{c} is outside the {len(ys)} x {len(xs)} grid")
    pieces = job / "pieces"
    pieces.mkdir(parents=True, exist_ok=True)
    comfy = Path(launch.get("comfy_dir", "/workspace/comfy"))
    api = launch.get("comfy_api", "http://127.0.0.1:8188")
    with Image.open(job / launch["input"]) as opened:
        source = opened.convert("RGB")
    total = len(wanted)
    for n, (j, i) in enumerate(wanted, start=1):
        tag = f"r{j:02d}c{i:02d}"
        piece = pieces / f"{tag}.png"
        if piece.exists():
            print(f"TILE {n}/{total} {tag} kept", flush=True)
            continue
        started = time.time()
        control = control_tile(source, width, height, xs[i], ys[j], tile)
        picture = draw_tile(api, comfy, control, f"{job.name}_{tag}", s, tile_seed(s, j, i),
                            float(launch.get("tile_timeout", 900)))
        picture.save(piece)
        print(f"TILE {n}/{total} {tag} {time.time() - started:.1f}s", flush=True)

    # Blend what was asked for: the whole map, or the box the asked tiles cover.
    x0 = min(xs[i] for _, i in wanted)
    y0 = min(ys[j] for j, _ in wanted)
    x1 = max(xs[i] for _, i in wanted) + tile
    y1 = max(ys[j] for j, _ in wanted) + tile
    acc = np.zeros((y1 - y0, x1 - x0, 3), np.float32)
    wsum = np.zeros((y1 - y0, x1 - x0, 1), np.float32)
    for j, i in wanted:
        w = tile_weight(xs, ys, i, j, tile)
        with Image.open(pieces / f"r{j:02d}c{i:02d}.png") as opened:
            acc[ys[j] - y0:ys[j] - y0 + tile, xs[i] - x0:xs[i] - x0 + tile] += np.asarray(opened, np.float32) * w
        wsum[ys[j] - y0:ys[j] - y0 + tile, xs[i] - x0:xs[i] - x0 + tile] += w
    # Ramps never reach 0, so wsum > 0 everywhere. The handoff's floor of 1e-6 darkened the outer
    # corners of a test area, where one tile's weight is ~1e-6 (a full run always sums to ~1).
    picture = Image.fromarray(np.clip(acc / np.maximum(wsum, 1e-12), 0, 255).round().astype(np.uint8))
    if only:
        name = launch["name"]
        picture.save(job / f"area_{name}.png")
        (job / f"area_{name}.json").write_text(json.dumps({"box": [x0, y0, x1, y1], "tiles": wanted}))
    else:
        if picture.size != (width, height):
            raise Failed(f"blended {picture.size}, expected {width}x{height}")
        picture.save(job / "out.png")
    print("TILES_DONE", total, flush=True)


def main(argv: list[str]) -> int:
    launch = json.loads(Path(argv[1]).read_text())
    try:
        run(launch)
    except (Failed, ValueError, OSError, urllib.error.URLError, KeyError) as exc:
        print("TILES_FAILED", str(exc).replace("\n", " ")[:2000], flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
