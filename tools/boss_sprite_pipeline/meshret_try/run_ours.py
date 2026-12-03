"""On the pod, copied into MeshRet's run/: their demo (run/demo.py main) on our pairs, without the videos.
MESHRET_KEYS = "src,motion id,tgt;..." (start frame 0); MESHRET_STRIDE (see sliding). Per pair writes, like the demo, <i>.bvh (retarget), <i>_src.bvh,
<i>_copy.bvh (source rotations on the target), and <i>.npz: x_hat and x as rotation matrices (T, 65, 3, 3, local, the
first frame's root turned to identity as their collate does), root_translation (T, 1, 3, relative to frame 0, in that
turned frame), meta. Arguments as run.demo's (config, ckpt_path, output_dir, data.*, num_samples).
"""
import os
from copy import deepcopy
from pathlib import Path

import numpy as np
import torch

from data_loaders.mret import MRetDataModule, all_pose_to_body_pose, all_static_to_body_static, body_pose_to_all_pose
from model.retnet import RetNet
from run.demo import GenCLI, export_bvh
from utils.body_armatures import MixamoBodyArmature
from utils.rotation_conversions import matrix_to_rotation_6d, rotation_6d_to_matrix


WIN = 30                                                            # their training length (config seq_len)
STRIDE = int(os.environ.get("MESHRET_STRIDE", WIN))                 # WIN: their demo's pieces; less: sliding


def demo_pieces(model, x_body, y_body, seq_len):
    """Their demo: back-to-back pieces, blended 3 frames at each seam."""
    n = seq_len // WIN
    x_hat = torch.cat([model(x_body[:, i * WIN:i * WIN + WIN], y_body) for i in range(n)], dim=1)
    for i in range(1, n):
        for k in range(3):
            m1 = x_hat[:, i * WIN - k:i * WIN - k + 2].mean(dim=1)
            m2 = x_hat[:, i * WIN + k:i * WIN + k + 2].mean(dim=1)
            x_hat[:, i * WIN - k] = m1
            x_hat[:, i * WIN + k + 1] = m2
    return x_hat


def sliding(model, x_body, y_body):
    """A WIN-frame piece starting every STRIDE frames (and one ending on the last frame). Each piece is turned so its
    first root is identity, as in training (their collate does it for the clip's frame 0 only; the demo's later pieces
    keep their turn), its output turned back; every frame's rotations averaged over the pieces covering it (6D mean, made
    a rotation again)."""
    T = x_body.shape[1]
    starts = list(range(0, T - WIN + 1, STRIDE))
    if starts[-1] != T - WIN:
        starts.append(T - WIN)
    acc = torch.zeros(x_body.shape[0], T, x_body.shape[2], 3, 3, device=x_body.device)
    cnt = torch.zeros(T, device=x_body.device)
    for st in starts:
        m = rotation_6d_to_matrix(x_body[:, st:st + WIN]).clone()
        r0 = m[:, :1, 0].clone()                                    # (B, 1, 3, 3)
        m[:, :, 0] = r0.transpose(-1, -2) @ m[:, :, 0]
        o = rotation_6d_to_matrix(model(matrix_to_rotation_6d(m), y_body)).clone()
        o[:, :, 0] = r0 @ o[:, :, 0]
        acc[:, st:st + WIN] += o
        cnt[st:st + WIN] += 1
    mean = acc / cnt.view(1, T, 1, 1, 1)
    return matrix_to_rotation_6d(mean)                              # 6D keeps the first two columns; re-made on use


def main():
    keys = [tuple(k.split(",")) for k in os.environ["MESHRET_KEYS"].split(";")]
    cli = GenCLI(RetNet, MRetDataModule, run=False)
    cli.model = RetNet.load_from_checkpoint(cli.config.ckpt_path, map_location=cli.model.device)
    cli.model.freeze()
    cli.datamodule.setup("test")
    dl = cli.datamodule.test_dataloader()
    dl.dataset.data_keys = [(s, m, t, 0) for s, m, t in keys]
    out = Path(cli.config.output_dir); out.mkdir(parents=True, exist_ok=True)
    joint_names = ["mixamorig:" + j for j in MixamoBodyArmature._standard_joint_names]
    for b, batch in enumerate(dl):
        with torch.inference_mode():
            x, y = batch["x"], batch["y"]
            x_body = all_pose_to_body_pose(x)
            y_body = deepcopy(y)
            y_body["src_static"] = all_static_to_body_static(y_body["src_static"])
            y_body["tgt_static"] = all_static_to_body_static(y_body["tgt_static"])
            if STRIDE >= WIN:
                x_hat = demo_pieces(cli.model, x_body, y_body, cli.config.data.seq_len)
            else:
                x_hat = sliding(cli.model, x_body, y_body)
            x_hat = body_pose_to_all_pose(x, x_hat)
        tgt, src = y["tgt_static"], y["src_static"]
        parents, rt = tgt["parents"], batch["root_translation"]
        for c in range(x.shape[0]):
            i = b * x.shape[0] + c
            export_bvh(joint_names, x_hat[c], tgt["joint_locations"][c], rt[c], parents, out / f"{i}.bvh")
            export_bvh(joint_names, x[c], src["joint_locations"][c], rt[c], parents, out / f"{i}_src.bvh")
            export_bvh(joint_names, x[c], tgt["joint_locations"][c], rt[c], parents, out / f"{i}_copy.bvh")
            np.savez(out / f"{i}.npz", x_hat=rotation_6d_to_matrix(x_hat[c]).cpu().numpy(),
                     x=rotation_6d_to_matrix(x[c]).cpu().numpy(), root_translation=rt[c].cpu().numpy(),
                     meta=np.array(batch["meta"][c], dtype=object).astype(str))
            print("PAIR", i, batch["meta"][c], flush=True)


if __name__ == "__main__":
    main()
