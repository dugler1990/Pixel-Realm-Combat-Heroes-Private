# Plan: try MeshRet on barb (2026-11-29)

Question: does MeshRet's released model map a Kimodo clip onto barb better than `human_ik` (the 2026-11-15 recipe) and
`human` (today)? One clip first: `walk_v1_00`. Options and papers: NOTES_retarget_options.md.
Not in the library until it wins. Status: done 2026-11-29, dropped (his grade; NOTES_retarget_options.md, Tried and dropped).

## What MeshRet needs (README, read 2026-11-29)

- Paper: Ye et al., "Skinned Motion Retargeting with Dense Geometric Interaction Perception", NeurIPS 2024. MIT.
- Weights: Google Drive, unzip to `artifact/mixamo_all_ret/`; demo checkpoint
  `lightning_logs/version_0/checkpoints/epoch=36-step=182743.ckpt`.
- Env: Python 3.10, PyTorch 2.2.0, CUDA 12.1, PyTorch3D (wheel py310_cu121_pyt210), Blender >= 2.82.
- Own characters: per character a folder with a T-pose FBX with its mesh, plus motion FBX files. "Each character shares
  the same skeleton structure as the Mixamo characters." Preprocess: `python -m run.preprocess_fbx --input_dir <fbx>
  --output_dir artifact/costumized_data/`, then `python -m run.motion2points --data_dir artifact/costumized_data/`.
- Demo: `python -m run.demo --config .../config.yaml --ckpt_path .../epoch=36-step=182743.ckpt --output_dir retarget_demo/
  --data.seq_len 60` (full line in the README).
- Not stated: GPU memory, run time, CPU inference, output format, behaviour off the Mixamo skeleton.

## The gap

| | MeshRet wants | we have |
|---|---|---|
| source | a Mixamo-skeleton character with its mesh, the motion as FBX | the Kimodo stick: SOMA BVH, no mesh on it (SOMA skin in `rigging/sources/soma_skin/`) |
| target | barb on the Mixamo skeleton, T-pose FBX with mesh | barb on UniRig bones (`bone_0`...), glb, rest not a T-pose |

## Steps (each ends on a check; stop and report when one fails)

0. Pod (RunPod, `gpu_box/`): Linux, one GPU, the env above, clone, weights, their preprocessed data. Run their demo
   unchanged. Check: it writes a result that plays in Blender. Cost: pod hours only.
1. Mixamo skeleton: read the bone names and hierarchy from one of their T-pose FBX. Check: list written here.
2. Barb as a Mixamo character: in Blender, an armature with Mixamo names at barb's joints (map by our roles: pelvis,
   spine, chest, neck, head, clavicle, upper_arm, forearm, hand, thigh, shin, foot; bones Mixamo has and he lacks placed
   between his), his weights moved onto it by that map, posed to T-pose, exported FBX with mesh. Check: the FBX loads in
   their preprocess; his mesh deforms the same as ours on one pose (by eye + vertex distance).
3. The source as a Mixamo character: the SOMA skin with a Mixamo-named armature at SOMA's joints, `walk_v1_00` on it by
   rotation copy (same body, so no proportion problem), FBX. Check: its joints match the BVH's every frame (distance).
4. Retarget `walk_v1_00` source -> barb with their demo. Seq length 60, the clip is 90 frames: see how it handles longer
   (to find out). Check: a result.
5. Back to our page: the result onto barb's own rig (bone map of step 2, reversed), split to a clip glb, kept as a
   snapshot `meshret` so "compare with" plays it beside `human_ik` and `human`.
6. Numbers, the same as for ours (map/checks on the result's joints): upper-arm turn (stick 68°, `human` 88°), leg angle
   from the hips, foot slide (stick 1.14 / 0.48), ankle gap in hip widths (stick 3.43), skin crossings. Table here.
7. His grade by eye, side by side. Decision: adopt (then plan how it enters the library), or drop (Tried and dropped).

## Risks (say before starting)

- Trained on Mixamo characters: barb's build may be outside what it learned.
- Steps 2-3 are retargeting jobs of their own (skeleton swap); errors there would look like MeshRet's.
- Fingers: Kimodo moves none (0.0° in 18 clips); Mixamo has finger bones; left at rest.
- Time: 1-2 days, mostly steps 2-3; not half a day.

## Log

- 2026-11-29 step 0 scripts: `gpu_box/meshret_go.sh "<ssh line>"` (here) runs `gpu_box/meshret_pod.sh` (pod), syncs
  `/workspace/out` to `<Boss>/generated/pod_sync/<date>_meshret/`. torch 2.2.1 + PyTorch3D `py310_cu121_pyt221`
  wheel: the README's wheel index `pyt210` is for torch 2.1.0; `pyt220` does not exist (403, checked).
- 2026-11-29 step 0 done. Pod: RTX A5000 24 GB, Ubuntu 24.04. Install ~2 min, downloads ~2 min (model 246 MB, data
  6.7 GB), data unpack ~8 min (8.3 GB). Demo: 118 s, 213 MiB GPU peak, 10 samples x (`_src`, retarget, `_copy`) BVH,
  60 frames, in `<Boss>/generated/pod_sync/20261129_meshret/out/retarget_demo/` (run 4's copy: `run4_retarget_demo/`).
  Check: sample_0 all three import in Blender (Boss .venv-bpy, `import_anim.bvh`): 65 bones, frames 1-60. Their mesh
  videos not made: pyvista needs a display (xvfb), skipped. Kept here: `ref/config.yaml`, `ref/Aj.npz`, `ref/XBot.npz`.
  Data: 27 files in `mixamo_all` (per character `.npz` + `_motion.pkl`), `split.json` uc = Ortiz, Kaya, XBot, Amy.
- 2026-11-29 step 1 done: the Mixamo skeleton = 65 bones, root `mixamorig:Hips`; Spine, Spine1, Spine2, Neck, Head,
  HeadTop_End; per side Shoulder, Arm, ForeArm, Hand, 5 fingers x 4 (Thumb/Index/Middle/Ring/Pinky 1-4); UpLeg, Leg,
  Foot, ToeBase, Toe_End (from the demo BVH).
- 2026-11-29 their format, read in their code: preprocess_fbx only turns the FBX into `<name>_motion.pkl` (verts, faces,
  vgrp_label 65, vgrp_cors, vgrp_parents, lbs_weights, motion_poses {id: (T,65,3,3) local, from T-pose},
  motion_translations {id: (T,1,3)}); motion2points adds sensor_data. Units cm, y up, facing +z, left +x, ground y 0,
  rest = T-pose. Network: body only (njoints 25: no fingers). Body height = HeadTop_End.y - LeftToeBase.y; joints and
  sensors are divided by it; their thresholds are relative (limb radius, weights). Demo: data_keys (src, motion id, tgt,
  start frame), 30-frame pieces blended; it gives the target the SOURCE's root translation unchanged (no scaling).
  So step 2 writes the pkl contents directly, no FBX: `meshret_try/to_meshret.py` (bpy), `meshret_try/npz_to_pkl.py`
  (pod, their numpy).
- 2026-11-29 step 2 done: `ours/barb.npz`. Rig v1 roles -> joints (pelvis Hips; spine, spine2, chest Spine/1/2; ankle
  Foot; foot ToeBase). T-pose: upper arm, forearm, hand along +-x; thigh, shin down; others keep rest angles.
  HeadTop_End: head x,y, top of head-weighted verts (bone ends at 0.373, mesh at 0.5). Toe_End: foot-weighted verts'
  front at ToeBase height (the foot bone's tail is 7.5 cm under the sole). Welded (glb splits at UV seams: 103k verts
  after a first decimate), decimated 712,855 -> 21,933 verts (aim 25k, XBot 24,754). Unweighted verts 0.
  Checks: picture beside XBot (`ours/barb_vs_xbot.png`): T-pose, facing +z, feet forward. Joints with < 20 verts
  (weight > 0.1): HeadTop_End, Toe_Ends, the same as XBot. Ratios to body height, barb / XBot: span 0.782 / 0.784, hip
  width 0.133 / 0.090, leg 0.444 / 0.488. Not checked: the FBX route (none); deforming by their LBS vs Blender (weights
  folded as their extract_mesh_data does; checked at step 5 on the result).
  Fixed 2026-11-29: bones below a hand (barb bone_10-12) kept their rest angle in the world, so pointed down from a
  level hand; now they follow the hand. Rebuilt: same 21,933 verts.
- 2026-11-29 step 3 done: `ours/soma.npz` (`meshret_try/source.py`, numpy, no Blender). SOMA skin (18,056 verts, bind
  = A-pose) to T-pose by the same rules; Kimodo axes are already theirs (y up, +z forward, left +x); m -> cm. Neck2,
  jaw, eyes, fingers fold into Neck / Head / Hand. Motion `walk_v1_00`, 90 frames: G = R O^T bind^T D^T per joint,
  stored local, root = clip Hips (cm). Check: their FK on the stored motion vs the clip's joints, all 90 frames: worst
  Head 0.194 cm (Neck2 not in their skeleton), every other joint 0.0 cm. Picture `ours/three_tposes.png` (soma, barb,
  XBot): all T-pose, +z forward. Ratios to height, soma / barb / XBot: span 0.823 / 0.782 / 0.784, hip width 0.115 /
  0.133 / 0.090, leg 0.489 / 0.444 / 0.488.
- 2026-11-29 step 4 done. `MODE=ours KEYS="soma,walk_v1_00,barb" SEQ=90 OURS=<Boss>/generated/pod_sync/20261129_meshret/ours
  bash gpu_box/meshret_go.sh "<ssh line>"`: model only (no 6.7 GB data), npz_to_pkl, their motion2points on both, then
  `meshret_try/run_ours.py` (their demo's code, our pair, no videos). New pod: install + run ~10 min; the model run 18 s.
  Out: `<Boss>/generated/pod_sync/20261129_meshret_ours/out/ours/` 0.bvh (retarget), 0_src.bvh, 0_copy.bvh, 0.npz
  (x_hat, x: (90, 65, 3, 3) local; root_translation relative to frame 0, in the first frame's turned root). Seq 90 =
  3 pieces of 30, blended at the seams by their code.
  How far MeshRet moved from a plain rotation copy (angle between x_hat and x per joint, 90 frames, mean / max deg):
  forearms L 28.4 / 45.3, R 25.5 / 35.4; hands 21-23 / 31-39; neck 17.1, head 14.5; clavicles 15-16; upper arms 10-14;
  thighs ~10; feet ~10; shins 6-7; spine 3-5; hips 0.2. Not yet looked at.
- 2026-11-29 step 5 done: `meshret_try/back.py` (bpy) -> snapshot `characters/barb/snapshots/meshret/walk_v1_00/`
  (`walk_v1_00.glb` + `bake/run.json`, template "meshret"). Their collate undone (root turn of the source's frame 0);
  each role bone's world rotation = G (Blender axes) x its own T-pose rotation (to_meshret.t_pose); hips path = the
  source's x target / source hip height (T-poses: 55.7 / 101.5 = 0.5484, measured); keyed as a bake keys
  (read_write.write_action), split with read_write.export_split. Work files: `<Boss>/generated/pod_sync/
  20261129_meshret_ours/back/`. Checks: path rebuilt vs the source's own 0.0003 cm; every role bone's head after keying
  (Blender, hips-relative) vs their FK on barb's skeleton, 90 frames: 0.0 mm. Page: anim_web.snapshot_report lists
  `meshret` beside `before`, `pre_refactor`; clip animates 29 nodes, all in view/v1/base.glb (as pre_refactor); 90 frames.
- 2026-11-29 his look at `meshret`: "doesn't look great, might be better than other methods, with tweaks". Numbers
  (step 6) dropped by him: he grades by eye.
- 2026-11-29 two variants, one pod run (70 s, 2 pairs): `MODE=ours TAG=_slide KEYS="soma,walk_v1_00,barb;soma_full,
  walk_v1_00,barb_full" SEQ=90 STRIDE=3`. Sliding (`run_ours.py`, MESHRET_STRIDE=3): a 30-frame piece every 3 frames
  (+ one ending on the last), each turned so its first root is identity as in training (their demo's later pieces keep
  their turn: out of training), averaged per frame. Full T-pose (`--full` on to_meshret / source / back): also spine,
  neck, head straight up and clavicles level (source check: head 0.332 cm worst). Snapshots `meshret_slide`,
  `meshret_slide_full`; back.py checks as before (path 0.0003 cm, heads 0.0 mm).

## Known errors (step 0)

| Symptom | Cause | Fix |
|---|---|---|
| `unzip`: End-of-central-directory not found | the Drive files are tar.bz2 named .zip | `tar -xjf` |
| `/usr/bin/time: No such file` | not in the RunPod image | `$SECONDS` |
| `No module named 'pkg_resources'` | uv venv has no setuptools; pytorch_lightning 2.2.1 imports it | `setuptools<70` |
| `No module named 'pyvista'` from `run.play_mesh` | demo.py Popens plain `python` | venv bin first in PATH |
| pyvista: needs `libgl1-mesa-glx xvfb` | no display on the pod | not fixed (videos skipped) |

## Tried and dropped

- 2026-11-29 dropped after his grade of the walk (meshret, meshret_slide, meshret_slide_full): not better than our best;
  fine-tuning dropped. Details: NOTES_retarget_options.md, Tried and dropped. Its tools (to_meshret, source, back, to_bvh)
  carried over to Kinematic Refinement (option 8).
