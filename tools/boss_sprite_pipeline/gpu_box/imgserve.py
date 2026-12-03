"""Runs ON THE POD: one open image model, loaded once, painting the jobs that arrive in /workspace/imgq/in/<id>/
(job.json + its images) into /workspace/imgq/out/<id>/output.png. The paint step's "pod" provider
(repaint/pod_paint.py) sends the jobs; several can wait, they are painted one after another.

    venv/bin/python -u imgserve.py <firered|qwen21|flux2>

firered = FireRed-Image-Edit-1.0, qwen21 = Qwen-Image-2.1 (40 steps, true CFG 4, empty avoid text);
flux2 = FLUX.2 [dev] (50 steps, guidance 4; its text part in 8-bit so both parts fit on the card).
Sizes are rounded to a multiple of 16. Prints SERVE_READY, then SERVED <id> <seconds> per job.
"""
import json
import os
import sys
import time
from pathlib import Path

import torch
from PIL import Image

Q = Path("/workspace/imgq")
HUB = "/workspace/.cache/huggingface/hub"
MODEL = sys.argv[1]


def load():
    if MODEL == "firered":
        from diffusers import QwenImageEditPlusPipeline
        return QwenImageEditPlusPipeline.from_pretrained("FireRedTeam/FireRed-Image-Edit-1.0", torch_dtype=torch.bfloat16,
                                                         cache_dir=HUB, device_map="cuda")
    if MODEL == "qwen21":
        from diffusers import DiffusionPipeline
        return DiffusionPipeline.from_pretrained("Qwen/Qwen-Image-2.1", torch_dtype=torch.bfloat16, cache_dir=HUB).to("cuda")
    if MODEL == "flux2":
        from diffusers import Flux2Pipeline, PipelineQuantizationConfig
        quant = PipelineQuantizationConfig(quant_backend="bitsandbytes_8bit", quant_kwargs={"load_in_8bit": True},
                                           components_to_quantize=["text_encoder"])
        return Flux2Pipeline.from_pretrained("black-forest-labs/FLUX.2-dev", torch_dtype=torch.bfloat16, cache_dir=HUB,
                                             quantization_config=quant, device_map="cuda")
    raise SystemExit(f"unknown model {MODEL}")


def paint(pipe, job: dict, images: list) -> Image.Image:
    w, h = (int(round(v / 16)) * 16 for v in (job["width"], job["height"]))
    # a new seed per job unless the job names one: the paint step's retries must differ (a fixed seed repaints
    # the identical picture, so a view that misses once misses every time)
    seed = int(job["seed"]) if "seed" in job else int.from_bytes(os.urandom(4), "little")
    gen = torch.Generator("cpu").manual_seed(seed)
    if MODEL == "flux2":
        return pipe(prompt=job["prompt"], image=images, width=w, height=h, num_inference_steps=50, guidance_scale=4.0,
                    generator=gen).images[0]
    return pipe(prompt=job["prompt"], image=images, negative_prompt=" ", true_cfg_scale=4.0, width=w, height=h,
                num_inference_steps=40, generator=gen).images[0]


def main() -> None:
    (Q / "in").mkdir(parents=True, exist_ok=True)
    (Q / "out").mkdir(parents=True, exist_ok=True)
    pipe = load()
    print("SERVE_READY", MODEL, flush=True)
    while True:
        waiting = sorted((d for d in (Q / "in").iterdir() if (d / "job.json").is_file()
                          and not (Q / "out" / d.name / "output.png").is_file()), key=lambda d: d.stat().st_mtime)
        if not waiting:
            time.sleep(1)
            continue
        d = waiting[0]
        out = Q / "out" / d.name
        out.mkdir(parents=True, exist_ok=True)
        t = time.time()
        try:
            job = json.loads((d / "job.json").read_text())
            images = [Image.open(d / n).convert("RGB") for n in job["images"]]
            got = paint(pipe, job, images)
            got.save(out / "tmp.png")
            (out / "tmp.png").rename(out / "output.png")
            (out / "info.json").write_text(json.dumps({"model": MODEL, "seconds": round(time.time() - t, 1),
                                                       "size": list(got.size)}))
            print("SERVED", d.name, round(time.time() - t, 1), flush=True)
        except Exception as e:                    # a failed job says so; the server goes on
            (out / "error.txt").write_text(repr(e))
            (out / "output.png").write_bytes(b"")
            print("FAILED", d.name, repr(e)[:300], flush=True)


if __name__ == "__main__":
    main()
