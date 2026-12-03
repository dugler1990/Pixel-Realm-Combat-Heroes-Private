# Refactor plan: the rigging library to its target structure

Written 2026-11-23, revised the same day after two reviews. From today's code (PROCESS_rigging.md, Library layout) to exactly
the structure below, **same motion**. Nothing new is built except
`map/pose.py`, `bake/compare` and the tests that prove the motion is the same. Everything else not done yet is in
PLAN_rigging_unfinished.md and runs after this.

**Status 2026-11-24: steps 0-8 built.** Left: `bake/compare` of the 13 page clips against `pre_refactor` (needs bakes, the user's go) and the
user's look at the page.

## Target structure (copy of STRUCTURE_rigging.md, which is the source)

```
rigging/
├── blocks/                        lowest level, knows nothing about bodies
│   ├── vectors.py                 directions and rotations
│   ├── shapes.py                  points, lines, tubes: distances, pushing apart
│   ├── limb_bend.py               bend a limb to reach a point
│   ├── smoothing.py               spread over time, ease into limits
│   ├── settings.py                how every number is declared
│   ├── step.py                    the shape every step has
│   ├── check.py                   the shape every check has
│   ├── paths.py                   where files live
│   └── commands.py                run and stop outside programs
│
├── body/                          what a body is
│   ├── part.py                    one part: bone, length, tube, joint limit
│   ├── body_type.py               parts, limbs, groups, what is joined
│   ├── body.py                    a body type with its own sizes
│   ├── motion.py                  a body's parts over every frame
│   ├── types/
│   │   ├── human.py
│   │   ├── demon.py
│   │   └── gargoyle.py
│   ├── label/                     which skin is which part
│   │   ├── from_skin.py           by the bone each bit of skin follows
│   │   └── from_sam.py            by SAM on pictures
│   └── measure/
│       ├── lengths.py             bones, limbs, torso
│       ├── widths.py              shoulders, hips
│       └── thickness.py           tube per part
│
├── sources/                       which joint is which part, per source
│   ├── bvh.py                     read a BVH file (text; bakes read through Blender)
│   ├── soma.py                    Kimodo stick
│   ├── g1.py                      Kimodo robot, converter included
│   ├── g1_skel.json               its skeleton, dumped from Kimodo
│   └── gargoyle.py                gargoyle clips (its converter needs Blender: blender/read_write)
│
├── rig/                           any model -> working rig + Body
│   ├── version.py                 numbered rig versions and their records
│   ├── glb.py                     read a rig's bones from its file
│   ├── run_step.py                run a rig step, make a new version
│   ├── steps/
│   │   ├── skeleton/
│   │   │   ├── make_skeleton.py   generate a skeleton (UniRig)
│   │   │   ├── find_parts.py      which bone is which part
│   │   │   ├── add_bone.py        add a missing bone
│   │   │   ├── move_joint.py      move the point a bone turns around
│   │   │   ├── change_parent.py   change what a bone hangs from
│   │   │   └── copy_skeleton.py   use another character's skeleton
│   │   ├── skin/
│   │   │   ├── bind_skin.py       which bone each bit of skin follows
│   │   │   ├── smooth_skin.py     soften the borders between bones
│   │   │   ├── move_skin.py       give skin to another bone
│   │   │   └── attach_loose_skin.py   skin on no bone joins its neighbours
│   │   └── import_rig.py          bring in a hand-made rig
│   └── checks/
│       ├── bone_count.py          did the skeleton come out complete
│       ├── parts_found.py         does every required part have a bone
│       ├── joint_moved.py         did the joint really move
│       ├── weights.py             loose skin, sudden jumps
│       ├── owner_map.py           picture of which bone owns which skin
│       ├── stretch.py             skin damage in test poses
│       └── pose_sheet.py          pictures of test poses
│
├── map/                           Motion on one body -> Motion on another
│   ├── match.py                   pair the parts of two bodies
│   ├── pose.py                    working pose: what the steps read and change
│   ├── template.py                an ordered list of steps
│   ├── character.py               body type, body, rig version, its differences
│   ├── pairs.py                   exceptions for one source on one character
│   ├── templates/
│   │   ├── human.py               today's body mode
│   │   ├── human_ik.py            the old ik mode
│   │   ├── human_rot.py           the old rot mode
│   │   └── demon.py
│   ├── steps/
│   │   ├── align.py               line parts up with the source
│   │   ├── copy.py                copy parts' rotation
│   │   ├── place.py               put parts where they go, by body size
│   │   ├── push.py                move parts out of each other
│   │   ├── swivel.py              turn a limb's middle joint clear
│   │   ├── limit.py               cap an angle or a reach
│   │   ├── solve.py               bend limbs to their targets
│   │   ├── orient.py              turn parts to their parent or the world
│   │   ├── hold.py                keep parts still
│   │   └── smooth.py              spread changes over time
│   └── checks/
│       ├── pose.py                angles off the source
│       ├── posture.py             stance off the source
│       ├── bend.py                joints past their limit
│       ├── reach.py               parts short of their target
│       ├── gap.py                 parts too close to the body
│       ├── crossing.py            parts through each other, tubes and real skin
│       ├── mirror.py              left and right uneven
│       ├── jolt.py                jumps the source doesn't make
│       ├── slide.py               planted feet moving
│       └── loop.py                loops that don't join
│
├── blender/                       the only place using Blender
│   ├── runner.py                  start Blender fresh for each job
│   ├── edit_rig.py                make the rig edits
│   ├── read_write.py              read rigs and clips, write animation
│   ├── skin.py                    skin weights and real skin crossing
│   └── render.py                  pictures for SAM, owner_map and pose_sheet
│
└── bake/
    ├── one.py                     one clip, one character
    ├── all.py                     every clip, redo what changed; the source check's cache
    ├── pod.py                     the same on a rented machine
    └── compare.py                 two bakes side by side, with numbers
```

## Rules

1. A folder uses only the ones above it. Only `rig/` and `bake/` call `blender/`. `body/` and the checks get their
   data handed in.
2. Steps and checks never name a body part. Names live in `body/types/`, `sources/` (which joint is which part),
   `templates/`, `character` and `pairs`. `find_parts` and `parts_found` may name parts: finding them is their job.
3. No number in code: every number is a declared setting. Plain 0, 1, 2, -1 are allowed; matrix positions, shapes and
   rounding digits do not count; tiny safety numbers have names in `blocks/`.
4. Steps never call each other; shared formulas live in `blocks/`.
5. Every check declares its limit, and whether it blocks or only reports.
6. Tests enforce 1 to 5.

## Changes made to the structure (user's ok 2026-11-23, in STRUCTURE_rigging.md)

1. **Working pose: `map/pose.py`.** What the map steps hand to each other; steps read and change only this.
   - per frame: every part's position and rotation
   - per limb, per frame: placed target (never overwritten), current target, eased target, bend direction, limb end's
     direction, push, swing
   - a limb is a list of parts, not always two bones (the demon's legs have three); `solve` stays two-bone in this plan
   - `Motion` stays the finished result. Without this file 5b-5d have nowhere to keep these, and the steps tangle again.
2. **The human template's order** (the one in STRUCTURE does not give today's motion):
   ```
   align   all
   copy    all
   place   root, limb ends (with their starting direction)
   repeat  3x, arms only, every round from the placed target
           push    hands out of core, then out of each other
           limit   reach
           solve   arms
           swivel  arms clear of core
           orient  hands
   smooth  pushes and swings, whole clip
   limit   reach
   solve   arms, then turn the elbow by the smoothed swing
   limit   arm raise, on the target; then reach
   solve   all limbs, with that elbow as the bend direction
   orient  hands only (feet stay as copied)
   ```
   Measured on icewiz shield, worst bone, if left out: the solve + swing after `smooth` 4.1°; the starting hand direction
   (round 1 takes it from the stick's hand through the chest, later rounds from the solved arm) 2.7°.
   `limit` reach (`reach_soft`) writes the eased target and leaves the target alone: `solve` bends to the eased one and aims the
   lower bone at the real one, `swivel` turns about the eased one, as today. Measured on icewiz's 4 clips, `body` without tubes:
   that way 4e-15 off at most; moving the target itself 0.65-0.76° off.
3. **Rule 2**: `rig/steps/skeleton/find_parts` and `rig/checks/parts_found` may name parts; finding them is their job.
4. **Rule 5 is tested too**: every check declares its limit and whether it blocks.
5. **Homes for loose files**: `g1_skel.json` beside `sources/g1.py`; `sources.label` / `get` in
   `sources/__init__.py`; the source check's cache (`check_all`) in `bake/all`.
6. "any animation -> Motion" and "converter included" (gargoyle): corrected as in step 3 and decision 2.

## Not built by this plan

Their place in the structure is kept for them; PLAN_rigging_unfinished.md builds them:
`label/from_sam` · `make_skeleton` · `move_skin` · `change_parent` · `copy_skeleton` · `add_bone` by geometry or SAM ·
`bone_count` · `owner_map` · `stretch` · `pose_sheet` · `posture` · `render` · enforced joint limits in `limit` · "redo
what changed" in `bake/all`. Eleven of these are files: no stubs, a file appears when it is built.

## Rules of the work

1. The motion does not change. Any step whose locks fail is not finished.
2. Values stay as they are; they only move into declared settings. No tuning, no fixes (barb's feet, head and knees wait).
3. One step below = one or more commits, each with every test passing. Nothing half-moved between steps.
4. Old code is deleted in the same step that replaces it. No second copy. One exception: `transfer.py` stays beside the new
   steps until the end of 5d, each mode run by only one of them.
5. A choice not written here: stop and ask.
6. Data on disk changes in the step whose code needs it, never later, each time with the user's go and the old file kept.
7. Locks are never loosened to make a split fit. Looser only with the reason written here and the user's ok.

## How "the same" is proven (step 0)

- Today's locks compare one worst angle per part (±0.1°), on 5 bakes. Too weak for this.
- **Motion locks**: every bone's matrix and the root's position, every frame, saved before anything moves:
  - icewiz 4 clips (shield, walk, roll, overhead) in `rot`, `ik`, `body`, `body` with tubes
  - barb `barb_hit` in `ik`; barb walk_v1_00 and wz_cast_shield_01 in `ik` and `body` with tubes (two new fixtures)
  - demon walk; anun2 walk_v1_00 in `ik` (new fixture)
  - one G1 clip on the demon (`g1_bugstomp1.bvh`; also the only motion lock of `pairs`), one gargoyle clip on the demon
    (`gar_Attack.bvh`, `root_loc` off). New fixtures; `make_rig_fixture.py` reads soma only today, gets a source argument.
- **Setting locks**: each setting on a clip where it changes the result. Every human is at arm cap 90, where it can not fire,
  and the demon's 35 does not fire on his walk (nor on shield, roll or overhead): the cap has no lock today. Measured,
  worst bone, icewiz:

  | Setting | Clip, mode | Changes |
  |---|---|---|
  | `arm_cap` 35 | roll: `rot` / `ik` / `body` without tubes | 4.8 / 8.4 / 14.5° |
  | `clavicle_damp` 0.5 | shield, `body` with tubes | 39.3° |
  | `hand_rotation` 0.5 | shield, `body` with tubes | 9.6° |
  | `root_loc` off | roll, `ik` | root 2.85 m, no angle |
  | `reference_pose` tpose; `bind_axis` bone_y | shield, `body` with tubes | 180°; 149° |
  | `ik_body` 0 (against 0.7) | roll, `ik` | 151° |
  | `reach_soft` 0; `elbow_straight` 0.5 | roll, `body` without tubes | 17; 27° |
  | `contact_near` 0; `contact_far` 0.3 | roll, `body` without tubes | 25; 40° |
  | `keep_out_smooth` 0 | roll, `body` with tubes | 23° |

  Not measured yet, find a clip for each in step 0: `keep_out_margin`, `jaw_closed`, `reference_pose` from an idle file.
- **Arm loop dump**: icewiz shield, per frame and round: placed target, hand direction, pushes, target, elbow, swing
  degrees; then the smoothed pushes and swings. A mismatch in 5d shows where it starts.
- **Number locks**: every check's output on the same bakes. `barb_hit` and demon walk have no frame time or ends, so the body
  checks skip them. The real-skin numbers need Blender: locked on the page bakes, not on fixtures.
- **Page bakes**: snapshot `pre_refactor` (`characters/<id>/snapshots/`) of the 13 bakes there are: icewiz wz_cast_shield_01,
  walk_v1_00, roll_back_00, cast_overhead_v1_00, dodge_roll_v1_00, roll_side_00; barb the same without roll_back_00, plus
  ma_combo_00, idle_v1_02. No new bakes needed: icewiz's first 4 (stamped 6c9e0484, made 5 minutes before the
  0.0005 hand split was committed) give today's pose and body check numbers exactly (0 of 1,299 differ); the other 9 are
  stamped f79dc79f, the last change to the code (not rerun). `bake/compare` against the snapshot at the end.
- Converters: one G1 and one gargoyle clip, no check: their inputs were not found (decision 5). Their clips' mapping is locked above.
- Pure locks run on the fixtures (no Blender). Fixtures, page bakes and converters need the Boss `.venv-bpy`.

## Steps

### 0. Locks and tools
- Record the locks above. `bake/compare` (two bakes of one clip, numbers side by side; replaces the scratch scripts).
- `tests/test_library_rules.py`: rules 1-5 of the structure, checked per
  folder; turned on for a folder when it is done.
- Done: locks pass on today's code; each setting lock fails when its setting is changed.

### 0b. Prove the arm loop
- Scratch, not kept, not in `rigging/`: the working pose and the arm part of the human template, as separate steps in the
  order above, on today's formulas. icewiz 4 clips and barb 2, `body` with tubes, against the motion locks and the dump.
- Moved to the front because it is the only part that can sink the design.
- Matches: go on. Does not: stop and show the user where. The locks are not weakened.

### 1. `blocks/`
| From | To |
|---|---|
| `settings.py`, `paths.py`, `proc.py` | `settings`, `paths`, `commands` |
| `map/linalg.py`, the `_unit` copies in `placement` and `keep_out` | `vectors` |
| `keep_out.closest`, `push_segment`, `turned`; `body_check._point_seg`, `_seg_seg`; `placement._point_seg` | `shapes`, once |
| `transfer.two_bone_ik` | `limb_bend` |
| `keep_out.smooth`, `soft_floor`; `transfer.soft_reach`; `placement._smooth` | `smoothing` |
| the rig step shape (`rig/steps/__init__`), the check rules (`rig/run_step.evaluate`) | `step`, `check` |

Done: one copy of each formula; rules on for `blocks/`.

### 2. `body/`
| From | To |
|---|---|
| `roles.py` (parts, chains) | `part`, `body_type` (with the old-name translation), `types/human`, `types/demon` |
| `map/limits.py` | joint limits on `Part` |
| `sources/gargoyle.py` joints | `types/gargoyle` (parts) |
| `proportions.py` | `measure/lengths`, `measure/widths` (the copies in `body_check` deleted) |
| `parts.py`, `pose_io.part_sizes`, `pose_io.owned_top` | `label/from_skin` (which skin) + `measure/thickness` (tubes) |
| his matrices per frame, the stick's matrices per frame | `Motion`; the stick is a `Body` |

- Tubes are saved with the rig version (`body.json`) instead of being computed in each bake (agreed 2026-11-22). Same values.
  `body.json` also says which label made the tubes (`skin` now, `sam` later), so both can be kept side by side.
- `blender/skin` is built here (the Blender half of `from_skin`: read the skin, hand it in), not in step 7.
- Data: `body.json` for the 7 existing rig versions, written by a script after the user's go. `rig/run_step` writes it for
  new versions; `pod/bake.py` sends it (today: rig, roles, map only); the `--rig --roles --map` form takes it too.
- Done: `Body` and `Motion` built from a fixture equal today's numbers; rules on for `body/`.

### 3. `sources/`
- `bvh.py`: the text reader, for the page and the clip checks: replaces `skeleton.load_bvh`, `frame_time` and
  `source_check.read_bvh`.
- Bakes keep Blender's reader (`pose_io.read_clip`, to `blender/read_write` in step 7). Text positions match it (0.002 mm, shield);
  rotations do not: Blender gives each joint its own bone axes, and `align` uses them (`bone_y`; head, hands and feet in
  `joint`). Copying its axis rules is not part of this.
- `soma`, `g1` (+ `rigfix/g1_to_bvh.py`), `gargoyle`.
- Done: text positions equal the Blender reader's on every fixture clip (0.01 mm); source check flags the same 58 of 312.

### 4. `rig/`
| From | To |
|---|---|
| `roles_walk` + `rigfix/anun_roles.py` | `steps/skeleton/find_parts` |
| `add_bone` (joint way), `move_pivot` | `steps/skeleton/add_bone`, `move_joint` |
| `reweight` heat, `reweight` smooth (`rigfix/rig_reweight.py`) | `steps/skin/bind_skin`, `smooth_skin` |
| `rehome_orphans` (`explode2/fix_neutral_bone.py`) | `steps/skin/attach_loose_skin` |
| `manual` | `steps/import_rig` |
| required roles, pivot moved, `checks/weights.py` | `checks/parts_found`, `joint_moved`, `weights` (its Blender half to `blender/skin`) |
| `blender/ops.py` | `blender/edit_rig` |
| `version.py`, `glb.py`, `run_step.py` | stay |

- `outfit.py` calls `rig_reweight.py`, `anun_roles.py` and `fix_neutral_bone.py`: switched to the library's steps in the
  same commit, then those three scripts are deleted. Outfits have no rig versions, so each step's work is a plain function
  (glb in, glb or parts out) that both `run_step` and `outfit.py` call. `pose_render.py`, `weapon_grip.py` and others read the
  old roles format (`arm_l`, `leg_l`): `find_parts` still writes it for outfits.
- `version.set_current` imports `map/character` (breaks rule 1): moves to `map/character`.
- `roles_style` in the templates: nothing reads it, deleted. `canonical`'s `demon_hand` style is used only by `migrate.py` and
  tests: goes with `migrate.py` (step 7).
- No old-step-name table: all 7 records on disk are `import`, which keeps its name.
- Done: `find_parts` gives what `anun_roles.py` gave on the 6 humans (the demon's parts were labelled by hand); the steps give
  the same weights on barb's rig; an outfit's roles and rig steps give the same files.

### 5. `map/` steps (the core)
Order matters; each part passes the motion locks before the next. `map/pose.py` first, then `template.py` (it runs the steps
and the `repeat`; steps never call steps). Until 5d `mode` stays in the character files and picks the engine for that mode.

| Part | Steps | Template | Deleted at the end of the part |
|---|---|---|---|
| 5a | `align` (`bind.py`), `copy`, `hold`, `limit` (arm raise on the bone), root by `place` | `human_rot`, `demon` | the `rot` branch |
| 5b | `place` (source limb / hips blend), `limit` (arm raise on the target), `solve` | `human_ik` | the `ik` branch, `placement.ik` |
| 5c | `place` (body sizes, floor height), `limit` (eased reach), `solve` (bend direction), `orient` | `human`, tubes off | the rest of `placement.py` |
| 5d | `push`, `swivel`, `smooth`, and the `repeat` in the template | `human` | `keep_out.py`, `transfer.py` |

- 5d is the hard one. Today, in one frame: both hands pushed out of the body, then out of each other, arms bent, elbows
  turned; 3 times, each time **from the placed target**, because the hand's tilt follows the forearm. Then a whole-clip
  blur of the pushes and turns, and a second pass that poses. As steps: the repeat reads the placed target, not its own
  last output, and `smooth` blurs what `push` and `swivel` changed (the working pose's pushes and swings), not the positions. Proven in
  0b; checked against the dump.
- `orient` copies the wrist bend for hands only. Feet keep their copied rotation (turning them tilts planted feet).
- `limit` (arm raise): in `body` it already runs after the smoothing and before the last solve, as in the template.
- `place` gets the parts it measures from (chest, neck, head, hips) from the template, none is built in, so a source without a
  neck (G1) can be handled later. Today's refusal stays: a template whose part is missing raises.
- Parts named in code today (hands, forearms, upper arm against the head only, last 15 % of the forearm) become
  template data.
- `character.py`: `mode` becomes a template name; only differences from the template stay in a character file.
  Per character: follow the template live (default), or keep its own frozen values (a full copy, as today).
  A difference can also switch a step off (tubes off = `push`, `swivel`, `smooth` off). `pairs.py` stays. `match.py` pairs two
  bodies.
- Data, in 5d's last commit, after the user's go: the 7 character files, by a script once, old ones kept as `.old.json`. The
  Map panel changes in the same commit. The `main` folder's copy can not read them until this branch is merged (it
  already refuses barb and icewiz).

  | Character | Today (template, mode) | Becomes |
  |---|---|---|
  | icewiz, barb | human, `body`, tubes | `human` |
  | anun0-3 | human, `ik` | `human_ik` (on `human` they would get keep-out) |
  | demon | demon, `rot` | `demon` |

  Template values: `human` = icewiz's and barb's (bind on for all, `bind_axis` joint, tubes on; the rest today's defaults);
  `human_ik` and `human_rot` = today's `human` template (`ik_body` 0.35, `bone_y`, root and neck not bound). icewiz's `ik_body`
  0.7 is not a `human` setting: it stays only in his `.old.json`.
- Done: every motion lock passes; rule 2 on for `map/steps`.

### 6. `map/checks/`
| From | To |
|---|---|
| `pose_check` | `pose` |
| `body_check` joint bend, placement error, gap, left / right, pops, foot slide, loop seam | `bend`, `reach`, `gap`, `mirror`, `jolt`, `slide`, `loop` |
| `body_check` inside, `mesh_check`, `source_check` | `crossing` (tubes; real skin; the clip's own body) |

- A check that makes sense on one motion takes one (`bend`, `jolt`, `slide`, `loop`, tube `crossing`); comparing with the source is
  a second, optional motion. Same numbers as today. The check on a clip alone (PLAN_rigging_unfinished.md, 1) then
  reuses them.
- Every limit declared (table below), all "only reports" as today, except where a check blocks today.
- Real skin: the bake calls `blender/skin`, which finds the crossings, and hands them to `crossing`. `map/` never calls Blender.
- Which parts are tested (hand / hand, forearm / torso, upper arm / head...) comes from the body type, also for `blender/skin`.
- `pose` today says FAIL over 40° in every mode, also `body` (the page shows it); it blocks nothing. Kept as it is. "Info in
  `body`" in PROCESS_rigging.md is how we read it, not code.
- `source_check.py` is deleted here.
- Data: `run.json` gets one entry per check. 1,585 bakes on disk have the old keys: the page reads both.
- Done: number locks pass; old and new bakes both show on the page; rule 2 on for `map/checks`.

### 7. `blender/` and `bake/`
- `runner`, `edit_rig`, `read_write` (`pose_io`, `viewer/export_split.py`), the rest of `skin` (what steps 2, 4 and 6 have
  not moved yet).
- `bake/one` (`retarget_bvh.py`), `bake/all` (the batch in `anim_web`), `bake/pod` (`pod/bake.py`, `pod/pod_side.py`).
- Callers switched: `anim_web.py`, tests. `rigfix/idle_pick.py` names `retarget_bvh.py` but never loads it: those lines go.
- Scripts that name `retarget_bvh.py` or `export_split.py`; their bake lines already use the old command line: `viewer/bake_all.sh`,
  `viewer/wire_picks.sh`, `gpu_box/par_retarget.sh` (with `gpu_box/pod_go.sh`, which copies it to the pod). Decision 7.
- Deleted: `retarget_bvh.py`, `pod/`, `migrate.py`.
- Done: rule 1 on everywhere.

### 8. Page, data, docs
- Page: the Map panel shows the template's steps and their settings, Rig panel the new step names.
- PROCESS_rigging.md: Library layout becomes the built one; STRUCTURE_rigging.md "Not built yet" removed; PROCESS_anim_web.md.
- Tests moved to the new names.
- User: the page works as before on icewiz and barb; `compare` against `pre_refactor` shows the same.

## Done when

- `rigging/` holds exactly the files in the structure (and each folder's `__init__.py`), except the not-built list above;
  no old file is left.
- Every motion and number lock passes; every rule test is on.
- icewiz's 6 and barb's 7 page clips compare equal to `pre_refactor`.
- A human character file is: body type, rig version, template, and only its differences.

## Hidden numbers that become declared settings (same values)

| Number | Today | Goes to |
|---|---|---|
| 45, 7.5, 30, 0.012 m, last 15 % of the forearm, first 25 % of the upper arm | `keep_out.swivel` arguments and code | `swivel` |
| 0.0005 m | `keep_out.separate` | `push` |
| 3 rounds | `transfer.KEEP_OUT_ROUNDS` | `human` template, repeat |
| 95 %, 0.98 | `parts.PCT`, `REACH` | `measure/thickness` |
| elbow back, knee forward | `placement.ELBOW_FALLBACK`, `KNEE_FALLBACK` | `types/human` |
| 150, 80, 150° | `limits.BEND` | joint limits on the parts |
| 40°, every 5th frame | `pose_check` | `pose` |
| 0.05, 0.3, 0.1, 2.0, 2.0, 0.03 | `body_check` (mirror, plant speed and height, pop ratio and floor, loop) | `mirror`, `slide`, `jolt`, `loop` |
| 60000 vertices, 2 pairs | `mesh_check` | `crossing` |
| 0.43, 0.37 head lengths | `source_check` | `crossing` (clip's own body) |
| 0.5 weight share | `ops._weighted_points` | `move_joint` |
| 0.3 jump, 1e-6 weld | `checks/weights` | `weights` |
| 0.5 (hands' direction too weak to separate), 1e-4 m (a grip is left alone) | `transfer._arms_clear`, `keep_out.separate` | `push` |
| 0.5 (head point halfway to its end) | `transfer._body_target`, `body_check._gaps` | body type |
| 1/30 s when a clip has no frame time | `transfer` | `smooth` |
| 2 frames shortest plant | `body_check._runs` | `slide` |
| 0.01 (cm to m), height from every 50th vertex | `pose_io`, `ops` | `read_write` |
| corrective smooth 1.0 x 25 | `pose_io.finish` | `read_write` |
| strongest 4 weights, 1e-6 weld | `mesh_check.read` | `skin` |
| 0.02 m (legs below the root), 0.01 weight, chains of 8 / 5 / 3 | `anun_roles.py` | `find_parts` |
| top 4 weights, 1e-3 least weight, 1/1000 rounding, 0.5 mix per pass, 1e-6 weld | `rig_reweight.py` | `bind_skin`, `smooth_skin` |
| 1e-6, 1e-4 least weight | `fix_neutral_bone.py` | `attach_loose_skin` |
| 1e-3 least weight counted | `checks/weights` | `weights` |
| 30 fps, 5 cm end site | `g1_to_bvh.py` | `sources/g1` |
| 8 frames shortest clip, 12 clips | `gargoyle_to_bvh.py` | `sources/gargoyle` |
| cores / 2, memory / 2, 8 GB when unknown, 10 s poll | `pod/bake.py` | `bake/pod` |
| 20 clips per Blender run | `anim_web.CHUNK` | `bake/all` |

Already declared, unchanged: `contact_near`, `contact_far`, `elbow_straight`, `hand_rotation`, `reach_soft`, `keep_out_margin`,
`keep_out_smooth`, `arm_cap`, `clavicle_damp`, `jaw_closed`, `ik_body`, `reference_pose`, `root_loc`, `bind`, `bind_axis`.

## Found on the way, not part of this

- `_checks/barb_unchanged.py` reads `TARGETS` from `retarget_bvh.py`, which is gone since 2026-11-21: already broken.
- `gpu_box/par_retarget.sh` uses the old command line (`--source anunaki --target barb`): already broken.
- `characters.retarget_target` describes rows in `retarget_bvh.TARGETS`, which no longer exist.
- `pose_io` takes the first mesh in a file, `ops` and `checks/weights` the biggest. Kept as two rules when they move.
- The forearm aims at the raw target; `_solve` (used for the elbow turn) assumes the softened one. Kept (0.65-0.76° if not).
- Head pitch (PLAN_rigging_unfinished.md, 2), a lead, not proven: the stick head's Blender axis is 37.5° off its head -> HeadEnd line
  (Blender averages jaw, eyes and head end), icewiz's 13.4° off his own. `align` lines those axes up; the 24° between them is close to
  the extra 21° measured on barb's head. Kept.

## Decisions (user, 2026-11-23)

0. The structure changes: ok.
1. Locks: 1e-9 on matrices and metres; 0.01° and 0.1 mm where a Blender bake is compared; 0.01 mm for the text reader.
2. Gargoyle converter: Blender half in `blender/read_write`, names in `sources/gargoyle`.
3. `main` merged into this branch before step 0.
4. Rule 3's test as in the rule. Without its exceptions the test flags 319 numbers in today's `rigging/`, 113 of them the 3 in
   matrix positions.
5. Converters: no G1 `.npz` (0 of 711 motion files in Boss `generated`), no gargoyle source `.glb`: "dont worry for now".
6. Templates: per character, follow live (default) or keep own values.
7. Old scripts (`bake_all.sh`, `wire_picks.sh`, `par_retarget.sh` + `pod_go.sh`, `barb_unchanged.py`,
   `characters.retarget_target`): not decided, so left.

## Made while building, not in the plan (user's "go" 2026-11-23 on keeping these)

1. Newly declared numbers have no min / max but where the maths needs one (a 1e-9 floor on divisors, 0-100 %, at least 1).
2. Nearly every number that was hidden in the mapping can be changed per character, as `<step>.<setting>` (`swivel.span`); the Map
   panel has an on/off box per step.
3. Character files: `body`, `follow`, `off` (steps or blocks switched off; tubes off = `keep_out` off).
4. The old roles translation stays in `body/body_type` (`from_old`, `to_old`), not `find_parts`: `import_rig` needs it too.
5. Settings: `role` -> `part`, `parent_role` -> `parent_part` (empty = where the face hangs), `reweight`'s `param` -> `cube_size` (bind_skin)
   and `passes` (smooth_skin, no default). Check record: `roles` -> `parts`, `missing_roles` -> `missing_parts`. Bake: `--map` -> `--char`.
6. Functions and constants inside the files renamed; extra classes `Tube`, `Joint`, `Limb`, `Use`, `Block`, `Ask`, `Bvh` and 3 errors.
7. `limit`: straight up is judged on the direction, not in metres. Locked by `edge_arm_straight_up_ik`.
8. `rig/run_step` measures the part sizes after every step; a bake stops without `body.json`.
9. Rule 3's test skips setting, check and joint declarations, templates and body types.
10. Outfit steps: weights and parts equal the old scripts'; textures and a whole outfit run not compared.
11. `add_bone`'s check sets its own number to 1, so it always passes. Not touched.

No bakes without asking (user 2026-11-23).
