# Mesh pose step 3: wounds on the pose and on roles (plan, 2026-12-04; user 2026-12-04: yes to all)

Goal: a broken limb is one override on the hero's one pose. His body, worn pieces, held weapon and hit shapes
all show it, because they all read that pose. Limbs are named by role, never by bone number.
Rules: `docs/ARCHITECTURE_mesh_pose.md` (R3, R4 step 3, R5, R9, R13). Process doc: `docs/PROCESS_mesh_pose.md`.
No paid calls, no pod, no pack re-export.

Not in this step: weapons as attachments (4), IK (5), crossfade (6), bosses and monsters (no wounds), healing
or respawn rules, a look for the wounded walk (a limp), blood.

## Facts (read 2026-12-04)

Branch `feat/mesh-wounds` (worktree `C:\Users\Douglas\Pixel-Realm-mesh-wounds`, 993bac39 = its remote; 41
commits behind main; its last own commit is "WIP, saved in the 2026-12-03 sweep, not reviewed"). Notes:
`docs/damage/NOTES_mesh_wounds.md` on that branch.

- Rules, kept as they are: `Code/wounds.py` (87 lines, no pygame, no numpy): four limbs, `LIMB_HP` 40, bleed
  1 hp/s arms and 2 hp/s legs for 20 s, speed x0.6 / x0.35 for one / two broken legs, no swing with the weapon
  arm broken. `tests/test_wounds.py` (5 tests).
- Hooks, kept, ported to today's code: `BasePlayer.receive_interaction` (a hit that cost health wounds the
  limb it landed on), move speed x `speed_factor()`, bleed in `Player.update`, `HeldWeaponAbility.try_start`
  refuses without `can_swing()`, debug keys F9-F13 behind `PRCH_WOUND_DEBUG=1`, scene `mesh_wounds`.
- Pose code, replaced: `Code/wound_pose.py` (175 lines), `bone_override=` in `player_mesh.py` and
  `render_backend.py` (a second one-row bone texture: step 2.3's pose row already is that).
- What is wrong with the pose code (each from its notes or the files):
  - **Left and right are swapped.** Its `arm_r` (the "weapon arm") is bones 7-12. `regions.json` and the Boss
    roles file (`bosses/barb/gear_test/barb_roles.json`) both say +X is his left: bones 7-12 are his left
    arm. Every weapon's `grip.json` names `bone_16` (right hand). So the branch hangs the empty arm and
    stops the swing, while the sword arm keeps swinging the clip. Same for the legs (20-23 are his left).
  - Bone numbers in the code (`LIMB_CHAINS`, `range(28)`), the pack name `"barb"` in the code.
  - No parents: each limb's parent is guessed per pack as the bone that stays nearest over all frames. One
    plate piece guesses another parent (`barb_fullplate/shoulder_l`: 3, not 6). The skeleton file has the
    parents now (step 2.1).
  - Draw only: the hit shapes, capsules and prints keep the unbroken pose (R5).
  - The arm hangs "down" in the collarbone's rest frame, so it leans when the shoulder leans (attack frame 46:
    hand 0.079 off; its test covers frames 0 and 23 only).
  - Per draw, per pack: +1.16 ms a frame with four limbs broken (its measure, GTX 1050).
  - Its own hit-to-limb pick (`pick_limb`: nearest capsule axis). Main already picks the body part a hit
    lands on for armour (`body_regions.py`: the capsule in front under the contact, region and side from
    `regions.json`), on the pose since step 2.4.
- The barb's bones (from `skeleton.json`): collarbones 6 (left) and 13 (right) under bone 3; upper arm,
  forearm, hand, three finger bones 7-12 (left) and 14-19 (right); thigh, shin, foot, toe 20-23 (left) and
  24-27 (right) under the root, bone 0.
- The Boss roles file names arm bones `shoulder` 6/13, `elbow` 7/14, `wrist` 8/15, `hand` 9/16 and leg bones
  `hip`, `knee`, `ankle`, `foot`. It is not in the repo and the game reads none of it (the grip tool reads
  it and writes bone names into `grip.json`).

## Decisions (user 2026-12-04: yes to all six)

| # | Question | Answer |
|---|---|---|
| W1 | How the branch's work comes in | not by merging the branch. `wounds.py`, its tests and its notes are copied onto `feat/weapons`; the hooks and the scene are ported by hand; `wound_pose.py` and `bone_override` are not taken. `feat/mesh-wounds` is left alone until you say what happens to it |
| W2 | Which arm stops the swing | the arm whose hand holds the weapon (`grip.json`'s hand, looked up in the roles). Bare hands: his right arm |
| W3 | How a broken arm hangs | straight down on screen whatever his torso does, rigid from the shoulder (upper arm, forearm, hand in their rest shape). Fingers of the weapon hand stay closed, the weapon hangs with the hand. The branch's arm leaned with the shoulder |
| W4 | How a broken leg looks | as the branch: locked straight in its rest shape under the hip, riding the hip. The foot can leave the ground line (the branch notes this). A limp is not in this step |
| W5 | Which limb a hit wounds | the body part the armour code already found for that hit (`body_regions`): upper arm, forearm, hand = that arm; thigh, shin, foot = that leg; anything else wounds no limb. One pick for armour and wounds |
| W6 | Health regen hides the bleed (regen 1 hp a frame, bleed 1-2 hp a second; branch notes) | not changed in this step: your call later, it is a game rule |

## Steps

Each sub-step is one commit and leaves the game working.

**3.1 Roles file in the game.** Built 2026-12-04. As built: the source file names the upper arm `elbow` and the
thigh `hip`; `tests/test_roles.py` 5 pass (limbs 6 / 6 / 4 / 4 bones, 28 bones' sides equal `regions.json`'s,
13 grips in `arm_r`'s hand).
- `Graphics/Meshes/<body>/roles.json`: the skeleton's stamp, and by role: each limb's first bone (`arm_l`,
  `arm_r`: the upper arm; `leg_l`, `leg_r`: the thigh), each hand, the root. Bone names, not numbers.
- A limb's other bones are not listed: they are every bone under its first bone in the skeleton's parents
  (forearm, hand, fingers; shin, foot, toe). So a rig with another finger count needs no other file.
- Written by `tools/boss_sprite_pipeline/export_roles.py` (numpy and json only) from the Boss roles file and
  the pack's `skeleton.json`. Stops when a named bone is not in the skeleton or a limb's first bone is not
  under the collarbone / root the roles name.
- `Code/roles.py`: load beside the skeleton, refuse another stamp, `limb_bones(limb)`, `limb_of(bone)`,
  `hand_limb(hand bone)`. `MeshBossPack` loads it with the skeleton (None without the file).
- Check: `tests/test_roles.py`: stamp refused when it differs; the four limbs' bones are 6 / 6 / 4 / 4 and
  share none; `limb_of` agrees with `regions.json`'s side for every arm and leg bone (28 bones); the hand in
  each of the 13 weapons' `grip.json` is `arm_r`'s.

**3.2 The override on the pose.** Built 2026-12-04. As built: a limb rigid in its rest shape under its parent
is the parent's own skin matrix on every bone of the limb (leg), turned about the shoulder for an arm: no
walk through the parents is needed (`mesh_pose._break`); the long way is written out in the test. Numbers
(`tests/test_wound_pose.py`, 7 pass, 285 frames): bones outside the limb 0.0; hand off the line under the
shoulder 1e-08 of his height (bound 1 %); shoulder off the collarbone 2e-08; arm length change 2e-07;
against the parents-first build 1e-15; sword (86,743 vertices) and gauntlet (7,078 off the fingers) against
one rigid matrix 6e-17; one pose 0.002 ms unbroken, 0.29 ms with four limbs broken, once per frame shown.
- `hero_pose(pack, frame, grip=None, broken=())`. Order (R4): the stored frame; then each broken limb; then
  the closed fingers (they are hand x closed, so they follow a hanging hand).
- A broken limb, from the skeleton: its first bone = its parent's posed matrix x an override relative to the
  parent; every bone under it = its own parent x its rest matrix relative to its parent. Leg: the override is
  the thigh's rest matrix relative to the root (locked). Arm: the rest matrix turned about the shoulder so
  shoulder -> hand points down in model space on this frame.
- `Pose.key` = (body, frame, grip id, broken limbs) (R9). `PlayerMesh.pose()` reads the hero's broken limbs
  (set in `update` as the branch does) and makes a new pose when they change.
- Nothing else changes: the draw, every worn piece, the weapon, hit shapes, capsules, prints and stuck arrows
  already read the pose.
- Check: `tests/test_wound_pose.py` rewritten on the pose, all 285 frames:
  - no limb broken: the pose equals step 2's, difference 0.0;
  - a broken limb changes no bone outside it (0.0);
  - arm: the hand is under the shoulder within 1 % of his height on every frame (the branch: 2 frames); the
    shoulder-to-hand length equals rest (rigid);
  - leg: thigh, shin, foot, toe relative to the root equal rest on every frame of walk and run;
  - a plate gauntlet's vertices and the weapon move with the body's hand (same pose: one check);
  - hit points of the broken arm lie under the shoulder too (hit = draw);
  - time to make a pose with four limbs broken against none (number reported; the branch cost 1.16 ms).

**3.3 Rules and hooks.** Built 2026-12-04. As built: the bleed goes through the resolver in whole points
(`source_kind="bleed"`, like venom): the branch subtracted health directly, which the one-path guard test
refuses. `tests/test_wounds.py` 7, `tests/test_wound_hits.py` 9 pass. Wider set 527 pass; the 9 that fail also
fail on main's code (3 known, 6 in abilities / co-op / remote player, run there the same way).
- `Code/wounds.py` and `tests/test_wounds.py` from the branch. `LIMB_CHAINS` and `limb_of_bone` leave it
  (the roles have them); `WEAPON_ARM` becomes an argument: `can_swing(weapon_arm)`.
- `BasePlayer`: `self.wounds`, `receive_interaction` (the limb from `body_regions`, W5), speed factor, bleed,
  debug keys. `HeldWeaponAbility.try_start`: no swing when the weapon arm is broken (W2).
- Check: the branch's rule tests pass with the names fixed; a test that a hit `body_regions` places on his
  right forearm lowers `arm_r`'s hp and no other limb's; `can_swing` False only for the arm that holds.

**3.4 Scene and look.** Built 2026-12-04: `mesh_wounds` headless PASS; full headless run as the baseline
(`knockback_mass`, `plate_stops` FAIL, known; 5 PASS; 10 probes). `draw_equipment.py --broken` draws him.
The user's look 2026-12-04 (four-panel picture, healthy against broken): not too bad, will need tweaks, move on. Seen: the sword sticks out level from the hanging hand and crosses his thighs from the
front; hanging arms close against the hips; locked legs slide.
- `mesh_wounds` in `Code/test_suite_driver.py` (the branch's, ported): full plate and a sword; weapon arm
  hangs, one leg locks, then the other; passes on the rules' numbers and on the pose key naming the three
  limbs. Headless and windowed.
- Your look: the sword arm hangs with the sword, the gauntlet stays on it, legs lock, nothing leaves the body.

**3.5 Docs.** Done 2026-12-04. `PROCESS_mesh_pose.md` log; `docs/damage/NOTES_mesh_wounds.md` brought over and corrected
(sides, method); architecture table row; `Code/PROCESS_test_suite.md` scene line.

## Risks

- A hanging arm passes through his hip or a worn piece: it is rigid and straight down. Seen only in the look;
  if it does, the fix is an angle out from the body (a number: asked first).
- `body_regions` names the part under the contact pixel; a hit with no contact point falls back to the centre
  of the overlap (the branch's rule), which is often the torso: such hits wound no limb.
- The branch's scene was written for the old driver name and an older `Scene` base: ported, not copied.
- Float order in the hierarchy rebuild: limbs are rebuilt from parents, so an unbroken limb is never touched
  (its numbers stay the stored frame's).
