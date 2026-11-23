# Plan: rigging library (what is left)

**Target structure: STRUCTURE_rigging.md (agreed 2026-11-23, replaces the layout this plan was written for). The
sprint plan for it is not written yet; orders 8-11 below still use the old names.**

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
| 6 | fit motion to the body (`mode: body`), 6.0-6.3 | 6.0 done (best `ik` = 0.7); 6.1 built; 6.2 `body` built 2026-11-23 (hand_rotation, soft reach; hands pair and foot lock not built), 4 clips baked for the grade |
| 7 | body thickness + keep-out | built 2026-11-23 from skin weights (parts to the fingertips, hand / body, hand / hand, elbow turn, smoothing, real-mesh check in every bake); the 4 icewiz clips rebaked and looked at. Left: roll_back_00's source goes through its own head (bad clip; keep-out bends the shoulder there). SAM source not built (skin weights have not failed) |
| 8 | rollout | after 6.3 (barb graded 2026-11-23: arms ok; feet, head, knees to fix, see Open; fingerprint for map all not built) |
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

Order per frame: spine and chest are posed first by angle copy (parents first, as the bake already
runs); the chest bone's posed rotation gives "the chest's own directions"; then placement runs once,
for both hands and both feet, before any arm or leg is solved (hands touching needs both targets).

1. **Measure both skeletons** (`proportions.py`): bone lengths, torso (root to neck), neck to head:
   stick from the BVH offsets (identical in every Kimodo clip: OFFSET hash equal on 3 clips), target
   from the rig rest. Shoulder and hip half-widths from the body midline: stick at frame 1 (its rest
   lies along +X, so offsets give no widths), target from the rig rest (A-pose irrelevant). Computed
   at each bake, not stored.
2. **Hands and feet placed on the body**:
   - Two placements of each hand, blended by the stick hand's distance from its
     own body (torso line or head point), between `contact_near` and `contact_far` arm lengths:
     near the body, the hand's offset from the chest in the chest's own directions, scaled across /
     up / forward by shoulder width / torso / arm reach, added to his chest (keeps contact); away from
     the body, the hand's offset from the shoulder scaled by arm length, added to his shoulder (keeps
     the reach direction; today's `ik` at `ik_body` 0). Feet from the hips, by leg.
   - `nearest` (chest + head): built, measured, dropped 2026-11-23 (PROCESS_rigging.md, Tried and
     dropped); `anchors` is no longer a setting.
   - **Hands touching**: stick's hands closer than `pair_near` arm lengths (0.15) are a pair: their
     midpoint is placed in chest space first, then each hand at the stick's hand-to-hand offset scaled
     by arm length.
     Apart beyond `pair_far` (0.25): each hand on its own; smooth between.
3. **Reach with his own limb**: the existing two-bone IK. Out of reach: the limb stretches toward the
   target and stops short (placement error).
4. **Elbow / knee direction** (IK pole), from the current frame only. On the stick: shoulder S, elbow E,
   hand H; u = unit(H - S); offset = (E - S) - ((E - S)·u) u, written in the chest's directions (knee:
   the hips'). On the target: that direction in his chest's directions, blended toward a declared
   fallback bend direction with weight w = min(1, |offset| / (`elbow_straight` × arm length)): bent
   arm follows the stick, straight arm falls back. Fallback: elbow backward in the chest's directions,
   knee forward in the hips' (straight rests, the stick's and UniRig legs, have no bend to measure).
   No memory of earlier frames; no flip.
5. **Grounded feet**: items 2 and 6 scale the stick's feet and hips about the same reference point by
   leg length, so a planted stick foot stays fixed on him without a lock. Built: a floor offset (his
   rest ankle height against the stick's × leg ratio) so the sole meets the floor. A lock only if the
   stick's own foot slides (Kimodo foot skate, seen by the foot slide check run on the stick):
   planted = slower than `plant_speed` leg lengths per second and within `plant_height` leg lengths
   of the clip's lowest foot height; his foot holds its place, easing in and out over `plant_blend`
   seconds (two passes: the held place is known only at plant start); in a looping clip a plant that
   runs off the end continues at the start, as one plant.
6. **Hips** height and travel scale by leg length, in `body` mode only (today: total height, which
   floats or sinks the feet). `rot` and `ik` keep total height, so their locks hold.
7. **Hand rotation** (`hand_rotation`, 0-1, `body` only): 1 = wrist bend copied relative to the
   forearm (default), 0 = palm faces where the stick's palm faces in the world (what `rot` and `ik`
   do today; their locks keep it), between = blend.
8. Spine, neck, head, clavicles copy angles (as rot). Arm cap limits the hand target before the IK
   (as `ik` does today), not the solved arm after.

The bake reads the clip's frame time (the BVH `Frame Time:` line, 0.0333 s in `walk_v1_00`) into the
clip data in `blender/pose_io.py` `read_clip` (not `skeleton.py`, which bakes never use), so every
threshold is per second or per limb length, never per frame.

**Settings** (declared in `map/character.py`; the page form shows them): `mode` rot / ik / body;
`contact_near`, `contact_far`; `body_parts`, `keep_out_margin`, `keep_out_smooth` (order 7); `pair_near`,
`pair_far`; `elbow_straight`; `plant_speed`, `plant_height`, `plant_blend`; `hand_rotation`;
`reach_soft` (added in 6.2: the last share of reach eased in, a hard stop popped knees). Shared
human defaults, in each setting's declaration (as `bind_axis`), not in templates: templates are copied
once, so the 7 existing character files would lack the keys and fail to load. A value is tuned only
when a graded failure needs it. `rot` and `ik` stay unchanged and configurable; `ik` is compared
against `body` on the same clips and checks.

### Checks (every bake, every mode; info until the 6.2 grades set the limits)

| check | measures | from |
|---|---|---|
| limb-to-body gap | closest point of each limb part (upper arm, forearm, hand, shin, foot; arm to arm) to the head point and torso line; his closest approach, the stick's gap beside it; % of height (not head lengths: not measurable on UniRig, PROCESS_rigging.md Log 2026-11-23) | 6.1 |
| left / right | on frames where the stick's hands mirror each other, how far his do not; % height | 6.1 |
| foot slide | his foot travel while the stick's foot is planted; % leg length | 6.1 |
| pops | per joint, speed and acceleration peaks against the stick's same joint; flags spikes the stick does not have | 6.1 |
| loop seam | when the stick's first and last frames match, his must too | 6.2 |
| placement error | where each hand / foot landed against where it was sent; limb lengths | 6.2 |
| joint bend | each joint's bend against `map/limits.py`; degrees past the limit (twist waits for the twist question, Open) | 6.2 |
| angle check | unchanged; info in body mode (angles are meant to differ) | exists |

Head point: the same definition on both bodies (eye midpoint on one and head bone middle on the other
would bias the gap): the middle of the head, from the head joint to the head's end (bone tail on the
target, end of the head joint on the stick). Defined in 6.1 and checked against both meshes there (a
hat can move the target's tail); drawn on the page in 6.2.

### Files

| file | change |
|---|---|
| `map/placement.py` | new: hand / foot targets; `ik` (moved from transfer.py first, same maths) and `body` |
| `map/transfer.py` | calls placement, then the existing two-bone IK and arm cap; gets shorter |
| `map/proportions.py` | + pose-independent lengths and widths |
| `map/body_check.py` | new: the checks above |
| `map/limits.py` | new: one table of human joint limits per role, a character overrides a role; `arm_cap` becomes an entry after 6.2 |
| `blender/pose_io.py` | `read_clip` reads the BVH frame time |
| `map/character.py` | the settings above, defaults in the declarations |
| `retarget_bvh.py` | run.json: measurements, checks, settings fingerprint |
| `anim_web.py` | map all rebakes on a fingerprint change; before snapshots |
| `web/anim.html` | before / after side by side; joint and head-point dots; the numbers |
| `tests/` | the tests below; fixtures for icewiz `wz_cast_shield_01` and `walk_v1_00`; fixtures store frame time |

### Tests (no Blender, from fixtures)

- **Scaled copy**: the stick onto itself scaled 0.6 gives the stick's motion scaled 0.6, hands and feet
  within 1 mm.
- **Short arms**: arms shortened 25 %: a hand on the chest stays on the chest; a stretched hand keeps its
  direction.
- **Mirror**: a mirrored clip gives a mirrored result.
- **Smooth in, smooth out**: no pop flagged on a smooth input, across every switch (pair blend, elbow
  fallback, plant blend, reach stop).
- **Grounded foot**: a planted stick foot gives his foot within 1 mm of where the plant began, until it
  lifts, by the scaling alone; with the lock, also on a skating input, and a plant across a loop seam
  is one plant.
- **Hands pair**: grip gap equals the stick's, scaled by arm length, within 1 mm.
- **Elbow**: an arm straightening and bending again keeps its bend side; a straight rest uses the
  declared fallback.
- **Locks**: rot and ik unchanged within ±0.1°, also after ik moves into placement.py.

Visual clips (the user grades): `wz_cast_shield_01` (face, crossing), `roll_side_00` (big swings; replaced `roll_back_00`, whose stick goes through its own head),
`walk_v1_00` (feet, loop), `cast_overhead_v1_00` (reach up); on icewiz, barb, demon. 6.3 adds 2-3
random clips per character.

### Steps (each ends with the user's check)

6.0 **The cheap test, no code**: first his current bakes of the 4 clips (rot, joint bind, all bound)
   are copied aside as the "before", since a page bake replaces the clip's only bake. Then
   `wz_cast_shield_01` and `walk_v1_00` on icewiz in `ik` at `ik_body` 0.7, then 1.0, each looked at
   on the page before the next.
   - User: does either fix the face and crossing? Whatever `ik` leaves wrong is what `body` has to fix.
6.1 **Thin groundwork**: icewiz fixtures (`wz_cast_shield_01`, `walk_v1_00`); frame time read; head
   point and torso line defined; checks gap, left / right, foot slide, pops into run.json (info only);
   a plain side-by-side view (before / after).
   - User: the view works; the numbers agree with what he sees on icewiz.
6.2 **Experiment: `body` against the best `ik` from 6.0**, on icewiz. First commit: ik moved into
   placement.py, locks pass. Then `body` with `anchors: chest`: lengths computed and joint dots drawn
   in the same commit; loop seam, placement error, joint bend checks. `hand_rotation` 1 is part of the
   first `body` bake: 6.0 showed `ik`'s world-kept hands bending the wrists unnaturally around each
   other (PROCESS_rigging.md Log); the joint bend check reads the wrist. Hands pair, and the foot lock
   (only if the stick skates), are added where a grade shows `ik` failing there.
   - User grades the 4 clips, two lists: on the body (face, crossing, feet grounded) and reach
     (placement error; an overhead reach can stop short and still be right on the body). Grades set
     the check limits; the method(s) kept are recorded.
6.3 **Barb and demon**: "before" bakes of their 4 clips, then the same clips plus 2-3 random ones with
   the method(s) kept. Settings fingerprint for map all (rebake on changed settings) added here.
   - User: no worse than their current bakes. The demon is shown for comparison only: he keeps his
     settings (rot, bind off, arm cap 35, jaw closed), all configurable; his three-segment legs do
     not fit the two-bone IK.

Done when (order 6): humans share the kept mode's defaults; the user's grades pass on the 4 clips plus
2-3 random ones per character; the rot and ik locks hold.

Lean execution: one branch (`feat/anim-suite`); unit tests before each bake; bakes only of the test
clips until order 8; every visual check on the page (no rendered sheets unless the user asks).

### Known systematic errors (reported as numbers beside each bake)

- Out of reach: the limb stops short, no special rule (placement error).
- Joint limits are flagged before they are enforced.

## 7. Body thickness + keep-out (only if limbs still hit the body after 6.2)

Mesh points labelled by part two ways, both built and shown on the page: SAM (`face_parts.py` method,
labels verified by the user in the SAM suite and polished there as needed) and skin weights
(`owner_map.py`). Part sizes from each into `body.json` in the rig version (rig step `body_parts`,
setting `source: sam | weights`). Keep-out gap for every limb part in placement; joint limits enforced
only if 6.2 flags bad bends. User checks the part colours, then the sizes, then the clips with each
source. Open: does the robe count as body.

Known systematic errors (numbers beside each bake):
- The stick has no mesh: its part sizes are standard human sizes, marked as assumed.
- SAM: points hidden in every view take the nearest labelled neighbour's part (count shown).
- Parts as rounded tubes approximate robes, hats, the demon's belly (worst gap shown).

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
- Twist (roll) in bind: added to order 6 only if a 6.2 problem is traced to twist. `hand_rotation` is the
  hand's part of the same roll question; keep them together.
- Hands: Kimodo clips have no finger motion (0.0°, 18 clips), so blocks and casts have limp hands whatever the
  mapping does. Hand-shape overlays, a hand-aware source or more finger bones: not decided (PROCESS_rigging.md Log).
- Forearm against forearm is not kept out (barb shield: 20 frames); only hand against hand is. User
  2026-11-23: hard to see, leave it.
- barb (user grade 2026-11-23, numbers in PROCESS_rigging.md Log): sideways foot position scales by leg length, not hip
  width (narrow, sassy walk); head pitched 11-21° too far; knees never straighter than 15°. To fix before order 8.
