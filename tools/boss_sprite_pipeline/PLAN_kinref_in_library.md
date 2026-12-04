# Kinref in the rigging library, then the kick tweak

Written 2026-12-03, rewritten the same day after two reviews (Sonnet; Opus xhigh). Log: PROCESS_rigging.md
(feat/anim-suite) once building starts.

## Status (2026-12-03, feat/anim-suite 0f38bd73)
- Steps 1, 2, 4 (code), 5 built. Step 1 checked: rebake from the existing results equals `kinref_moves` (66) and
  `kinref` (7 sampled), quaternions <= 1.5e-6, root <= 1e-6 m; pod inputs equal the old ones (<= 0.0004 cm). The pod
  run of `bake/kinref.py` is untried (needs a pod).
- Changes from the text below: the kin/geo stage is a `bake/kinref.py` option (`--stage`), not a template setting;
  the crossing check got shins vs trunk only (the barb's thigh tubes touch the trunk standing: 7.9 cm every frame);
  `bake/one.py` also got `--template`, `--off`, `--set` (one setting for one bake).
- Kick tweak numbers (6 kicks, share 0 / 0.5 / 1): thigh lift and lean at share 1 equal the stick's; knee and foot the
  same at every share; shins into trunk 0. Share and default: his eye (videos `snap_tests/20261203_b/videos/*_tweak.mp4`).
- Step 3 done 2026-12-04 (his ok): removed `gpu_box/kinref_pod.sh` (its paper demo test not kept), the kinref branch of
  `gpu_box/meshret_go.sh`, `kimodo/kinref_prep.py`. Kick tweak: both shares kept; he likes 1.0, default stays 0.5.

## Goal
1. Clean-up: kinref, the mapping we keep, moves out of the trial scripts and into the rigging library as a template,
   working exactly as today. Other mappings stay possible (a character picks its template, as now).
2. Kick tweak: one small option after kinref that lifts the thigh and back lean toward the stick's, since kinref takes
   a little off a kick on the barb.

## Rules for this work
- Clean, no mess: no scratch scripts in the repo, no second copy of code, no half-moved files, no dead settings;
  `git status` clean on every branch touched; process docs updated so nothing depends on this session.
- In the library's structure: every file where STRUCTURE_rigging.md says that kind of file goes, under its six rules
  (folders use only those above; only `rig/` and `bake/` reach Blender, through `blender/`; steps and checks name no
  body part; every number a declared setting; steps never call each other; checks declare their limits). New
  STRUCTURE_rigging.md entries are part of this plan and need his ok.
- The tweak is a patch: named so in the template and docs, one switchable line, removable without touching anything
  else.
- Reuse first; nothing in the library is redesigned beyond what is listed here.

## Facts (2026-12-03, PROCESS_move_library.md)
- Live `human` template on the barb's kicks: knee 72-93 deg bent (stick 11-26), foot flexed. Kinref: knee 13-27,
  foot like the stick; thigh lift at the peak 13-16 deg (stick 15-18), back lean 40-48 (stick 44-52).
- Kinref today: `meshret_try/` (source.py, to_bvh.py, to_meshret.py, back.py, run_kinref.py, run_kinref_geo.py,
  kinref_mesh.py), `gpu_box/kinref_pod.sh`, `gpu_box/meshret_go.sh`; method in NOTES_retarget_options.md. Model on a
  GPU pod in its own Python 3.8 env (66 clips: kin 28 s, geo 209 s on an A40); keying local (back.py, bpy).
- Its output is one frame shorter than the clip (first frame dropped). Hips path scaled by the target's leg length.
- source.py, to_bvh.py, to_meshret.py, back.py and meshret_go.sh are also used by the R2ET trial.

## The real complications (from the reviews) and the answer to each
| # | Complication | Answer |
|---|---|---|
| 1 | Steps only see the working pose (`map/pose.py`); it has no slot for kinref's result, and `bake/one.py` only reads clips | `Pose` gets one field: another method's result (per part, world rotations; the root's path). `bake/one.py` fills it when the template asks, from a results folder given on the command line, matched by clip name |
| 2 | `copy` replaces the rotation; it does not blend, and turning the thigh alone would change the knee | `copy` gets a way `toward`: blend the current rotation toward the copied one by `share`, and turn the parts below by the same amount (knee and foot stay as kinref made them). The formula goes in `blocks/` |
| 3 | Code that builds the target files uses Blender (to_meshret), so it cannot sit in `sources/` | target files built in `blender/` (called from `bake/`); reading results and writing source files is numpy only: `sources/kinref.py` |
| 4 | The pod-side scripts import kinref's own code in its Python 3.8 env; they are not library code | own folder `rigging/pod/kinref/` (STRUCTURE entry), shipped to the pod as files; the local side reuses `bake/pod.py`'s helpers |
| 5 | The crossing check covers arms only, so a thigh pushed into the belly would not show | add legs vs trunk to the human type's crossing list (data in `body/types/human.py`) |
| 6 | Trial files are shared with R2ET | remove only kinref-only files; R2ET's keep working |

## Files (feat/anim-suite, rigging/)
| What | Place | From |
|---|---|---|
| source files kinref wants (T-pose frame 0); reading its result BVH (joints by input order, world turns, hips path) | `sources/kinref.py` | source.py, to_bvh.py, back.py `from_bvh` |
| target files per rig version (skeleton BVH; mesh npz for the geo stage) | `blender/kinref_target.py`; stored under the rig version (`characters/<id>/rig/v<n>/kinref/`) | to_meshret.py |
| the pod run: upload, run kin or geo, pull | `bake/kinref.py` (reuses `bake/pod.py` helpers) | meshret_go.sh, kinref_pod.sh |
| pod-side scripts | `pod/kinref/` (run_kinref.py, run_kinref_geo.py, kinref_mesh.py, setup.sh) | as they are |
| start the pose from the result | `map/steps/adopt.py` ("start from another method's result"); `Pose` field; `bake/one.py --from <results dir>` | back.py keying math |
| the template | `map/templates/human_kinref.py` | new |
| blend toward | `copy` way `toward`; formula in `blocks/` | copy.py |
| legs in the crossing check | `body/types/human.py` | data |

The `human_kinref` template:
```
align    all                      (sets the start pose `copy` measures from; rotations replaced next)
adopt    kinref result            stage kin or geo: setting `kinref_stage`
copy     toward, thighs + trunk   share `kick_tweak_share`        PATCH: kick tweak, skipped via the character's `off`
```
Checks run as today (bake/one.py runs every check after the template).

## Steps
1. Clean-up, no behaviour change: `sources/kinref.py`, `blender/kinref_target.py`, `pod/kinref/`, `bake/kinref.py`,
   `adopt`, `Pose` field, `bake/one.py --from`, `human_kinref` without the tweak.
   Same result as today: `bake/compare.py` against the `kinref_moves` snapshot (66 clips) and a sample of the 312
   `kinref` ones, allowing the one-frame offset; differences within compare.py's numbers.
2. One command maps a folder of clips onto a character through kinref (pod for the model, local for the rest).
3. Remove the kinref-only trial files (run_kinref.py, run_kinref_geo.py, kinref_mesh.py, kinref_pod.sh, the kinref
   branch of meshret_go.sh) and `kimodo/kinref_prep.py` (docs/move-library); rewrite the kinref Method in
   NOTES_retarget_options.md to the new command. With his ok.
4. Kick tweak: `copy` way `toward`, legs in the crossing check, the tweak line in `human_kinref`. Run on the kick
   clips at shares 0.5 and 1.0: thigh lift and back lean against the stick, crossing check; his eye sets the share.
5. Tests for the new files (rule 6), STRUCTURE_rigging.md entries, PROCESS_rigging.md method and known errors.
   `git status` clean on both branches; report branch, commits, pushed state.

Numbers in the trial code become settings when moved: frame time (from the clip, not 30 fps fixed), geo-stage vertex
count, offset tolerance, weight cut-off.

## Done when
- Step 1: kinref through the library matches today's snapshots.
- Step 4: kicks keep kinref's knee and foot, thigh lift and lean close to the stick's (he judges), no new crossing.
- Nothing the method needs lives in scratch or in `meshret_try/` for kinref.

## Decisions (his)
| # | Decision | Recommendation |
|---|---|---|
| K1 | This plan and its STRUCTURE_rigging.md entries (`pod/kinref/`, `adopt`, the `Pose` field, `copy` way `toward`) | yes |
| K2 | Remove the kinref-only trial files after step 1 | yes |
| K3 | Tweak share, and which characters use it | from step 4; barb first |
| K4 | Kin or geo stage as default | kin (geo lowers the thigh more on kicks) |
