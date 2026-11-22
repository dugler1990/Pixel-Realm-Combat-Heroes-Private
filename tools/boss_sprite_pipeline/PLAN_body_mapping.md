# Plan: fit motion to each character's body

Written 2026-11-22. Builds on the rigging library (PLAN_rig_library.md, steps 1-5 done). Nothing in it
is rebuilt; this adds one mapping mode, a few checks and two page controls.

## Why

What the user sees on icewiz (`wz_cast_shield_01`, mode rot): shoulders slightly off, hands go into his
face, crossed hands are not symmetric.

Cause, measured 2026-11-22:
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

## Today -> goal

| | today | goal |
|---|---|---|
| body fit | height ratio; arm / leg length in ik | every main joint measured; hands and feet placed relative to the body |
| per character | hand-tuned settings (barb ik 0.35, demon arm cap 35) | measurements, same settings for all |
| checks | angle per bone | + hand-to-head gap, left / right match, foot slide, placement error |
| comparing | by memory | before / after side by side on the page |
| rollout | map all skips clips baked with older settings | settings fingerprint; map all rebakes them |

## How the new mode works (`mode: body`)

Spine, neck, head, clavicles and hands keep the rotation copy (as rot today). Arms and legs are placed:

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
   anchor. Anchors blended by closeness on the stick: a hand near the face follows the face, a hand
   out to the side follows the shoulder.
4. **Reach it with his own arm or leg**: the existing two-bone IK. The elbow / knee bends toward where
   the stick's does, mapped the same way. Out of reach: stop at full reach, recorded.
5. **Arm cap** still applies after (the demon's fused armpit).
6. **Hips height** scales by leg length, not total height, so feet neither float nor sink.

Settings (declared in `map/character.py`, so the page form gets them):
- `mode`: rot / ik / body
- `anchor_falloff`: how fast the nearest anchor takes over. One value for all characters, chosen on
  the test clips, then locked.
- rot and ik keep working unchanged; their locks still pass.

## Checks (on every bake, every mode)

All start as info (shown, not failing). Pass limits are set after the user grades step 2, so the numbers
match what the eye says.

| check | measures | units |
|---|---|---|
| hand-to-head gap | closest wrist to head point on the target, against the stick's own gap | head lengths |
| left / right | on frames where the stick's hands mirror each other, how far the target's do not | % height |
| foot slide | target foot travel while the stick's foot is planted | % leg length |
| placement error | body mode: where each hand / foot landed against where it was sent | limb lengths |
| angle check | stays; info in body mode (angles are meant to differ) | degrees |

Head point: head bone middle on the target; eye midpoint on the stick. Both drawn on the page for the
user to confirm (step 1).

## Files

| file | change |
|---|---|
| `rigging/map/proportions.py` | + pose-independent lengths and widths (the ratios stay) |
| `rigging/map/placement.py` | new: anchors, offsets, rebuilt targets, elbow / knee direction |
| `rigging/map/transfer.py` | body mode calls placement, then the existing two-bone IK and arm cap |
| `rigging/map/body_check.py` | new: gap, left / right, foot slide, placement error |
| `rigging/map/character.py` | `mode` gets `body`; `anchor_falloff` |
| `retarget_bvh.py` | run.json: measurements, the new checks, settings fingerprint |
| `anim_web.py` | map all rebakes on a fingerprint change; before snapshots |
| `web/anim.html` | before / after side by side; joint and head-point dots; the new numbers |
| `tests/test_rigging.py` | invariants below |

Pod bake: no change (it packs all of `rigging/`).

## Tests

Automatic (no Blender, from the saved fixtures):
- **Scaled copy**: the stick mapped onto itself scaled 0.6 must give the stick's motion scaled 0.6,
  hands and feet exact (< 1 mm). Proves placement adds no error of its own.
- **Short arms**: the stick with arms shortened 25 %: a hand touching the chest on the stick touches
  the chest; a hand stretched out stays pointing the same way.
- **Mirror**: a mirrored clip gives a mirrored result.
- **Locks**: rot and ik bakes unchanged within ±0.1° (existing).

Visual (the user grades), clips `wz_cast_shield_01` (face, crossing), `roll_back_00` (big swings),
`walk_v1_00` (feet), `cast_overhead_v1_00` (reach up). All four exist on icewiz, barb and demon.

## Steps

Each ends with the user's check. The next does not start before it passes.

0. **Groundwork**: the new checks (every mode), settings fingerprint, before snapshots, before / after
   view. Bake the 4 clips on icewiz, barb and demon with their current settings as "before".
   - User checks: before / after view works; the numbers agree with what he sees (hands in face shows
     a small gap number on icewiz).
1. **Measure**: lengths and widths on both bodies, dots and head points drawn on the page.
   - User checks: dots sit on the joints; head point sits in the head.
2. **Body mode on icewiz**: the 4 clips.
   - User checks against before and the stick: shoulders, face, crossing, feet. Then pass limits for
     the checks are set from his grades.
3. **Barb and demon**: the same 4 clips in body mode.
   - User checks: no worse than their hand-tuned bakes. If the demon (wings, digitigrade legs) needs
     more, he stays on rot and it is recorded; it does not block the humans.
4. **Thickness, only if hands still hit the body after step 2**: body parts labelled by SAM
   (`face_parts.py` method) and by the skin weights (`owner_map.py`), both coloured on the page; user
   picks the truer one; part sizes from it; keep-out gap added to placement.
5. **Rollout**: human template -> body mode; map all on the pod; the page lists worst numbers first;
   user spot-checks the worst.

Lean execution: one branch (`feat/anim-suite`), unit tests before each bake, bakes only of the 4 clips
until step 5, page used for every visual check (no rendered sheets unless asked).

## Decisions for the user

1. **Hips height from leg length** (feet planted; a long-legged character stands taller than the
   stick) or from total height (today). Recommended: leg length.
2. **When a short arm cannot reach**: keep touching the body part (hand stays on the chest) or keep the
   direction (arm points the same way, hand falls short). Recommended: the anchor blend does both:
   touching near the body, direction away from it.
3. **The robe** (step 4 only): counts as body (hands stay off it) or only the body under it.
4. **Demon**: must pass step 3 in body mode, or may stay on rot.
5. **Default**: after step 3, new characters start in body mode.

## Not in this plan

Rig repair steps (transfer_weights, blur_weights, reparent, copy_skeleton), the shared idle pose,
rebuilding templates beyond step 5, twist (roll) fixing in bind: added only if a step-2 problem is
traced to twist.

## Log

- 2026-11-22: written. Measurements above from `bakes/wz_cast_shield_01/run.json`, the icewiz rig
  (`pod_sync/20261116/out/unirig_icewiz/rigged.glb`) and 3 BVH offset blocks.
