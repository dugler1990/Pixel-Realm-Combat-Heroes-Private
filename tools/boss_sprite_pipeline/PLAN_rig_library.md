# Plan: rigging library (what is left)

Written 2026-11-21; trimmed 2026-11-22 to the work left. The finished design (layout, rig versions,
character file, settings, rig steps, map functions, locks, rig histories) and its method are in
PROCESS_rigging.md.

Goal: every technique that made a character usable is a named step with declared settings, run from the
anim page, recorded per rig version, and checked by numbers. No character code, no bone numbers in code,
no hidden defaults.

## State (feat/anim-suite, 2026-11-22)

| Order | Part | State |
|---|---|---|
| 1-5 | library, rig versions, character files, map split, proportions, rig steps roles_walk / reweight / rehome_orphans / manual / move_pivot / add_bone joint, Rig section, stale flags | done; 29 tests pass. Gaps: `stretch`, `owner_map`, `pose_sheet` checks not built (order 10) |
| 6 | fit motion to the body (`mode: body`), 6.0-6.3 | **next** |
| 7 | body thickness + keep-out | only if limbs still hit the body after 6.2 |
| 8 | rollout | after 6.3 |
| 9 | add_bone geometry + sam | not built |
| 10 | transfer_weights, blur_weights, reparent, copy_skeleton; checks stretch, owner_map, pose_sheet | not started |
| 11 | experiment 2: a shared idle as reference pose | not run |

## 6. Fit motion to the body

### Why

icewiz, `wz_cast_shield_01`, mode rot: shoulders slightly off, hands into his face, crossing not
symmetric. Measured 2026-11-22 (rig v1, that bake's run.json):
- The mapping copies joint angles; the only body fit is one height ratio (root travel) and, in ik mode,
  total arm / leg length.
- icewiz over height against the stick: arms 0.77, shoulders 0.83, legs 0.91. Same angles on shorter
  arms and narrower shoulders put the hands elsewhere.
- His rig is symmetric (4 mm; hands 12 mm). The angle check scored 0.3° and cannot see where hands land.
- NOTES_retarget_kimodo.md (demon, 2026-09): same ceiling, joints 10 % of height apart; "past it lies
  copying end-effector positions". Never built.

### How body mode works

1. **Measure both skeletons**, pose-independent (`proportions.py`): every bone length; shoulder and hip
   half-widths from the body midline; torso (root to neck); neck to head. Stick from the BVH offsets
   (identical in every Kimodo clip: OFFSET hash equal on 3 clips), target from the rig rest (A-pose
   irrelevant). Computed at each bake, not stored.
2. **Hands and feet placed on the body** (`anchors` setting):
   - `chest` (built first): hand offset from the chest in the chest's own directions, scaled across /
     up / forward by shoulder width / torso / arm reach, added to his chest. Feet from the hips, by leg.
   - `nearest`: several anchors (chest, head, shoulder, other hand) combined, closest counting most.
     Built only if `chest` leaves the face gap wrong in 6.2.
   - **Hands touching**: stick's hands closer than `pair_near` arm lengths (0.15) are a pair: their
     midpoint is placed first, then each hand at the stick's hand-to-hand offset scaled by arm length.
     Apart beyond `pair_far` (0.25): each hand on its own; smooth between.
3. **Reach with his own limb**: the existing two-bone IK. Out of reach: the limb stretches toward the
   target and stops short (placement error).
4. **Elbow / knee direction** (IK pole), from the current frame only. On the stick: shoulder S, elbow E,
   hand H; u = unit(H - S); offset = (E - S) - ((E - S)·u) u, written in the chest's directions (knee:
   the hips'). On the target: that direction in his chest's directions, blended toward his rest bend
   direction with weight w = min(1, |offset| / (`elbow_straight` × arm length)): bent arm follows the
   stick, straight arm falls back to his rest bend. No memory of earlier frames; no flip.
5. **Planted feet locked to the floor**: planted = the stick's foot slower than `plant_speed` (leg
   lengths per second) and within `plant_height` (leg lengths) of the clip's lowest foot height. While
   planted his foot holds where the plant began (floor height, place, heading); blend in and out over
   `plant_blend` seconds.
6. **Hips** height and travel scale by leg length (today: total height, which floats or sinks the feet).
7. **Hand rotation** (`hand_rotation`, 0-1): 1 = wrist bend copied relative to the forearm (default),
   0 = palm faces where the stick's palm faces in the world, between = blend.
8. Spine, neck, head, clavicles copy angles (as rot). Arm cap still applies after placement.

`skeleton.py` reads the clip's frame time, so every threshold is per second or per limb length, never
per frame.

**Settings** (declared in `map/character.py`; the page form shows them): `mode` rot / ik / body;
`anchors` chest / nearest; `anchor_falloff` (nearest only); `pair_near`, `pair_far`; `elbow_straight`;
`plant_speed`, `plant_height`, `plant_blend`; `hand_rotation`. One value set for all characters, set on
the test clips in 6.2, then locked. `rot` and `ik` stay unchanged and configurable; `ik` is compared
against `body` on the same clips and checks.

### Checks (every bake, every mode; info until 6.2 grades set the limits)

| check | measures | from |
|---|---|---|
| limb-to-body gap | closest point of each limb part (upper arm, forearm, hand, thigh, shin, foot) to the head point and torso line, against the stick's own gap; head lengths | 6.0 |
| left / right | on frames where the stick's hands mirror each other, how far his do not; % height | 6.0 |
| foot slide | his foot travel while the stick's foot is planted; % leg length | 6.0 |
| pops | per joint, speed and acceleration peaks against the stick's same joint; flags spikes the stick does not have | 6.0 |
| loop seam | when the stick's first and last frames match, his must too | 6.2 |
| placement error | where each hand / foot landed against where it was sent; limb lengths | 6.2 |
| joint bend | each joint's bend and twist against `map/limits.py`; degrees past the limit | 6.2 |
| angle check | unchanged; info in body mode (angles are meant to differ) | exists |

Head point: head bone middle on the target, eye midpoint on the stick; both drawn on the page (6.1).

### Files

| file | change |
|---|---|
| `map/placement.py` | new: hand / foot targets; `ik` (moved from transfer.py first, same maths) and `body` |
| `map/transfer.py` | calls placement, then the existing two-bone IK and arm cap; gets shorter |
| `map/proportions.py` | + pose-independent lengths and widths |
| `map/body_check.py` | new: the checks above |
| `map/limits.py` | new: one table of human joint limits per role, a character overrides a role; `arm_cap` becomes an entry after 6.2 |
| `map/skeleton.py` | reads frame time |
| `map/character.py` | the settings above |
| `retarget_bvh.py` | run.json: measurements, checks, settings fingerprint |
| `anim_web.py` | map all rebakes on a fingerprint change; before snapshots |
| `web/anim.html` | before / after side by side; joint and head-point dots; the numbers |
| `tests/` | the tests below; fixtures for icewiz `wz_cast_shield_01` and `walk_v1_00` |

### Tests (no Blender, from fixtures)

- **Scaled copy**: the stick onto itself scaled 0.6 gives the stick's motion scaled 0.6, hands and feet
  within 1 mm.
- **Short arms**: arms shortened 25 %: a hand on the chest stays on the chest; a stretched hand keeps its
  direction.
- **Mirror**: a mirrored clip gives a mirrored result.
- **Smooth in, smooth out**: no pop flagged on a smooth input, across every switch (pair blend, elbow
  fallback, plant blend, reach stop).
- **Foot lock**: a planted foot within 1 mm of where the plant began, until it lifts.
- **Hands pair**: grip gap equals the stick's, scaled by arm length, within 1 mm.
- **Elbow**: an arm straightening and bending again keeps its bend side.
- **Locks**: rot and ik unchanged within ±0.1°, also after ik moves into placement.py.

Visual clips (the user grades): `wz_cast_shield_01` (face, crossing), `roll_back_00` (big swings),
`walk_v1_00` (feet, loop), `cast_overhead_v1_00` (reach up); on icewiz, barb, demon. 6.3 adds 2-3
random clips per character.

### Steps (each ends with the user's check)

6.0 **Groundwork**: frame time read; settings fingerprint (map all rebakes changed settings); before
   snapshots; side-by-side view; checks gap, left / right, foot slide, pops. Bake the 4 clips on icewiz
   (his latest settings), barb and demon (theirs) as "before".
   - User: the view works; the numbers agree with what he sees on icewiz.
6.1 **Measure**: lengths and widths on both bodies; dots and head points on the page.
   - User: dots sit on the joints, head point in the head.
6.2 **Body mode on icewiz**. First commit: ik moved into placement.py, locks pass. Then body
   (`anchors: chest`), loop seam, placement error, joint bend. Bake the 4 clips in `ik` at `ik_body`
   0.35 / 0.7 / 1.0 and in `body`.
   - User: each against before and the stick (shoulders, face, crossing, feet). His grades set the
     check limits and the shared setting values; the method(s) kept are recorded.
6.3 **Barb and demon**: the 4 clips plus 2-3 random ones, with the method(s) kept.
   - User: no worse than their current bakes. The demon is shown for comparison only.

### Known systematic errors (reported as numbers beside each bake)

- Out of reach: the limb stops short (placement error).
- The stick has no mesh: its part sizes (order 7) are standard human sizes, marked as assumed.
- SAM (order 7): points hidden in every view take the nearest labelled neighbour's part (count shown).
- Parts as rounded tubes approximate robes, hats, the demon's belly (worst gap shown).
- Joint limits are flagged before they are enforced.

### Decisions (2026-11-22)

- Hips scale by leg length. Out of reach: no special rule.
- Demon keeps his settings (rot, bind off, arm cap 35, jaw closed), all configurable; his three-segment
  legs do not fit the two-bone IK.
- Rollout default: whichever mode the user grades best.
- Before / after side by side. icewiz "before" = his latest bakes (rot, joint bind, all bound).

## 7. Body thickness + keep-out (only if limbs still hit the body after 6.2)

Mesh points labelled by part two ways, both built and shown on the page: SAM (`face_parts.py` method,
labels verified by the user in the SAM suite and polished there as needed) and skin weights
(`owner_map.py`). Part sizes from each into `body.json` in the rig version (rig step `body_parts`,
setting `source: sam | weights`). Keep-out gap for every limb part in placement; joint limits enforced
only if 6.2 flags bad bends. Open: does the robe count as body.

## 8. Rollout

Human template -> the mode graded best; map all on the pod; the page lists the worst numbers first; the
user spot-checks those.

## 9-11

9. `add_bone` geometry and sam, proved by replaying the demon head against
   `rig/jaw/rigged_jaw_hinge.glb`; then the barb jaw.
10. `transfer_weights`, `blur_weights`, `reparent`, `copy_skeleton` from the demon scripts; checks
    `stretch`, `owner_map`, `pose_sheet`.
11. Experiment 2: a shared idle as `reference_pose`.

Done when: a new UniRig character is a copied template plus `unirig` and `roles_walk`, then map and
checks from the page with no code edit; the chosen mode passes the user's grade on the test clips; the
barb chain replays to a rig that passes its checks; the locks hold.

## Open

- The demon's rig-step order between 09-24 and 09-26 (only file times). Does not block anything.
- Twist (roll) in bind: added to order 6 only if a 6.2 problem is traced to twist.
