# Retarget options: other methods and papers (2026-11-29)

Why: `copy` + `proportion` + `anchor` adds one rule per relationship; each new body shows a new gap (2026-11-28: barb's
arms swing 88° where the stick's swing 68°, because the shoulder correction stretches the arm's own swing). Wanted: one
general method that keeps every joint's relation to the others. Baseline to beat: the 2026-11-15 IK recipe (`human_ik`)
and `human`, on his clips, by his eye, plus the numbers (arm turn, leg angle, foot slide, gaps, crossings).
Searched the notes 2026-11-29: none of these tried before.

## Options, in the order to try

| # | Option | What | Code | Fit for us |
|---|---|---|---|---|
| 1 | MeshRet (NeurIPS 2024) | trained; skinned characters; keeps contacts, no limbs through the body | [abcyzj/MeshRet](https://github.com/abcyzj/MeshRet), MIT, weights released | closest fit; both characters must be on the Mixamo skeleton (PLAN_meshret.md) |
| 2 | NVIDIA soma-retargeter | reads SOMA BVH (Kimodo's own), scales joints, IK per frame; Newton + Warp, GPU | [NVIDIA/soma-retargeter](https://github.com/NVIDIA/soma-retargeter) | robots only; scale + IK, the kind we have |
| 3 | GMR (ICRA 2026) | general retargeting, real time on CPU | [YanjieZe/GMR](https://github.com/YanjieZe/GMR) | robots only; scale + IK |
| 4 | retarget-toolbox | gradient descent, sliders | [0aqz0/retarget-toolbox](https://github.com/0aqz0/retarget-toolbox) | robots only |
| 5 | Interaction mesh (2010) | keep every joint's place among its neighbours, solve his joints under his bone lengths | none found; build: scipy Delaunay + least squares | library step `relate`, replaces proportion + anchor; if 1 fails |
| 6 | OmniRetarget (2025) | interaction mesh for humanoid robots | code status unknown | method reference for 5 |
| 7 | Spacetime (1998) | motion as close to the original as it can be, under constraints (foot contacts) | none | simplest classic |
| - | now: `human` | copy, proportion, anchor, keep-out | in the library | graded wins on icewiz; the 88° fault |
| - | baseline: `human_ik` | the 2026-11-15 recipe | in the library | the one to beat |

## Papers

1. Gleicher, "Retargetting Motion to New Characters", SIGGRAPH 1998.
2. Ho, Komura, Tai, "Spatial Relationship Preserving Character Motion Adaptation", SIGGRAPH 2010 (interaction mesh).
3. Aberman et al., "Skeleton-Aware Networks for Deep Motion Retargeting", SIGGRAPH 2020.
4. Villegas et al., "Contact-Aware Retargeting of Skinned Motion", ICCV 2021.
5. Ye, Liu, Jia, Sun, Shou, "Skinned Motion Retargeting with Dense Geometric Interaction Perception" (MeshRet),
   NeurIPS 2024 spotlight, [arXiv 2410.20986](https://arxiv.org/abs/2410.20986).
6. OmniRetarget, 2025, [arXiv 2509.26633](https://arxiv.org/pdf/2509.26633).
7. GMR: General Motion Retargeting, ICRA 2026 ([code](https://github.com/YanjieZe/GMR)).

Also seen, not candidates: HMC, skeleton-free retargeting ([HoeTosaki/HMC_repo](https://github.com/HoeTosaki/HMC_repo)).

## Research 2026-11-29 (web, read not run)

- MeshRet in use: no community reports. 10 GitHub issues, maintainer silent since 2024-11. #10 (2025-11): jolt every
  second from the 30-frame pieces, no fix. #5: their own preprocessing on Mixamo gives "unnatural motion". Paper: needs
  clean source contact, no foot/ground handling, trained on 9 Mixamo cartoon characters + 90 ScanRet scans.
- Kimodo -> game rigs: nobody found using a learned retargeter on Kimodo. NVIDIA's path (soma-retargeter, GMR) is robots
  only. Kimodo docs: SMPL-X output has "particularly severe retargeting artifacts"; stay on SOMA.
- Newer, code status: Kinematic Refinement (Hong et al., TOG 2026, arXiv 2609.06517,
  [repo](https://github.com/seokhyeonhong/kinematic-refinement)) code + weights, any target skeleton, admits failures on
  "highly exaggerated" bodies; STaR (ICCV 2025) partial, Mixamo only; SPACE (SIGGRAPH 2026, arXiv 2605.19355, aimed at
  exaggerated proportions) code "coming soon"; ReFM (Autodesk, arXiv 2609.32068) no code, refines a HumanIK result.
- Production: IK retargeters. Unreal IK Retargeter ops: pelvis scale, stretched chains, IK feet + floor, speed
  planting, stride warping, root scaled by height. Blender: Rokoko, Diffeomorphic retarget_bvh. Cascadeur AutoPhysics
  for foot clean-up.
- Agent's ranking for us: 1. IK retargeter base (our human_ik direction); 2. Kinematic Refinement test; 3. MeshRet low
  investment; watch SPACE, ReFM.

## Ideas list (2026-11-29, all raised so far; status)

MeshRet tweaks:
1. Sliding pieces (1 s every 0.1 s, each turned to training's start) - done, snapshot `meshret_slide`.
2. Full T-pose (spine/neck up, clavicles level) - done, snapshot `meshret_slide_full`.
3. 0.1 s pieces (3 frames) - not run; model trained on 30 frames, expected jittery.
4. IK after MeshRet: its rotations as `human_ik`'s input; feet planted, hands placed - not done.
5. Hips path: now source x hip-height ratio (0.548); other sizing - not tried.
6. Judge on a contact clip (hands on hips, clap, sword grip), not only the walk - not done.
7. Fine-tune MeshRet on our characters - dropped (learns only its rules; can't fix what looks wrong).
Other methods:
8. Kinematic Refinement (TOG 2026): code + weights, any skeleton - next, most promising.
9. R2ET (CVPR 2023): code, weights unclear - if 8 fails.
10. STaR (ICCV 2025): checkpoint, Mixamo only.
11. SPACE (SIGGRAPH 2026): made for exaggerated bodies, no code yet - watch.
12. ReFM (Autodesk): no code - watch.
13. Interaction mesh (2010), our own step: keep each joint's place among its neighbours, his bone lengths, feet on the
    floor; 1-2 days numpy/scipy.
14. OmniRetarget (2025): interaction mesh + contacts; code status not checked.
15. Spacetime / per-clip optimisation of MeshRet's own goals (distances, no going inside, close to source), no training.
16. GMR / soma-retargeter: IK retargeters for humanoid robot models; barb as a robot model file (GMR custom humanoid
    support not checked).
17. retarget-toolbox: gradient descent with sliders.
Our own pipeline:
18. Foot planting (feet locked to the floor in contact) and stride warping in `human_ik` / `human`: production IK
    retargeters have them, we only check slide.
Outside tools:
19. Unreal IK Retargeter (scriptable from Python).
20. Blender: Rokoko, Diffeomorphic retarget_bvh, Auto-Rig Pro, Kimodo Blender bridge (Superhive), Fab SOMA->UE5 asset.
21. Cascadeur AutoPhysics: foot / contact clean-up.
Dropped by him: step 6 numbers (he grades by eye); 7.
Older, from the proportion work (2026-11-28), awaiting his ok: "map this clip" saves the form first; one shared leg
setting for root and feet (or 4 knobs leg/arm width/reach); the proportion split fix; capture.py / preview.py into
STRUCTURE_rigging.md.

## Method: Kinematic Refinement on our clips (repeat these)

All local commands from `C:\Users\Douglas\Pixel-Realm-anim-suite`, Git Bash, `ANIM_DATA_ROOT=<Boss>`,
`PYTHONPATH=<anim-suite>`; `PY` = sprite_venv python, `PYB` = Boss .venv-bpy python. Scripts in `meshret_try/` (trial,
not the library). Pod: any 24 GB+ GPU; launcher `gpu_box/meshret_go.sh "<RunPod ssh line>"` with `SCRIPT=kinref_pod.sh`.
1. Source, every clip: `$PY -m ...meshret_try.source <soma_all.npz> <clip ids...>` (SOMA skin to T-pose + each clip's
   turns from it; check prints FK vs the clip, worst ~1 cm at the head from Neck2).
2. Each character: `$PYB -m ...meshret_try.to_meshret --character <id> --verts 25000 <id>.npz` (role bones -> joints,
   T-pose, decimate; never below ~20k: arms lose their vertices).
3. BVHs their loader wants (frame 0 = T-pose): `$PY -m ...meshret_try.to_bvh <npz> <out.bvh> [clip]` per clip (source)
   and per character (target, no clip). Write `pairs.txt`: `/workspace/ours_kr/src_<clip>.bvh,/workspace/ours_kr/tgt_<id>.bvh,<id>__<clip>`.
4. Skeleton stage: `SCRIPT=kinref_pod.sh MODE=ours TAG=<t> OURS=<dir with bvh + pairs.txt> PAIRS="@/workspace/ours_kr/pairs.txt"
   bash gpu_box/meshret_go.sh "<line>"` -> `<Boss>/generated/pod_sync/<date>_kinref_ours<t>/out/ours/`. ~2.6 clips/s.
5. Mesh stage (optional, limbs out of the body): targets scaled to the source's height (npz verts and joints x
   source HeadTop / target HeadTop), their BVHs from the scaled npz; `soma_mesh_src.npz` (source npz without motions);
   pairs lines `src.bvh,tgt.bvh,name,/workspace/ours_kr/m_soma.npz,/workspace/ours_kr/m_<id>.npz`; `MODE=geo` (builds
   the mesh files with kinref_mesh.py on the pod, then run_kinref_geo.py) -> `out/geo/`. ~5 s a clip on 24 GB, most
   clips in 2 halves (out of memory whole); a 48-80 GB GPU should run them whole.
6. Onto the rigs: `$PYB -m ...meshret_try.back --character <id> --clips <file: clip,result.bvh per line>
   --names <the target bvh given to the pod> --target <the UNSCALED <id>.npz> --work <dir> --snapshot <name>`; one
   Blender per character, run several in parallel (barb + icewiz 312 each: ~25 min). Page: "compare with" -> <name>.

## Method: R2ET on our clips (repeat these)

Same setup as above (local commands from anim-suite, `PY`, `PYB`, the launcher). Steps 1-2 of Kinematic Refinement
give the inputs (source npz with all clips; per character npz, ~20k+ vertices).
1. Height-scale each target npz to the source's height (verts and vgrp_cors x source HeadTop y / target HeadTop y;
   keep the unscaled one for step 4).
2. `$PY -m ...meshret_try.r2et_prep <out> <source mesh npz> <dir of src_<clip>.bvh> <clip,clip,...> <id>=<scaled npz> ...`
   -> `<out>/shape/*.npz` (full_width, joint_shape), `<out>/src/<clip>.bvh`, `<out>/<id>/<clip>.bvh` (T-pose x the
   clip's frames), `<out>/pairs.txt`.
3. `SCRIPT=r2et_pod.sh MODE=ours OURS=<out> bash gpu_box/meshret_go.sh "<ssh line>"` (first run installs, ~3 min;
   then ~1 s a pair) -> `<Boss>/generated/pod_sync/<date>_r2et_ours/out/results/<id>/src_to_<id>_<clip>.bvh`.
4. `$PYB -m ...meshret_try.back --character <id> --clips <file: clip,result per line> --target <UNSCALED npz>
   --skip 1 --work <dir> --snapshot r2et` (no `--names`: R2ET keeps our joint names; `--skip 1`: frame 0 is the
   T-pose). Page: "compare with" -> r2et. Settings at their config defaults (k 0.8); not yet varied.

## Known errors (Kinematic Refinement)

| Symptom | Cause | Fix |
|---|---|---|
| `freeglut: failed to open display` | their code opens a window even in tests | `xvfb-run -a` (a fake screen) |
| kin_test / geo_test run forever, GPU 0% | they are interactive viewers waiting for keys | kin_save_bvh / geo_save_bvh, or our run_kinref(_geo).py |
| output joints named `joint_<id>` | their graph_2_skel names them | same order as the input: back.py `--names <input target bvh>` (offsets checked) |
| a root OFFSET read two ways | BVH readers differ on adding it to the root channels | to_bvh writes root OFFSET 0 |
| barb 23 / icewiz 13 arm vertices | decimated to 5k | keep ~20k+ vertices |
| every clip after one out-of-memory fails | retrying inside the `except` kept the failed tensors | retry outside it, gc + empty_cache |
| model reloads each run; outputs late | one process per run; sync timer was 2 min | one process for all pairs; sync checks every 20 s, copies once |
| demon upper body off by up to 4.7 cm | no spine2 / neck bones: placed joints' turns dropped | open (spread their turns onto spine / chest) |
| all roll_back clips break (roll_back_02 worst) | the model on curled, upside-down poses: hips ~100-173° off the source, knees ~70°, thighs ~50° (f12-20); in the whole-clip skeleton run too, so not the split; deterministic, a rerun gives the same | open: per-frame guard blending to a plain copy (proposed), our `human` for rolls, or capped corrections |

## Log: option 8, Kinematic Refinement

- 2026-11-29 step 0 (their data, their code): `SCRIPT=kinref_pod.sh bash gpu_box/meshret_go.sh "<ssh line>"`. Python 3.8
  (uv), torch 2.4.1 cu121, torch_geometric 2.6.1; weights in the repo (result/kin, result/geo, 19 MB each); datasets
  Google Drive folder (gdown --folder) 22 GB unpacked. Known errors: `freeglut: failed to open display` -> xvfb-run;
  kin_test / geo_test are interactive viewers (wait for keys; 30 min of pod lost): use kin_save_bvh / geo_save_bvh.
  5 min caps: kin 2,761 BVHs (~2 s a pair), geo 174 (~12 s a pair, OOM on 24 GB -> their 16-frame chunk retry).
  Out: `<Boss>/generated/pod_sync/20261129_kinref_demo/`; `kr_out/` Claire->Mutant, Claire->Claire (Source, geo,
  Target = Mixamo's own); `claire2mutant_bat_swing.gif` stick comparison. Custom data: SAME preprocessing (BVH ->
  npz + pair.txt); the geo stage also needs meshes preprocessed with aPyOpenGL (src/preprocess/preprocess_mesh.py).
- 2026-11-29 our walk on barb, kinematic stage only (no mesh): `meshret_try/to_bvh.py` writes the MeshRet npz as BVH,
  frame 0 the T-pose (their motion_normalize_h2s takes frame 0 as T-pose), 22 body joints + End Sites, root OFFSET 0
  (read back 0.0001 cm). `meshret_try/run_kinref.py` (pod, src/): their kin_test's random-target path without the viewer
  (target = skeleton only, repeated per frame), `retarget()`. `MODE=ours SCRIPT=kinref_pod.sh PAIRS="src,tgt,name;..."`.
  Run: 7 s for 2 pairs; 89 frames out (T-pose frame and first frame dropped by their loader). Output: barb's own
  offsets and cm (root path theirs, no scaling needed), joints named joint_<id> in input order: back.py `--names
  <input target bvh>` maps by order, offsets checked equal (1e-6). Snapshots `kinref`, `kinref_full` (full T-pose);
  heads vs their FK 0.0 mm. Geometry stage (mesh) not run on ours: needs aPyOpenGL mesh preprocessing.
  Pod waste noted: fixed 2-min sync timer; model reload per run (~20 s).
- 2026-11-29 all clips, kin stage, plain T-pose: 312 on barb + icewiz, 5 (walk, idle, cast, roll, combo) on demon,
  anun0-3 = 649 pairs. Local: source.py all 312 (25 s; head worst 1.05 cm wz_death_02, Neck2), to_bvh 312, to_meshret
  per character (rule changes: HeadTop/Toe from vertices whose strongest bone is the role bone or one below it, else the
  bone's tail - icewiz / anun had none > 0.5 on the bone; demon: Spine1, Neck placed evenly between chain neighbours).
  Pod: 649 pairs in 255 s, 0 failed (`PAIRS=@pairs.txt`, one process). Launcher now checks every 20 s, copies once.
  Local keying (`back.py --clips`, one Blender per character, mesh hidden for checks): ~25 min, barb and icewiz in
  parallel; snapshots `kinref` on all 7 (barb 312, icewiz 312, others 5). Heads vs FK: 0 mm on all but demon (5.9-46.7
  mm: no spine2 / neck bones, the placed joints' turns are dropped). Pod: 7.6 cores (cgroup) of 96 listed.
- 2026-11-29 mesh (geo) stage, test: 10 clips x barb, icewiz. Clips from `anim_library/source_check.json` (the
  measured source penetration; 93 of 312 have problems): bad greatsword_sweep_v1_00 (10.2 cm), death_v1_00, wz_staff_slam_01,
  sword_combo_v1_02, roll_back_02, cross_v1_02; clean walk_v1_00, idle_v1_02, cast_overhead_v1_00, ma_combo_00.
  Their mesh file written without FBX / aPyOpenGL: `meshret_try/kinref_mesh.py` (pod; joint order from their own loader,
  weights by name, End joints none, bind = inverse T-pose transform of their normalized skeleton, mesh shifted as their
  normalize moves the root, parts by strongest joint; joints vs ours 0.0). Only the target mesh is used by the model.
  Targets scaled to the source's height (177.4; their characters are human size, cm); back.py scales back by leg
  length (0.568). `meshret_try/run_kinref_geo.py`: their retarget with SkelPoseMeshGraph; no inference_mode.
  Known errors: decimating to 5k verts left barb 23 / icewiz 13 left-arm verts (22k: 1,417 / 1,311): use the 22k
  meshes. 22k on 24 GB: out of memory whole -> halve; retrying inside the except kept the failed tensors (every later
  clip failed): retry outside it + gc. Result: 20 / 20, most in 2 halves (a join mid-clip), 93 s. Snapshots
  `kinref_geo` (barb, icewiz, 10 clips); heads vs FK 0.0 mm. Not told to him before he watched that most ran in 2
  halves (he should have been told first).
- 2026-11-29 his look: most clips "seem to work fine"; all roll_back clips bad, roll_back_02 worst ("bugs out" as he
  rolls onto his back). Measured (body shape change per frame, % of height, f12-20): source 7-15, skeleton stage
  (whole) 40-71, mesh stage (halves) 36-69; at the join f29-30 both 19-22: not the split. Hips heading turns <= 4°
  a frame in the source (the "facing flips" guess: wrong). Output vs source, f12-20: hips 173° max / 98° mean,
  knees ~70°, thighs ~50° (relative to parent). Deterministic. Options in Known errors; his choice pending.
- 2026-11-29 is it us? (he doubted a model trained on 6,417 motions fails a roll). Their train_kin: 6,551 BVHs, 6,417
  distinct motions, 12 characters, sources ACCAD, SFU, TotalCapture, lafan1, mixamo, pfnn; on-the-ground clips exist
  (lafan1 ground1_*, fallAndGetUp, pushAndFall, crawls); none named roll / flip / somersault. Test (skeleton stage,
  out vs their own reading of the source): A our roll_back_02 -> their Claire: hips max 170°, 5 frames > 90°;
  D our roll -> barb (scaled): 161°, 5; B lafan1 ground1_subject1_0 -> barb: 5°, 0; C same -> Claire: 8°, 0. Their
  reading of our roll vs our clip: hips 3° every frame, shape 4-5 % of height: our input is read right. So: barb's
  setup fine (B), our conversion fine; the model fails on the backward roll itself, on any target.
  Files: `<Boss>/generated/pod_sync/20261129_kinref_diag/diag/`.

## Log: option 9, R2ET (CVPR 2023, github.com/Kebii/R2ET)

- 2026-11-29 test, 12 clips (the 10 mesh-stage test clips + roll_back_00, roll_back_01) x barb, icewiz. Weights in the
  repo (pretrain/shape_aware.pt). Its inference reads per character only `full_width` and `joint_shape` (22 x 3: extent
  of the vertices whose strongest joint is each joint): `meshret_try/r2et_prep.py` writes them from our npz (targets
  the 22k, height-scaled ones) + source / target BVHs (frame 0 its skeleton: our T-pose; target = T-pose repeated to
  the source's frame count: it writes the result onto the target BVH's frames). `gpu_box/r2et_pod.sh` (torch 2.2.1
  cu121 instead of its 1.10 / CUDA 10.2, numpy 1.23.5; SDF CUDA extension built, 34 s), `meshret_try/r2et_run.py`
  (its `inference` per pair; no yaml). Launcher: `SCRIPT=r2et_pod.sh MODE=ours OURS=<r2et_prep out> meshret_go.sh`.
  Run: 24 pairs, 21 s, whole clips (no splitting). Output keeps our joint names; frame 0 = the T-pose (back.py
  `--skip 1`). Rolls, out vs source: hips 2-4° off every frame (Kinematic Refinement: up to 170°), shape change per
  frame ~1x the source's. Snapshots `r2et` on barb, icewiz (12 clips); heads vs FK 0.0 mm.
  Known errors: `No module named 'tkinter'` (src/forward_kinematics.py line 1 `from tkinter import N`, stray, unused):
  line removed in the pod's copy, MPLBACKEND=Agg; results folder named like the pod's marker file `r2et`
  (NotADirectoryError): results in `out/results`.

- 2026-11-29 his verdict: R2ET "looks awesome", "just the best consistently". Full run: the 219 valid clips (source
  check clean) x 7 characters = 1,533 pairs. Targets height-scaled from the kinref_all npz (demon 43k verts, anun
  19-24k). r2et_prep 1 min; upload as one tar (`--no-same-owner`: Windows owners fail chown on the pod, and the failed
  tar skipped the next step); pod 1,533 pairs at ~1.6 / s, 0 failed; keying 4 characters at once (RAM: 1.8 GB free of
  16 with 4 Blenders; the pod's 7.6 cores would need Blender + rigs uploaded, no gain), ~35 min. Snapshots `r2et`:
  219 on every character (barb, icewiz 227 with the 8 invalid test clips). Heads vs FK 0 mm except demon (all 219, worst
  62 mm: no spine2 / neck bones, as with kinref).
- Page (same day): invalid clips tagged INVALID in the list, "hide invalid" filter (also limits "map all shown").

## Tried and dropped

- MeshRet (option 1), 2026-11-29, walk_v1_00 on barb: released model, our own format writer (PLAN_meshret.md).
  His grade: "not terrible but not better than our best previous methods for walk". Variants, none better by his
  eye: sliding 1-s pieces every 0.1 s (`meshret_slide`), full T-pose (`meshret_slide_full`). Fine-tuning it on our
  characters dropped: it learns only its own rules (contacts, no going inside, plausible), can't fix what looks
  wrong. Research: no users, maintainer silent since 2024-11 (see Research).
- Full T-pose (spine / neck straight up, clavicles level) before mapping, with MeshRet and Kinematic Refinement
  (`kinref_full`): his eye: "better without".
