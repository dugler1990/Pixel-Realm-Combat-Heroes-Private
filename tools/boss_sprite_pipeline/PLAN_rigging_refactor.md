# Refactor plan: the rigging library to its target structure

Written 2026-11-23. From today's code (PROCESS_rigging.md, Library layout) to exactly the structure below, **same
motion**. Nothing new is built except `bake/compare` and the tests that prove the motion is the same. Everything else not
done yet is in PLAN_rigging_unfinished.md and runs after this.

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
├── sources/                       any animation -> Motion
│   ├── bvh.py                     read a BVH file
│   ├── soma.py                    Kimodo stick
│   ├── g1.py                      Kimodo robot, converter included
│   └── gargoyle.py                gargoyle clips, converter included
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
    ├── all.py                     every clip, redo what changed
    ├── pod.py                     the same on a rented machine
    └── compare.py                 two bakes side by side, with numbers
```

## Rules

1. A folder uses only the ones above it. Only `rig/` and `bake/` call `blender/`. `body/` and the checks get their
   data handed in.
2. Steps and checks never name a body part. Names live in `body/types/`, `sources/` (which joint is which part),
   `templates/`, `character` and `pairs`.
3. No number in code: every number is a declared setting.
4. Steps never call each other; shared formulas live in `blocks/`.
5. Every check declares its limit, and whether it blocks or only reports.
6. Tests enforce 1 to 4.

## Not built by this plan

Their place in the structure is kept for them; PLAN_rigging_unfinished.md builds them:
`label/from_sam` · `make_skeleton` · `move_skin` · `change_parent` · `copy_skeleton` · `add_bone` by geometry or SAM ·
`bone_count` · `owner_map` · `stretch` · `pose_sheet` · `posture` · `render` · enforced joint limits in `limit` · "redo
what changed" in `bake/all`.

## Rules of the work

1. The motion does not change. Any step whose locks fail is not finished.
2. Values stay as they are; they only move into declared settings. No tuning, no fixes (barb's feet, head and knees wait).
3. One step below = one or more commits, each with every test passing. Nothing half-moved between steps.
4. Old code is deleted in the same step that replaces it. No second copy.
5. A choice not written here: stop and ask.

## How "the same" is proven (step 0)

- Today's locks compare one worst angle per part (±0.1°), on 5 bakes. Too weak for this.
- **Motion locks**: every bone's rotation and the root's position, every frame, saved before anything moves:
  icewiz 4 clips (shield, walk, roll, overhead) in `rot`, `ik`, `body`, `body` with tubes; barb `barb_hit` in `ik`;
  barb walk_v1_00 and wz_cast_shield_01 in `ik` and `body` with tubes (two new fixtures, `make_rig_fixture.py`); demon walk.
- **Number locks**: every check's output on the same bakes.
- **Page bakes**: snapshot `pre_refactor` of icewiz's 6 and barb's 7 clips; `bake/compare` against them at the end.
- Converters: one G1 and one gargoyle clip, BVH saved before and after.

## Steps

### 0. Locks and tools
- Record the locks above. `bake/compare` (two bakes of one clip, numbers side by side; replaces the scratch scripts).
- `tests/test_library_rules.py`: rules 1-4 of the structure, checked per folder; turned on for a folder when it is done.
- Done: locks pass on today's code.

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
| `roles.py` (parts, chains) | `part`, `body_type`, `types/human`, `types/demon`; the old-name translation goes to `find_parts` |
| `map/limits.py` | joint limits on `Part` |
| `sources/gargoyle.py` joints | `types/gargoyle` (parts) |
| `proportions.py` | `measure/lengths`, `measure/widths` (the copies in `body_check` deleted) |
| `parts.py`, `pose_io.part_sizes`, `pose_io.owned_top` | `label/from_skin` (which skin) + `measure/thickness` (tubes) |
| his matrices per frame, the stick's matrices per frame | `Motion`; the stick is a `Body` |

- Tubes are saved with the rig version (`body.json`) instead of being computed in each bake (agreed 2026-11-22). Same values.
- Done: `Body` and `Motion` built from a fixture equal today's numbers; rules on for `body/`.

### 3. `sources/`
- `bvh.py`: one reader. Today three: `skeleton.load_bvh` (page), `source_check.read_bvh`, `pose_io.read_clip` (Blender).
- `soma`, `g1` (+ `rigfix/g1_to_bvh.py`), `gargoyle`.
- Done: the text reader gives the Blender reader's matrices on every fixture clip. If it can not, the Blender reader
  stays in `blender/read_write` and the bake keeps using it; `bvh.py` serves the page and the clip checks.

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
  same commit, then those three scripts are deleted.
- Old records keep their old step names; a table of old name -> new name reads them.
- Done: `find_parts` finds the same parts on every character; the steps give the same weights on barb's rig.

### 5. `map/` steps (the core)
Order matters; each part passes the motion locks before the next.

| Part | Steps | Template | Deleted at the end of the part |
|---|---|---|---|
| 5a | `align` (`bind.py`), `copy`, `hold`, `limit` (arm raise on the bone), root by `place` | `human_rot`, `demon` | the `rot` branch |
| 5b | `place` (source limb / hips blend), `limit` (arm raise on the target), `solve` | `human_ik` | the `ik` branch, `placement.ik` |
| 5c | `place` (body sizes, floor height), `solve` (bend direction, eased reach), `orient` | `human`, tubes off | the rest of `placement.py` |
| 5d | `push`, `swivel`, `smooth`, and the `repeat` in the template | `human` | `keep_out.py`, `transfer.py` |

- 5d is the hard one. Today, in one frame: both hands pushed out of the body, then out of each other, arms bent, elbows
  turned; 3 times, each time **from the placed target**, because the hand's tilt follows the forearm. Then a whole-clip
  blur of the pushes and turns, and a second pass that poses. As steps: the repeat reads the placed target, not its own
  last output, and `smooth` blurs what `push` and `swivel` changed. If separate steps can not match, stop and show the user.
- Parts named in code today (hands, forearms, upper arm against the head only, last 15 % of the forearm) become
  template data.
- `character.py`: `mode` becomes a template name; only differences from the template stay in a character file.
  `pairs.py` stays. `match.py` pairs two bodies.
- Done: every motion lock passes; rule 2 on for `map/steps`.

### 6. `map/checks/`
| From | To |
|---|---|
| `pose_check` | `pose` |
| `body_check` joint bend, placement error, gap, left / right, pops, foot slide, loop seam | `bend`, `reach`, `gap`, `mirror`, `jolt`, `slide`, `loop` |
| `body_check` inside, `mesh_check`, `source_check` | `crossing` (tubes; real skin through `blender/skin`; the clip's own body) |

- Every limit declared (table below), all "only reports" as today, except where a check blocks today.
- `pose` today fails over 40° in `rot` and `ik` and is info in `body`: kept as it is.
- Done: number locks pass; rule 2 on for `map/checks`.

### 7. `blender/` and `bake/`
- `runner`, `edit_rig`, `read_write` (`pose_io`, `viewer/export_split.py`), `skin` (`mesh_check`, the weights measure, the
  skin reading of `from_skin`).
- `bake/one` (`retarget_bvh.py`), `bake/all` (the batch in `anim_web`), `bake/pod` (`pod/bake.py`, `pod/pod_side.py`).
- Callers switched: `anim_web.py`, `rigfix/idle_pick.py` (loads the text of `retarget_bvh.py`), tests.
- Deleted: `retarget_bvh.py`, `pod/`, `migrate.py`.
- Done: rule 1 on everywhere.

### 8. Page, data, docs
- Page: the Map panel shows the template's steps and their settings, Rig panel the new step names.
- Character files (Boss data folder, 7 characters): migrated by a script once, old files kept beside them as `.old.json`,
  after the user's go.
- PROCESS_rigging.md: Library layout becomes the built one; STRUCTURE_rigging.md "Not built yet" removed; PROCESS_anim_web.md.
- Tests moved to the new names.
- User: the page works as before on icewiz and barb; `compare` against `pre_refactor` shows the same.

## Done when

- `rigging/` holds exactly the files in the structure, except the not-built list above; no old file is left.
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
| whatever `anun_roles.py`, `rig_reweight.py`, `fix_neutral_bone.py` hold | found when folded in | listed for the user before moving |

Already declared, unchanged: `contact_near`, `contact_far`, `elbow_straight`, `hand_rotation`, `reach_soft`, `keep_out_margin`,
`keep_out_smooth`, `arm_cap`, `clavicle_damp`, `jaw_closed`, `ik_body`, `reference_pose`, `root_loc`, `bind`, `bind_axis`.

## Found on the way, not part of this

- `_checks/barb_unchanged.py` reads `TARGETS` from `retarget_bvh.py`, which is gone since 2026-11-21: already broken.
- `gpu_box/par_retarget.sh` uses the old command line (`--source anunaki --target barb`): already broken.
- `characters.retarget_target` describes rows in `retarget_bvh.TARGETS`, which no longer exist.

## Decisions for the user before step 0

1. Tolerance of the motion locks: proposed 0.01° and 0.1 mm.
2. `rigfix/gargoyle_to_bvh.py` needs Blender, and the structure keeps Blender out of `sources/`. Proposed: its Blender
   half goes to `blender/read_write`, `sources/gargoyle` keeps the names; the structure line "converter included" is
   corrected for the gargoyle.
3. `main` is 19 commits ahead of this branch (none touch `tools/boss_sprite_pipeline`). Merge it in first, or after.
4. Rule 3 in the test: proposed only 0, 1, 2 and -1 allowed as plain numbers outside `blocks/`.
