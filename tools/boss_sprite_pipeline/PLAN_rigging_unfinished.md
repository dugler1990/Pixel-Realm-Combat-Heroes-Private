# Unfinished plan: rigging library work still to do

Was PLAN_rig_library.md (orders 6-11; full old text: `git show 242b5674:tools/boss_sprite_pipeline/PLAN_rig_library.md`).
Salvaged 2026-11-23: only what was not done, in the names of STRUCTURE_rigging.md. **Runs after
PLAN_rigging_refactor.md** (built 2026-11-24), so nothing is built twice. Go over it with the user before starting each item.
What was tried and why it was dropped: PROCESS_rigging.md, Tried and dropped. Read it before proposing anything here.

Rules: a new number, rule or setting gets the user's ok first. Tested on at least two characters (icewiz and barb).
No long self-made test sets. Each item ends with the user's look.

## Order

| # | Item | Why | Needs | Size |
|---|---|---|---|---|
| 1 | Is the animation itself valid | bad clips waste every later step | refactor | medium |
| 2 | Posture check, then barb's feet, head, knees | the faults the user sees; no check measures them | refactor | medium |
| 3 | Redo what changed (`bake/all`) | rollout needs it | refactor | small |
| 4 | Rollout to the whole library | the point of the work | 1, 2, 3 | pod run |
| 5 | Hands: pair rule, hand shapes | limp blocks and casts | refactor | medium |
| 6 | Labels: SAM against skin | better part sizes, finds UniRig mistakes | refactor | large |
| 7 | Joint limits enforced | impossible bends are only flagged | refactor | small |
| 8 | Rig steps and checks not built | a new model without hand work | refactor | large |
| 9 | The mage's skin | nearly as rough as barb's was | pose_sheet (8) | small |
| 10 | Robot clips (G1) with body placement | refused today | refactor | small |
| 11 | Demon with body placement | three-part legs, no neck | refactor | medium |
| 12 | Later, small | see below | | |

## 1. Is the animation itself valid

Asked by the user 2026-11-23 ("some sort of check on the animation to check if the animation is valid").

Built (f79dc79f): `source_check.py`, 58 of 312 clips flagged, marked "!" in the list and IMPOSSIBLE SOURCE on the page.
Only: upper arm, forearm, hand against the stick's head line (7 cm) and forearm, hand against its torso line (6 cm).

Not covered:
- legs, or any part other than the arms
- impossible joint bends, jolts, sliding feet and loops that do not join, in the clip itself (`body_check` measures
  bends and foot slide on the stick, but only to compare with the character, and only after mapping)
- robot (G1) clips: no head or neck, so the check returns nothing for them
- clips that look bad without touching themselves: an unflagged clip is not proven good

To build: the same `map/checks` run on the clip's own `Motion`, before mapping:
- `crossing`: every part against every other, with assumed human tubes for the stick (marked as assumed)
- `bend`, `jolt`, `slide`, `loop` on the source alone
- a source without a part skips the pairs that need it, and says which
- results beside each clip on the page, as today's "!"

Decide with the user: which of them block a clip from map all, and which only mark it. Today they mark only.

Done: the five rolls flagged today stay flagged, the four clean ones stay clean (counts in PROCESS_rigging.md), the
flagged list is looked at once by the user.

## 2. Posture check, then barb's feet, head, knees

User on barb (2026-11-23): ma_combo_00 not fully extending, head buried in the chest; walk_v1_00 sassy; "very triangular
shape we are not fully accounting for". Measured (PROCESS_rigging.md Log, stick / old ik / body):

| Fault | Numbers | Cause |
|---|---|---|
| Feet too close | walk gap in hip widths 1.83 / 1.62 / 1.43 | `place` scaled the sideways foot position by leg length, not hip width. Built 2026-11-28: PLAN_place_proportions.md (across by hip width); not graded |
| Head too far forward | ma_combo tilt off the torso 20 / 41 / 41°, walk 11 / 22 / 23° | not proven (same in the old bakes); suspect the head's `align` (no joint below it) |
| Knees never straight | walk least bend L 4 / 2 / 17°, R 3 / 2 / 15° | suspect `reach_soft` 0.05 in `limit`; not proven |

1. `map/checks/posture`: feet gap in hip widths, head tilt off the torso, straightest knee and elbow, him against the
   source. Must fail on barb as he is. Limits with the user.
2. Find the head and knee causes before changing anything.
3. Fix in the steps, for every character. Barb passes, icewiz does not get worse.
4. User grades ma_combo_00 and walk_v1_00 on barb (they were not graded against `before`: the directions were unclear)
   and the 4 clips on icewiz.

## 3. Redo what changed

`bake/all` bakes again every clip whose rig version, settings or code changed (planned as the settings fingerprint in
6.3, never built). Today map all only bakes clips that are not on the current rig.

## 4. Rollout

Human template onto every human (icewiz, barb, anun0-3), whole library on the pod, worst check numbers first on the
page, the user looks at those. Invalid clips (item 1) handled as decided there. Data today: anun2, anun3, barb, demon, icewiz have 312 bakes, mostly in the old settings.

## 5. Hands

- **Pair rule** (agreed 2026-11-22 18:11 UTC, "for hands touching, i like it too"; never built): hands closer than 0.15 arm
  lengths are a pair: their midpoint is placed first, then each hand at the source's gap scaled by arm length;
  apart beyond 0.25 each on its own; smooth between. Two-handed weapon grips need it. Built instead, unasked: hands
  pushed apart (`push`, both move). Decide with the user whether both stay.
- **Hand shapes** (user: likes the basic approach "for now"): a small library of hand shapes and wrist angles (block, fist,
  cast, grip) laid over parts of a clip. Kimodo fingers do not move (0.0° in 18 clips); icewiz's rig has one finger
  chain per hand. Casting needs accurate hand motions (user). Other ideas, not chosen: a hand-aware source, more finger bones.

## 6. Labels: SAM against skin

Agreed 2026-11-22: "we do both and allow to clearly check/configure both". Only skin is built.
- `body/label/from_sam`: pictures (`blender/render`), SAM outlines, pixel to vertex. SAM has never labelled a whole body
  here, only the demon's jaw (`face_parts.py`, demon units, its SAM driver and head render are lost).
- The user approves the labels in the SAM suite before any size is taken from them. Required.
- The page shows the part colours, then the part sizes, for either label (planned in order 7, not built).
- Compare: both labels on icewiz and barb, same clips, same checks; the better is the default, the other stays selectable.
- Also used for `owner_map` (where UniRig gave skin to the wrong bone, user 2026-11-22) and `add_bone` (item 8).
- Known errors to report as numbers: points hidden in every picture take the nearest label (count); SAM outlines "arm",
  so the split still uses the joints; the stick's tubes are assumed human sizes; one tube is crude for robes, hats, bellies.
- Open: does the robe count as body.

## 7. Joint limits enforced

`limit` on joints (per part, in the body type; a character may override, as the demon's `arm_cap`). Today elbow 150°, wrist
80°, knee 150° are only flagged. Planned: enforce only if flagged bends are real. Stick elbows reach 159-160° in the
overhead clips, past the table.

## 8. Rig steps and checks not built

| Piece | What is missing |
|---|---|
| `make_skeleton` | UniRig as a step (pod lane); run by hand today (`gpu_box/unirig_cli.py`) |
| `add_bone` | geometry and SAM ways; proved by replaying the demon head against `rig/jaw/rigged_jaw_hinge.glb`, then the barb jaw |
| `move_skin`, `change_parent`, `copy_skeleton` | from the demon scripts (`fix_head_weights`, `fix_chest_weights`, `fix_wing_parent`, `fix_shoulder_parent`) and `outfit_skeleton.py` |
| `bone_count`, `owner_map`, `stretch`, `pose_sheet` | checks |
| barb's rig from scratch | replaying his steps must give a rig that passes: `bind_skin` on his current rig left 146,277 loose vertices, the original run 752 |
| demon's rig history | step order 09-24 to 09-26 not recorded (only file times); blocks nothing |

Done: a new unrigged human goes from model to mapped clip on the page with no code edit and no hand setup.

## 9. The mage's skin

Edges with a sudden weight jump: icewiz 1.64 %, barb from UniRig 1.95 %, barb after `bind_skin` 0.24 %. The check's limit is
1.95 %, barb's own bad number, and only reports. Look at icewiz in a `pose_sheet`; if he crinkles, `bind_skin`. Then
set a real limit with the user. His tube sizes come from his skin, so compare the mapping before and after.

## 10. Robot clips with body placement

`body` placement needs a neck; G1 clips have no head, neck or collarbones, so they are refused. `place` must not need a
part the source lacks (it falls back to the parts it has).

## 11. Demon with body placement

Keeps his settings (rot, bind off, arm cap 35, jaw closed 14), all configurable. For comparison only, agreed 2026-11-22.
Needs: three-part legs in `solve` (two-bone today), and no neck role on him.

## 12. Later, small

- Foot lock, only if the source's own foot slides (agreed: "not a hard foot lock").
- Forearm against forearm (barb shield f14, 20 frames): user 2026-11-23, hard to see, leave it. Legs are not pushed clear
  of anything yet.
- Fixed distances that ignore body size: 0.012 m (`swivel`), 0.0005 m (`push` split). Into body proportions; the motion
  changes a little, so after the refactor. The other tuned numbers were set on icewiz only: check on barb.
- Experiment: one shared idle as the reference pose (was order 11; planned as small).
- Twist (roll) in `align`: only if a fault is traced to it; `hand_rotation` is the hand's part of the same question.
- Tests the old plan promised and that do not exist: short arms, mirrored clip, planted foot within 1 mm, hands pair, and
  a whole motion scaled by 0.6 (the scaled hand placement is tested).
- icewiz `before` bakes of walk_v1_00, roll_back_00, cast_overhead_v1_00 are the old barb defaults, not his last
  settings: question never answered.
