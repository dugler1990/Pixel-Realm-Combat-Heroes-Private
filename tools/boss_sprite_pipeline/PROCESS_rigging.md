# Process: rigging library (rig a character, map motion onto it)

The library `tools/boss_sprite_pipeline/rigging/` and how it is used. Its structure and rules: STRUCTURE_rigging.md. What is left:
PLAN_rigging_unfinished.md (how it got here: PLAN_rigging_refactor.md). Page and bake runs: PROCESS_anim_web.md.

## Method that works

### Data layout

```
generated/bosses/characters/<id>/       (git-ignored; not generated/characters/, which shows untracked)
  character.json      current rig version + mapping decisions
  rig/v<N>/           record.json, roles.json, body.json (part sizes); v1 points at the old glb
  bakes/<clip>/       run.json (rig version, template, resolved settings with sources, pairs, one entry per check)
                      + animated.blend / animated.glb
  view/v<N>/          base.glb (mesh, once) + clips/<clip>.glb (one action each)
generated/bosses/anim_library/          the clip index
```

Fixtures (tests/fixtures/rig_*.npz): source and target matrices of one clip on one rig, made by `make_rig_fixture.py` under the Boss
`.venv-bpy`: `make_rig_fixture.py <rig.glb> <roles.json> <clip.bvh> <out.npz> [source]` (forward slashes in bash).
Locks: `rig_locks/motion/` (47 cases, 1e-9; `tests/rig_bakes.py`), `rig_locks/*.json` (angles, 0.1 deg).

### Library layout

As built 2026-11-24 = STRUCTURE_rigging.md (the tree is there) except what PLAN_rigging_unfinished.md builds: `label/from_sam`,
`make_skeleton`, `change_parent`, `copy_skeleton`, `move_skin`, `bone_count`, `owner_map`, `stretch`, `pose_sheet`, `posture`, `render`.
`tests/test_library_rules.py` checks rules 1 to 5 on every folder.

Blender is run two ways, always fresh: `blender/runner.py <job> ...` (check, body, shape, op, old_roles, export_split, gargoyle_to_bvh) and
`-m tools.boss_sprite_pipeline.rigging.bake.one` in the repo's folder (a bake).

### The rig version (where rigging and mapping meet)

A rig version is `rig.glb` + `roles.json` + `body.json` + bone list + `record.json`. The map side reads only that. `body.json`: tubes and tops of
its parts, which label made them, the body type; measured after every rig step; a bake stops without it.

`record.json`: step, resolved settings with sources, input version, check results, who/when, and for
`import_rig` the reason. Roles live in the version because steps change them (`add_bone` adds `jaw`).

A rig step is `vN + settings → vN+1 + record`. The chain is read by following input links back from the
current version; there is no separate chain list. Two steps from the same input are branches (heat and
smooth both from v3; keep one). A version becomes current only when accepted; accept is blocked until
every gate check in its record passes. One writer (`version.py`) assigns N, so the local lane and the
pod lane never take the same number.

Steps are one of two kinds:
- **weights-only**: same bone set. Existing bakes stay valid.
- **bone-set changing** (`find_parts`, `move_joint`, `add_bone`, `import_rig` when it changes bones): every bake
  and every outfit built on an older version is flagged stale on the page.

### The character file (decisions only)

`characters/<id>/character.json` (`map/character.py`, `Character`): `body` (body type), `rig` (current version), `template`, `follow`, `map`, `off`, `note`.
- `follow` true (default): the template's values are live, `map` holds only this character's differences; per-part tables (`bind`) merge.
  false: `map` holds every value, a template edit does not reach it.
- `off`: steps or blocks of the template switched off (no tubes = `keep_out`).

Not in it: pose-check angles, proportions, axis errors (results: they go in the bake's `run.json`, the
page shows them beside the decision for the open clip); the source skeleton (a property of the clip);
source × character exceptions (`map/pairs.py`).

`reference_pose` is one setting used by both `proportions` and `bind`: `frame1` (today, graded good)
or an idle pose file. Until a shared idle is the reference, the page shows proportions for the open
clip and does not save them.

Templates (`map/templates/`, how they work: `map/template.py`):
- **human**: sized by `proportion`, hung by `anchor` (PLAN_place_proportions.md), tubes; bind on for all, `bind_axis` joint (icewiz, barb).
- **human_ik** = barb bake graded good 2026-11-15 (`barb/anim_test/retarget_ik2`): IK body 0.35, bind on except root and neck (anun0-3).
- **human_rot**: rotation copy only. **demon**: rotation copy, bind off, arm cap 35, jaw closed 14.

### Settings and checks

Every step and check declares its settings (`blocks/settings.py`: name, type, default, one-line doc). The page builds its forms from the
declarations; records store each resolved value with its source (template / character / pair). A template names the settings a
character may change (`arm_cap`, `reach_soft`...); a step's other settings are `<step>.<setting>` (`swivel.span`).

A check's limits are `Check`s (`blocks/check.py`): number, operator, limit, and whether it blocks (a rig version can not be accepted) or
only reports. Map checks only report; `reach`, `gap`, `mirror`, `slide`, `loop` have no limit yet, `bend`'s are the body type's.

### Rig steps

| Step | Kind | From | Proven on | Settings | Checks |
|---|---|---|---|---|---|
| `make_skeleton` (not built) | bone set | `gpu_box/unirig_cli.py`, PROCESS.md §6b | demon, anunaki, barb, icewiz | pod (pod lane) | bone count |
| `find_parts` | bone set (labels) | was `rigfix/anun_roles.py` | anunaki, barb, icewiz | per-role override patch | required roles present, optional recorded, rest unmapped (stay at rest) |
| `bind_skin`, `smooth_skin` | weights | were `rigfix/rig_reweight.py` | barb: heat 0.5 | method heat / smooth, voxel %, iterations | weight jumps (gate), pose sheet |
| `move_skin` (not built) | weights | `fix_head_weights`, `fix_chest_weights` | demon | from roles, to roles, axis, inner / outer radius, protected role | owner map, stretch |
| `smooth_skin` (demon's script) | weights | `fix_smooth_weights` | demon | passes, held-out role | weight jumps, stretch |
| `change_parent` (not built) | bone set | `fix_wing_parent`, `fix_shoulder_parent` | demon | role → new parent role | owner map |
| `move_joint` | bone set | `fix_jaw_hinge.py`, pivot part of `fix_head_weights` | demon jaw, skull | role, target (geometry top / sole / point) | pose sheet; independent of any weight cut |
| `add_bone` | bone set | see placements | demon wings, jaw | placement, parent role, falloff near / far, fades | pose sheet, check sheet |
| `attach_loose_skin` | weights | was `explode2/fix_neutral_bone.py` | barb loincloth | none | 0 verts on `neutral_bone` (gate) |
| `copy_skeleton` | bone set | `outfit_skeleton.py` (proxy heat), swordsman scratch (nearest) | swordsmen (rough) | method, voxel %, scaling, facing | 0 unweighted (gate), pose sheet. Out of every template until a pose sheet is accepted. |
| `import_rig` | either | — | barb repaint, demon hand roles | glb, reason | all gate checks of the declared kind |

`add_bone` placements; the weight rule is always distance (never a box):
- `joint`: the source joint's rest offset from its parent (eyes, jaw). Was `rigmap.fit.edits`.
- `geometry`: vertex extremes (the demon wings, NOTES_rig_jaw_sam3 §2).
- `sam`: lit render, front 15° elevation + side yaw 90; local SAM3 (`C:\Users\Douglas\sam3local`);
  union of instances filtered by a height band (scores do not rank by extent); pixels → vertices by a
  world-position render (`face_parts.py`), not the UV atlas.

Added bones with no moving source joint (jaw, eyes, wings, tail): held at a setting (`jaw_closed`) or
driven by the procedural layer (`animate_procedural.py`). Never mapped from a static Kimodo joint.

`diagnose` is not a step. Owner map, stretch map, weight jumps and pose sheet are checks inside a step's
record.

### Mapping one clip

`map/match.pose_for` (clip + `Body` -> working pose) -> `template.run` (its steps change the pose) -> `Pose.keys` (what Blender keys) and
`map/checks.measure` (one entry per check). The steps: `map/steps/` (each file's first lines say what it does). `bake/one` is the caller.

- The working pose (`map/pose.py`) is all that steps share. Per limb: placed target (never changed), target, eased target, pole, middle joint, end
  direction, push, swing.
- `limit` reach writes the eased target, not the target: `solve` bends to the eased one and aims the second part at the real one (0.65-0.76 deg off if not).
- The stick's copied matrices are not exactly orthonormal (1e-6): keep the order of the products or the locks fail.
- Bakes read clips through Blender (`blender/read_write.read_clip`); `sources/bvh.py` gives the same positions, not the same bone axes, which `align` uses.

### Kinematic Refinement (template `human_kinref`; PLAN_kinref_in_library.md, docs/move-library)

From the repo folder, `ANIM_DATA_ROOT=<Boss>`, sprite_venv python:
`python -m tools.boss_sprite_pipeline.rigging.bake.kinref --character <id> [--stage kin|geo] --pod "<RunPod ssh line>"
[--snapshot <name>] [--off "kick tweak"] <bvh_dir> <out_dir>`. Without `--pod`: rebakes from `<out_dir>/results/<clip>.bvh`.
- Target files: `characters/<id>/rig/v<n>/kinref/` (target.npz, tpose.json), made once by `runner.py kinref_target <id>`
  (`blender/kinref_target`; 25k vertices, plain T-pose). Pod inputs and result reading: `sources/kinref` (numpy).
- Pod side: `rigging/pod/kinref/` (setup.sh installs once per pod into /workspace/kinref; run in /workspace/kr). Any 24 GB+
  GPU; geo whole clips need ~48 GB.
- Bake: `bake/one.py --character <id> --template human_kinref --from <results>`: `adopt` sets every part kinref drives and
  the root from its result (`pose.given`), then the kick tweak (patch, `copy` way `toward`, `kick_tweak_share`).
- Its result is one frame shorter (their loader drops the T-pose and the clip's first frame): `given` repeats its first
  frame, so frame k of the bake is clip frame k (the old back.py snapshots keyed result[k] at frame k+1).
- Trials `meshret_try/` (back.py, source.py, to_bvh.py, to_meshret.py) now import the library; R2ET and MeshRet use them.

### Source validity (clip's own motion, before mapping)

`bake/all.source_problems` → `crossing.own` with `method=tubes|mesh` (default mesh). Tubes: assumed radii,
margin 1.0, min 2 frames. Mesh: Kimodo SOMA skin, `mesh_cm` 2.0. Mark only. Cache VERSION 3.

Penetration paint (on demand): `bake/paint_crossing.py` / runner `paint_crossing` →
`characters/<id>/view/v<N>/clips/<clip>.cross.json` (posed hit tris, Y-up; clip.glb untouched). Pose from
the baked clip; `skin.crossings(..., only=, return_faces=True)` + inside via soma_body `_closed`/`_winding`
(every near vert); rest-skip. Anim web: **build paint** + **show penetration** (red overlay, depthTest false);
**pair** dropdown + **loop pair** (min/max from frames with hits>0, else all listed for that label).
Proof `roll_back_00` icewiz f20 `forearm.L / head`: cut before rest-skip 434 = `crossings()` 434; after skip 278 tris.
Timeline: drive by **canonical 1-based frame index** (marks/paint); each pane maps frame→mixer time via its own track key times / fps (stick BVH often 30, baked glTF often 24). Shared seconds was wrong when fps differed. Footer: stick/mesh fps+dur, paint fps, per-pane times, warn on n/fps mismatch. Goto sticks when paused (wrap min–max only while playing).
List: yellow `!` = source problem; pink `!Ncm` = deepest `depth_cm` from mesh source_check (tooltip lists pairs). Mesh check ~24 s/clip (bpy). Seeded 2026-11-26: 312/312 (`done=297 skipped=15 failed=0`, 3756 s) → full `source_check.json`.

### Method: seed all source mesh marks (`source_check.json`)
Worktree: `Pixel-Realm-anim-suite` (code). Data: Boss via `ANIM_DATA_ROOT`.
```
cd C:\Users\Douglas\Pixel-Realm-anim-suite
set ANIM_DATA_ROOT=C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss
set PYTHONPATH=%CD%
"%ANIM_DATA_ROOT%\tools\boss_sprite_pipeline\.venv-bpy\Scripts\python.exe" -m tools.boss_sprite_pipeline.rigging.bake.seed_source_mesh
```
- Resume-safe (skips matching keys). `--force` redo all. Optional clip ids: `... seed_source_mesh roll_back_00 idle_v1_00`.
- Writes after each clip → `generated/bosses/anim_library/source_check.json` (same key as `bake/all.check_all` VERSION 3).
- Expect ~24 s/clip, ~2 h for ~300. Log lines: `CLEAN` / `FLAG max Ncm`.
- After: restart `anim_web` (or touch `anim_library/index.json`) so pink `!Ncm` appears.
- Do not edit other agents' files; leave cache committed only if user asks.

### Locked references (tests/test_rigging_motion_locks.py, test_rigging_locks.py)

Each lock is a recorded number within ±0.1°, not a ceiling.
- barb `barb_hit_heavy_01`, human template: env equals `retarget_ik2` (`tests/test_rigmap_recipe.py`);
  pose check 29.4 on the neck.
- the known failures stay failures: bind on the hips 149.3 (hips); bind off 153.3 (right forearm).
- neck bound (not skipped) on the same clip: angle recorded before the split, so the hard-coded neck skip
  cannot survive inside `bind`.
- demon: one named clip, per-bone angles recorded before the split.
- pair sets: demon 20, barb 22 (`tests/test_rigmap.py`).
- a setting the template does not know, or a missing one of a frozen character, raises.

### Page

- **Map panel**: follow template on/off, the template's settings, its steps in order (each with an on/off box and its own settings), per-part bind
  flags with the open bake's angle; forms built from the declarations; stale bakes flagged.
- **Rig tab**: the current version and its input links back to v1; each registered step a button with
  its declared settings; local lane for Blender steps, pod lane for UniRig and SAM; check results and
  images under each new version; accept blocked until gates pass.

### Rig histories (the v1 records)

- **demon**: UniRig → hand roles (arms off by one) → wing bones (`add_wing_bones.py`) → jaw from SAM3
  (`face_parts.py` → `rig/jaw/rigged_jaw.glb`) → `fix_wing_parent` → `fix_shoulder_parent` → wing
  weights → `fix_head_weights` → `fix_chest_weights` → `fix_smooth_weights` → `fix_jaw_hinge` →
  `rig/jaw/rigged_jaw_hinge.glb`. Order between 09-24 and 09-26 not recorded; only file times.
- **barb**: UniRig (`gear_test/barb_base_rigged.glb`) → `anun_roles.py` (`barb_roles.json`) →
  `rig_reweight.py heat 0.5` + repaint (manual) → `rigfix/barb_final.glb` → `fix_neutral_bone.py` →
  `rigfix/barb_final_nb.glb`.
- **anunaki ×4, icewiz**: UniRig → `anun_roles.py`.
- **swordsmen**: no rig of their own; barb armature by nearest vertex (scratch, one bound at 180°).
- **barb armour**: `explode2/outfit_skeleton.py`. Owned by the outfit pipeline, not this library.

### Migration (done 2026-11-21)

| Today | Becomes |
|---|---|
| `anim_library/characters.json` | `characters/<id>/character.json` |
| `DEFAULT_CHARACTERS` in `anim_web.py` | deleted; new characters copy a template |
| `anim_library/fits/<id>.json` | merged into the character file |
| `rigmap/recipe.py` | `map/templates.py` |
| `rigmap/legacy.py` | deleted; `sources/soma.py` + labellers |
| `TARGETS`, profile, fallbacks in `retarget_bvh.py` | deleted |
| `PAIRS` | `map/pairs.py` |
| `recipe.json` beside each bake | `run.json` holds the resolved settings |

## Known errors

- Chest pose-check segment depended on bone-table order (demon chest measured to the head 11.1, barb to
  the left clavicle 25.8) -> segment runs to the anatomical child (chest -> neck, clavicle -> upper arm).
- Shoulder width read 4.4x on the barb from clavicle heads (SOMA's start at the midline, UniRig's do not)
  -> measured from upper-arm heads (barb 1.14, demon 1.81).
- Moved pivots did not mark bakes stale -> `bone_hash` covers names, parents and rest TRS.
- Data under `generated/characters/` showed untracked in the Boss worktree -> `generated/bosses/characters/`.
- Kimodo BVH rest lies along +X: never measure proportions or axes at rest; use the reference pose.
- UniRig head bone is short: icewiz `bone_5` 4.7 cm (= his neck bone; 0.38 of his forearm), the stick's
  Head -> HeadEnd 16.2 cm (0.60 of its forearm). Its tail is not the top of the head, so "head point =
  halfway to the head's end" sits at his skull base and his gaps in head lengths read ~2x. Head end now
  from skin weights (mesh top): 13.1 cm on icewiz, a real head (his mesh has no hat; render 2026-11-23).
- Stick hand end: `LeftHandMiddle1` is the knuckle (3.3 cm); the fingertip `LeftHandMiddleEnd` (19.1 cm,
  0.71 of the forearm) matches a UniRig hand bone's tail (icewiz 0.71). ENDS use the fingertip.

- `bakes/<clip>/animated.blend` and `.glb` can be older than run.json and the page (a batch bake does
  not rewrite them: 2026-11-22 22:49 here, ik, while live was body 2026-11-23 00:53), and
  `snapshots/*/bake/` copies them. Render or measure from `view/v1/base.glb` + `view/v1/clips/<clip>.glb`
  (or `snapshots/<name>/<clip>/<clip>.glb`), never from animated.blend.

- `import bmesh` before `import bpy` fails under the bpy module (`No module named 'bmesh'`) -> import bpy first.
- Leg-vs-trunk tubes: the barb's thigh tubes (r ~9 cm) overlap the spine tube standing (7.9 cm every frame) -> the
  crossing check tests shins only against spine, spine2, chest (a knee driven into the belly).

## Log

- 2026-11-21: order 1-5 done (version, settings, character files, migration, map split, proportions,
  runner, roles_walk, reweight, rehome_orphans, manual, Rig section, stale flags; move_pivot, add_bone
  joint). Locks equal the old bake within 0.1°.
- 2026-11-21: experiment 1, bind_axis joint vs bone_y (barb_hit_heavy_01, all bound): hips 149.3 -> 0.0,
  neck 0.2, worst 22.2 right shin, 0 fails. Kept as the `bind_axis` setting, default bone_y.
- 2026-11-22: icewiz with bind_axis joint, all bound, mode rot: pose check 0.3°, hands into the face by
  eye. Body fitting planned: PLAN_rig_library.md order 6.
- 2026-11-22: plan 6.0 on icewiz, `ik`, joint bind, all bound (before bakes + character file copied
  to `characters/icewiz/before/`). User, `wz_cast_shield_01` + `walk_v1_00`: `ik_body` 0.7 feet on
  the floor, wrists pass through each other, a little better than rot; 1.0 about the same, wrists a
  little worse. Angle check shield 0.7 44.4 (R forearm), 1.0 54.6 (L forearm); walk 33.5 / 38.5 (ik
  moves angles; not graded). Best ik = 0.7. Left for `body`: hands crossing / touching.
- 2026-11-22: user, closer look at `ik` on `wz_cast_shield_01`: hands and wrists no longer overlap, but
  the wrists bend unnaturally around each other (looks like passing through from some angles); too
  distorted. Cause: `ik` re-aims the arm but keeps each hand's world rotation (= `hand_rotation` 0),
  so the wrist absorbs the difference. Fix in plan 6.2: `body` with `hand_rotation` 1 (wrist bend
  copied relative to the forearm); measured by the joint bend check (wrist).
- 2026-11-22: plan 6.1 built (9fd74e18). Body check on the icewiz fixtures, same as the page bakes
  (rot = his before settings; ik joint bind, all bound):
  | clip | setting | gap worst (head lengths, his - stick) | left / right | foot slide his / stick (% leg) | pops |
  |---|---|---|---|---|---|
| bake/kinref: results packed while the pod still runs ("tar: file changed as we read it") | their model load prints "... last_model.pt  DONE"; the follow matched "DONE" anywhere | wait for a line starting "DONE " (fixed 2026-12-06) |
  | shield | rot | hand.L -0.42 f48 (hand into face) | stick never mirrors | 1.9 / 0.5 | none |
  | shield | ik 0.7 | arms -0.26 f14 (wrists closer than the stick's) | stick never mirrors | 3.1 / 0.6 | ankle.R, foot.R |
  | shield | ik 1.0 | arms -0.16 f31 | stick never mirrors | 3.3 / 0.6 | foot.R, forearm.R |
  | walk | rot | all positive (no part closer) | 5.7 % worst, 6 frames | 5.0 / 1.1 | none |
  | walk | ik 1.0 | all positive | 6.5 % worst | 6.4 / 1.1 | shin.L, shin.R |
  Gaps in head lengths read ~2x on him (short head bone, Known errors): signs and frames hold, sizes not.
  Matches the user's grades: rot hand in face; ik wrists cross; feet on the floor (slide small).
- 2026-11-22: "before" copies (`characters/icewiz/before/`): only `wz_cast_shield_01` is his last
  settings (rot, joint bind, all bound). `walk_v1_00`, `roll_back_00`, `cast_overhead_v1_00` are the
  02:xx map-all bakes with the barb defaults (ik 0.35, bone_y, root + neck off). Not rebaked; user to say.
- 2026-11-22: head size by skin weights (plan order 7 method, head only): his head end = highest rest
  vertex whose strongest weight is the head bone (`pose_io.owned_top`), carried by the head bone;
  `body_check.head_end` says "mesh top" or "bone tail". icewiz: z 0.501 = the top of his whole mesh,
  13.1 cm above the head joint, 1.09 of his forearm (stick 0.60; a standard head at his 0.84 m skeleton
  ~8.5 cm). CORRECTED 2026-11-23: "includes the hat" was assumed, not looked at. A render of his
  base.glb shows a bald body, no hat: 13.1 cm is his real head (crown above the skull-base joint).
  His head is larger for his size than the stick's (stick 0.60 of the forearm, his 1.09).
- 2026-11-22: page server was running from `main` (Private checkout); restarted from the anim-suite
  worktree (same code until 9fd74e18). icewiz left at `ik` 1.0.
- 2026-11-23: plan 6.2. Step 1 (4b0fd445): ik targets into `map/placement.py`, locks pass. Step 2
  (5a22b228): `body` mode, checks placement / joint bend / loop seam, snapshots, dots. Changes found
  on the way, each from a measured number:
  - gap unit head lengths -> % of his own height, ranked by his closest approach: head length is not
    from the bone (4.7 cm), and his - stick alone measured proportions (his hanging
    hands nearer his body for his height: 19 % vs the stick's 29 %, same in every mode).
  - soft reach (`reach_soft` 0.05, body only): the hard stop at full stretch popped knees and ankles
    (accel 3x the stick's); with it 0 pops on both fixtures. ik keeps the hard stop (lock).
  - loop seam compares root-relative: a walk loop travels (raw first vs last 64 % of height).
  - wrist fix applies to the arms only (on the legs it would tilt a planted foot).
  Fixtures, rot / ik 0.7 / body (joint bind, all bound), his worst (stick's worst):
  | clip | mode | closest to body % h | wrist ° | elbow ° | knee ° | placement (limb) | foot slide % leg | pops |
  |---|---|---|---|---|---|---|---|---|
  | shield | rot | hand.R 4.9 (12.3) | 42 / 39 (42 / 41) | 129 / 113 | 56 / 53 | - | 1.9 (0.5) | none |
  | shield | ik 0.7 | arms 1.8 (6.3) | 66 / 76 | 98 / 80 | 5 / 2 | hand.R 0.24, ankles 0.12 | 3.1 (0.6) | foot.R |
  | shield | body | hand.R 3.3 (12.3) at f60 | 42 / 39 | 129 / 112 | 45 / 41 | 0, ankles 0.045 | 1.6 (0.6) | none |
  | walk | rot | forearm.L 12.3 (11.3) | 23 / 22 (16 / 24) | 70 / 61 | 69 / 68 | - | 5.0 (1.1) | none |
  | walk | ik 0.7 | forearm.L 11.6 | 43 / 40 | 16 / 3 | 55 / 56 | hands 0.17, ankles 0.09 | 5.7 (1.1) | shins |
  | walk | body | forearm.L 12.6 | 23 / 22 | 70 / 62 | 64 / 65 | hands 0.05, ankles 0.06 | 2.7 (1.1) | none |
  Reading: ik straightens his elbows and knees and bends the wrists (the user's "wrists bend around
  each other"); body keeps the stick's bends and wrists, wrists apart (6.2 % vs the stick's 6.9 %),
  feet slide half as much. Open for the grade: body brings the right hand to 3.3 % of height from his
  body at the end of the shield clip (stick 12.3 %): forward offsets scale by arm (0.48 of the stick)
  while up scales by torso (0.59), so a hand in front of the chest comes in closer.
- 2026-11-23: page bakes for the grade (5a22b228, joint bind, all bound): the 4 clips in `ik` 0.7,
  kept as snapshot `ik_07`, then in `body` (current). icewiz now `mode: body`. Angle check worst: ik
  44.4 / 33.5 / 76.6 / 33.6, body 9.8 / 9.9 / 14.4 / 10.0 (shield / walk / roll / overhead).
  | clip | mode | closest % h (stick) | wrists ° (stick) | elbows ° (stick) | placement worst | pops |
  |---|---|---|---|---|---|---|
  | roll_back_00 | ik 0.7 | upper_arm.L 5.9 (17.9) | 75 / 106 (40 / 57) | 3 / 96 (122 / 150) | hands 1.34-1.38 | 9 joints |
  | roll_back_00 | body | forearm.L 4.8 (12.2) | 62 / 67 (40 / 57) | 117 / 151 | 0.04 | none |
  | cast_overhead_v1_00 | ik 0.7 | arms 6.1 (5.8) | 53 / 58 (50 / 66) | 142 / 151 | hands 0.40 | 3 |
  | cast_overhead_v1_00 | body | hand.L 3.7 (9.6) | 40 / 51 (50 / 66) | 161 / 162 (159 / 160) | 0.02 | none |
  Elbows past the 150 limit in overhead on the stick too (159-160): the Kimodo clip folds further than
  the table's human limit. Roll: ik's hip-anchored targets go 1.3 arm lengths out of reach mid-roll.
- 2026-11-23: user: body and ik_07 "almost identical positioning", hands in an impossible place. Blender
  renders of the clip files (base.glb + split clip, workbench, front; script kept in the session
  scratchpad, not the repo) confirm the page: overall poses close; body keeps the stick's knee /
  elbow bends where ik straightens them (roll f45 ik near straight, body crouched). Shield f20 / f40:
  in body his palms are ON his face; ik crosses the forearms higher, hands above the face. The gap
  check did not flag it (hand.R closest 3.3 % only at f60): the stick's hands are as close to its own
  head point, and the check has no body thickness. Likely cause: his head is bigger for his size
  (1.09 of his forearm vs the stick's 0.60), so a hand at the stick's chest-relative place lands
  inside his face. Plan answers: `anchors: nearest` (head as an anchor, "built only if chest leaves
  the face gap wrong in 6.2": it does) and order 7 keep-out. User to choose.
  Renders: rest pose at first (Blender 4.5 glTF actions need `action_slot` set, not only `action`).
- 2026-11-23: user grade 6.2, icewiz, 4 clips: `body` (mapped) IS better than `ik` 0.7, but still some
  of the same imperfections (hands into the face in the shield clip). Kept: `body`. Open: the face.
- 2026-11-23: face, built and compared (user: "get all the way there, then assess the options"):
  - order 7 part sizes, source weights (`pose_io.part_sizes`, at bake time, not yet a rig step): per
    role a capsule along the bone, radius = 80th percentile of its vertices' distance. icewiz: head
    r 6.0 cm (13.4 long), chest 9.8, root 10.5, forearm 2.4-2.6, hand 2.5-3.0, thigh 5.2.
  - `anchors: nearest` (chest + head, head scaled by head size 0.83): little change on shield and walk (the
    stick's hands are about as close to its chest as to its head, so the chest anchor wins); on
    roll_back it jolts once keep-out is on (next entry).
  - keep-out (`body_parts: weights`): first the wrist only (palm stayed on the face), then the whole
    hand (palm centre and fingertip). Shield: 0 cm into his head or torso (was 3.1 head, 8.4 hips),
    0 pops; walk 0. Roll and overhead were not reported here: next entry. Capsules put his two hands
    4.8 cm into each other: real on the mesh, see the next entry.
  - measured cause of the face: the stick holds its hands 1.7-2.5 of its head lengths in front of its
    face at chin height; body puts his 0.6-1.1 of his in front at mid-face. His arms are short and his
    head big (against the stick: arm 0.48, head 0.83 in metres), so the stick's elbow bend on his arm
    cannot also keep the stick's hand-to-face distance. ik keeps the distance (hands further out) by
    straightening the elbows; body keeps the bend and the hand hugs the face (keep-out: just clear).
  - renders (front + side, Blender, of the clip files; scratchpad script): ik hands in front, arms
    near straight; body chest palm on the face; keep-out hands just clear of the face.
  Snapshots on icewiz: before, ik_07, body_chest, body_nearest, body_chest_keep; live: body nearest +
  keep-out. Not built: SAM part source (needs the SAM server and the user's label check), hands touching.
- 2026-11-23: user grade of live (`body`, nearest + keep-out), icewiz, against the old bakes (the
  compare-with pick per check was read off the user's words; 1 = body_chest, 2 = ik_07, 4-6 not named):
  1 shield: body_chest goes through his face, mapped does not, mapped's hands look good; the hand
  placement on the defence is still a bit off. 2 shield: mapped better than ik_07 ("looks weird").
  3 shield front: hands do not go through each other. 4 overhead: better than the compared bake (hands
  glitch in the face), moves a little weird, "good". 5 roll: very similar, "ok". 6 walk: arms maybe a
  little wider, not very noticeable.
  Same clips, body check from each run.json (inside = into his body, worst; "-" = not measured in that
  code; pops = acceleration / stick):
  | clip | nearest (655079a9) | chest + keep (2d9b4e18) | nearest + keep (live) |
  |---|---|---|---|
  | shield | hand.R 8.4 root, hand.L 2.1 chest | 0; hands 4.8 into each other | 0; hands 4.9 into each other |
  | overhead | hand.L 8.2 chest, forearm.L 4.5 root | forearm.L 2.0 root, hand.L 1.9 chest | same: 2.0, 1.9 |
  | roll_back | hand.L 7.1, forearm.L 7.1 head | forearm.L 6.7, upper_arm.L 5.7, hand.L 2.4 head; 0 pops | forearm.L 5.1, upper_arm.L 5.6, hand.L 2.3 head; POPS f19: hand.L 9.2x, hand_end.L 5.6x, forearm.L 4.6x |
  | walk | forearm.L 0.1 root | 0 | 0 |
  ik_07 and body_chest have no inside numbers (older code); their fixture-era shield figure is 3.1 head.
  Agree: 1, 2, 4. 3: the user saw none at speed; tested on the page's own clip (base.glb + view clip,
  all 60 frames, hand mesh against hand mesh, triangle crossings): the hands DO cross, f44-50 (7
  frames, 0.23 s), worst f48, in live and in chest + keep (f44-49). Without keep-out (body_chest,
  body_nearest) they never cross. So keep-out causes it: it pushes the left hand out of the face,
  into the right. ik_07: hands never cross, arms cross f12-43. The hands-touching rule is needed.
  Render: hands_cross_f48.png (session scratchpad). 5: the user saw nothing, the
  check finds a jolt in roll_back at f19 and his left forearm and upper arm in his head: keep-out moves
  only the hand, so the arm above it is not kept out. 6: on the walk fixture keep-out moves the hands
  out 0.3 mm on average, the widest reach is unchanged: not from keep-out.
  Kept: chest + keep-out (6c9e0484 on); nearest dropped.
- 2026-11-23: order 7 keep-out finished (user: "go ahead with the plan, document what we throw away").
  Mesh check first (new, every bake), it reproduced the shield (hands f45-49, ik arms f12-43) and found
  contacts the capsules missed. Causes found: hand capsule stopped at the hand bone, his fingers reach
  1.30 / 1.58 of it; radius p80 let the nose and palms through. Built: parts to the fingertips, radius
  p95, hand as one segment, hand / hand, elbow turn, smoothing. Fixture runs (skin crossing skin frames):
  | clip | chest | keep-out before (2d9b4e18) | + fingertips, pair, elbow, p80 | + p95 | + turn 45°, smooth 0.03 s |
  |---|---|---|---|---|---|
  | shield | hand.L/head 10-50, hand.R/torso 58-60 | hands 45-49, hand.L/head 14-20 | hand.L/head 10-50 | hand.L/head 49 | hand.L/head 49 |
  | overhead | hand + forearm / torso most of the clip, hand.R/head 53-56 | forearm.R/torso 1-46, hands 8-10 | forearm.R/torso 8-24, 37-46 | none | none |
  | roll | hands / head, forearm.L/head 18-25 | hand.R/head 54-60, hand.L/head 26-31, forearm.L/head 19-23 | same + POPS f21 forearm.L 5.7x | forearm.L/head 22-23, POPS f22 4.2x | forearm.L/head 20-23, hands 23, hand.R/head 58-60; 0 pops |
  | walk | hand.R/torso 82 | hand.R/torso 82 | hand.R/torso 82 | none | none |
  Hand split `even` 0.01 -> 0.0005 (the hand the body pushed moves back less): shield hand.L/head 173 ->
  27 crossing pairs, f49 only. Page bakes (icewiz, 14:27, full-detail mesh of the page's own clips, same
  frames as the bake's check): shield hand.L/head f49 (was hands f44-50, forearm/hand f44-47, hand.L/head
  f10, 14-19); overhead none (was hands f8-10, hand.R/head f56); roll forearm.L/head f20-23, hands f23,
  hand.R/head f58-60 (was hand.L/head f26-31, hand.R/head f54-60, forearm.L/head f19-22); walk none.
  0 pops on the 4 clips. Roll's angle check reads 40.3 (limit 40, LeftArm, f21): info in body mode.
  Cost: 81 s for the 4 clips in one batch. Known left: roll f20-23 left arm through his head (0.13 s):
  cause in the next entry (the source clip, and the push-out makes the shoulder worse). Overhead elbows bend less
  than the stick's (123 / 135 vs 159 / 160): fists kept further out of his chest.
  Snapshots: + `body_nearest_keep` (the bakes graded above). Tests 52 passed at 6c9e0484 (rigging locks unchanged).
- 2026-11-23: user grade after order 7 (ebb462a5 bakes, compare body_nearest_keep): shield hands ok,
  the block pose is off (hands at a slight angle, limp), no solution yet; roll: the arm looks unnatural;
  overhead: elbow change barely noticeable, hands bad, casting needs accurate hand motions.
- 2026-11-23: why the roll arm is wrong. Measured on the BVH (distance of the stick's arm segment to its
  head line, head -> HeadEnd; a human head is ~7-9 cm thick there):
  - the source is wrong: roll_back_00 forearm 2.9 cm, hand 2.6 cm at f18 (under 7 cm f18-19): the stick's
    arm goes through its own head. It has no head volume, so nothing shows.
  - other clips under 7 cm: roll_back_01 L hand f23-33 (min 1.8), roll_back_02 L hand f18-21 (0.1) and R hand
    f16-19 (0.7), roll_side_02 L hand f34-36 (4.8), dodge_roll_v1_01 L hand f1-9 (2.5). Never under 7 cm:
    roll_side_00 / 01, dodge_roll_v1_00 / 02, wz_cast_shield_00-02, cast_overhead_v1_00-02, walk_v1_00-02.
  - the stick's upper arm is forward and near level: 16° up at f15, 2° at f19, -44° at f27, elbow bent 122-109°.
  - keep-out makes the shoulder worse: f19 upper arm 49° up (stick 2°), then across his midline at f20-24
    (f21: -0.37 across, stick +0.19), elbow 64° (stick 115°), upper arm 3.1 cm from his head line (no
    keep-out: 8.2). It carries the hand round the far side of the head the stick goes through.
- 2026-11-23: why hands look limp. 0.0° finger motion in all 18 clips checked (the BVH has all finger
  joints; Kimodo leaves them still). Wrists do move (shield L 48, R 89°; overhead 107°). The hand's
  shape never changes: it can not form a block palm, fist or cast gesture. icewiz's rig has one finger
  chain per hand (3 bones under the hand bone), undriven: a mitten. Nothing in the mapping fixes this.
  Ideas, none built: (a) a small library of hand shapes + wrist angles (block, fist, cast, grip) laid over
  parts of a clip; (b) generate with a hand-aware source; (c) more finger bones on his rig.
- 2026-11-23: source check built (f79dc79f). Matches the Blender numbers (roll_back_00 f18-19, forearm 0.18,
  hand 0.16 head lengths). Library: 58 of 312 clips flagged (51 hand in head, 9 forearm in head; greatsword_sweep,
  parry_v1_00 / 02, sword_combo, sword_slash and wz_death_00 hand in torso). Rolls: 5 of 9 flagged; clean:
  dodge_roll_v1_00 / 02, roll_side_00 / 01. Casts 0 of 21, walks 0 of 9.
- 2026-11-23: 6.3 barb. Snapshot `before` (his ik 0.35, bone_y bakes), then body, joint, bind root + neck,
  body_parts weights (icewiz's). 7 clips: 4 minus roll_back_00, plus dodge_roll_v1_00 and roll_side_00 and two
  random clean ones (ma_combo_00, idle_v1_02, seed 63). Thinned-mesh crossing frames, old -> new:
  shield 38 forearm.L/torso, 8 hand.L/head -> 3 hand.L/torso, **20 arms (forearm / forearm, f14 worst; old 1)**;
  overhead 47 forearm.R/torso, 8 hands, 8 hand / head -> 13 forearm.R/torso, 1 hand.R/torso; dodge_roll 9
  hand.L/head, 2 forearm.L/torso -> 6 hand.L/head; roll_side 12 hand / head, 9 torso -> 2 hand.R/torso; ma_combo
  75 hand / head and many torso -> 0; walk, idle 0 -> 0. 0 pops on all 7. Angle check over 40: overhead
  43.6, ma_combo 43.9 (info in body mode). icewiz dodge_roll_v1_00: hands 4 frames, hand.L/head 10;
  roll_side_00: none. Replacement for roll_back_00: roll_side_00.
  Not done in 6.3: settings fingerprint for map all; the demon (no neck role, so body mode refuses him; keeps his
  settings); forearm / forearm keep-out (the hand pair does not cover it).
- 2026-11-23: user grade of barb (9512715f): shield ok, forearm crossing hard to see (forearm keep-out not
  needed for now); roll_side_00 natural, good swap; ma_combo: not fully extending, head buried in the chest;
  walk: looks sassy, the stick does not; "very triangular shape we are not fully accounting for". The
  comparison with `before` was not understood for ma_combo and walk, so not graded against old.
- 2026-11-23: barb measured against the stick for that grade (joint positions of the page clips, every frame;
  median unless said; stick / old ik / new body). All three complaints show; none is one of our checks:
  - feet too close for his hips: walk ankle gap in hip widths 1.83 / 1.62 / 1.43 (his rest 2.06). His hips are
    wider for his legs (0.298 of the leg, stick 0.235); body mode scaled the sideways foot position by leg
    length only (0.426 of the leg, stick 0.430). Hip tilt range same (12.8 / 12.0 / 12.3°).
  - head pitched further off the torso line: ma_combo 20 / 41 / 41°, walk 11 / 22 / 23°, shield 10 / 21 / 23°
    (his rest 6°). Head top above the neck, in torso lengths: ma_combo 0.57 / 0.48 / 0.44, lowest 0.33 / 0.17 /
    0.12 (rest 0.59). Same in the old bakes, so not from body mode. Cause not proven; suspect the head's bind
    (no joint below it). The angle check does not list the head.
  - legs never straight: least knee bend walk L 4 / 2 / 17°, R 3 / 2 / 15°, shield L 5 / 2 / 18°. Suspect
    `reach_soft` 0.05 (a leg at full reach is pulled to ~98 %); not proven. Elbows do extend (ma_combo least bend L
    25 / 3 / 28°, R 73 / 47 / 70°).
- 2026-11-23: skin weights check (`rig/checks/weights`) on both, edges with a weight jump > 0.3: icewiz v1 (UniRig, never
  reweighted) 1.639 % (p99 0.373); barb UniRig 1.949 % (0.401); barb now (heat 0.5 + rehome) 0.24 % (0.163). Loose verts
  0 on all three (barb's 752 came from the heat run, not UniRig). icewiz was never run through this check or a pose
  sheet. The `reweight` check's limit, 1.95 %, is barb's bad number, so icewiz passes it; it is info only.
- 2026-11-23: refactor step 0. Motion and number locks: `tests/rig_bakes.py` (44 cases, 2.9 MB, 138 s to run; record with
  `python tests/rig_bakes.py record`, never overwrites), `test_rigging_motion_locks.py` (1e-9). New fixtures: barb walk, shield;
  anun2 walk; demon with a G1 and a gargoyle clip (`make_rig_fixture.py ... [source]`). Arm loop dump
  `rig_locks/arm_loop_icewiz_shield.npz`. `bake/compare`. Snapshot `pre_refactor` on icewiz (6) and barb (7). Rules test
  `test_library_rules.py`, no folder on yet.
- 2026-11-23: refactor step 0b, arm loop as separate whole-clip steps (scratch, not kept), template order of STRUCTURE: icewiz 4
  clips, barb 2, arm cap 35, hand_rotation 0.5: arms' final rotations off by 4e-15 at most, every round's trace 9e-16.
  The stick's copied matrices are not exactly orthonormal (1e-6): keep the order of the products or the locks fail.
- 2026-11-23: refactor steps 1-5. Every motion lock within 9e-15 (47 cases now: + ankle missing x2, arm straight up, recorded on
  5772d567), every number the same. Rig steps equal the old scripts (6 humans' parts, weights 0.0). Page bakes equal pre_refactor
  (0.0000 deg, 0 numbers; scratch bakes of icewiz shield, barb walk). Data: body.json x7, character.json x7 (old: .old.json).
  `map/mapped.py` goes in step 6.
- 2026-11-23: refactor step 6, map/checks. Number locks the same on 47 cases; 58 of 312 clips flagged as before; skin crossings (counted in
  Blender on the fixtures, no bake) equal pre_refactor on icewiz shield, roll and barb shield. run.json: one entry per check; old bakes
  read through `bake/compare.new_names`. `map/mapped.py` gone.
- 2026-11-24: refactor steps 7-8. `bake/` (one, all, pod, compare), `blender/` (runner, edit_rig, read_write, skin); every rule test on for every folder; files =
  STRUCTURE (74) with 11 not built. Whole path run in Blender's memory, nothing saved: keys read back within 1e-7, icewiz shield's numbers equal
  pre_refactor. Not run: a bake to disk through `bake/one`, `bake/all` and the split; the pod; the gargoyle converter (no source).
- 2026-11-24: PLAN #1 source validity. `BodyType.joined()`; `crossing.own` is general assumed tubes (radius = share of segment
  length, margin 1.0 thinner-radii, min 2 frames); hands-together aside; arm-only own_top/own_trunk gone. `bake/all.source_problems`
  VERSION 2; bend/jolt/slide/loop run, mark only on crossing. Rolls vs old arm-only: back 00/01/02, side 02, dodge 01 still FLAG;
  side 00/01, dodge 00 still CLEAN; **dodge_02 now FLAG** (hand.L through thigh/shin — old check only looked at head/torso).
  Mark only, not block. Assumed tubes; Kimodo skin added 2026-11-25 as method=mesh.

- 2026-11-25: PLAN #1 mesh method. Kimodo SOMA skin in `sources/soma_skin/` (npz + offsets). `crossing` setting
  `method=tubes|mesh` (default mesh). `mesh_cm` 2.0, same `frames` min-run. `sources/soma_body.py` poses the skin;
  mark skips joined + hands + upper_arm/chest. bake/all VERSION 3. Tubes path unchanged.
- 2026-11-25: penetration paint. `skin.crossings` optional `only` + `return_faces`; `bake/paint_crossing` sidecar;
  anim web build paint / show penetration. Proof icewiz `roll_back_00` f20 forearm.L/head cut=434=crossings.
- 2026-11-28: PLAN_place_proportions.md built. `place` keeps `root_height`, `blend` (human_ik, human_rot); `human` places by
  `proportion` (sizes: base, corrections {axis, size, per}) then `anchor` (near / far, bend, hand direction). Root and feet: base
  `leg`, across x `hips`/`leg`, lift by leg; hands: base `arm`, across x `shoulders`/`arm`. Widths `shoulders`, `hips`
  (`half_shoulder`, `half_hip` gone); `measure.sizes` = every width of the type. `root_loc` on `human` = switch "place root" off.
  Settings `contact_near/far` -> `anchor_near/far` (rig_bakes case names kept until the locks are recorded again).
  Part `root` -> `pelvis` (root = the role, `pose.root`); files written before read as `pelvis` (`body_type.current_names`,
  `compare.renamed_parts`), roles_hash of the file as written, so no bake goes stale.
  Tests: rename alone left every lock but `human`'s equal (rot, ik, demon, g1, gargoyle: 43 cases). The 25 `human` cases
  change by design; not recorded again until the user's grade. Fixtures, median: barb walk ankle gap in hip widths
  (thigh joints) stick 3.43, leg only 2.69, now 2.87; icewiz 3.71. Foot slide worst (% leg) barb L/R 2.14 / 2.33 (was
  2.15 / 1.52), icewiz 2.69 / 1.77 (2.72 / 2.0).
- 2026-11-28: `proportion` setting `spread` (user): corrected direction times it, default 1 (locks unchanged); page per use,
  "place feet proportion.spread" widens or narrows the feet from the hips. tests: test_rigging_checks pass; rules only the 4 old.

- 2026-12-03: kinref into the library (PLAN_kinref_in_library.md). `sources/kinref`, `blender/kinref_target`,
  `bake/kinref`, `pod/kinref/`, `adopt`, `Pose.given`, `bake/one --template/--off/--from`, `human_kinref`. Same as before:
  barb target files vs `pod_sync/20261129_kinref_all/in/barb.npz` 0.0 (joints, verts, weights); pod inputs vs
  `20261203_kinref_moves/in` and `in_geo` <= 0.0004 cm (BVHs read back); rebake from the existing results vs snapshot
  `kinref_moves` 66/66 and `kinref` 7 sampled, one frame shifted: quaternions <= 1.5e-6, root <= 1e-6 m; back.py through the
  library vs `kinref_moves` and `r2et` 0 diff. Pod run itself not tried yet.
- 2026-12-03: kick tweak (copy way `toward`, hips, spine, spine2, chest, thighs). Kicking leg at the stick's highest ankle,
  6 kicks (r3a low/mid/high, r2 roundhouse none/endeff/fullbody own): thigh lift share 0 / 0.5 / 1 / stick e.g. high
  13.8 / 15.8 / 17.9 / 17.9, lean 48.5 / 51.4 / 52.4 / 52.4; share 1 equals the stick on all 6; knee bend and foot-to-shin
  the same at every share; shins into trunk 0 cm. Crossing check: shins vs trunk added; locks got the two shin entries
  only (43 files, insertions only); tests back to the old 29 failures (4 rules, 25 `human` locks).

## Tried and dropped

- `axis_error` > 45° as the bind skip list (2026-11-21): the Kimodo rest has every bone along +X, so
  every bone reads ~90°; blind to the hip fold. The pose check catches the fold instead.
- Experiment 3, the IK blend set from one arm-length / height ratio (2026-11-22, not run): one number
  cannot fit width, reach and head size at once. Replaced by body mode (plan order 6).
- Choosing a mode by the angle check (2026-11-22): rot scored 0.3° on icewiz with the hands in his face.
  The angle check cannot see where hands land. See PROCESS_anim_web.md, Tried and dropped.
- `ik` as the human mode (6.0, 2026-11-22: ik_body 0.7, 1.0): 0.7 the best of the old modes, but the arms
  straighten, wrists bend around each other, hands up to 1.3-1.4 arm lengths off in the roll, 9 joints
  pop in the roll, his arms cross f12-43 in the shield. `body` beat it in the user's grade.
- `rot` as the human mode: hands end up in his face (short arms, angles copied).
- `anchors: nearest` (chest + head placement, closer counts most; settings `anchors`, `anchor_falloff`;
  code 655079a9, removed 6c9e0484): shield and walk barely change (the stick's hands are as near its
  chest as its head), and with keep-out the roll jolts at f19 (hand.L 9.2x). Retry only with a source
  whose hands hold to the head.
- Head size as a scale for anything (head_ratio 0.83, measured for nearest): not used any more. UniRig's
  head bone is 4.7 cm long; the head end is the top of the mesh it owns (13.1 cm). His mesh has no hat.
- Keep-out of the wrist only: the palm stayed on the face (first version, before 2d9b4e18).
- Keep-out of wrist, palm centre and fingertip as three points, two passes: the soft floor is not
  idempotent, the second pass pushed a hand already on the surface out again. One pass; now one segment.
- Keep-out of the hands only: the other hand ends inside it (hands through each other, shield f44-50).
- Hand capsule to the end of the hand bone (fingers outside it) and radius p80: crossings not prevented
  (shield f10-50, roll hand.R/head f54-60). p95 and fingertips fixed most.
- Elbow turn up to 100°: in the roll it hit the limit then flipped 119° in one frame (forearm.L 4.2x).
  45° + smoothing: 0 pops. Wider turns with smoothing 0.03 were mixed in the roll
  (forearm.L/head: 45° 4 frames / 749 pairs, 70° 3 / 466, 100° 3 / 611; hands crossing 1, 2, 2 frames); no
  turn at all 5 / 654, and overhead forearm.R/torso crosses 3 frames without it.
- Smoothing 0 s: pops (roll forearm.L 4.1x f21). 0.05, 0.07 s: no pops, more crossing left (roll
  hand.R/head 109, 221 pairs against 29 at 0.03).
- Wrist / ankle hand_rotation on legs: turned the feet; arms only.
- Hard stop at full reach: pops knees and ankles; `reach_soft` 0.05.
- Gap in head lengths, and his-minus-stick: measured proportions, not contact. % of height, ranked by
  his closest.
- Loop seam not root-relative: failed every travelling clip.
- Reading or rendering `bakes/<clip>/animated.blend`: can be an older bake (Known errors).
- Keep-out on a clip whose stick goes through its own head (roll_back_00): pushes the hand round the far side,
  the shoulder swings 49° up and across the body. Not a fix for a bad source: check the source first.
- Feet across by `half_hip` as a replaced axis, `across` choice setting (2026-11-27): replaced by `proportion`'s base +
  correction (plan: no replaced axis, no method choice).
- `proportion` reading a fixed point's offset (feet, root) in each frame's trunk directions (2026-11-28, not kept): as the hips
  turn, a planted foot's fixed offset is sized differently across and forward: slide worst barb 10.4 / 18.4 % leg (was
  2.15 / 1.52), icewiz 3.7 / 7.3. First frame's directions: 2.14 / 2.33. Limit: a clip that turns keeps the first frame's
  across for its stance.
- Trusting the eye at full speed (2026-11-23): 0.2 s of hands through each other was missed in a grade;
  use the mesh check and its frame numbers, then look at those frames.
