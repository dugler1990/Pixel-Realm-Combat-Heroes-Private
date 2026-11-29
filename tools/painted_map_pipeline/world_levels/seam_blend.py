"""The seam pass of the blend (PLAN_seam_blend.md), this computer's side: settings, the band to redraw,
and the pod (install once, send a job, run ``seam_pod.py``, copy the result back). The pod is the review
page's connection (``pod_upscale.Remote``), shared with the Upscale tab. Tests pass a fake remote.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

from .pod_upscale import PodError, Remote, _tail

POD_ROOT = "/workspace/seam_blend"
POD_SCRIPT = Path(__file__).resolve().parent / "seam_pod.py"
MODEL = "diffusers/stable-diffusion-xl-1.0-inpainting-0.1"
SIZES = (1, 2, 4)
# The winner of 2026-11-29 (PLAN_seam_blend.md, "Defaults").
DEFAULTS: dict[str, Any] = {
    "band": 160, "size": 2, "strength": 0.4, "steps": 30, "guidance": 5.0,
    "prompt": "seamless tileable game floor texture, top-down, uniform, consistent texture and colour, "
              "even flat lighting",
    "avoid": "seam, border, edge, patch, gradient, vignette, lighting change, shadow, highlight, "
             "different texture, blurry",
    "colour_lock": False, "seed": 0,
}

CHECK_SH = f"""if [ -f {POD_ROOT}/SETUP_OK ]; then echo READY; else echo MISSING; fi
"""
# Own venv over the image's torch (--system-site-packages): nothing shared with TRELLIS or HYPIR.
SETUP_SH = f"""set -euo pipefail
if [ -f {POD_ROOT}/SETUP_OK ]; then echo READY; exit 0; fi
mkdir -p {POD_ROOT}
python3 -m venv --system-site-packages {POD_ROOT}/venv
{POD_ROOT}/venv/bin/pip install -q diffusers transformers accelerate
HF_HOME=/workspace/.cache/huggingface {POD_ROOT}/venv/bin/python -c "from huggingface_hub import snapshot_download as s; s('{MODEL}', allow_patterns=['*.json', '*.txt', '*fp16*'])"
{POD_ROOT}/venv/bin/python -c "import torch, diffusers; assert torch.cuda.is_available(); print('TORCH', torch.__version__)"
touch {POD_ROOT}/SETUP_OK
echo READY
"""


def check(settings: dict[str, Any] | None) -> dict[str, Any]:
    s = dict(DEFAULTS, **(settings or {}))
    size = int(s["size"])
    if size not in SIZES:
        raise ValueError(f"the size is one of {SIZES}")
    return {
        "band": int(np.clip(int(s["band"]), 32, 320)),
        "size": size,
        "strength": float(np.clip(float(s["strength"]), 0.1, 0.8)),
        "steps": int(np.clip(int(s["steps"]), 10, 50)),
        "guidance": float(np.clip(float(s["guidance"]), 1.0, 10.0)),
        "prompt": str(s["prompt"]),
        "avoid": str(s["avoid"]),
        "colour_lock": bool(s["colour_lock"]),
        "seed": int(s["seed"]),
    }


def band_weight(padding_mask: np.ndarray, land: np.ndarray, band: int) -> np.ndarray:
    """How much of each pixel the seam pass redraws: the new cell only, 1 for the first half of
    ``band`` px from the padding, fading to 0 at ``band``."""
    centre = land & ~padding_mask
    if not (padding_mask & land).any():
        return np.zeros(padding_mask.shape, np.float32)
    distance = cv2.distanceTransform((~(padding_mask & land)).astype(np.uint8), cv2.DIST_L2, 5)
    return (np.clip((band - distance) / (band * 0.5), 0.0, 1.0) * centre).astype(np.float32)


def prepare(remote: Remote, label=None) -> str:
    """Install the seam pass on the pod once (~4 min: libraries and the ~7 GB model)."""
    if label:
        label("Checking the seam pass on the pod")
    if "READY" in remote.run(CHECK_SH, timeout=60).split():
        return "The seam pass is already on the pod."
    if label:
        label("Installing the seam pass on the pod (about 4 minutes the first time)")
    done = remote.run(SETUP_SH, timeout=3600)
    if "READY" not in done.split():
        raise PodError(_tail(done) or "the seam pass install did not finish")
    return "The seam pass is installed on the pod."


def run(remote: Remote, picture: np.ndarray, padding_mask: np.ndarray, weight: np.ndarray,
        settings: dict[str, Any], dest: Path, label=None) -> Path:
    """Send one cell, run the seam pass, save the result at ``dest``."""
    s = check(settings)
    prepare(remote, label)
    job = f"{POD_ROOT}/job"
    with tempfile.TemporaryDirectory() as folder:
        local = Path(folder)
        Image.fromarray(picture[..., :3].astype(np.uint8)).save(local / "picture.png")
        Image.fromarray((padding_mask * 255).astype(np.uint8)).save(local / "padmask.png")
        Image.fromarray(np.rint(weight * 255).astype(np.uint8)).save(local / "weight.png")
        (local / "settings.json").write_text(json.dumps({**s, "model": MODEL}))
        if label:
            label("Sending the cell to the pod")
        remote.run(f"rm -rf {job}; mkdir -p {job}", timeout=60)
        for name in ("picture.png", "padmask.png", "weight.png", "settings.json"):
            remote.put(local / name, f"{job}/{name}")
        remote.put(POD_SCRIPT, f"{POD_ROOT}/seam_pod.py")
    if label:
        label(f"Seam pass on the pod ({s['size']}x, about a minute)")
    done = remote.run(f"cd {POD_ROOT} && HF_HOME=/workspace/.cache/huggingface "
                      f"venv/bin/python -u seam_pod.py {job} 2>&1 | grep -v '%|' | tail -40", timeout=3600)
    if "SEAM_OK" not in done:
        raise PodError(_tail(done) or "the seam pass did not finish")
    if label:
        label("Copying the result back")
    dest.parent.mkdir(parents=True, exist_ok=True)
    remote.get(f"{job}/out.png", dest)
    return dest
