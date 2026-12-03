#!/usr/bin/env bash
# On a GPU pod (24 GB+): install Kinematic Refinement (Hong et al., TOG 2026, github.com/seokhyeonhong/kinematic-refinement)
# in its own Python 3.8 env, as its install.sh (first line "cpip" is a typo for pip). Kept between runs on the same pod.
# Started by rigging/bake/kinref.py; prints KINREF_READY last. Was gpu_box/kinref_pod.sh (its install part).
set -euxo pipefail
W=/workspace/kinref
mkdir -p $W
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y git unzip freeglut3-dev libgl1 libegl1 libglib2.0-0 xvfb
command -v uv || curl -LsSf https://astral.sh/uv/0.8.17/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
cd $W
[ -d kinematic-refinement ] || git clone --recursive https://github.com/seokhyeonhong/kinematic-refinement
cd kinematic-refinement
PY=$W/kinematic-refinement/.venv/bin/python
if ! $PY -c "import torch_geometric" 2>/dev/null; then
  [ -d .venv ] || uv venv --python 3.8 .venv
  uv pip install --python $PY torch==2.4.1 torchvision==0.19.1 torchaudio==2.4.1 --index-url https://download.pytorch.org/whl/cu121
  uv pip install --python $PY pyg_lib torch_scatter torch_sparse torch_cluster torch_spline_conv -f https://data.pyg.org/whl/torch-2.4.1+cu121.html
  uv pip install --python $PY torch_geometric
  uv pip install --python $PY scipy tqdm IPython tensorboard matplotlib plotly pyyaml pynvml gputil trimesh glfw imgui opencv-python scikit-learn gdown "setuptools<70"
  uv pip install --python $PY -e .
  uv pip install --python $PY -e src/fairmotion
  uv cache clean
fi
$PY -c "import torch, torch_geometric; print(torch.__version__, torch.cuda.is_available(), torch_geometric.__version__)"
git rev-parse HEAD
echo KINREF_READY
