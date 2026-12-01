"""On the pod, run from the R2ET repo root with its python: its inference_bvh (inference + main), our pairs, no yaml
(its `yaml.load(f)` without a Loader fails on PyYAML 6, its own pin). Config as its config/inference_bvh_cfg.yaml.

    python r2et_run.py <in dir from r2et_prep.py> <out dir>

Per pair writes <out>/<char>/src_to_<char>_<clip>.bvh (its naming: <inp folder>_to_<tgt folder>_<file>).
"""
import argparse
import sys
import traceback
from pathlib import Path

sys.path.insert(0, "outside-code")
sys.argv = sys.argv[:1] + sys.argv[1:]
import inference_bvh as I                                           # noqa: E402

CFG = {"phase": "test", "num_joint": 22, "weights": "./pretrain/shape_aware.pt", "device": [0], "k": 0.8,
       "ret_model_args": {"num_joint": 22, "token_channels": 64, "hidden_channels_p": 256, "embed_channels_p": 128,
                          "kp": 1.0}}


def main(inp, out):
    inp, out = Path(inp), Path(out)
    arg = argparse.Namespace(**CFG, save_path="", load_inp_data={})
    model = I.getmodel(arg.weights, arg)
    import numpy as np
    parents = np.array([-1, 0, 1, 2, 3, 4, 0, 6, 7, 8, 0, 10, 11, 12, 3, 14, 15, 16, 3, 18, 19, 20])   # its main()
    failed = 0
    lines = [l.strip().split(",") for l in open(inp / "pairs.txt", encoding="utf-8") if l.strip()]
    for clip, char in lines:
        arg.save_path = str(out / char)
        arg.load_inp_data = {"inp_shape_path": str(inp / "shape" / "src.npz"),
                             "tgt_shape_path": str(inp / "shape" / f"{char}.npz"),
                             "stats_path": "./datasets/mixamo/stats",
                             "inp_bvh_path": str(inp / "src" / f"{clip}.bvh"),
                             "tgt_bvh_path": str(inp / char / f"{clip}.bvh")}
        try:
            I.inference(model, parents, arg)
            print("PAIR", char, clip, flush=True)
        except Exception as e:                                       # noqa: BLE001 - one bad pair must not stop the rest
            failed += 1
            print("FAILED", char, clip, type(e).__name__, str(e)[:300], flush=True)
            traceback.print_exc(limit=3)
    print("DONE", len(lines) - failed, "failed", failed, flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
