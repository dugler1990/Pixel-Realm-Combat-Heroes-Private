#!/bin/bash
# POD SETUP (2x A40, RunPod PyTorch template torch 2.8 cu128, 300 GB volume on /workspace). ~10-15 min.
# Needs the Hugging Face token in /root/.hf_token first (pod.py secret /root/.hf_token); deleted here either way.
# Installs: ComfyUI at the 07/02 commit + Flux.1-dev, clip_l, t5xxl_fp16, ae VAE, jasperai Upscaler ControlNet (comfy venv);
# Qwen2.5-VL-7B-Instruct with transformers 4.57.6 as on 07/02 (vlm venv). Starts one ComfyUI per GPU (8188, 8189, ...).
# Argument pass1_only: no Qwen (pass 1 only). Re-running skips what is there. Log /workspace/lu/setup.log; last line SETUP_DONE or SETUP_FAILED. Versions: versions.txt
mkdir -p /workspace/lu
exec > /workspace/lu/setup.log 2>&1
set -e
trap 'rm -f /root/.hf_token; echo SETUP_FAILED line $LINENO' ERR
cd /workspace
[ -d comfy ] || git clone -q https://github.com/comfyanonymous/ComfyUI.git comfy
cd comfy && git checkout -q 3b9177116cf537d4b31b5d09662743767dc60fa6
[ -d venv ] || python3 -m venv --system-site-packages venv
. venv/bin/activate
pip -q install -U pip && pip -q install -r requirements.txt && pip -q install -U "huggingface_hub[hf_transfer]"
export HF_HUB_ENABLE_HF_TRANSFER=1
HF_TOKEN=$(cat /root/.hf_token 2>/dev/null || true) python3 - <<'PY'
import os
from huggingface_hub import hf_hub_download
M = "/workspace/comfy/models"
for repo, f, dest in [
    ("comfyanonymous/flux_text_encoders", "clip_l.safetensors", "text_encoders/clip_l.safetensors"),
    ("comfyanonymous/flux_text_encoders", "t5xxl_fp16.safetensors", "text_encoders/t5xxl_fp16.safetensors"),
    ("Comfy-Org/z_image_turbo", "split_files/vae/ae.safetensors", "vae/ae.safetensors"),
    ("jasperai/Flux.1-dev-Controlnet-Upscaler", "diffusion_pytorch_model.safetensors", "controlnet/jasperai_flux1dev_upscaler.safetensors"),
    ("black-forest-labs/FLUX.1-dev", "flux1-dev.safetensors", "diffusion_models/flux1-dev.safetensors"),
]:
    d = os.path.join(M, dest)
    if os.path.exists(d):
        print("HAVE", d, flush=True); continue
    try:
        p = hf_hub_download(repo, f, local_dir="/workspace/hf/" + repo.replace("/", "_"))
    except Exception as e:
        raise SystemExit("FAIL " + repo + " " + type(e).__name__ + " " + str(e)[:200].replace(os.environ.get("HF_TOKEN") or "x", "***"))
    os.makedirs(os.path.dirname(d), exist_ok=True); os.link(p, d)
    print("OK", d, os.path.getsize(d) // 2**20, "MB", flush=True)
PY
rm -f /root/.hf_token
echo "TOKEN_FILE_REMOVED $([ -e /root/.hf_token ] && echo no || echo yes)"
echo "COMFY $(git rev-parse HEAD)" > /workspace/lu/versions.txt
pip freeze >> /workspace/lu/versions.txt
deactivate
cd /workspace
if [ "$1" != "pass1_only" ]; then   # pass1_only: no Qwen (no detection on this pod; run setup again without it later)
[ -d vlm ] || python3 -m venv --system-site-packages vlm
. vlm/bin/activate
pip -q install -U pip && pip -q install "transformers==4.57.6" accelerate "huggingface_hub[hf_transfer]"
python3 - <<'PY'
from huggingface_hub import HfApi, snapshot_download
sha = HfApi().model_info("Qwen/Qwen2.5-VL-7B-Instruct").sha
snapshot_download("Qwen/Qwen2.5-VL-7B-Instruct", revision=sha, local_dir="/workspace/hf/Qwen2.5-VL-7B-Instruct")
open("/workspace/lu/versions.txt", "a").write("QWEN Qwen/Qwen2.5-VL-7B-Instruct " + sha + "\n")
print("QWEN", sha, flush=True)
PY
echo "--- vlm venv" >> /workspace/lu/versions.txt; pip freeze >> /workspace/lu/versions.txt
deactivate
fi
cd /workspace/comfy && . venv/bin/activate
G=$(nvidia-smi -L | wc -l)   # one ComfyUI per GPU, any count: GPU g on port 8188 + g
for g in $(seq 0 $((G - 1))); do
  port=$((8188 + g))
  if ! curl -s -m 3 127.0.0.1:$port/system_stats >/dev/null; then
    CUDA_VISIBLE_DEVICES=$g setsid nohup python main.py --listen 127.0.0.1 --port $port > /workspace/lu/comfy_gpu$g.log 2>&1 < /dev/null &
  fi
done
for g in $(seq 0 $((G - 1))); do until curl -s -m 3 127.0.0.1:$((8188 + g))/system_stats >/dev/null; do sleep 3; done; done
nvidia-smi --query-gpu=index,name,memory.total --format=csv,noheader
echo SETUP_DONE
