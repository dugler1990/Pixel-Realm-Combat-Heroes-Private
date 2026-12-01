#!/usr/bin/env bash
# NOTES_retarget_options.md option 9, on the pod: install R2ET (github.com/Kebii/R2ET, CVPR 2023; weights in the repo),
# build its SDF CUDA extension (its model imports it), run meshret_try/r2et_run.py on /workspace/ours_r2et (r2et_prep.py
# output). Its pins are torch 1.10 / CUDA 10.2 (no Ampere): torch 2.2.1 cu121 here, numpy 1.23 as pinned.
# Started by meshret_go.sh with SCRIPT=r2et_pod.sh MODE=ours. Out: /workspace/out; SESSION_DONE at the end.
set -euxo pipefail
O=/workspace/out; W=/workspace/r2et
[ -f $O/r2et ] || { [ -d $O ] && mv $O /workspace/out_before_r2et_$(date +%s); mkdir -p $O; touch $O/r2et; }
mkdir -p $O $W
trap 'echo "exit $?" > $O/STATUS; date > $O/SESSION_DONE' EXIT
command -v uv || curl -LsSf https://astral.sh/uv/0.8.17/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
cd $W
[ -d R2ET ] || git clone https://github.com/Kebii/R2ET
cd R2ET; git rev-parse HEAD > $O/commit.txt
PY=$W/R2ET/.venv/bin/python
if [ ! -f $O/versions.txt ]; then
  [ -d .venv ] || uv venv --python 3.10 .venv
  uv pip install --python $PY torch==2.2.1 --index-url https://download.pytorch.org/whl/cu121
  uv pip install --python $PY numpy==1.23.5 scipy trimesh tensorboardX pyyaml tqdm matplotlib "setuptools<70" wheel ninja
  (cd outside-code/sdf && uv pip install --python $PY --no-build-isolation .) > $O/sdf_build.txt 2>&1 || { tail -40 $O/sdf_build.txt; exit 3; }
  $PY -c "import torch, sdf; print(torch.__version__, torch.cuda.is_available(), 'sdf ok')" | tee $O/versions.txt
  uv cache clean
fi
cp /workspace/ours_r2et/r2et_run.py .
# src/forward_kinematics.py line 1 `from tkinter import N` is a stray unused import; uv's python has no tkinter
sed -i '/^from tkinter import N$/d' src/forward_kinematics.py
export MPLBACKEND=Agg                                               # src/utils.py imports pyplot
t0=$SECONDS
$PY r2et_run.py /workspace/ours_r2et $O/results 2>&1 | grep -vE "it/s|^\s*$" | tail -n 120 > $O/r2et_run.txt
echo "r2et seconds $((SECONDS - t0))" >> $O/times.txt
