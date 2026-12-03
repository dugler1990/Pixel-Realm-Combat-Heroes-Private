"""The paint step's "pod" provider: sends one view (prompt + images + size) to the open image model served on the
pod (gpu_box/imgserve.py) and waits for the painting. Files go through the pod's Jupyter (gpu_box/jupyter_link.py).

repaint.py uses it when REPAINT_PROVIDER=pod; REPAINT_POD_MODEL names the model the server was started with
(recorded in check.json). REPAINT_POD_MAX_PIXELS, if set, caps a view's size (aspect kept, multiple of 16;
projection scales it, as it does for Leonardo's 1K fallback); unset, the view is painted at the size asked.
"""
from __future__ import annotations

import json
import math
import os
import sys
import tempfile
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "gpu_box"))
import jupyter_link  # noqa: E402

WAIT_S = 3600


def size_for(w: int, h: int) -> tuple[int, int]:
    cap = int(os.environ.get("REPAINT_POD_MAX_PIXELS") or 0)
    if cap and w * h > cap:
        k = math.sqrt(cap / (w * h))
        w, h = int(w * k) // 16 * 16, int(h * k) // 16 * 16
    return w, h


def generate(prompt: str, input_images: list, output_path: Path, width: int, height: int) -> dict:
    job_id = uuid.uuid4().hex[:12]
    remote = f"/workspace/imgq/in/{job_id}"
    jupyter_link.mkdir(remote)
    names = []
    for n, p in enumerate(input_images, 1):
        name = f"image{n}{Path(p).suffix or '.png'}"
        jupyter_link.upload_file(Path(p), f"{remote}/{name}")
        names.append(name)
    w, h = size_for(width, height)
    with tempfile.TemporaryDirectory() as t:
        job = Path(t) / "job.json"
        job.write_text(json.dumps({"prompt": prompt, "images": names, "width": w, "height": h}))
        jupyter_link.upload_file(job, f"{remote}/job.json")           # last: the server starts on it
    t0 = time.time()
    out = f"/workspace/imgq/out/{job_id}"
    while time.time() - t0 < WAIT_S:
        if jupyter_link.download_file(f"{out}/output.png", Path(output_path)):
            if Path(output_path).stat().st_size == 0:
                err = Path(output_path).with_suffix(".error.txt")
                jupyter_link.download_file(f"{out}/error.txt", err)
                raise RuntimeError(f"the pod model failed: {err.read_text()[:500] if err.is_file() else '?'}")
            return {"seconds": round(time.time() - t0, 1), "size": [w, h], "job": job_id}
        time.sleep(5)
    raise RuntimeError(f"no painting from the pod after {WAIT_S} s (job {job_id})")
