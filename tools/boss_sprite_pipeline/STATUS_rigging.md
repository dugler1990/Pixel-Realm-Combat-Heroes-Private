# Status: rigging library, 2026-11-24

Branch `feat/anim-suite`, folder `C:\Users\Douglas\Pixel-Realm-anim-suite`, not pushed. Read this page, then STRUCTURE_rigging.md (the structure
and its rules), PROCESS_rigging.md (how it works, what was tried and dropped), PLAN_rigging_unfinished.md (the salvaged items).

Quotes are the user's words from the sessions of 21 to 24 November, spelling corrected. "Notes" = written by an agent, not his words.

## What this is

"Start building a production level toolset/library for mapping animations onto my models: this means identifying the bones, mapping animations and
everything in between."

Why: animations have to work as they are added "to lots of different characters". It is "a critical part of our asset generation process".

## The idea of the library

- "Low level building blocks from which we do everything else, and a clear structure and classes that help us keep this organised": "simple, clear, good
  naming", "clean and scalable", "without duplication".
- A type like human, that "can be configured if it's long, skinny, wide". "Skinny human or fat human or demon", and later a gargoyle or a dwarf.
- Parts found "with SAM or with UniRig": "we do both, and allow to clearly check / configure both".
- Animations come from two places: Kimodo's stick figure or its robot.
- "Separate pieces we can switch on and off", and "all aligned in how it works".
- "Systematic checks and functions that are automatable", not measurements and tweaks by hand.
- Nothing hidden: no "auto bind with random hidden silent changes"; "you need to be able to config bone by bone".
- "The whole idea of a library is to be more general than that": holding a jaw or damping a collarbone is fine "in the interim"; pushing hands apart and out
  of the torso is "non general".
- It "can't be some fictional perfect thing": keep in mind what exists.

How it is built: a source and a character are both a `Body` with the same named parts. Ten small steps change the motion (`align copy place push swivel limit
solve orient hold smooth`). A template puts them in order. A character is a template plus its own differences. Checks measure, apart from the steps. A
folder uses only the ones above it: `blocks body sources rig map blender bake`.

## How it got here

| When | What |
|---|---|
| 21 Nov | first refactor of the old mapping script into `rigging/`; page: map all, stop, pod |
| 22 Nov | the wizard (icewiz): "hands go into his face", "shoulders not in the right place". Matching was mostly by height. Plan: proportions, part sizes, not going through himself |
| 22-23 Nov | `body` placement and tubes built, graded by the user (below) |
| 23 Nov | user: it is random measurements, tuning numbers and rules for single body parts, not the library. Structure defined with him, two plans written: refactor, unfinished |
| 23-24 Nov | refactor built, same motion |
| 24 Nov | clip check tried on Kimodo's own body |

## Rules for this work

- The structure is agreed. STRUCTURE_rigging.md changes only with his ok, there first. Its rules 1 to 5 are tested.
- Any decision not agreed, or a difficulty: stop and ask, with "context that I would have", no made-up terms. Do not ask what he has already answered.
- A question is not an instruction: answer it, and do nothing else.
- Short, plain, consistent answers; one sentence when asked for one. The same answer each time. Check before stating; say when it is from notes.
- No "random little tweaks that are not replicable": nothing per clip or per character. A fix is a step's rule, from measured body size, for every body.
- No tuning numbers, rules for single parts, or per-character switches he has not agreed.
- Checks are general, not special cases.
- What is thrown away is documented (what was measured, why it did not work): PROCESS_rigging.md, Tried and dropped. Read it before proposing anything.
- He checks visually: say exactly which clip, which character, and what against what. "Not long sets of tests you made yourself."
- No bakes without asking. Only the tests that cover a change; the full set once per step.
- Lean: reuse what exists.

## Built

The refactor (PLAN_rigging_refactor.md, steps 0 to 8). The library matches STRUCTURE: 74 files, none extra, 11 left for later by plan. `transfer.py` is now ten steps and
four templates: `human` (placement by body size, tubes), `human_ik`, `human_rot`, `demon`. Motion and every check number equal the old code on 47 locked cases.
The structure's rules 1 to 5 are tested on every folder.

Data (Boss folder): `body.json` on 7 rig versions; 7 character files moved to templates, old ones beside them as `character.old.json`; snapshot `pre_refactor` of 13
clips (icewiz 6, barb 7). icewiz and barb use `human`, anun0-3 `human_ik`, demon `demon`; none has differences of its own.

**The page on 8768 must be restarted**: it runs the code from before.

Built but never run: a bake saved to disk, map all, splitting for the page (in Blender's memory everything was right, nothing saved); the pod part; a whole outfit; the robot
converter on real motion; the gargoyle converter; the page with a clip open.

## His ideas, and where each stands

| Idea | Where it stands |
|---|---|
| match proportions, not only height; the main joints, any body part, not only hands | arms, legs, torso and shoulder width are used (`place`). Sideways foot position still by leg length only |
| "a system to define how large each area of the body is so it doesn't collide" (his ok 22 Nov to a volume that stops him going through himself) | tubes from his skin, arms only (`push`, `swivel`). 24 Nov: use the real model; keep tubes, "not the standard path" |
| parts by SAM and by skin, both selectable; SAM labels checked by him in the SAM suite | skin only |
| palms by the forearm, or the other way, or a mix | built (`hand_rotation`) |
| hands touching: a pair rule ("I like it too") | agreed, not built. Pushing hands apart was built instead, unasked |
| standard hand shapes ("I like the basic hand approach you suggest for now"; "casting needs nice accurate hand motions") | not built. Kimodo's fingers do not move |
| feet: "not a hard foot lock", "keeping him grounded" | floor height only |
| "some sort of check on the animation, to check if the animation is valid" | in the repo: arms into head or torso only. General one: tried, below |
| posture measured by a check | not built |
| add a bone by different ways (jaw, eyes, wings), reuse the demon's processes, all configurable on the page | one of three ways (from a source joint). The demon's skin and parent scripts are not steps yet |
| a body type with variants (skinny, wide), their defaults overriding | types exist; the "variant" layer in STRUCTURE is not built |
| joint limits | flagged, not enforced |
| new model to mapped clip, no hand work | UniRig makes the skeleton (pod, outfit pipeline). Not startable from this library; no way to add a character from the page |
| robot clips | labels and converter exist; `human` refuses them (no neck); none in the library |
| compare side by side ("I like side by side generally") | page snapshots; `bake/compare` for numbers |
| template live or a character's own values | built (`follow`), his switch |

## What he saw

- icewiz ("standard humanoid, quite close to the original Kimodo stick man proportions", model in a neutral A pose): `body` better than `ik`. Shield: hands ok, but not
  a block pose, "a bit limp". Roll: arm unnatural (the clip itself is wrong). Overhead: better, the hands are bad.
- barb: `ma_combo` "the barb isn't fully extending, I think he is slightly bigger than we are making out, also his head kind of gets buried in his chest". Walk "looks very sassy";
  "he is a very triangular shape we are not fully accounting for; it might just be this kind of animation for this kind of character". `roll_side_00` natural, good swap.
  Notes turned this into "feet, head and knees": not his words. Measured: head 41 deg forward against the stick's 20 in `ma_combo`; the legs there were never measured. Nothing is fixed.

## Wrong or missing in the code

- "what is joined" (STRUCTURE, `body_type.py`) is not built
- the clip check knows only arms and assumes a human; characters' skin check uses a hand-written list of arm pairs
- `reach gap mirror slide loop` have no limit, and the test that every check declares one passes with none
- `add_bone`'s check always passes; check settings can not be changed from the page or per character
- unused: `Part` (a test only), the gargoyle body type, `Pose.motion()`; the same numbers declared in several places (`weld strongest least levels`)
- names of settings, functions, extra classes and `run.json`'s layout were not agreed (list: PLAN_rigging_refactor.md, Made while building)

## Clip check on Kimodo's own body

Agreed: is a clip valid, meaning does the body go through itself. Any part against any other, on any body. The standing pose first, on the real skin: touching is fine, going through is
not. Attached parts are checked too (a forearm can fold through its own upper arm); only the skin right at the joint is left out. Hands together are not a fault, listed apart. Also bends past a joint's
limit, sliding planted feet, jolts, loops that do not join. The mapping is not touched.

Found:
- The body is on Kimodo's GitHub (`nv-tlabs/kimodo`, `kimodo/assets/skeletons/somaskel77/`): `skin_standard.npz` (18,056 points, 77 joints, 8 weights each; no pod) and
  `standard_t_pose_global_offsets_rots.p` (one rotation per joint; read the raw floats from the zip, do not unpickle). He okayed downloading it. Not in the repo.
- All 312 clips have its bone lengths exactly. Posing it: joint rotation = the clip's world rotation x the joint's offset rotation transposed; position = the clip's joint. Every joint lands on the
  clip's (0.00000 m, 4 clips). Standing: nothing goes through anything.
- Dropped for checking: tubes. Its hand comes out 7.5 cm in radius (the thumb), its chest 4 cm too deep.
- Trial, numbers only, on the 254 clips that pass today's check. Not counted: a bent limb pressing on itself (forearm / upper arm, shin / thigh, upper arm / chest) and hands together (61 clips). Nothing through
  anything: 129. Something: 125 (56 by more than 2 cm). **Nobody has looked at any of these clips**, so the check is not confirmed; cm at each pair's three worst frames, on a sample of points. The scripts are in
  scratch, not in the repo. It need not be run on all of them again.

Nothing through: block_2h_v1 00/01/02, box_combo_v2 01, box_guard_v1 00/01, cast_overhead_v1 02, cast_push_v1 00/01/02, climb_vault 00/02, dash_v1 00/01/02,
dash_v2 00/01/02, dodge_roll_v1 00, front_kick_v1 00, grab_throw_v1 00/01/02, greatsword_overhead_v1 00/01/02, greatsword_overhead_v2 00/01/02, hit_react_v2 00/02,
idle_v1 00/01/02, idle_v2 00/01/02, jump_long 01/02, jump_up 00/01, kick_combo_v1 01, knee_v1 00/01/02, leap_v1 00/02, leap_v2 01/02, low_kick_v1 01,
ma_backfist 01/02, ma_headbutt 00/02, ma_shoulder_throw 00/01/02, mace_swing_v1 00, parry_v1 01, parry_v2 00/01/02, roar_v1 00/01/02, roll_side 00/01,
roundhouse_v1 02, run_v1 01, run_v2 00/01/02, shield_bash_v1 00/01/02, shield_block_v1 00/02, sidestep_v1 02, slide_v1 01/02, slide_v2 00/01/02, spear_thrust_v1 00,
staff_spin_v1 01, sword_combo_v1 01, sword_slash_v1 01/02, sword_slash_v2 02, sword_thrust_v1 02, uppercut_v1 00, victory_v1 01, w_axe_sweep 01, w_flail 02,
w_hammer_spin 00/01/02, w_shield_charge 00/01/02, w_sword_spin 00/01/02, w_sword_uppercut 00, walk_v1 00/01/02, walk_v2 01/02, wz_cast_beam 02, wz_cast_point 01,
wz_cast_shield 01/02, wz_cast_summon 00/01/02, wz_gesture 00/01/02, wz_hit 02, wz_idle 01, wz_knockdown 00/01, wz_run 02, wz_walk 00/01/02, wz_wand_flick 00/02

More than 2 cm: axe_chop_v1 02, barb_death_back 01/02, climb_vault 01, dagger_stab_v1 02, death_v1 00/02, dodge_roll_v1 02, dual_slash_v1 02, flying_knee_v1 00/01,
front_kick_v1 01, greatsword_sweep_v1 01/02, ground_pound_v1 00, hit_react_v1 02, hit_react_v2 01, hook_v1 02, jump_attack 01, jump_long 00, knockdown_v1 00/02,
leap_v1 01, low_kick_v1 00, ma_axe_kick 00, run_v1 00/02, slide_v1 00, slip_counter_v1 00, spear_sweep_v1 00/01, spear_thrust_v1 02, staff_spin_v1 00/02,
sword_slash_v2 00/01, uppercut_v1 01, victory_v1 02, w_flail 00, w_spear_throw 00/01/02, w_sword_uppercut 01, w_twin_daggers 00/01/02, wz_cast_point 00/02,
wz_cast_shield 00, wz_cast_throw 00/02, wz_hit 00, wz_idle 02, wz_knockdown 02, wz_run 01, wz_wand_flick 01


## Next steps

1. One real bake to disk, then the 13 clips against `pre_refactor` (ask first; into scratch). Closes the refactor.
2. Clip check into the library on Kimodo's body. He looks at a few clips it calls bad, to confirm it.
3. The "wrong or missing" list, with his answers below.
4. Posture check: him against the stick (PLAN_rigging_unfinished.md 2). What it finds is fixed only as rules in steps.
5. Adding a new character from the page.
6. Bodies: a skinny one, one about the wizard's size, one wider than barb (his list). anun1 is wider than barb and already rigged (shoulders against legs: icewiz 0.37, barb 0.53, anun1 0.61), on
   `human_ik` today.
7. Motion: Kimodo robot clips; the gargoyle (he has one on another laptop; notes: downloaded from `Linzhan/Objaverse-XL-Rigged-Animated`, `f3e0215859604f7c97cba7367ce27931`, licence not checked. He remembers it as made easily on
   the pod: no note of that found).
8. The pod part, run once.

Salvaged and waiting: hands (pair rule, hand shapes), SAM labels, joint limits, the mage's skin, rebake only what changed, the whole library.

## Not decided (ask him)

- where "bad" starts, and whether a bad clip is blocked or only marked
- `joined`: a list in each body type (STRUCTURE), or taken from which parts' skin meets on the model (as in the trial)
- how much skin around a joint is left out; whether a calf pressing on a thigh (up to 7.6 cm in a crouch) is a fault
- tubes "not the standard path": also in the mapping (`push`, `swivel`)?
- may a check have no limit
- the new models: which, and from where
