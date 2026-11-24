# Status: rigging library, 2026-11-24

Read first: this page, then STRUCTURE_rigging.md (the structure and its rules), PROCESS_rigging.md (how it works),
PLAN_rigging_unfinished.md (the salvaged items). Branch `feat/anim-suite`, folder `C:\Users\Douglas\Pixel-Realm-anim-suite`. Not pushed.

## What this is

A library for mapping animations onto our models: "identifying the bones, mapping animations and everything in between" (user).
"Raw building blocks that could definitely be built upon", "in a very scalable and maintainable, clean way" (user).

The idea:
- a source (Kimodo's stick figure) and a character are both a `Body` with the same named parts; mapping is one body onto another
- small steps change the motion (`align copy place push swivel limit solve orient hold smooth`); a template puts them in order; a character
  is a template plus its own differences
- checks measure it, apart from the steps; every piece can be switched on and off
- each folder uses only the ones above it: `blocks body sources rig map blender bake`

## The user's rules for this work

- The structure is agreed and is the product. STRUCTURE_rigging.md changes only with his ok, there first.
- Any decision not already agreed, or a difficulty: stop and ask, in his words, with the context he has. No made-up terms.
- A question is not an instruction. Anger is not an instruction. Answer it; do nothing.
- Short, plain answers. No walls of text. Say when something comes from notes, and check before stating it.
- "Random little tweaks" that can not be repeated are prohibited: nothing per clip or per character. A fix is a change to a step's rule, from measured
  body size; every body gets it.
- Checks are general. "This is a serious library with its fundamental pieces that you can build on": not a list of special cases.
- Use the real model for checks. Tubes stay, "but it's not the standard path".
- No bakes without asking. Only the tests that cover the change; the full set once per step.
- No new tuning numbers without asking.

## Built

The refactor (PLAN_rigging_refactor.md, steps 0 to 8): the library matches STRUCTURE, 74 files, none extra, 11 not built by plan. `transfer.py` is now ten
steps and four templates (`human`, `human_ik`, `human_rot`, `demon`). Motion and every check number equal the old code on 47 locked cases. Rules 1 to
5 are tested on every folder.

Data (Boss folder): `body.json` on 7 rig versions; 7 character files moved to templates, old ones beside them as `character.old.json`; snapshot `pre_refactor`
of 13 clips (icewiz 6, barb 7). icewiz and barb use `human`, anun0-3 `human_ik`, demon `demon`. No character has differences.

**The page on 8768 must be restarted**: it runs the old code.

## Built but never run

- a bake saved to disk with the new code (read, map, key and all numbers were right in Blender's memory, nothing saved), map all, splitting for the page
- the pod part; a whole outfit; the robot converter on real motion (made-up motion only); the gargoyle converter

## Wrong or missing in the code

- "what is joined" is in STRUCTURE (`body_type.py`) and is not built
- the clip check only knows arms against the head and torso, and assumes a human; characters' skin check uses a hand-written list of arm pairs
- `reach gap mirror slide loop` have no limit; the test that every check declares one passes with none
- `add_bone`'s check always passes; check settings can not be changed from the page or per character
- unused: `Part` (a test only), the gargoyle body type, `Pose.motion()`
- the same numbers declared in several places: `weld`, `strongest`, `least`, `levels`
- names of settings, functions and extra classes, and `run.json`'s layout, were not agreed (list: PLAN_rigging_refactor.md, "Made while building")
- no way to add a new character from the page

## Found today: checking clips on Kimodo's own body

- Kimodo's body is on their GitHub (`nv-tlabs/kimodo`, `kimodo/assets/skeletons/somaskel77/`): `skin_standard.npz` (18,056 points, 77 joints, 8 weights each; no pod
  needed) and `standard_t_pose_global_offsets_rots.p` (one rotation per joint; read the raw floats from the zip, do not unpickle). The user okayed downloading
  Kimodo's body file. Neither is in the repo.
- All 312 clips have that body's bone lengths exactly.
- Posing it on a clip: joint rotation = (clip's world rotation) x (joint's offset rotation, transposed); joint position from the clip. Every joint lands on the
  clip's own joint (0.00000 m, 4 clips).
- Standing pose: no part goes through another.
- Tried and dropped for checking: tubes. Its hand comes out 7.5 cm in radius (the thumb), its chest 4 cm too deep.
- Trial on the 254 clips that pass today's check (numbers only). Parts sharing a joint: the skin around the joint left out. Not counted below: a bent limb pressing
  on itself (forearm / upper arm, shin / thigh, upper arm / chest), and hands together (61 clips), as listed by the trial.
  - nothing goes through anything: 129 clips. Something does: 125 (56 by more than 2 cm, 69 by less)
  - **nobody has looked at any of these clips yet**, so the check is not confirmed. The cm were measured at each pair's three worst frames on a sample of points.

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

## Agreed for the clip check

- Is a clip valid: does the body go through itself. Any part against any other, on any body.
- The standing pose is checked first, on the real skin: touching is fine, going through is not.
- Attached parts are checked too (a forearm can fold through its own upper arm); only the skin right at the joint is left out.
- Hands together are not a fault (the pair rule: PLAN_rigging_unfinished.md 5, from notes, never built); listed apart.
- Also bends past a joint's limit, sliding planted feet, jolts, loops that do not join.
- No bakes. The mapping is not touched.

## What the user said about barb

"ma_combo not fully extending, head buried in the chest; walk looks sassy." Older notes turned this into "feet, head and knees"; those are not his words. Measured
(PROCESS_rigging.md Log): head 41 deg forward against the stick's 20 in ma_combo. The legs in ma_combo were never measured. Nothing is fixed.

## Next steps

1. One real bake to disk, then the 13 clips against `pre_refactor` (into scratch; ask first). It closes the refactor.
2. Clip check into the library, on Kimodo's body. The trial is done; it need not be run on 254 again. The user looks at a few clips it calls bad, to confirm it.
3. The "wrong or missing" list above, with the user's answers.
4. Posture check: him against the stick (PLAN_rigging_unfinished.md 2). Fixes only as rules in steps, for every body.
5. Adding a new character from the page.
6. Bodies: anun1 (wider than barb, already rigged) on `human`; then a skinny one and one about the wizard's size, model to animation (UniRig on the pod makes
   the skeleton).
7. Motion: Kimodo robot clips (refused by `human` today: no neck); the gargoyle (notes: downloaded, not made by us: `Linzhan/Objaverse-XL-Rigged-Animated`,
   `f3e0215859604f7c97cba7367ce27931`; the user has one on another laptop).
8. The pod part, run once.

Salvaged and waiting: hands (pair rule, hand shapes: agreed, not built), SAM labels, joint limits, the mage's skin, rebake only what changed, whole library.

## Not decided (ask the user)

- where "bad" starts in cm, and whether a bad clip is blocked or only marked
- `joined`: a list in each body type (STRUCTURE), or taken from which parts' skin meets on the model (the trial did this)
- how much skin around a joint is left out; and calf / thigh pressing (up to 7.6 cm in a crouch): fault or not
- tubes "not the standard path": does this also mean `push` and `swivel` in the mapping, which use them today
- may a check have no limit
- the two new models: which, and from where
