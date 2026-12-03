#!/usr/bin/env bash
# PLAN_meshret.md, here (Git Bash, repo root of this worktree):
#     bash tools/boss_sprite_pipeline/gpu_box/meshret_go.sh "<RunPod ssh line>"                 step 0: their demo
#     MODE=ours KEYS="soma,walk_v1_00,barb" SEQ=90 [STRIDE=3] OURS=<dir of our npz> bash .../meshret_go.sh "<line>"   step 4
# Uploads meshret_pod.sh, starts it detached, then every 2 minutes pulls /workspace/out into
# <Boss>/generated/pod_sync/<date>_meshret/ until SESSION_DONE. Ctrl+C stops the sync, not the pod.
set -u
LINE="$1"
REPO=$(pwd); G=$REPO/tools/boss_sprite_pipeline/gpu_box; PY=/c/Users/Douglas/Pixel-Realm-Combat-Heroes-Private/Code/sprite_venv/Scripts/python.exe
K="C:/Users/Douglas/Pixel-Realm-Combat-Heroes-Private/ppp"
read H P < <($PY $G/pod.py address "$LINE" | awk '/^POD/{print $2, $3}')
[ -n "${H:-}" ] || { echo "no pod address"; exit 1; }
O="-i $K -o StrictHostKeyChecking=accept-new -o ConnectTimeout=20 -o ServerAliveInterval=30"
sshp() { timeout 300 ssh $O -p $P root@$H "$@"; }
echo "pod $H:$P"

sshp "mkdir -p /workspace/gpu_box /workspace/logs"
MODE=${MODE:-demo}; SCRIPT=${SCRIPT:-meshret_pod.sh}           # SCRIPT=kinref_pod.sh: retarget option 8, step 0
timeout 300 scp $O -P $P $G/$SCRIPT root@$H:/workspace/gpu_box/
if [ $SCRIPT = r2et_pod.sh ]; then                                # OURS = r2et_prep.py's folder
  sshp "rm -rf /workspace/ours_r2et /workspace/out/results; mkdir -p /workspace/ours_r2et"
  tar -cf /tmp/ours_r2et.tar -C $OURS .                           # one file: thousands of small BVHs upload slowly
  timeout 1800 scp $O -P $P /tmp/ours_r2et.tar $REPO/tools/boss_sprite_pipeline/meshret_try/r2et_run.py root@$H:/workspace/
  sshp "tar --no-same-owner -xf /workspace/ours_r2et.tar -C /workspace/ours_r2et && mv /workspace/r2et_run.py /workspace/ours_r2et/ && rm /workspace/ours_r2et.tar"
  rm -f /tmp/ours_r2et.tar
elif [ $MODE != demo ] && [ $SCRIPT = kinref_pod.sh ]; then
  sshp "rm -rf /workspace/out/ours /workspace/out/geo /workspace/ours_kr; mkdir -p /workspace/ours_kr"   # this run only
  T=$REPO/tools/boss_sprite_pipeline/meshret_try
  timeout 900 scp $O -P $P $OURS/*.bvh $(ls $OURS/pairs.txt $OURS/*.npz 2>/dev/null) \
    $T/run_kinref.py $T/kinref_mesh.py $T/run_kinref_geo.py root@$H:/workspace/ours_kr/
elif [ $MODE = ours ]; then
  sshp "mkdir -p /workspace/ours"
  timeout 900 scp $O -P $P $OURS/*.npz $REPO/tools/boss_sprite_pipeline/meshret_try/npz_to_pkl.py \
    $REPO/tools/boss_sprite_pipeline/meshret_try/run_ours.py root@$H:/workspace/ours/
fi
sshp "sed -i 's/\r\$//' /workspace/gpu_box/$SCRIPT; rm -f /workspace/out/SESSION_DONE; \
  MODE=$MODE SEQ=${SEQ:-60} MESHRET_KEYS='${KEYS:-}' MESHRET_STRIDE=${STRIDE:-30} KINREF_PAIRS='${PAIRS:-}' nohup bash /workspace/gpu_box/$SCRIPT > /workspace/out_log.txt 2>&1 < /dev/null & echo STARTED"

D=/c/Users/Douglas/Pixel-Realm-Combat-Heroes-Boss/generated/pod_sync/$(date +%Y%m%d)_${SCRIPT%_pod.sh}_$MODE${TAG:-}; mkdir -p $D
# every SYNC seconds (default 20): done yet? and the log's last line; the outputs are copied once, at the end
while true; do
  sleep ${SYNC:-20}
  st=$(sshp "test -f /workspace/out/SESSION_DONE && echo DONE; tail -n 1 /workspace/out_log.txt | cut -c1-120")
  echo "$(date +%T) $(echo "$st" | tail -n 1)"
  if echo "$st" | grep -q '^DONE'; then
    sshp "cp /workspace/out_log.txt /workspace/out/log.txt; cd /workspace && tar -cf /workspace/sync.tar out" && \
      timeout 1800 scp $O -P $P root@$H:/workspace/sync.tar $D/ && tar -xf $D/sync.tar -C $D && rm $D/sync.tar
    echo "SESSION_DONE ($(cat $D/out/STATUS)): $D; stop the pod"; break
  fi
done
