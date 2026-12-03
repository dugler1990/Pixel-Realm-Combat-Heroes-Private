# Target structure: rigging library

Agreed with the user 2026-11-23 (working pose, template order, rules 2, 3, 6 and loose files added the same day, with his ok);
`proportion` and `anchor` in place of `place`'s hand, foot and leg-root ways, and the part `pelvis` (was `root`) added
2026-11-28 with his ok (PLAN_place_proportions.md). Built
2026-11-24 but the pieces under Not built; how it is used: PROCESS_rigging.md. What is left: PLAN_rigging_unfinished.md. How it was built:
PLAN_rigging_refactor.md. Change it only with the user's ok, here first.

Task: a production-level library for mapping animations onto our models: identify the bones, map the animations, and
everything in between. Low-level building blocks, clear names, separate pieces that can be switched on and off, all
working the same way.

## Structure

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
│   ├── kinref.py                  Kinematic Refinement's files, both ways: its source and target BVHs, its result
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
│   ├── pose.py                    working pose: what the steps read and change (and another method's result, `given`)
│   ├── template.py                an ordered list of steps
│   ├── character.py               body type, body, rig version, its differences
│   ├── pairs.py                   exceptions for one source on one character
│   ├── templates/
│   │   ├── human.py               today's body mode
│   │   ├── human_ik.py            the old ik mode
│   │   ├── human_rot.py           the old rot mode
│   │   ├── human_kinref.py        kinref's pose as it made it; patch: kick tweak
│   │   └── demon.py
│   ├── steps/
│   │   ├── align.py               line parts up with the source
│   │   ├── adopt.py               start from another method's result
│   │   ├── copy.py                copy parts' rotation, or turn them part of the way toward it (way `toward`)
│   │   ├── place.py               put the root and limb ends where they go, by height or a blend (old modes)
│   │   ├── proportion.py          size the root's travel and the limb ends' places to his body
│   │   ├── anchor.py              hang limb ends from the trunk or their own limb root; how they bend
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
│   ├── kinref_target.py           a character as kinref's target, kept with its rig version
│   └── render.py                  pictures for SAM, owner_map and pose_sheet
│
├── bake/
│   ├── one.py                     one clip, one character
│   ├── all.py                     every clip, redo what changed; the source check's cache
│   ├── pod.py                     the same on a rented machine
│   ├── kinref.py                  clips through Kinematic Refinement: its model on a GPU pod, then one.py
│   └── compare.py                 two bakes side by side, with numbers
│
└── pod/                           run on a rented machine in another Python; nothing imports them, rules do not apply
    └── kinref/                    Kinematic Refinement: setup.sh, run_kinref.py, run_kinref_geo.py, kinref_mesh.py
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

## Building blocks

| Class | What it is |
|---|---|
| `Part` | one body part: its bone, length, tube, joint limit |
| `BodyType` | human, demon...: its parts, limbs, groups (core, limbs, limb ends), which parts are joined |
| `Body` | one body type with its own sizes (long, skinny, wide). The source of a clip is a `Body` too |
| `Motion` | every part over every frame |
| `Pose` | the working pose: parts per frame, and per limb the sized places (`proportion`'s, one per point it is measured from), placed target, current target, eased target, bend direction, limb end's direction, push, swing. Steps hand each other only this. A limb is a list of parts. The root is the part the body hangs from (the trunk's first: `pelvis` on a human) |
| `Step` | one change to a motion or a rig: name, settings, run |
| `Check` | one number with a limit; blocks or only reports |
| `Template` | the ordered steps for a body type |
| `Character` | body type + body + rig version + its differences. Per character: follow its template live (default) or keep its own frozen values |

Values override in this order: body type defaults, variant, measured sizes, character exceptions. Sizes adapt by
themselves; settings do not tune themselves (a failed check says what is wrong, a person changes the setting).
Different sizes = same type, new `Body`. Different anatomy = new `BodyType`. `body/label` (skin or SAM) feeds
`measure`, `add_bone` and `owner_map`; both labels stay selectable.

The human template (parts by group, no hand or torso named):

```
align   all
copy    all
proportion  root                 its travel by body size (base and corrections)
proportion  hands                sized from between the limb roots and from their own
anchor      hands                from the trunk when near it, from their limb root when away; bend, starting direction
proportion  feet                 sized from the root's first place, as the root
anchor      feet                 from that one place; bend
repeat  3x, every round from the placed target; today arms only
        push    limb ends out of core, then apart
        limit   reach
        solve   limbs
        swivel  limbs clear of core
        orient  limb ends
smooth  pushes and swings, whole clip
limit   reach
solve   limbs, then turn the middle joint by the smoothed swing
limit   angle on the target, then reach
solve   all limbs, with that middle joint as the bend direction
orient  limb ends (today hands; feet stay as copied)
```

## Old names

| Today | Becomes |
|---|---|
| `unirig` | `make_skeleton` (UniRig is one method) |
| `roles_walk` | `find_parts` |
| `move_pivot` | `move_joint` |
| `reparent` | `change_parent` |
| `reweight` (heat) | `bind_skin` |
| `reweight` (smooth), `blur_weights` | `smooth_skin` (they did the same job) |
| `transfer_weights` | `move_skin` |
| `rehome_orphans` | `attach_loose_skin` (runs after `bind_skin`) |
| `manual` | `import_rig` |
| `roles.py` | `body/part`, `body/types` |
| `linalg`, the formulas in `placement` and `keep_out` | `blocks/` |
| `proportions`, `parts` | `body/measure` |
| `limits` | joint limits on `part`, the `limit` step, the `bend` check |
| `bind` | `align` |
| `transfer` (`rot`, `ik`, `body` modes) | the ten map steps and the templates |
| `pose_check`, `body_check`, `mesh_check`, `source_check` | `map/checks` (`source_check` = `crossing` on the clip's own body) |
| `retarget_bvh`, `pod/`, the bake-all in `anim_web` | `bake/` |
| `ops`, `pose_io` | `blender/edit_rig`, `blender/read_write` |
| `skeleton.py` (`load_bvh`), `g1_to_bvh`, `gargoyle_to_bvh` | `sources/` |
| `proc.py` | `blocks/commands` |
| `place` ways `contact`, `floor`, `root_limb` | `proportion` (sizes), `anchor` (what a place hangs from, bend) |
| the part `root` | `pelvis`; root is only the role (the part the body hangs from). Files written before are read as `pelvis` |
| `migrate.py` | deleted (one-time job) |

## Outside on purpose

The page (`anim_web`), making new animations (Kimodo), procedural motion (`animate_procedural`), outfits, texture
repaint.

## Not built

- `from_sam`, `posture`, `render`, enforced joint limits, `make_skeleton` as a step, `move_skin`, `change_parent`, `copy_skeleton`; checks `bone_count`,
  `owner_map`, `stretch`, `pose_sheet`. `add_bone` has 1 of its 3 ways (source joint; not geometry or SAM).
- Pushing legs (arms only today), forearm against forearm, three-part legs (`solve` is two-bone).
- `human` needs a neck, so it refuses G1 clips; `proportion` and `anchor` must not need a part the source lacks.
