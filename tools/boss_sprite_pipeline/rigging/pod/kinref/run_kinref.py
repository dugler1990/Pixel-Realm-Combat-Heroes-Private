"""On the pod, run from Kinematic Refinement's src/: its kinematic stage on our pairs, as their kin_test does with a
random target skeleton (a skeleton only, no motion), without the viewer. KINREF_PAIRS = "src.bvh,tgt.bvh,name;..." or "@<file>" (one per line)
(BVHs from rigging/sources/kinref.write_bvh: frame 0 the T-pose). Writes <out>/<name>.bvh (retarget on the target) and <name>_src.bvh
(their reconstruction of the source).

    python run_kinref.py <out dir> [kin]
"""
import os
import sys
from pathlib import Path

from conversions.motion_to_graph import motion_2_states, skel_2_graph
from fairmotion.data import bvh
from fairmotion.data.bvh import save as save_bvh
from kinref.kin_dataset import npz_2_data
from kinref.kin_save_bvh import prepare_model_test, retarget
from kinref.skel_pose_graph import SkelPoseBatch, SkelPoseGraph
from utils.motion_utils import motion_normalize_h2s


def load(path):
    m = bvh.load(path, ignore_root_skel=True, ee_as_joint=True)       # as their bvh_2_graph
    return motion_normalize_h2s(m, False)[0]


def main():
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    stage = sys.argv[2] if len(sys.argv) > 2 else "kin"
    device = "cuda:0"
    model, cfg, ms_dict = prepare_model_test(stage, device)
    pairs = os.environ["KINREF_PAIRS"]
    if pairs.startswith("@"):                                       # @file: one "src,tgt,name" per line
        pairs = ";".join(l.strip() for l in open(pairs[1:], encoding="utf-8") if l.strip())
    skel = {}
    failed = 0
    for pair in pairs.split(";"):
        src, tgt, name = pair.split(",")
        try:
            run_one(model, cfg, ms_dict, src, tgt, name, out, skel)
        except Exception as e:                                      # noqa: BLE001 - one bad clip must not stop the batch
            failed += 1
            print("FAILED", name, type(e).__name__, str(e)[:200], flush=True)
    print("DONE", len(pairs.split(";")) - failed, "failed", failed, flush=True)


def run_one(model, cfg, ms_dict, src, tgt, name, out, skel):
    if True:
        sm = load(src)
        (lo, go, qb, edges), (q, p, r, pv, qv, pprev, c) = motion_2_states(sm)
        sk, poses = npz_2_data(lo, go, qb, edges, q, p, qv, pv, pprev, c, r)
        n = len(poses)
        src_batch = SkelPoseBatch.from_data_list([SkelPoseGraph(sk, x) for x in poses]).to(device=model.device)
        if tgt not in skel:
            skel[tgt] = load(tgt).skel
        tgt_batch = SkelPoseBatch.from_data_list([skel_2_graph(skel[tgt])] * n).to(device=model.device)
        src_m, _tgt_m, out_m = retarget(model, src_batch, tgt_batch, ms_dict,
                                        out_rep_cfg=cfg["representation"]["out"], consq_n=n)
        save_bvh(out_m, str(out / f"{name}.bvh"))
        save_bvh(src_m, str(out / f"{name}_src.bvh"))
        print("PAIR", name, n, "frames", flush=True)


if __name__ == "__main__":
    main()
