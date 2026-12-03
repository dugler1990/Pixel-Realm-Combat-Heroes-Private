"""Runs ON THE POD (seam_blend.py copies it there): the seam pass of the blend (PLAN_seam_blend.md).

    /workspace/seam_blend/venv/bin/python -u seam_pod.py <job folder>

In the job folder: picture.png (the cell after the colour step, padding pasted), padmask.png (the padding:
restored exactly at the end), weight.png (how much of each pixel is redrawn, 0-255), settings.json. Writes
out.png. Stable Diffusion XL inpainting redraws the band piece by piece: each piece is enlarged ``size``
times to the model's 1024, redrawn at low strength, shrunk back. Prints PIECE n/N, then SEAM_OK.
"""

import json
import sys
from pathlib import Path

import numpy as np
import torch
from diffusers import StableDiffusionXLInpaintPipeline
from PIL import Image

MODEL_SIDE = 1024


def main() -> None:
    job = Path(sys.argv[1])
    s = json.loads((job / "settings.json").read_text())
    picture = np.asarray(Image.open(job / "picture.png").convert("RGB"))
    pad = np.asarray(Image.open(job / "padmask.png").convert("L")) > 0
    weight = np.asarray(Image.open(job / "weight.png").convert("L")).astype(np.float32) / 255
    pipe = StableDiffusionXLInpaintPipeline.from_pretrained(
        s["model"], torch_dtype=torch.float16, variant="fp16").to("cuda")
    up = int(s["size"])
    side = MODEL_SIDE // up
    step = side * 3 // 4 if up > 1 else 640
    height, width = weight.shape
    starts = lambda n: sorted({min(v, max(0, n - side)) for v in range(0, max(1, n - side + step), step)})  # noqa: E731
    pieces = [(x, y) for y in starts(height) for x in starts(width)
              if (weight[y:y + side, x:x + side] > 0).any()]
    redrawn = picture.astype(np.float32).copy()
    for n, (x, y) in enumerate(pieces):
        part = np.s_[y:y + side, x:x + side]
        inside = weight[part] > 0
        before = redrawn[part].copy()
        h, w = inside.shape
        big = Image.fromarray(np.clip(np.rint(before), 0, 255).astype(np.uint8)).resize((w * up, h * up), Image.LANCZOS)
        mask = Image.fromarray((inside * 255).astype(np.uint8)).resize((w * up, h * up), Image.NEAREST)
        got = pipe(prompt=s["prompt"], negative_prompt=s["avoid"], image=big, mask_image=mask,
                   width=w * up, height=h * up, strength=float(s["strength"]),
                   num_inference_steps=int(s["steps"]), guidance_scale=float(s["guidance"]),
                   generator=torch.Generator("cuda").manual_seed(int(s["seed"]) + n)).images[0]
        small = np.asarray(got.resize((w, h), Image.LANCZOS), np.float32)
        if s["colour_lock"]:   # back to the average colour this piece went in with
            small = small + (before[inside].mean(axis=0) - small[inside].mean(axis=0))
        redrawn[part] = np.where(inside[..., None], small, before)
        print(f"PIECE {n + 1}/{len(pieces)}", flush=True)
    out = picture.astype(np.float32) * (1 - weight[..., None]) + redrawn * weight[..., None]
    out[pad] = picture[pad]
    Image.fromarray(np.clip(np.rint(out), 0, 255).astype(np.uint8)).save(job / "out.png")
    print("SEAM_OK", flush=True)


if __name__ == "__main__":
    main()
