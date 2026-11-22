# Plan: rigging library (rig a character, map motion onto it, fit it to the body)

Written 2026-11-21, rewritten the same day after two reviews. Replaces the transfer part of
`~/.cursor/plans/animation_suite.plan.md` and `retarget_paths_knobs_d4334792.plan.md`.

Goal: every technique that made a character usable is a named step with declared settings, run from the
anim page, recorded per rig version, and checked by numbers. No character code, no bone numbers in code,
no hidden defaults.

## State today (feat/anim-suite, 2026-11-22)

| Order | Part | State |
|---|---|---|
| 1 | rig/version.py, settings.py, v1 imports | done: barb, demon, icewiz, anun0-3 |
| 2 | character files + migration | done; characters.json, fits/, DEFAULT_CHARACTERS, recipe.py, legacy.py gone |
| 3 | bind / transfer / pose_check pure, driver | done; locks equal the old bake within 0.1 (chest segment rule changed) |
| 4 | proportions at the reference pose | done (shoulder width from upper-arm heads); measured only, not used |
| 5 | runner, roles_walk, reweight, rehome_orphans, manual, Rig section, stale flags | done |
| 6 | fit motion to the body (`mode: body`), steps 6.0-6.3 | **next** |
| 7 | body thickness + keep-out (SAM and skin weights) | only if limbs still hit the body after 6.2 |
| 8 | rollout: human template -> the mode graded best, map all on the pod | after 6.3 |
| 9 | add_bone geometry + sam (move_pivot done, demon oracle 1 mm; add_bone joint done) | not built |
| 10 | transfer_weights, blur_weights, reparent, copy_skeleton | not started |
| 11 | experiment 2 (shared idle as reference pose) | not run. Experiment 1 done (bind_axis joint, a setting); experiment 3 replaced by order 6 |
| - | PROCESS_rigging.md | not written; method + tried-and-dropped so far in PROCESS_anim_web.md |

Data lives under generated/bosses/characters/<id>/ (generated/bosses/** is git-ignored in every
worktree; a new top-level generated/characters/ showed untracked in the Boss worktree).

Measured 2026-11-21, first 40 of the 312 Kimodo clips: `Jaw` rotates at most 1.1° (median 0.4), eyes
3.7° (0.5), `Head` 46° (20). Kimodo does not move the jaw or eyes. An added jaw or eye bone is posed
(held, e.g. jaw closed) or procedural, never driven by the clip.

## Rig histories (become the v1 records)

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

## Library layout

```
tools/boss_sprite_pipeline/rigging/      (was rigmap/)
  roles.py          the role list + chains (arm = upper_arm-forearm-hand, leg = thigh-shin-ankle, wing, tail, fingers)
  sources/          one file per motion source: labeller, converter, rest convention
    soma.py           Kimodo/SOMA (rest along +X; jaw and eyes static)
    g1.py             uses g1_to_bvh.py
    gargoyle.py       uses gargoyle_to_bvh.py
  settings.py       Setting(name, type, default, range, doc); resolve() records each value's source
  rig/              rigging a character: slow, once per character
    version.py        rig version = glb + roles + bone list + record; the only code that numbers versions; import_v1
    steps/            one file per step; each declares its settings and its checks
      unirig.py  roles_walk.py  reweight.py  transfer_weights.py  blur_weights.py
      reparent.py  move_pivot.py  add_bone.py  rehome_orphans.py  copy_skeleton.py  manual.py
    checks/           numbers + optional image, each marked gate or info
      weight_jumps.py  owner_map.py  stretch.py  pose_sheet.py
  map/              mapping motion: pure maths, no Blender
    skeleton.py       (was bvh.py)
    match.py
    proportions.py    (was fit.py) measured at the one reference pose
    bind.py  transfer.py  pose_check.py
    templates.py      (was recipe.py) human, demon
    pairs.py          source x character exceptions (demon + G1: skip the feet)
    character.py      the character file: load, validate, migrate
  blender/          the only folder that imports bpy
    runner.py         blender_run <step> <in.glb> <settings.json> -> out.glb + record.json, fresh process
    pose_io.py        read bone matrices, write poses
```

Renames: `rigmap` → `rigging`; `fit` → `proportions` (bind skips no longer come from it); `recipe` →
`templates` (copied once, never applied live); `creature` → `demon` (his settings, not a general
creature); `edits()` → `add_bone` placement `joint`; `legacy.py` deleted (becomes `sources/soma.py`).

## Data layout

```
generated/characters/<id>/
  character.json      current rig version + mapping decisions
  rig/v<N>/           rig.glb, roles.json, record.json   (v1 = today's rig, imported; points at the old file)
  bakes/<clip>/       run.json (rig version, resolved settings, pose check) + glb
generated/bosses/anim_library/   the clip index, stays
```

Nothing under `generated/bosses/` is moved.

## The rig version (where rigging and mapping meet)

A rig version is `rig.glb` + `roles.json` + bone list + `record.json`. The map side reads only that.

`record.json`: step, resolved settings with sources, input version, check results, who/when, and for
`manual` the reason. Roles live in the version because steps change them (`add_bone` adds `jaw`,
`reparent` changes parents).

A rig step is `vN + settings → vN+1 + record`. The chain is read by following input links back from the
current version; there is no separate chain list. Two steps from the same input are branches (heat and
smooth both from v3; keep one). A version becomes current only when accepted; accept is blocked until
every gate check in its record passes. One writer (`version.py`) assigns N, so the local lane and the
pod lane never take the same number.

Steps are one of two kinds:
- **weights-only**: same bone set. Existing bakes stay valid.
- **bone-set changing** (`add_bone`, `reparent`, `unirig`, `manual` when it changes bones): every bake
  and every outfit built on an older version is flagged stale on the page.

## The character file (decisions only)

`characters/<id>/character.json`:
- `rig`: current version, e.g. `v3`
- `template`: which template it was copied from (record only; editing the template later does not
  change the character)
- `mode` (ik / rot), `ik_body`, `root_loc`, `reference_pose`
- `bind`: per role, on/off, only roles that differ from the template
- `arm_cap`: upper arms (the fused-armpit fact is about that bone)
- `clavicle_damp`: one value for the pair
- `jaw_closed`: degrees, when the rig has a jaw

Not in it: pose-check angles, proportions, axis errors (results: they go in the bake's `run.json`, the
page shows them beside the decision for the open clip); the source skeleton (a property of the clip);
source × character exceptions (`map/pairs.py`).

`reference_pose` is one setting used by both `proportions` and `bind`: `frame1` (today, graded good)
or an idle pose file. Until a shared idle is the reference, the page shows proportions for the open
clip and does not save them.

Templates (`map/templates.py`):
- **human** = barb bake graded good 2026-11-15 (`barb/anim_test/retarget_ik2`): ik, IK body 0.35,
  bind on except root and neck, arm cap 90, clavicle 1, root on, frame1.
- **demon** = what the page sent the demon: rot, bind off, arm cap 35, jaw closed 14.

## Settings and checks

Every step and the map side declare their settings in `settings.py` form: name, type, default, range,
one-line doc. The page builds its forms from the declarations; the command line validates against them;
records store each resolved value with its source (template / character / panel). Calling `transfer`
without a required setting raises.

A check returns numbers plus an optional image, with its pass threshold in the declaration, and is
**gate** (blocks accept) or **info**. Pose check measures transfer (mesh bone vs stick); `stretch`
measures mesh damage (worst edge stretch over the pose sheet). Both on every bake.

## Rig steps

| Step | Kind | From | Proven on | Settings | Checks |
|---|---|---|---|---|---|
| `unirig` | bone set | `gpu_box/unirig_cli.py`, PROCESS.md §6b | demon, anunaki, barb, icewiz | pod (pod lane) | bone count |
| `roles_walk` | bone set (labels) | `rigfix/anun_roles.py` | anunaki, barb, icewiz | per-role override patch | required roles present, optional recorded, rest unmapped (stay at rest) |
| `reweight` | weights | `rigfix/rig_reweight.py` | barb: heat 0.5 | method heat / smooth, voxel %, iterations | weight jumps (gate), pose sheet |
| `transfer_weights` | weights | `fix_head_weights`, `fix_chest_weights` | demon | from roles, to roles, axis, inner / outer radius, protected role | owner map, stretch |
| `blur_weights` | weights | `fix_smooth_weights` | demon | passes, held-out role | weight jumps, stretch |
| `reparent` | bone set | `fix_wing_parent`, `fix_shoulder_parent` | demon | role → new parent role | owner map |
| `move_pivot` | bone set | `fix_jaw_hinge.py`, pivot part of `fix_head_weights` | demon jaw, skull | role, target (geometry top / sole / point) | pose sheet; independent of any weight cut |
| `add_bone` | bone set | see placements | demon wings, jaw | placement, parent role, falloff near / far, fades | pose sheet, check sheet |
| `rehome_orphans` | weights | `explode2/fix_neutral_bone.py` | barb loincloth | none | 0 verts on `neutral_bone` (gate) |
| `copy_skeleton` | bone set | `outfit_skeleton.py` (proxy heat), swordsman scratch (nearest) | swordsmen (rough) | method, voxel %, scaling, facing | 0 unweighted (gate), pose sheet. Out of every template until a pose sheet is accepted. |
| `manual` | either | — | barb repaint, demon hand roles | glb, reason | all gate checks of the declared kind |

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

What worked and what did not (heat 0.5 over smooth 150, no hand-mapping UniRig bones, no box weighting,
lit two-view SAM, fresh-process verification) goes in `PROCESS_rigging.md`, Method and Tried and dropped,
not repeated here.

## Map functions

| Function | Today | Change |
|---|---|---|
| `skeleton`, `match` | `bvh.py`, `match.py` | renamed / kept |
| `proportions` | `fit.py`, rest pose | at `reference_pose`; shoulder width, chain length ratios. `axis_error` dropped (tried 2026-11-21: Kimodo rest gives ~90° everywhere; blind to the hip fold) |
| `bind` | in `retarget_bvh.py` | pure function; per-role flags from the character file; the hard-coded neck skip removed |
| `transfer` | in `retarget_bvh.py` | pure function: rotation delta, IK chains from `roles.py` (not typed `LeftArm`), arm cap, clavicle damp, jaw closed |
| `pose_check` | in `retarget_bvh.py` | pure function, same numbers |

`retarget_bvh.py` becomes a driver: `pose_io` reads matrices, `map/` computes, `pose_io` writes.
`TARGETS`, the profile layer and the demon fallback defaults are deleted. `PAIRS` moves to
`map/pairs.py`. The command line takes a character file, like the page.

Pure functions get fixtures: source and target matrices for the locked clips, saved once from Blender,
so a refactor is tested without a bake.

## Migration (step 2)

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

## Locked references (tests)

Each lock is a recorded number within ±0.1°, not a ceiling.
- barb `barb_hit_heavy_01`, human template: env equals `retarget_ik2` (`tests/test_rigmap_recipe.py`);
  pose check 29.4 on the neck.
- the known failures stay failures: bind on the hips 149.3 (hips); bind off 153.3 (right forearm).
- neck bound (not skipped) on the same clip: angle recorded before the split, so the hard-coded neck skip
  cannot survive inside `bind`.
- demon: one named clip, per-bone angles recorded before the split.
- pair sets: demon 20, barb 22 (`tests/test_rigmap.py`).
- `transfer` without a required setting raises.

## Experiments (not defaults; judged by the pose check and stretch against the locks)

1. Bind by joint-to-joint direction instead of bone +Y axes. Judged only by the hip (149.3) and head
   angles with the hips not skipped.
2. A shared idle as `reference_pose` instead of frame1. Makes proportions a character property.
3. Replaced 2026-11-22 by order 6 (body mode): one ratio for the IK blend cannot fit width, reach and
   head size at once.

## Fitting motion to the body (order 6-8)

Added 2026-11-22. Order 1-5 organised the code and kept the motion identical (locks within 0.1°). This
is the first change to the motion itself: one new mapping mode, a few checks, two page controls. It
plugs into the library; nothing is rebuilt.

### Why

What the user sees on icewiz (`wz_cast_shield_01`, mode rot): shoulders slightly off, hands go into his
face, crossed hands are not symmetric.

Cause, measured 2026-11-22 (icewiz rig v1, one clip's run.json `bakes/wz_cast_shield_01`):
- The mapping copies joint angles. Fitting to the body is one height ratio (root travel) and, in ik
  mode only, total arm / leg length.
- icewiz against the stick, over height: arms 0.77, shoulders 0.83, legs 0.91. The same angles on
  shorter arms and narrower shoulders put the hands somewhere else.
- His rig is symmetric: left / right joints mirror within 4 mm, hands within 12 mm. The lopsided
  crossing is not the bones.
- NOTES_retarget_kimodo.md (demon, 2026-09) reached the same ceiling: same angles, joints 10 % of
  height apart; "past it lies copying end-effector positions". Never built. No other attempt in the
  notes (searched: relationship, anchor, egocentric, interaction).
- The angle check cannot see this. It scored rot 0.3° on that clip, so it was recommended. It counts
  every deliberate move away from the stick's angles as error.

### Today -> goal

| | today | goal |
|---|---|---|
| body fit | height ratio; arm / leg length in ik | every main joint measured; hands and feet placed relative to the body |
| per character | hand-tuned settings (barb ik 0.35, demon arm cap 35) | measurements, same settings for all |
| checks | angle per bone | + limb-to-body gap, left / right match, foot slide, placement error, joint bend |
| comparing | by memory | before / after side by side on the page |
| rollout | map all skips clips baked with older settings | settings fingerprint; map all rebakes them |

### How the new mode works (`mode: body`)

Spine, neck, head and clavicles keep the rotation copy (as rot today); hand rotation is the `hand_rotation`
setting (7). Arms and legs are placed:

1. **Measure both skeletons**, pose-independent: every bone length, shoulder half-width (chest to
   upper-arm head), hip half-width (root to thigh head), torso (root to neck), neck to head.
   - Stick: from the BVH offsets. The stick skeleton is identical in every Kimodo clip (OFFSET block
     hash equal on 3 clips, 2026-11-22), so it is one body.
   - Target: from the rig rest. His A-pose does not matter; lengths do not depend on pose.
2. **Describe each hand and foot relative to the body**, per frame, on the stick: its offset from each
   anchor (shoulders, chest, head, hips, the other hand; feet: hips and ground), in that anchor's own
   frame (so "in front of the chest" stays in front when he turns).
3. **Rebuild on the target**: each offset scaled by the matching measurement (from the shoulder by arm
   length; across the chest by shoulder width; from the head by neck-to-head), added to his own
   anchor. Which anchors, a setting (`anchors`):
   - `chest` (built first, the baseline): every hand from the chest, scaled across / up / forward by
     shoulder width / torso / arm reach; every foot from the hips. One anchor, nothing switches.
   - `nearest`: several anchors (chest, head, shoulder, other hand), combined smoothly with the
     closest counting most. Built only if `chest` leaves the face gap wrong in 6.2.
   - `ik` mode stays as the third comparison.
   - **Hands touching**: when the stick's hands are under 15 % of arm length apart, they are a pair:
     the point midway between them is placed first (by the rule above), then each hand at the stick's
     hand-to-hand offset, scaled by height. Further apart, each hand on its own; smooth change between
     15 % and 25 %. Two-handed grips hold and crossing is symmetric (both hands from one point).
4. **Reach it with his own arm or leg**: the existing two-bone IK. Out of reach: stop at full reach,
   recorded.
   - **Elbow / knee direction** (the IK pole). On the stick: shoulder S, elbow E, hand H;
     u = unit(H - S); bend = unit((E - S) - ((E - S)·u) u), the elbow's sideways offset from the
     shoulder-hand line, written in the chest's own directions (knee: the hips'). On the target: the
     same direction in his chest's directions, pole = his shoulder + bend. Only the direction is used,
     so no scaling enters. Arm nearly straight (|offset| < 2 % of arm length): keep the last frame's
     direction.
   - **Planted feet locked to the floor.** Planted = the stick's foot moves less than 2 % of its leg
     length per frame and is within 5 % of leg length of the clip's lowest foot height (both set on
     `walk_v1_00`). While planted, his foot stays where it was when the plant began: floor height,
     same place, same heading. 3-frame blend in and out at plant and lift. A lock the leg cannot
     reach shows in placement error.
5. **Arm cap** still applies after (the demon's fused armpit).
6. **Hips height** scales by leg length, not total height, so feet neither float nor sink.
7. **Hand rotation**, a setting (`hand_rotation`, 0 to 1): 1 = the wrist bend copied relative to the
   forearm (wrist always natural; default), 0 = the palm faces where the stick's palm faces in the
   world (aiming, casting), between = a blend. The joint-bend check flags wrists past their limit.

Settings (declared in `map/character.py`, so the page form gets them):
- `mode`: rot / ik / body
- `anchors`: chest / nearest (above)
- `anchor_falloff` (nearest only): how fast the closest anchor takes over. One value for all
  characters, chosen on the test clips, then locked.
- `hand_rotation`: 0 to 1 (above)
- rot and ik keep working unchanged; their locks still pass.
- Both placement methods stay, each configurable on the page and compared on the same clips with the
  same checks (decided 2026-11-22): `ik` (existing: arm-scaled target blended with hip-scaled by
  `ik_body`) and `body` (above). Neither is dropped until the user's grades say so.
- Where sizes come from (decided 2026-11-22): joint lengths from the rig's bones first (6.1). Part
  thickness (order 7) only if limbs still hit the body, measured both ways: SAM part labels and skin
  weights. Both built, both shown on the page, a per-character setting picks which one placement uses.
- Every body part is covered: hands and feet are placed; elbows and knees follow (IK, bend toward the
  stick's); spine, neck, head, clavicles copy angles and sit on his own skeleton; hips scaled by legs.
  Gap checks and keep-out apply to every limb part (upper arm, forearm, hand, thigh, shin, foot), not
  only the hands.

### Checks (on every bake, every mode)

All start as info (shown, not failing). Pass limits are set after the user grades 6.2, so the numbers
match what the eye says.

| check | measures | units |
|---|---|---|
| limb-to-body gap | closest point of each limb part (upper arm, forearm, hand, thigh, shin, foot) to the head point and torso line, against the stick's own gap | head lengths |
| left / right | on frames where the stick's hands mirror each other, how far the target's do not | % height |
| foot slide | target foot travel while the stick's foot is planted | % leg length |
| placement error | body mode: where each hand / foot landed against where it was sent | limb lengths |
| joint bend | each joint's bend and twist against its limit in `map/limits.py`; flags impossible bends (elbow or knee backwards, knee sideways, neck over-twisted) | degrees past the limit |
| angle check | stays; info in body mode (angles are meant to differ) | degrees |

Head point: head bone middle on the target; eye midpoint on the stick. Both drawn on the page for the
user to confirm (6.1).

### Files

| file | change |
|---|---|
| `rigging/map/proportions.py` | + pose-independent lengths and widths (the ratios stay) |
| `rigging/map/placement.py` | new: hand / foot targets for both methods: `ik` (moved here from transfer.py, same maths, locks hold) and `body` (anchors, offsets, elbow / knee direction, foot lock) |
| `rigging/map/transfer.py` | calls placement for ik and body, then the existing two-bone IK and arm cap; gets shorter |
| `rigging/rig/steps/body_parts.py` | new (order 7): labels mesh points by part, setting `source: sam \| weights`; part sizes into `body.json` in the rig version. SAM labels verified in the SAM suite. Lengths are not stored (computed at each bake) |
| `rigging/map/body_check.py` | new: gap, left / right, foot slide, placement error, joint bend |
| `rigging/map/limits.py` | new: one table of human joint limits per role (bend, side, twist ranges); a character overrides a role in its file (the demon's armpit). Data plus one function; `arm_cap` becomes one entry of it once 6.2 passes |
| `rigging/map/character.py` | `mode` gets `body`; `anchors`, `anchor_falloff`, `hand_rotation` |
| `retarget_bvh.py` | run.json: measurements, the new checks, settings fingerprint |
| `anim_web.py` | map all rebakes on a fingerprint change; before snapshots |
| `web/anim.html` | before / after side by side; joint and head-point dots; the new numbers |
| `tests/test_rigging.py` | invariants below |

Pod bake: no change (it packs all of `rigging/`).

### Tests

Automatic (no Blender, from the saved fixtures):
- **Scaled copy**: the stick mapped onto itself scaled 0.6 must give the stick's motion scaled 0.6,
  hands and feet exact (< 1 mm). Proves placement adds no error of its own.
- **Short arms**: the stick with arms shortened 25 %: a hand touching the chest on the stick touches
  the chest; a hand stretched out stays pointing the same way.
- **Mirror**: a mirrored clip gives a mirrored result.
- **Foot lock**: a planted foot stays within 1 mm of where the plant began, until it lifts.
- **Hands pair**: in a two-handed grip the hand-to-hand gap is the stick's, scaled, within 1 mm.
- **Elbow direction**: an arm straightening and bending again keeps its bend side (no flip).
- **Locks**: rot and ik bakes unchanged within ±0.1° (existing).

Visual (the user grades), clips `wz_cast_shield_01` (face, crossing), `roll_back_00` (big swings),
`walk_v1_00` (feet), `cast_overhead_v1_00` (reach up). All four exist on icewiz, barb and demon.

### Steps (order 6-8)

Each ends with the user's check. The next does not start before it passes.

6.0 **Groundwork**: the new checks (every mode), settings fingerprint, before snapshots, before / after
   view. Bake the 4 clips on icewiz, barb and demon with their current settings as "before".
   - User checks: before / after view works; the numbers agree with what he sees (hands in face shows
     a small gap number on icewiz).
6.1 **Measure**: lengths and widths on both bodies, dots and head points drawn on the page.
   - User checks: dots sit on the joints; head point sits in the head.
6.2 **Both methods on icewiz**: the 4 clips in `ik` at `ik_body` 0.35, 0.7, 1.0, and in `body`
   (`anchors: chest`; `nearest` added only if the face gap is still wrong).
   - User checks each against before and the stick: shoulders, face, crossing, feet. Then pass limits
     for the checks are set from his grades, and which method (or both, per character) is recorded.
6.3 **Barb and demon**: the same 4 clips, the method(s) that passed 6.2 (demon: comparison only, he keeps his settings).
   - User checks: no worse than their hand-tuned bakes. If the demon (wings, digitigrade legs) needs
     more, he stays on rot and it is recorded; it does not block the humans.
7. **Thickness, only if limbs still hit the body after 6.2**: body parts labelled by SAM
   (`face_parts.py` method) and by the skin weights (`owner_map.py`), both built and coloured on the
   page; part sizes from each; a per-character setting picks the source; keep-out gap for every limb
   part added to placement. SAM labels are verified by the user in the SAM suite before any size is
   taken from them (required, like every SAM output). User checks the colours, the sizes, then the
   clips with each source.
   - Joint limits enforced (placement clamps the bend after IK) only if 6.2 shows impossible bends in
     the joint-bend check; until then the check flags them.
8. **Rollout**: human template -> the mode graded best in 6.2-6.3; map all on the pod; the page lists worst numbers first;
   user spot-checks the worst.

Lean execution: one branch (`feat/anim-suite`), unit tests before each bake, bakes only of the 4 clips
until order 8, page used for every visual check (no rendered sheets unless asked).

### Known systematic errors (reported, not hidden)

Each shows as a number in run.json and on the page beside the bake, so it is read, not guessed:
- Out of reach: a scaled target past full stretch; the arm stops short (placement error).
- The stick has no mesh: its part sizes are standard human sizes written once in the code, marked as
  assumed (affects the gap check and keep-out).
- SAM: points hidden in every view take their nearest labelled neighbour's part (count reported).
- Parts as rounded tubes: robes, hats, the demon's belly are approximated (worst gap reported).
- Joint limits: flagged before they are enforced (joint bend).

SAM stays the part source to polish as we go (manual tweaks in the SAM suite when needed). The demon
stays on his settings; his three-segment legs do not fit the two-bone IK, so body mode is not for him
yet.

### Decisions (2026-11-22)

1. **Hips**: height and travel scale by leg length (body mode). Not a choice, the correct formula: today's
   total-height scale floats or sinks the feet when the legs are a different share of the height.
2. **Out of reach**: no special rule. The arm stretches straight toward the target and stops short; the
   shortfall shows in placement error.
3. **The robe** (order 7 only): counts as body (limbs stay off it) or only the body under it. Open.
4. **Demon**: stays on his current settings (rot, bind off, arm cap 35, jaw closed); all of them stay
   configurable. 6.3 shows him in body mode only for comparison.
5. **Default**: after 6.3, new characters start in whichever mode the user graded best.
6. **Before / after**: side by side.
7. **icewiz "before"**: his latest bakes (rot, joint bind, all bound).

## Page

- **Map panel**: per-role bind flags, arm cap, clavicle, jaw closed, mode, IK body, reference pose,
  root; forms built from the declarations; per-bone pose-check angle and stretch from the open bake
  beside each decision; stale bakes flagged.
- **Rig tab**: the current version and its input links back to v1; each registered step a button with
  its declared settings; local lane for Blender steps, pod lane for UniRig and SAM; check results and
  images under each new version; accept blocked until gates pass.

## Order

1. `rig/version.py` + `settings.py`. Import barb, demon, anunaki ×4, icewiz as v1 with their histories.
2. Character file + migration table above. Locked references pass.
3. Record the locks that need a before value (neck bound, one demon clip). Save fixtures. Split `bind`,
   `transfer`, `pose_check` into `map/`; driver deletes `TARGETS` and fallbacks. Locks pass within ±0.1°.
4. `proportions` at the reference pose.
5. `blender/runner.py`; steps `roles_walk`, `reweight`, `rehome_orphans`, `manual`; Rig tab from the
   registry; stale flags.
6. Fit motion to the body, 6.0-6.3 (section above).
7. Body thickness + keep-out, only if needed after 6.2.
8. Rollout of body mode.
9. `add_bone` (geometry, sam); `move_pivot` done. The sam path is proved by replaying it on the
   demon head against `rig/jaw/rigged_jaw_hinge.glb` (parents, role labels, weight checks). Then the
   barb jaw.
10. `transfer_weights`, `blur_weights`, `reparent`, `copy_skeleton` generalised from the demon scripts.
11. Experiment 2.

Done when: a new UniRig character is a copied template plus `unirig` and `roles_walk`, then map and
checks from the page with no code edit, and body mode passes the user's grade on the 4 test clips; the barb chain replays (manual steps included) to a rig that
passes its checks; the locks hold. The demon chain is done when a replay matches the hinge-glb oracle,
whatever the historical order was. Reproducing the demon is not required for the rest.

## Open

- The demon's rig-step order between 09-24 and 09-26 (only file times). Does not block anything.
- Twist (roll) in bind: added to order 6 only if a 6.2 problem is traced to twist.
