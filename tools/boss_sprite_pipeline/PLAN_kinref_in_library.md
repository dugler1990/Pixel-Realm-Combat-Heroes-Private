# Kinref in the rigging library, with the kick patch

PARKED 2026-12-03 (his call: too big for what was asked). Reviewed by Sonnet and Opus (xhigh), both "not ready":
`copy` overwrites instead of blending; no way into the working pose; Blender code placed in `sources/`; leg crossing
not checked; trial files shared with R2ET. Revisit only if new kick prompts don't give a high enough kick.

Written 2026-12-03. Process log: PROCESS_move_library.md (kinref lines) until the build starts, then PROCESS_rigging.md.

## Goal
Clips go onto a character through Kinematic Refinement (kinref) as a proper template of the rigging library, not
through trial scripts. One small, switchable patch after it gives back the thigh lift and back lean kinref takes
off a kick.

## Rules for this work
- Clean. No mess left behind: no scratch scripts in the repo, no second copy of code that already lives somewhere,
  no half-moved files, no dead settings. `git status` clean on every branch touched; the work's own process doc
  updated; nothing left that only this session understands.
- In the library's structure. Every file goes where STRUCTURE_rigging.md (feat/anim-suite) says that kind of file
  goes, and follows its six rules (a folder uses only those above it; only `rig/` and `bake/` call Blender; steps and
  checks never name a body part; no number in code, every number a declared setting; steps never call each other;
  every check declares its limit). New entries in STRUCTURE_rigging.md only with his ok: this plan asks for it below.
- The patch is a patch. It is named and documented as a temporary correction for one known fault of kinref,
  switched off by default, switched on per character or per clip, written into each bake's `run.json` when used,
  and meant to be removed when the mapping no longer needs it. No other code may depend on it.
- Reuse first. The patch is the existing `copy` step (map/steps/copy.py: "copy parts' rotation from the source,
  all of it or a share"), configured. No new step for it.

## Facts (measured 2026-12-03, PROCESS_move_library.md)
- The live mapping (`human` template, `bake.one`) bends the barb's kicking knee 72-93 deg where the stick bends
  11-26, and flexes the foot (84-108 deg to the shin, stick 36-55): it places the foot at 69-81 % of his leg.
- Kinref keeps knee and foot (13-27 / 37-56 deg) but lowers the kick: thigh lift at the peak 13-16 deg (stick
  15-18), ankle above hip 0.12-0.20 leg lengths (stick 0.16-0.25), back lean 40-48 deg (stick 44-52).
  Kinref geo lowers the thigh further (7-9 deg).
- Kinref today: `meshret_try/` (source.py, to_bvh.py, run_kinref.py, run_kinref_geo.py, kinref_mesh.py, back.py)
  plus `gpu_box/kinref_pod.sh` and `meshret_go.sh`; method in NOTES_retarget_options.md. Its model needs a GPU pod
  (kin stage 66 clips in 28 s on an A40, geo 209 s); keying onto the rig is local (back.py, bpy).
- Known kinref fault: backward rolls break (hips up to 170 deg off). Out of scope here; the template must still let
  a clip fall back to another template.

## Where it goes (feat/anim-suite, rigging/)
| What | Place | From |
|---|---|---|
| read a kinref result (joint names by input order, world turns from the T-pose, hips path) | `sources/kinref.py` | back.py `from_bvh` |
| source and target files kinref's loader wants (T-pose frame 0, root OFFSET 0) | `sources/kinref.py` | source.py, to_bvh.py, to_meshret.py (only what kinref needs) |
| the GPU run: upload, run, pull | `bake/kinref_pod.py`, beside `bake/pod.py` | meshret_go.sh, kinref_pod.sh, run_kinref.py, run_kinref_geo.py, kinref_mesh.py |
| start the working pose from the kinref result | `map/steps/adopt.py`: "start from another method's result" | back.py's keying math |
| the template | `map/templates/human_kinref.py` | new |
| the parts the patch turns | a group in `body/types/human.py` (thighs + trunk) | new group, no new part |
| Blender work (T-pose of the rig, keying) | `blender/read_write.py` as today | back.py |

The `human_kinref` template:
```
adopt   kinref result (kin or geo stage: setting `kinref_stage`)
copy    patch group, share `kinref_patch_share` (0 = off)    PATCH: see below
checks  as `human`: pose, posture, bend, gap, crossing, jolt, slide
```
Once moved and tested, the trial copies in `meshret_try/` and `gpu_box/` are removed, with his ok (not before:
the anim web's existing `kinref` snapshots name them in their notes).

## The patch
- What: after kinref, turn the patch group (thighs, trunk) back toward the source's own rotation, by a share.
- Why: kinref takes 3-5 deg off the thigh lift and ~4 deg off the back lean of a kick, and the kick reads lower and
  stiffer on the barb.
- Settings (declared, rule 3): `kinref_patch_share` (0-1, default 0 = off), `kinref_patch_parts` (the group name).
  Values set with him from the numbers below.
- Risk: turning the thigh back can push the leg into his body; the crossing check runs after it and reports.
- Marked: the template's docstring, the setting's doc, `run.json` ("patch: copy <group> share <x>"), and the
  Known errors line in PROCESS_rigging.md say it is a temporary patch.

## Steps
1. Read `meshret_try/` and `gpu_box/` kinref code in full, and `map/pose.py`, `map/template.py`, `bake/one.py`,
   to confirm the places above (a change here comes back to him before building).
2. `sources/kinref.py`, `bake/kinref_pod.py`; same results as today's scripts on the 66 move clips (heads vs FK
   0.0 mm, as back.py prints).
3. `adopt` step + `human_kinref` template with the patch off: bake matches today's `kinref_moves` snapshot
   (per-bone angle difference ~0).
4. Patch on, shares 0.5 and 1.0 on the kick clips: thigh lift, ankle height, lean against the stick
   (`lift_cmp`-style numbers); crossing check; his eye. He sets the share.
5. Tests for the new files (rule 6), STRUCTURE_rigging.md entries, PROCESS_rigging.md method and known error,
   NOTES_retarget_options.md pointer to the new home. Old trial files removed with his ok.
6. `git status` clean on feat/anim-suite and docs/move-library; report branch, commits, pushed state.

## Done when
- Kick clips through `human_kinref`: knee and foot as kinref today; with the patch on, thigh lift and back lean
  within a limit of the stick he sets (proposed: 2 deg); crossing check no worse than without the patch.
- One command maps a folder of clips onto a character through kinref (pod for the model, local for keying).
- Nothing left in scratch that the method needs.

## Tests that feed it (PLAN_move_library.md R3c)
Session C on one pod: 9 kick ideas x 5 takes, each at its own length (standing ~2-2.5 s, jumping / running ~3 s),
two passes (unpinned, then the guard pinned whole-body on the first and last frames, placed on each take's own spot
and heading), the foot-pin idea with its frame taken from the take's highest foot. Then kinref + geo, the patch
when built, stick-over-barb videos.

## Decisions (his)
| # | Decision | Recommendation |
|---|---|---|
| K1 | This plan, and the new STRUCTURE_rigging.md entries | yes |
| K2 | Patch share and the stick limit | from step 4's numbers |
| K3 | Remove the trial copies once moved | yes, after step 5 |
| K4 | Kin or geo stage as the template's default | kin for kicks (geo lowers the thigh more); his eye on the rest |
