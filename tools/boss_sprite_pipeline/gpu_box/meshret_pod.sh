#!/usr/bin/env bash
# PLAN_meshret.md, on the pod: install MeshRet and its weights, then MODE=demo (step 0: their data, their demo
# unchanged) or MODE=ours (step 4: our npz in /workspace/ours -> their pkl, their motion2points, meshret_try/run_ours.py
# on MESHRET_KEYS). Started detached by meshret_go.sh. Everything to keep goes to /workspace/out; SESSION_DONE is written at the end,
# failed or not (STATUS says which), so the sync loop here stops.
set -euxo pipefail
MODE=${MODE:-demo}
O=/workspace/out; W=/workspace/meshret; mkdir -p $O $W
trap 'echo "exit $?" > $O/STATUS; date > $O/SESSION_DONE' EXIT
nvidia-smi > $O/nvidia-smi.txt
cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max > $O/limits.txt 2>/dev/null || true

apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y git unzip libgl1 libegl1 libglib2.0-0 libxrender1
command -v uv || curl -LsSf https://astral.sh/uv/0.8.17/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"

cd $W
[ -d MeshRet ] || git clone https://github.com/abcyzj/MeshRet
cd MeshRet; git rev-parse HEAD > $O/commit.txt
PY=$W/MeshRet/.venv/bin/python
if [ ! -f $O/versions.txt ]; then
[ -d .venv ] || uv venv --python 3.10 .venv
# torch 2.2.1, not the README's 2.2.0: PyTorch3D has wheels for 2.1.0 and 2.2.1 on cu121, none for 2.2.0
uv pip install --python $PY torch==2.2.1 torchvision==0.17.1 --index-url https://download.pytorch.org/whl/cu121
grep -v -e '^torch==' -e '^torchvision==' -e '^open3d-python' requirements.txt > /tmp/req.txt
uv pip install --python $PY -r /tmp/req.txt gdown
uv pip install --python $PY open3d-python==0.3.0.0 > $O/open3d_install.txt 2>&1 || echo "open3d-python failed" >> $O/open3d_install.txt
uv pip install --python $PY --no-index pytorch3d \
  -f https://dl.fbaipublicfiles.com/pytorch3d/packaging/wheels/py310_cu121_pyt221/download.html
$PY -c "import torch, pytorch3d; print(torch.__version__, torch.cuda.is_available(), pytorch3d.__version__)" | tee $O/versions.txt
uv pip freeze --python $PY > $O/freeze.txt
uv cache clean
fi
# pytorch_lightning 2.2.1 imports pkg_resources: uv's venv has no setuptools, and setuptools 81+ drops pkg_resources
uv pip install --python $PY "setuptools<70"

# weights and preprocessed data (Google Drive, from the README), unzipped here as the README says
[ -f model.zip ] || $PY -m gdown 1hETgVFnXd8dFag5aKlBdRLC5n4_aHv86 -O model.zip
[ $MODE = ours ] || [ -f data.zip ] || $PY -m gdown 1-QbrNePyy0OLZ0K5E5gnIqLH2FOYYssu -O data.zip
# named .zip, but both are tar.bz2 (checked: `file`, `tar -tjf`)
[ -d artifact/mixamo_all_ret ] || tar -xjf model.zip
[ $MODE = ours ] || [ -d artifact/datasets ] || tar -xjf data.zip
find artifact -maxdepth 3 > $O/artifact_tree.txt
export PATH=$W/MeshRet/.venv/bin:$PATH    # demo.py renders by Popen("python -m run.play_mesh"): plain python must be the venv's
L=artifact/mixamo_all_ret/lightning_logs/version_0

if [ $MODE = ours ]; then
  D=artifact/ours; mkdir -p $D
  for f in /workspace/ours/*.npz; do $PY /workspace/ours/npz_to_pkl.py $f $D/$(basename $f .npz)_motion.pkl; done
  echo '{"uc": [], "um": []}' > $D/split.json
  $PY -m run.motion2points --data_dir $D
  cp /workspace/ours/run_ours.py run/run_ours.py
  nvidia-smi --query-gpu=memory.used --format=csv,noheader -lms 500 > $O/ours_gpu_mem.txt &
  t0=$SECONDS
  NPAIRS=$(echo "$MESHRET_KEYS" | awk -F';' '{print NF}')
  $PY -m run.run_ours --config $L/config.yaml --ckpt_path $L/checkpoints/epoch=36-step=182743.ckpt \
    --output_dir $O/ours/ --data.data_dir $D --data.split ac+am --data.seq_len $SEQ --num_samples $NPAIRS --data.num_workers 0
  echo "ours seconds $((SECONDS - t0))" > $O/ours_time.txt; kill %1 || true
  exit 0
fi

# their demo, unchanged (README line)
nvidia-smi --query-gpu=memory.used --format=csv,noheader -lms 500 > $O/demo_gpu_mem.txt &
t0=$SECONDS
$PY -m run.demo --config $L/config.yaml --ckpt_path $L/checkpoints/epoch=36-step=182743.ckpt \
  --output_dir $O/retarget_demo/ --data.seq_len 60
echo "demo seconds $((SECONDS - t0))" > $O/demo_time.txt; kill %1 || true
find $O/retarget_demo -type f > $O/demo_files.txt
