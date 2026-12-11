# Mesh characters: skeleton, shape, animation, pose (2026-12-03, for the user's check)

Status: direction agreed by the user 2026-12-03; nothing built. This doc sets the rules; each step gets its own
plan before building. Step 2's plan: `PLAN_mesh_pose_step2.md`. Process doc: `PROCESS_mesh_pose.md`.
Decided by the user 2026-12-03: one pose per character per tick is the direction; the file split comes later;
weapons become attachments; a spike first (done, below).
Reviewed 2026-12-03 by five agents (2 Sonnet, Opus medium / high / extra high): all "right direction, with
changes"; the changes are folded in. Lines marked (review) are a reviewer's finding, not re-checked.

## The problem

A pack stores the finished matrix of every bone on every frame (`skin.npz` `skin_mats`). The game can only ask
for "frame N of pack X". It has no skeleton (parents, rest pose) and no pose of its own. What follows from that:

- every worn piece and weapon carries a copy of the body's whole animation (26 barb packs, identical, diff 0.0);
  a new clip means re-exporting every piece;
- a held weapon copies the animation of the body and of every worn piece (`MeshBossPack.gripped`);
- `feat/mesh-wounds` guesses parents from the motion and hard-codes barb bone numbers;
- `PLAN_two_handed.md` bakes the left arm into one clip offline: the game cannot bend an arm;
- the move library cannot crossfade (`PLAN_move_library.md:194-195`).

At the move library's size (112 barb clips, about 7,425 frames) one fully dressed barb would hold about 185 MB
of animation, plus about 171 MB per weapon held (review, arithmetic from pack shapes). With one pose per tick:
about 6 MB per hero.

## Spike (2026-12-03, barb, nothing in the repo changed)

Scripts and outputs: session scratchpad `spike/` (`dump_skeleton.py`, `spike.py`, `crossfade_compare.png`), not
in the repo; the method and numbers are in `PROCESS_mesh_pose.md`.
Method: parents and rest matrices read from `barb/game_clips/clips.blend` (opened, never saved), tested against
`Graphics/Meshes/barb/skin.npz` with numpy.

- The pack's bone order equals the armature's deform bones (29) + `__identity__`. All 29 are deform bones.
- Each bone's transform relative to its parent, recovered from the stored matrices: rigid (det 1.00000,
  orthogonality error 5e-06).
- Relative position of every non-root bone: constant over all 285 frames and equal to the rest pose (change
  0.00000 of his height). So a frame is the root's position + one rotation per bone, nothing else.
- Skin matrices rebuilt from those: max error 1.8e-07 with float32 storage. A number-identical check is possible.
- Crossfade half-way, joint opening as a share of his height, 36 frame pairs per clip pair:

  | Clip pair | Blend of finished matrices (median / max) | Blend relative to parent (max) |
  |---|---|---|
  | idle -> attack | 0.117 / 0.450 | 0.000 |
  | move -> attack | 0.097 / 0.414 | 0.000 |
  | run -> jump | 0.078 / 0.225 | 0.000 |
  | attack -> cast | 0.180 / 0.359 | 0.000 |
  | idle -> run | 0.053 / 0.075 | 0.000 |

  Picture (idle f56 -> attack f31): the finished-matrix blend crumples the sword arm; the parent-relative blend
  gives a whole body. So blending needs the skeleton; it cannot run on today's packs alone.
- Foot anchor: the pack's pivot is (0.137, -0.067), floor -0.531. The rest mesh's centre is (0.000, 0.002),
  floor -0.504. Per clip alone the centre runs from (-0.019, 0.017) (idle) to (0.134, -0.212) (attack): the
  anchor is set by whichever clip reaches furthest, and moves when a clip is added.
- Upstream already has most of the skeleton: `characters/barb/rig/v1/record.json` holds each bone's parent and
  rest (position + rotation) and `bone_hash` (d2281fd9771e, 29 bones); `rig/v1/roles.json` holds 22 roles, no
  fingers.

Not covered by the spike: other characters; whether the left hand can reach the handle through the sweep (the
sweep is not in the pack); game renders (the picture is a point cloud).

## Rules

**R1. Skeleton, one per character, shipped to the game.** Bones in skinning order, each bone's parent, rest
matrices, the armature's world matrix, the foot anchor, height and reach box (R8). Written by the export from
the same armature the clips use. First as a small file beside today's packs; no pack is re-made for it.

**R2. Stamp.** One hash of the skeleton: bone order (the index space of `joints`), parents, rest matrices,
armature world matrix. Not names, roles, capsules, anchor or clips. The rig record's `bone_hash` already hashes
names, parents and rest pose (`PROCESS_rigging.md:35`): extend or reuse it, do not add a second one. Every
shape, animation, grip and roles file carries the stamp; the loader refuses a mismatch. Bone names cannot do
this: they are generic (`bone_0`...), and four of six humanoids share names and parents (review).

**R3. Roles, never bone numbers.** One shared role vocabulary for all humanoids (the rigging library's body
types), each character's roles file mapping role -> bone. To add: finger chains, limb chains, sockets (R7).
Game code, grip, IK and wounds name roles. One skeleton per character stays; a shared skeleton per body type is
not planned (fitting an outfit to another body is geometry, not skeleton).

**R4. One pose per character per tick.** A pose is the root's position and one parent-relative rotation per
bone. The simulation owns it, not the draw (hits must not depend on what was drawn). Built in this order:

1. sample the clip at its clip time (time scaling allowed), relative to parent;
2. crossfade / layers, relative to parent;
3. overrides relative to parent: closed fingers (grip), a broken limb hanging (wounds);
4. build world matrices, parents first;
5. attachments: the weapon from its socket (R7);
6. IK, targets read from the attachments (left hand onto the handle); a broken arm switches its IK off;
7. rebuild the children of anything IK moved, then the attachments again;
8. finished skin matrices.

Mirroring stays offline (clips are mirrored when made).

**R5. Everything reads the pose.** Body, worn pieces, weapon, hit shapes, capsules, body regions, body contact,
footprints and stuck arrows take the character's pose. None reads a pack frame itself. One upload of the pose
per character per tick, shared by the body, every piece and the print pass.
Readers of a frame today (found by the reviews; list to confirm when step 2 is planned): `player_mesh.py`
(draw, `piece_frames`, `update` sets `skin.frame`), `render_backend.py` (`draw_mesh_boss`, `_print_mesh`,
`_skin_pack_state`), `mesh_points.py` (`posed`, `outline`, `frames_of`, `_mats`), `Player.py:326,352,374`,
`stuck_arrows.py:95`, `mesh_boss.py` (`posed_capsule_ends`, `body_mask`, `body_bounds`), `body_regions.py:92`,
`body_contact.py:201`, `YsortCameraGroup.py:797`, `combat_unit.py:700-791`.

**R6. Game logic reads clip time and named events.** Hit windows, phases, jump timing and input windows are
clip-local. Only the pose builder turns clip time into frames. No code names a pack-wide frame number.

**R7. A weapon is a rigid attachment.** The weapon's shape lives in its own grip space and is made once. Each
character has a socket: a hand role and a transform. The grip (finger pose) is per character and handle size.
Today a weapon is skinned to barb's hand bone, so it is exported per character and per clip
(`export_outfit.py`). `grip_fit` already computes the weapon's placement relative to the hand.

**R8. The character's origin belongs to the skeleton, not to the clips.** One rule for every character:
- origin = the point on the floor under the root bone in the rest pose (x, y of the root's rest head; z = the
  lowest point of the rest mesh, his soles);
- height = the rest mesh's height (the hero's size on screen already comes from his rest pose,
  `player_mesh.py:82-91`, so this does not resize him);
- a clip's root position is relative to that origin. Walk and run already have their travel removed
  (`player_clips.py`); a lunge or a jump keeps its travel as motion about the origin;
- the cull / depth box is bounded at run time from the posed bones (each bone's radius measured once from the
  shape). No stored box, nothing derived from clips.
Today (`export_mesh_runtime.py`) pivot and box come from the posed extents of every exported frame, and the
shader turns him about that pivot (`render_backend.py:363,423`): the barb's is (0.137, -0.067) while his idle
body is centred at (-0.019, 0.017), so he stands and turns about a point 16 % of his height beside him, set by
how far the attack reaches. A new clip moves it. Changing to the rule shifts him on screen: one look from the
user, in step 2.

**R9. Caches key on the pose.** An unmodified clip frame keeps a cheap key (clip, frame, grip, wounds); a
blended or IK pose keys on a hash of its numbers. Hit shapes are posed only when something asks. Posing the hit
points as one matrix multiply costs 0.87 ms against 4.0 ms today, same result (review).

**R10. Bosses stay on stored frames for now.** Many of a kind share one upload. Their capsule and mask code
takes a pose through a frame adapter, so there is one reader path. Later line (not planned): per instance, an
unmodified clip frame uses the shared upload; a blended or wounded one uploads its own.

**R11. Room for extra bones.** A shape may carry bones the body lacks (cape, chain), each parented to a role.
They do not change the stamp. Not built until a piece needs it; the formats must not rule it out.

**R12. Destination file layout (later, when clip count or export time hurts).** Shape files hold mesh, weights
and texture, no animation. One animation file per clip, bones only (root position + rotations: 476 bytes a frame
against 1,920). The export checks skinning on a fixed set of test poses, not on every clip. Old and new formats
load side by side (`pack.json` `format`). Not now: re-making 28 tracked binary packs at once conflicts with every
branch that touches a pack.

**R13. Checks are numbers, not pixels.** A change that must not alter the result is checked by comparing
matrices and hit points against today's, every frame of every pack (to about 2e-07). There is no pixel-compare
tool in the repo.

## What exists and where it lands

Nothing is deleted until its replacement is built and checked.

| Thing | Fate | When |
|---|---|---|
| Outfit and weapon pipelines up to export (concept, views, TRELLIS, cut, paint, hides) | kept | - |
| Grip solver and finger data (`weapon_grip.py`, `grip_fit.py`) | kept; the closed fingers are an override on the pose (step 2: `mesh_pose.hero_pose`); the weapon's placement is the socket in `<body>/grips/<weapon>.json` (`weapon_attach.py`, `Code/grips.py`) | done 2026-12-05 |
| Rigging library, anim web, clip cutter, move library plan | kept; the move library's "current pose" row is this doc | - |
| Skinning shader | kept; the hero's draws read one uploaded pose row (`render_backend._pose_row`), bosses a frame row | done 2026-12-04 |
| Bosses on stored frames | kept (R10) | - |
| `MeshBossPack.gripped` (full animation copies) | removed; the finger override on the pose | done 2026-12-04 |
| `PlayerMesh.piece_frames`, `WornCloud.frames_of` / per-pack matrix stacks | removed; everything reads `PlayerMesh.pose()` | done 2026-12-04 |
| Animation copies inside piece packs | unread by the game since step 2 (a worn pack needs the body's stamp in `pack.json`, `stamp_packs.py`); removed with the file split | step 7 |
| `PLAN_shared_motion.md` | superseded by step 2 (kept, marked) | - |
| `PLAN_two_handed.md` | paused; step 3 (25 re-exports) dropped, left arm by run-time IK; rewritten at step 5 | step 5 |
| `feat/mesh-wounds` pose code (`wound_pose.py`, hard-coded chains) | not taken; a broken limb is an override in `mesh_pose.hero_pose`, limbs from `roles.json`. Its rules and tests (`wounds.py`, `WoundState`) are on `feat/weapons` (`docs/damage/NOTES_mesh_wounds.md`) | done 2026-12-04 |
| `tools/merge_mesh_clip.py` | still needed for bosses and old packs | - |
| Weapons skinned to the hand, per clip (`barb_weapons/`) | removed; a weapon is a rigid pack in grip space (`Graphics/Meshes/weapons/<weapon>`), placed by one slot of the pose | done 2026-12-05 |

## Order

Each step ships alone and gets its own plan first.

0. Spike. Done.
1. This doc, checked by the user.
2. Skeleton file for the barb + one pose per tick on today's packs: draw, pieces, grip as a finger override, hit
   shapes, capsules, prints, arrows, then the origin rule. Check: R13, plus the test suite.
   Plan: `PLAN_mesh_pose_step2.md`. Done 2026-12-04 (2.1-2.5; numbers in `PROCESS_mesh_pose.md`).
3. Wounds on the pose and on roles. Plan: `PLAN_mesh_pose_step3.md`. Done 2026-12-04; the user's look: not too bad, tweaks later.
4. Weapons as attachments. Plan: `PLAN_mesh_pose_step4.md` (user 2026-12-05: yes to X1-X5). Done 2026-12-05.
5. Two-handed: run-time left-arm IK. First an offline reach check on the sweep.
6. Crossfade (move library phase 4). Plan: `PLAN_mesh_pose_step6.md`. Built 2026-12-06 for the hero (the pose
   shown, held still, into the new clip); blend times per move pair and the old clip playing on: not built.
7. File split (R12).

Separate small job, any time: drop unused vertices (about two thirds of all pack vertices, review), share
identical textures (the 10 fullplate `albedo.png` are byte-identical), weapon triangle counts (18.6k-47k against
3,500 planned).

## Decisions

| # | Question | Answer |
|---|---|---|
| A1 | Origin (R8) | user 2026-12-03: do it properly and generally, from the skeleton. Built in step 2.5; his look 2026-12-04: the barb with a weapon OK |
| A2 | `feat/footprints` (unmerged commits in `player_mesh.py`, `render_backend.py`, `mesh_points.py`) | user 2026-12-03: not a design matter, can be merged. Merge order only: before step 2.3 |
| A3 | Wounds pose code (step 3) | user 2026-12-04: yes to the step 3 plan's six answers (W1-W6). Rules, hooks and tests kept; the pose patch is one override step on the pose |
| A4 | Bosses later on the same animation format (stored textures built from it at load) | not now; R10 keeps the door open |
| A5 | The barb's game clips from the kinref mapping instead of the live one | user 2026-12-04: the barb generally uses kinref, decided clip by clip (not one switch for all). Built 2026-12-06 for the one-handed weapons: 11 kinref clips added to his pack by frames only (no body rebuild), played by style (`clips.json` `sets`, `tools/boss_sprite_pipeline/PLAN_armed_in_game.md`); unarmed still plays the live six |

## Not solved by this

- Outfits are generated and fitted per character: characters x outfits paid runs and looks.
- Every clip is baked and checked by eye per character: characters x clips. The human bottleneck.
- Graphics memory: uncompressed textures, one per pack; about 1 GB for a dozen differently dressed heroes
  (review). The separate cleanup job above.
- Python CPU cost if crowds of mesh monsters later get live poses.
- Which mapping feeds the game. The barb pack is built from the live mapping (`characters/barb/view/v1/clips`,
  baked 2026-11-21), not from kinref (`snapshots/kinref`). The pose work reads whatever the mapping produced; same
  rig, same stamp. Switching is a `clips.view` change and a body rebuild (its own decision).
- Not checked: whether network play needs hits identical on every machine.
