#!/usr/bin/env bash
# NOTES_retarget_options.md option 8, step 0, on the pod: install Kinematic Refinement (Hong et al., TOG 2026,
# github.com/seokhyeonhong/kinematic-refinement), its datasets, run its kin_test and geo_test unchanged (README lines).
# Started by meshret_go.sh with SCRIPT=kinref_pod.sh [MODE=ours KINREF_PAIRS=...]. Out: /workspace/out; SESSION_DONE at the end, failed or not.
set -euxo pipefail
O=/workspace/out; W=/workspace/kinref
[ -f $O/kinref ] || { [ -d $O ] && mv $O /workspace/out_before_kinref_$(date +%s); mkdir -p $O; touch $O/kinref; }   # earlier runs synced already
mkdir -p $O $W
trap 'echo "exit $?" > $O/STATUS; date > $O/SESSION_DONE' EXIT
nvidia-smi > $O/nvidia-smi.txt

apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y git unzip freeglut3-dev libgl1 libegl1 libglib2.0-0 xvfb
command -v uv || curl -LsSf https://astral.sh/uv/0.8.17/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"

cd $W
[ -d kinematic-refinement ] || git clone --recursive https://github.com/seokhyeonhong/kinematic-refinement
cd kinematic-refinement; git rev-parse HEAD > $O/commit.txt; git submodule status > $O/submodules.txt
PY=$W/kinematic-refinement/.venv/bin/python
if [ ! -f $O/versions.txt ]; then
  [ -d .venv ] || uv venv --python 3.8 .venv
  # install.sh, line by line (its first line is "cpip": a typo for pip)
  uv pip install --python $PY torch==2.4.1 torchvision==0.19.1 torchaudio==2.4.1 --index-url https://download.pytorch.org/whl/cu121
  uv pip install --python $PY pyg_lib torch_scatter torch_sparse torch_cluster torch_spline_conv -f https://data.pyg.org/whl/torch-2.4.1+cu121.html
  uv pip install --python $PY torch_geometric
  uv pip install --python $PY scipy tqdm IPython tensorboard matplotlib plotly pyyaml pynvml gputil trimesh glfw imgui opencv-python scikit-learn gdown "setuptools<70"
  uv pip install --python $PY -e .
  uv pip install --python $PY -e src/fairmotion
  $PY -c "import torch, torch_geometric; print(torch.__version__, torch.cuda.is_available(), torch_geometric.__version__)" | tee $O/versions.txt
  uv pip freeze --python $PY > $O/freeze.txt
  uv cache clean
fi

# MODE=ours: our BVHs (/workspace/ours_kr, meshret_try/to_bvh.py) through meshret_try/run_kinref.py; no datasets
if [ "${MODE:-demo}" = ours ]; then
  cd src
  cp /workspace/ours_kr/run_kinref.py .
  t0=$SECONDS
  KINREF_PAIRS="$KINREF_PAIRS" xvfb-run -a $PY run_kinref.py $O/ours kin 2>&1 | tail -n 60 > $O/ours_run.txt
  echo "ours seconds $((SECONDS - t0))" >> $O/times.txt
  exit 0
fi
# MODE=geo: mesh stage. Our meshes -> their mesh files (meshret_try/kinref_mesh.py), then meshret_try/run_kinref_geo.py
if [ "${MODE:-demo}" = geo ]; then
  cd src
  cp /workspace/ours_kr/kinref_mesh.py /workspace/ours_kr/run_kinref_geo.py .
  I=/workspace/ours_kr
  $PY kinref_mesh.py $I/soma_mesh_src.npz $(ls $I/src_*.bvh | head -1) $I/m_soma.npz 2>&1 | tail -n 3 >> $O/geo_mesh.txt
  for c in barb icewiz; do $PY kinref_mesh.py $I/${c}_lo_h.npz $I/tgt_$c.bvh $I/m_$c.npz 2>&1 | tail -n 3 >> $O/geo_mesh.txt; done
  t0=$SECONDS
  KINREF_PAIRS="$KINREF_PAIRS" xvfb-run -a $PY run_kinref_geo.py $O/geo 2>&1 | grep -v "it/s" | tail -n 80 > $O/geo_run.txt
  echo "geo seconds $((SECONDS - t0))" >> $O/times.txt
  exit 0
fi

# datasets: a Google Drive folder (README); extracted under data/
mkdir -p data/_dl
[ -n "$(ls -A data/_dl)" ] || $PY -m gdown --folder https://drive.google.com/drive/folders/1GNW5wY71BwRY9y0pJLLJ-dAPEmU_1MgN -O data/_dl
find data/_dl -type f -exec ls -la {} \; > $O/download.txt
for f in $(find data/_dl -type f); do
  case "$f" in
    *.zip) [ -f data/.unzipped_$(basename $f) ] || { unzip -q -n "$f" -d data; touch data/.unzipped_$(basename $f); } ;;
    *.tar.gz|*.tgz) tar -xzf "$f" -C data ;;
    *.tar.bz2) tar -xjf "$f" -C data ;;
    *.tar) tar -xf "$f" -C data ;;
  esac
done
find data -maxdepth 3 -not -path 'data/_dl*' > $O/data_tree.txt
du -sh data > $O/sizes.txt

# their batch scripts (kin_save_bvh / geo_save_bvh; kin_test and geo_test are interactive viewers that wait for keys),
# each capped at 5 minutes: they loop over every motion x character pair. Under xvfb (freeglut asks for a display).
cd src
for stage in kin geo; do
  t0=$SECONDS
  ds=test_${stage}_$([ $stage = kin ] && echo fixed_uc || echo uc)
  timeout 300 xvfb-run -a $PY -m kinref.${stage}_save_bvh --model_epoch $stage --data_dir $ds/motion/processed     --device cuda:0 > $O/${stage}_save.txt 2>&1 || echo "${stage} exit $?" >> $O/times.txt
  echo "${stage} seconds $((SECONDS - t0))" >> $O/times.txt
  (find save_bvh_$ds -name '*.bvh' 2>/dev/null || true) | wc -l >> $O/times.txt
  tar -cf $O/${stage}_bvh.tar $(find save_bvh_$ds -name '*.bvh' | head -n 30) 2>/dev/null || true
done
