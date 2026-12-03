"""PROMPTS, ON THE POD (vlm venv): one prompt per refine tile. Qwen2.5-VL-7B answers the level's yes/no checklist on
the tile (greedy); the prompt is built from the fixed phrases of the "yes" items (config.build_prompt). One process per GPU.
    python3 prompts.py <tiles folder> <out prompts json> <part i> <of n>
    python3 prompts.py merge <out prompts.json> <part json> [...]"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import QWEN, load_level, build_prompt

LV = load_level()
if sys.argv[1] == "merge":
    out = {}
    for f in sys.argv[3:]:
        out.update(json.load(open(f)))
    json.dump(dict(sorted(out.items())), open(sys.argv[2], "w"), indent=1)
    print("PROMPTS_MERGED", len(out), flush=True); raise SystemExit(0)

import torch  # noqa: E402
from PIL import Image  # noqa: E402
from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration  # noqa: E402
i, n = int(sys.argv[3]), int(sys.argv[4])
model = Qwen2_5_VLForConditionalGeneration.from_pretrained(QWEN, torch_dtype=torch.bfloat16, device_map="cuda:0")
proc = AutoProcessor.from_pretrained(QWEN, min_pixels=256 * 28 * 28, max_pixels=1024 * 28 * 28)
out = {}
files = [f for f in sorted(os.listdir(sys.argv[1])) if f.endswith(".png")]
for f in files[i::n]:
    tile, yes = Image.open(os.path.join(sys.argv[1], f)).convert("RGB"), []
    for k, q, _ in LV["checklist"]:
        msgs = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": q + " Answer only yes or no."}]}]
        text = proc.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        inp = proc(text=[text], images=[tile], return_tensors="pt").to("cuda:0")
        with torch.no_grad():
            ids = model.generate(**inp, max_new_tokens=3, do_sample=False)
        if proc.batch_decode(ids[:, inp["input_ids"].shape[1]:], skip_special_tokens=True)[0].strip().lower().startswith("yes"):
            yes.append(k)
    out[f[:-4]] = {"yes": yes, "prompt": build_prompt(LV, yes)}
    print(f[:-4], ",".join(yes), flush=True)
json.dump(out, open(sys.argv[2], "w"), indent=1)
print("PROMPTS_DONE", flush=True)
