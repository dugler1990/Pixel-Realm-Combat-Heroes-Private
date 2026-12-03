"""On the pod, run from Kinematic Refinement's src/: its mesh stage (geo model, which holds the kinematic prior) on our
pairs, as their geo_save_bvh does, with a target that has a skeleton and a mesh but no motion. KINREF_PAIRS =
"@<file>", one "src.bvh,tgt.bvh,name,src_mesh.npz,tgt_mesh.npz" per line (BVHs: rigging/sources/kinref.write_bvh; meshes: kinref_mesh.py).
Whole clip at once; out of GPU memory -> halved until it fits, pieces stitched with their stitch_motion_segments.
No inference_mode: the geo model takes Jacobians with autograd (README).

    python run_kinref_geo.py <out dir>
"""
import gc
import os
import sys
from pathlib import Path

import numpy as np
import torch

from conversions.motion_to_graph import motion_2_states, skel_2_state
from fairmotion.data import bvh
from fairmotion.data.bvh import save as save_bvh
from kinref.geo_dataset import SkelData, npz_2_data, npz_2_mesh_data
from kinref.geo_save_bvh import prepare_model_test, retarget, stitch_motion_segments
from kinref.skel_pose_mesh_graph import SkelPoseMeshBatch, SkelPoseMeshGraph
from utils.motion_utils import motion_normalize_h2s




def load(path):
    return motion_normalize_h2s(bvh.load(path, ignore_root_skel=True, ee_as_joint=True), False)[0]


def mesh(path, name):
    d = np.load(path)
    return npz_2_mesh_data(d["vp"], d["vn"], d["skin_w"], d["bind_xform_inv"], d["vidx_part"], d["face"], name)


def main():
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    model, cfg, ms_dict = prepare_model_test("geo", "cuda:0")
    dev = next(model.parameters()).device
    lines = [l.strip() for l in open(os.environ["KINREF_PAIRS"][1:], encoding="utf-8") if l.strip()]
    cache, failed = {}, 0
    for line in lines:
        src, tgt, name, src_mesh, tgt_mesh = line.split(",")
        try:
            run_one(model, cfg, ms_dict, dev, src, tgt, name, src_mesh, tgt_mesh, out, cache)
        except Exception as e:                                       # noqa: BLE001 - one bad clip must not stop the batch
            failed += 1
            print("FAILED", name, type(e).__name__, str(e)[:300], flush=True)
        gc.collect()
        torch.cuda.empty_cache()
    print("DONE", len(lines) - failed, "failed", failed, flush=True)


def run_one(model, cfg, ms_dict, dev, src, tgt, name, src_mesh, tgt_mesh, out, cache):
    sm = load(src)
    (lo, go, qb, edges), (q, p, r, pv, qv, pprev, c) = motion_2_states(sm)
    sk, poses = npz_2_data(lo, go, qb, edges, q, p, qv, pv, pprev, c, r)
    if tgt not in cache:
        tlo, tgo, tqb, tedges = skel_2_state(load(tgt).skel)
        cache[tgt] = (SkelData(torch.tensor(tlo), torch.tensor(tgo), torch.tensor(tqb, dtype=torch.bool),
                               torch.tensor(tedges[:, :2], dtype=torch.long).transpose(1, 0),
                               torch.tensor(tedges[:, 2:], dtype=torch.long)), mesh(tgt_mesh, "tgt"))
    if src_mesh not in cache:
        cache[src_mesh] = mesh(src_mesh, "src")
    tsk, tmesh = cache[tgt]
    smesh = cache[src_mesh]

    def go_(a, b):
        sb = SkelPoseMeshBatch.from_data_list([SkelPoseMeshGraph(sk, x, smesh) for x in poses[a:b]]).to(device=dev)
        tb = SkelPoseMeshBatch.from_data_list([SkelPoseMeshGraph(tsk, None, tmesh)] * (b - a)).to(device=dev)
        return retarget(model, sb, tb, ms_dict, out_rep_cfg=cfg["representation"]["out"], consq_n=b - a)

    def span(a, b):                                                 # out of memory: halve, down to one frame (as theirs)
        try:
            return [go_(a, b)]
        except RuntimeError as e:
            if "out of memory" not in str(e).lower() or b - a == 1:
                raise
        # retry outside the handler: inside it the error's traceback keeps the failed attempt's tensors on the GPU
        gc.collect()
        torch.cuda.empty_cache()
        m = (a + b) // 2
        return span(a, m) + span(m, b)

    n = len(poses)
    parts = span(0, n)
    if len(parts) == 1:
        src_m, _t, out_m = parts[0]
    else:
        src_m, out_m = stitch_motion_segments([x[0] for x in parts]), stitch_motion_segments([x[2] for x in parts])
    how = "whole" if len(parts) == 1 else f"{len(parts)} pieces, smallest {min(len(x[2].poses) for x in parts)} frames"
    save_bvh(out_m, str(out / f"{name}.bvh"))
    save_bvh(src_m, str(out / f"{name}_src.bvh"))
    print("PAIR", name, n, "frames", how, flush=True)


if __name__ == "__main__":
    main()
