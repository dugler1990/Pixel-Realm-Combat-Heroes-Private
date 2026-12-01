"""PLAN_meshret.md step 5 / NOTES_retarget_options.md option 8: a learned retarget's result back onto the character's
own rig, as page snapshots. Trial, not in the library. Under the Boss .venv-bpy python, ANIM_DATA_ROOT set:

    one clip:  python -m tools.boss_sprite_pipeline.meshret_try.back --character barb --clip walk_v1_00
                 --result <0.npz | kinref .bvh> --target <barb.npz> [--source <soma.npz>] [--names <input target .bvh>]
                 --work <dir> --snapshot <name> [--full]
    many:      ... --clips <file: one "clip,result" per line> instead of --clip / --result

Results:
- MeshRet npz (run_ours.py): their collate undone (root turn G0 = the source's frame-0 root, translation G0 r + t0,
  checked against the source's own path); world turns G = G_parent L; hips path = the source's x target / source hip
  height (T-poses of the two npz). Needs --source.
- Kinematic Refinement BVH (run_kinref.py): its joints are at identity in the T-pose, so a joint's world rotation is
  its turn from the T-pose; joints named joint_<id> in the input's order (--names: mapped by order, offsets checked);
  hips path its own, scaled to the target by thigh + shin length (1.0 when it kept the target's size).
Then each role bone's world rotation = G (Blender axes) x its own T-pose rotation (to_meshret.t_pose); keyed as a bake
keys (read_write.write_action); one blend, split with read_write.export_split; each clip to
characters/<id>/snapshots/<name>/<clip>/<clip>.glb + bake/run.json (an existing one is left, said).
Check (printed, every 10th frame, mesh hidden): role bones' heads, hips-relative, after keying vs their FK.
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

import numpy as np

from .to_meshret import NAMES, PARENTS, ROLE_JOINT, TO_THEIRS, t_pose

C = TO_THEIRS / 100.0                                              # the turn alone; theirs = C (100 x Blender) for points


def opt(args, k, default=None):
    return args[args.index(k) + 1] if k in args else default


def from_bvh(path, names, cors_t):
    """(G per joint (n, 3, 3), hips path (n, 3) cm theirs, scale) from a Kinematic Refinement BVH."""
    from ..rigging.sources import bvh
    bv = bvh.read(open(path, encoding="utf-8").read())
    if names:
        ref = bvh.read(open(names, encoding="utf-8").read())
        assert len(ref.names) == len(bv.names), (len(ref.names), len(bv.names))
        worst = max(float(np.abs(bv.offset[x] - ref.offset[y]).max()) for x, y in zip(bv.names[1:], ref.names[1:]))
        assert worst < 1e-3, f"offsets differ from the input skeleton by {worst}"
        m = dict(zip(bv.names, ref.names))
        bv.names = [m[x] for x in bv.names]
        bv.parent = {m[x]: (m[p] if p else None) for x, p in bv.parent.items()}
        bv.offset = {m[x]: v for x, v in bv.offset.items()}
        bv.channels = [(m[x], ch) for x, ch in bv.channels]
    R, P = bvh.world(bv)
    G = [None] * len(NAMES)
    for k in range(len(NAMES)):
        G[k] = R[NAMES[k]] if NAMES[k] in R else G[PARENTS[k]]
    tgt_leg = (np.linalg.norm(cors_t[NAMES.index("LeftLeg")] - cors_t[NAMES.index("LeftUpLeg")])
               + np.linalg.norm(cors_t[NAMES.index("LeftFoot")] - cors_t[NAMES.index("LeftLeg")]))
    s = tgt_leg / (np.linalg.norm(bv.offset["LeftLeg"]) + np.linalg.norm(bv.offset["LeftFoot"]))
    return G, P["Hips"] * s, float(s), float("nan")


def from_meshret(path, clip, cors_t, src_z):
    res = np.load(path)
    L = res["x_hat"].astype(float)
    G0 = src_z[f"motion_poses__{clip}"][0, 0].astype(float)
    t0 = src_z[f"motion_translations__{clip}"][0, 0].astype(float)
    t = np.einsum("ij,nj->ni", G0, res["root_translation"][:, 0].astype(float)) + t0
    path_err = float(np.abs(t - src_z[f"motion_translations__{clip}"][:len(L), 0]).max())
    L[:, 0] = np.einsum("ij,njk->nik", G0, L[:, 0])
    G = [None] * len(NAMES)
    for k in range(len(NAMES)):
        G[k] = L[:, k] if PARENTS[k] < 0 else np.einsum("nij,njk->nik", G[PARENTS[k]], L[:, k])
    s = cors_t[0, 1] / src_z["vgrp_cors"].astype(float)[0, 1]
    return G, s * t, float(s), path_err


def main(argv):
    import bpy
    from mathutils import Matrix
    from ..rigging.blender import read_write
    from ..rigging.blocks import paths
    from ..rigging.blocks.vectors import mat_to_quat
    from ..rigging.map import character as Ch
    from ..rigging.rig import version as V

    a = list(argv)
    cid, name, work = opt(a, "--character"), opt(a, "--snapshot"), Path(opt(a, "--work"))
    if "--clips" in a:
        jobs = [l.strip().split(",", 1) for l in open(opt(a, "--clips"), encoding="utf-8") if l.strip()]
    else:
        jobs = [(opt(a, "--clip"), opt(a, "--result"))]
    tgt_z = np.load(opt(a, "--target"))
    src_z = np.load(opt(a, "--source")) if "--source" in a else None
    cors_t = tgt_z["vgrp_cors"].astype(float)
    snap = paths.character_dir(cid) / "snapshots" / name
    jobs = [(c, r) for c, r in jobs if not (snap / c / f"{c}.glb").is_file() or print("HAVE", c, flush=True)]
    if not jobs:
        return

    rec = V.load(cid, int(Ch.Character.load(cid).rig))
    roles = rec["roles"]
    arm, mesh, rig = read_write.load_target(rec["glb_path"])
    assert np.allclose(rig["tw"], np.eye(4)), "armature not at the origin"
    t_pose(arm, roles, "--full" in a)                                # as the target npz was made
    tp = {b: np.array(arm.pose.bones[b].matrix) for b in roles.values()}
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    mesh.hide_viewport = True                                       # checks step frames: no mesh deform
    bpy.context.view_layer.update()
    bone_joint = {b: NAMES.index(ROLE_JOINT[r]) for r, b in roles.items() if r in ROLE_JOINT}
    pelvis = roles["pelvis"]
    floor = tp[pelvis][:3, 3] - C.T @ cors_t[0] / 100.0
    rest = rig["rest_arm"]
    done, scales = [], {}

    for clip, result in jobs:
        try:
            if result.lower().endswith(".bvh"):
                G, t, s, path_err = from_bvh(result, opt(a, "--names"), cors_t)
            else:
                G, t, s, path_err = from_meshret(result, clip, cors_t, src_z)
        except Exception as e:                                       # noqa: BLE001 - one bad clip must not stop the batch
            print("FAILED", clip, type(e).__name__, str(e)[:200], flush=True)
            continue
        skip = int(opt(a, "--skip", 0))                              # R2ET keeps the input's T-pose as frame 0
        G, t = [g[skip:] for g in G], t[skip:]
        n = len(t)
        W = {b: np.einsum("ij,njk,kl,lm->nim", C.T, G[k], C, tp[b][:3, :3]) for b, k in bone_joint.items()}
        hips = np.einsum("ij,nj->ni", C.T, t) / 100.0 + floor
        rot, loc = {}, {}
        for b in bone_joint:
            p = rig["parent"][b]
            if p is None:
                basis = np.einsum("ji,njk->nik", rest[b][:3, :3], W[b])
                loc[b] = np.einsum("ji,nj->ni", rest[b][:3, :3], hips - rest[b][:3, 3])
            else:
                rel = np.linalg.inv(rest[p]) @ rest[b]
                basis = np.einsum("ji,nkj,nkl->nil", rel[:3, :3], W[p], W[b])
            qs = []
            for m in basis:
                q = mat_to_quat(m)
                if qs and float(np.dot(qs[-1], q)) < 0:
                    q = -q
                qs.append(q)
            rot[b] = np.array(qs)
        frames = list(range(1, n + 1))
        read_write.write_action(arm, clip, frames, rot, loc, {})

        arm.animation_data.action = bpy.data.actions[clip]
        worst = 0.0
        for f in frames[::10]:
            bpy.context.scene.frame_set(f)
            bpy.context.view_layer.update()
            pos = np.zeros((len(NAMES), 3))
            for k in range(len(NAMES)):
                if PARENTS[k] >= 0:
                    pos[k] = pos[PARENTS[k]] + G[PARENTS[k]][f - 1] @ (cors_t[k] - cors_t[PARENTS[k]])
            h0 = np.array(arm.pose.bones[pelvis].head)
            for b, k in bone_joint.items():
                worst = max(worst, float(np.linalg.norm((np.array(arm.pose.bones[b].head) - h0) - C.T @ pos[k] / 100.0)))
        arm.animation_data.action = None
        print("CLIP", clip, n, "frames; heads vs FK worst mm", round(worst * 1000, 2), "; path vs source cm",
              round(path_err, 4), "; hip scale", round(s, 4), flush=True)
        done.append(clip)
        scales[clip] = s

    if not done:
        return
    work.mkdir(parents=True, exist_ok=True)
    mesh.hide_viewport = False
    blend = str(work / f"{cid}_{name}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    read_write.export_split(blend, str(work / "split"), clips_only=False)
    kind = "kinref" if jobs[0][1].lower().endswith(".bvh") else "meshret"
    for clip in done:
        d = snap / clip
        (d / "bake").mkdir(parents=True, exist_ok=True)
        shutil.copy(work / "split" / "clips" / f"{clip}.glb", d / f"{clip}.glb")
        (d / "bake" / "run.json").write_text(json.dumps({
            "when": time.strftime("%Y-%m-%d %H:%M"),
            "note": ("Kinematic Refinement (TOG 2026) kin stage, NOTES_retarget_options.md option 8" if kind == "kinref"
                     else "MeshRet (NeurIPS 2024) released model, PLAN_meshret.md step 5")
                    + "; hips path x %.4f" % scales[clip],
            "template": kind, "rig_version": int(rec["version"])}, indent=1), encoding="utf-8")
    print("SNAPSHOT", snap, len(done), "clips", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
