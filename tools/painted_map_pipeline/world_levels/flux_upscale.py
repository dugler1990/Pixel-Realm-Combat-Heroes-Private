"""Whole-map Flux upscale on the pod, this computer's side (PLAN_leo_cells.md, "Whole-map Flux upscale
on the pod"). Settings, sizes, the pod (install once, send a job, start it, follow it, copy back), the
cut to the land's shape and the run record. The pod is reached through ``pod_upscale.Remote`` (the
review page's connection code); tests pass a fake remote. The pod side is ``flux_tiles_pod.py``.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import time
from pathlib import Path
from typing import Any

from PIL import Image

from ..leonardo_api import UPSCALE_CREATIVITY, UPSCALE_FACTORS, UPSCALE_MAX_PIXELS
from .flux_tiles_pod import starts
from .pod_upscale import PodError, Remote, _tail

Image.MAX_IMAGE_PIXELS = None

POD_SCRIPT = Path(__file__).resolve().parent / "flux_tiles_pod.py"
COMFY = "/workspace/comfy"
POD_ROOT = "/workspace/flux_up"
TILE = 1408
SECONDS_PER_TILE = 62  # measured on an A40, 2026-12-01 (handoff)
OVERLAPS = (256, 512)
# The values the user approved on test tiles (2026-12-01). Anything else is shown as untested.
TESTED: dict[str, Any] = {"strength": 0.6, "steps": 28, "overlap": 256, "seed": 5227, "seed_per_tile": False,
                          "guidance": 3.5, "creativity": "low"}
DEFAULTS = dict(TESTED)
# ComfyUI commit to install. Empty: the commit found or cloned is used and recorded in run.json.
# Set it to the commit of the test pod (``git -C /workspace/comfy rev-parse HEAD``) to pin it.
COMFY_COMMIT = ""
HF_TOKEN = re.compile(r"hf_[A-Za-z0-9]{20,}")


def check(settings: dict[str, Any] | None) -> dict[str, Any]:
    s = dict(DEFAULTS, **{k: v for k, v in (settings or {}).items() if v not in (None, "")})
    overlap = int(s["overlap"])
    if overlap not in OVERLAPS:
        raise ValueError(f"the overlap is one of {OVERLAPS}")
    creativity = str(s["creativity"]).lower()
    if creativity not in UPSCALE_CREATIVITY:
        raise ValueError(f"creativity is one of {', '.join(UPSCALE_CREATIVITY)}")
    strength = float(s["strength"])
    if not 0.1 <= strength <= 1.0:
        raise ValueError("strength is between 0.1 and 1.0")
    steps = int(s["steps"])
    if not 8 <= steps <= 60:
        raise ValueError("steps are between 8 and 60")
    return {"strength": strength, "steps": steps, "overlap": overlap, "seed": int(s["seed"]),
            "seed_per_tile": bool(s["seed_per_tile"]), "guidance": float(s["guidance"]),
            "creativity": creativity, "tile": TILE}


def untested(s: dict[str, Any]) -> list[str]:
    """The settings that differ from the tested values, as ``name value (tested value)``."""
    return [f"{k} {s[k]} (tested {TESTED[k]})" for k in TESTED if s.get(k) != TESTED[k]]


def grid(map_px, overlap: int) -> dict[str, Any]:
    w, h = int(map_px[0]), int(map_px[1])
    xs, ys = starts(w, TILE, overlap), starts(h, TILE, overlap)
    return {"xs": xs, "ys": ys, "cols": len(xs), "rows": len(ys), "tiles": len(xs) * len(ys)}


def plan(map_px, input_size, s: dict[str, Any]) -> dict[str, Any]:
    """What a full run will do, before anything runs."""
    g = grid(map_px, s["overlap"])
    return {"map_px": [int(map_px[0]), int(map_px[1])], "input_px": [int(input_size[0]), int(input_size[1])],
            "stretch": round(int(map_px[0]) / int(input_size[0]), 2), "cols": g["cols"], "rows": g["rows"],
            "tiles": g["tiles"], "seconds": g["tiles"] * SECONDS_PER_TILE, "untested": untested(s)}


def leonardo_input(size) -> tuple[int, tuple[int, int]]:
    """Route B: the factor and input size for one Leonardo call on the whole composed. The smallest
    allowed factor whose largest input under the 105 MP cap is not bigger than the composed; that
    input is the composed shrunk, aspect kept, edges whole multiples of 16 (07/02: x4, 3456 x 1888)."""
    w, h = int(size[0]), int(size[1])
    for factor in sorted(UPSCALE_FACTORS):
        scale = math.sqrt(UPSCALE_MAX_PIXELS / (factor * factor * w * h))
        iw, ih = int(w * scale) // 16 * 16, int(h * scale) // 16 * 16
        if iw <= w and ih <= h and iw * factor * ih * factor <= UPSCALE_MAX_PIXELS:
            return factor, (iw, ih)
    factor = max(UPSCALE_FACTORS)
    return factor, (w // 16 * 16, h // 16 * 16)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def job_name(folder: str, input_hash: str, map_px, s: dict[str, Any]) -> str:
    """The pod folder of a job: changes with the input, the size or any setting, so pieces of another
    input or other settings are never reused. Creativity is Leonardo's, already in the input."""
    key = json.dumps({"input": input_hash, "size": list(map(int, map_px)),
                      **{k: v for k, v in s.items() if k != "creativity"}}, sort_keys=True)
    return f"{folder}_{hashlib.sha256(key.encode()).hexdigest()[:12]}"


def tiles_at(map_px, overlap: int, x: int, y: int, size: int) -> list[list[int]]:
    """The tile (size 1) or 2 x 2 tiles (size 2) of the full run's grid at map point (x, y): the tile
    whose centre is nearest, then its right and lower neighbours (left / upper at the last ones)."""
    g = grid(map_px, overlap)
    col = min(range(g["cols"]), key=lambda i: abs(g["xs"][i] + TILE / 2 - x))
    row = min(range(g["rows"]), key=lambda j: abs(g["ys"][j] + TILE / 2 - y))
    if size == 1:
        return [[row, col]]
    if size != 2:
        raise ValueError("a test is 1 tile or 2 x 2 tiles")
    c0 = min(col, g["cols"] - 2) if g["cols"] > 1 else 0
    r0 = min(row, g["rows"] - 2) if g["rows"] > 1 else 0
    return [[r, c] for r in range(r0, min(r0 + 2, g["rows"])) for c in range(c0, min(c0 + 2, g["cols"]))]


def stretch_box(source: Path, map_px, box) -> Image.Image:
    """The plain stretch of ``source`` to the map size, at ``box``: what the test tile is compared to."""
    x0, y0, x1, y1 = box
    with Image.open(source) as opened:
        picture = opened.convert("RGB")
    sx, sy = picture.width / int(map_px[0]), picture.height / int(map_px[1])
    return picture.resize((x1 - x0, y1 - y0), Image.LANCZOS, box=(x0 * sx, y0 * sy, x1 * sx, y1 * sy))


# -- the pod -----------------------------------------------------------------------------------

CHECK_SH = f"""M={COMFY}/models
if [ -f $M/diffusion_models/flux1-dev.safetensors ] && [ -f $M/controlnet/jasperai_flux1dev_upscaler.safetensors ] \\
   && [ -f $M/text_encoders/t5xxl_fp16.safetensors ] && [ -f $M/text_encoders/clip_l.safetensors ] \\
   && [ -f $M/vae/ae.safetensors ] && [ -x {COMFY}/venv/bin/python ]; then echo READY; else echo MISSING; fi
"""


def setup_sh(token: str) -> str:
    """From the handoff's ``setup_pod.sh``. The token is only in this script's environment, sent on
    stdin to ``bash -s`` (no file, no shell history), and never printed."""
    checkout = f"git -C {COMFY} checkout -q {COMFY_COMMIT}" if COMFY_COMMIT else "true"
    return f"""set -euo pipefail
export HF_TOKEN='{token}'
export HF_HUB_ENABLE_HF_TRANSFER=1
cd /workspace
[ -d {COMFY} ] || git clone -q https://github.com/comfyanonymous/ComfyUI.git {COMFY}
{checkout}
cd {COMFY}
[ -x venv/bin/python ] || python3 -m venv --system-site-packages venv
venv/bin/pip -q install -U pip
venv/bin/pip -q install -r requirements.txt
venv/bin/pip -q install -U "huggingface_hub[hf_transfer]"
venv/bin/python - <<'PY'
import os
from huggingface_hub import hf_hub_download
M = "{COMFY}/models"
for repo, f, dest in [
    ("black-forest-labs/FLUX.1-dev", "flux1-dev.safetensors", "diffusion_models/flux1-dev.safetensors"),
    ("jasperai/Flux.1-dev-Controlnet-Upscaler", "diffusion_pytorch_model.safetensors",
     "controlnet/jasperai_flux1dev_upscaler.safetensors"),
    ("comfyanonymous/flux_text_encoders", "clip_l.safetensors", "text_encoders/clip_l.safetensors"),
    ("comfyanonymous/flux_text_encoders", "t5xxl_fp16.safetensors", "text_encoders/t5xxl_fp16.safetensors"),
    ("Comfy-Org/z_image_turbo", "split_files/vae/ae.safetensors", "vae/ae.safetensors"),
]:
    p = hf_hub_download(repo, f, local_dir="/workspace/hf/" + repo.replace("/", "_"))
    d = os.path.join(M, dest)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    if not os.path.exists(d):
        os.link(p, d)
    print("OK", dest, flush=True)
PY
unset HF_TOKEN
echo READY
"""


START_SH = f"""if ! curl -s -o /dev/null http://127.0.0.1:8188/; then
  cd {COMFY} && nohup venv/bin/python main.py --listen 127.0.0.1 --port 8188 > /workspace/comfy.log 2>&1 &
fi
for i in $(seq 1 120); do
  if curl -s -o /dev/null http://127.0.0.1:8188/; then echo COMFY_UP; exit 0; fi
  sleep 2
done
echo COMFY_DOWN; tail -20 /workspace/comfy.log
"""


def prepare(remote: Remote, token: str | None, label=None) -> str:
    """Install ComfyUI and the models once (~36 GB, a few minutes), then make sure ComfyUI answers."""
    if label:
        label("Checking Flux on the pod")
    if "READY" not in remote.run(CHECK_SH, timeout=60).split():
        if not token:
            raise ValueError("Flux is not on the pod yet: set the Hugging Face token first (FLUX.1-dev is gated)")
        if label:
            label("Installing ComfyUI and the Flux models on the pod (about 5 minutes, 36 GB)")
        try:
            done = remote.run(setup_sh(token), timeout=7200)
        except PodError as exc:
            raise PodError(scrub(str(exc), token)) from None
        if "READY" not in done.split():
            raise PodError(scrub(_tail(done), token) or "the Flux install did not finish")
    if label:
        label("Starting ComfyUI on the pod")
    up = remote.run(START_SH, timeout=300)
    if "COMFY_UP" not in up:
        raise PodError(_tail(up) or "ComfyUI did not start")
    return "Flux is ready on the pod."


def scrub(text: str, token: str | None) -> str:
    text = text.replace(token, "[token]") if token else text
    return HF_TOKEN.sub("[token]", text)


def pod_facts(remote: Remote) -> dict[str, str]:
    out = remote.run(f"echo GPU=$(nvidia-smi -L | head -1); echo COMMIT=$(git -C {COMFY} rev-parse HEAD)", timeout=60)
    facts = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    return {"gpu": facts.get("GPU", "").strip(), "comfy_commit": facts.get("COMMIT", "").strip()}


def launch(remote: Remote, *, job: str, name: str, input_path: Path, map_px, s: dict[str, Any],
           only: list[list[int]] | None, label=None) -> str:
    """Send what the job needs (the input once per job) and start it in the background with nohup, so it
    goes on without this page and its SSH connection. Returns the pod's log path."""
    folder = f"{POD_ROOT}/jobs/{job}"
    remote.run(f"mkdir -p {folder}", timeout=60)
    size = Path(input_path).stat().st_size
    have = remote.run(f"stat -c %s {folder}/input.png 2>/dev/null || echo 0", timeout=60).strip().splitlines()
    if not have or have[-1].strip() != str(size):
        if label:
            label("Sending the input to the pod")
        remote.put(Path(input_path), f"{folder}/input.png")
    remote.put(POD_SCRIPT, f"{POD_ROOT}/flux_tiles_pod.py")
    launch_file = {"job": folder, "name": name, "input": "input.png", "width": int(map_px[0]),
                   "height": int(map_px[1]), "settings": s, "only": only, "comfy_dir": COMFY,
                   "tile_timeout": 900}
    body = json.dumps(launch_file)
    log = f"{folder}/log_{name}.txt"
    remote.run(f"cat > {folder}/launch_{name}.json <<'JSON'\n{body}\nJSON\n"
               f"cd {folder} && nohup {COMFY}/venv/bin/python -u {POD_ROOT}/flux_tiles_pod.py "
               f"launch_{name}.json > {log} 2>&1 < /dev/null &\necho STARTED", timeout=60)
    return log


def poll(remote: Remote, log: str) -> dict[str, Any]:
    """The run's log: tiles done, seconds per tile, done or failed (with the reason)."""
    text = remote.run(f"cat {log} 2>/dev/null || true", timeout=120)
    return read_log(text)


def read_log(text: str) -> dict[str, Any]:
    tiles = re.findall(r"TILE (\d+)/(\d+) (r\d+c\d+) ([\d.]+s|kept)", text)
    failed = re.search(r"TILES_FAILED (.*)", text)
    seconds = {tag: float(sec[:-1]) for _, _, tag, sec in tiles if sec != "kept"}
    return {"done_tiles": int(tiles[-1][0]) if tiles else 0, "total": int(tiles[-1][1]) if tiles else None,
            "finished": "TILES_DONE" in text, "failed": failed.group(1).strip() if failed else None,
            "seconds": seconds, "pieces": [tag for _, _, tag, _ in tiles], "log": text}


def stop(remote: Remote, job: str) -> None:
    remote.run(f"pkill -f 'flux_tiles_pod.py' || true; curl -s -X POST http://127.0.0.1:8188/interrupt || true",
               timeout=60)


def fetch_piece(remote: Remote, job: str, tag: str, dest: Path) -> Path:
    remote.get(f"{POD_ROOT}/jobs/{job}/pieces/{tag}.png", dest)
    return dest


def fetch(remote: Remote, job: str, remote_name: str, dest: Path) -> Path:
    remote.get(f"{POD_ROOT}/jobs/{job}/{remote_name}", dest)
    return dest


# -- the result ------------------------------------------------------------------------------------

def cut_to_shape(raw: Path, polygon: list, map_px, dest: Path) -> Path:
    """The result cut to the shape the map was meant to have (the snapped landmass polygon), black
    outside, as the cell flow cuts: ``masks.rasterize_polygon`` then ``land_fit.cut_to_mask``."""
    from .land_fit import cut_to_mask
    from .masks import rasterize_polygon

    with Image.open(raw) as opened:
        picture = opened.convert("RGBA")
    size = (int(map_px[0]), int(map_px[1]))
    if picture.size != size:
        raise ValueError(f"the result is {picture.size[0]}x{picture.size[1]}, the level is {size[0]}x{size[1]}")
    mask = rasterize_polygon(size, tuple((float(x), float(y)) for x, y in polygon))
    cut = cut_to_mask(picture, mask, outside_color=(0, 0, 0, 255))
    dest.parent.mkdir(parents=True, exist_ok=True)
    cut.convert("RGB").save(dest)
    return dest


def preview(pieces: dict[str, Path], map_px, overlap: int, scale: int, dest: Path) -> Path:
    """The tiles back so far, shrunk by ``scale``, pasted at their places (no blend: a look only)."""
    g = grid(map_px, overlap)
    canvas = Image.new("RGB", (int(map_px[0]) // scale, int(map_px[1]) // scale), (40, 40, 40))
    for tag, path in pieces.items():
        row, col = int(tag[1:3]), int(tag[4:6])
        with Image.open(path) as opened:
            small = opened.convert("RGB").resize((TILE // scale, TILE // scale), Image.LANCZOS)
        canvas.paste(small, (g["xs"][col] // scale, g["ys"][row] // scale))
    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(dest)
    return dest


def record(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")
