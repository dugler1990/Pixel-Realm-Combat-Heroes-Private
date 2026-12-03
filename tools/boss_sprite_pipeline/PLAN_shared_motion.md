# Worn pieces move with the body's animation: plan (2026-12-03, for the user's check)

> **Superseded 2026-12-03, kept for reference.** Replaced by step 2 of `docs/ARCHITECTURE_mesh_pose.md` (one pose per
> character per tick). Not built. Its facts and the review findings still hold.

Goal: a new animation is built once, on the body, and every outfit piece and weapon follows it with no rebuild.
Today each piece pack carries its own copy of every animation, so a new clip means re-exporting every piece.
This builds the "storage" row of PLAN_move_library.md (game side: "worn pieces share the body's matrices (one copy)"),
agreed there for phase 4 and not built anywhere (checked 2026-12-03: no branch, no uncommitted work).
Branch `feat/weapons` (the two-handed plan needs it first), worktree `C:\Users\Douglas\Pixel-Realm-weapons`.

Not in this plan (stay in PLAN_move_library.md phase 4): loading only the equipped moves' clips, splitting the
bone texture past the card's row limit, compact storage (rotation + position per bone).

## Facts (checked 2026-12-03)

- A skinned pack stores its shape (rest_pos, normals, uv, indices, joints, weights) and its motion: `skin_mats`
  [frames, bones, 4, 4] per frame, plus `ranges` (clip -> frames) (`Code/mesh_boss.py:290-301`).
- The 25 barb piece packs (barb_armour, fullplate x 10, loincloth, weapons x 13) hold the body's motion exactly:
  same shape (285, 30, 4, 4), same bone names, same ranges, max difference 0.0 (Opus review, 2026-12-03). Their
  copies total 13.7 MB on disk; the body's is 0.5 MB.
- Where a piece's own motion is read:
  - draw: `PlayerMesh.piece_frames` (`player_mesh.py:223`) maps the body's clip and step into the piece's own
    ranges; `render_backend._skin_pack_state` uploads one bone texture per pack (`render_backend.py:1342`);
  - hits and stuck arrows: `mesh_points.WornCloud.frames_of` / `_mats` (`mesh_points.py:257-274`) stack every
    pack's own matrices; `Player._worn_cloud`, `swing_shape`, `hit_outline` use it (`Player.py:355-364`);
  - a closed hand: `MeshBossPack.gripped` makes a copy of the body AND of every piece with the fingers closed
    (`player_mesh.py set_pieces`, `mesh_boss.py:334-361`).
- A piece that lacks a body clip: `clip_in` finds no stand-in for a new clip, and the piece is read at the body's own
  frame number (`player_mesh.py:232`, `mesh_points.py:266`): wrong pose, or past the end of its frames.
- Piece capsules (`body.json`, baked from `skin.npz`, sha-checked at load: `mesh_boss.py:363-383`) are not used for
  the player's hits: those come from the point cloud (`Settings.py:108` "points").
- Bone texture: one row per frame; many cards stop at 16,384 rows (PLAN_move_library.md). The body has 285: room for
  roughly 100 more clips of today's length before the deferred split is needed.
- Other branches change the same files, not merged: `feat/mesh-wounds` (`player_mesh.py`: broken limbs pose the
  body), `feat/footprints`. With shared motion a broken arm also bends the sleeve; merging needs care.

## Design

One rule: a piece whose bone names equal the body's (same order) is drawn and hit-tested with the BODY's matrices at
the body's frame. Its own `skin_mats` and `ranges` are not read. The piece keeps its shape, texture, skin weights and
hides (`body_hides.py`). A piece that does not match (another skeleton) keeps today's route, with one warning.

## Decisions (proposed: the user answers)

| # | Question | Proposed |
|---|---|---|
| S1 | A piece whose bones do not match the body | today's route (its own motion), one warning per piece; never silently wrong |
| S2 | The piece files on disk | unchanged for now: nothing re-exported, the old copies simply go unread. New piece exports stop writing the motion later, with move-library phase 4 (saves 13.7 MB today; not needed for the goal) |
| S3 | A held weapon's closed fingers | one gripped copy of the body only; the pieces (gauntlets) read it, so their fingers close with his |
| S4 | GPU bone textures | one per body (gripped or not), shared by its pieces; a piece uploads only its shape and texture |

## Steps

0. This plan checked by you.
1. **Before pictures.** `_checks/draw_equipment.py`: fullplate + loincloth + sword on the barb, the six clips and the
   attack strip, 4 facings (today's code). Kept beside PROCESS_weapons.md's log.
2. **Draw.** `PlayerMesh.draw` / `piece_frames`: a matching piece draws at the body's frame; `draw_mesh_boss` takes
   the body's pack for the bones (piece geometry, body bone texture); `set_pieces` grips the body only (S3);
   `_skin_pack_state` makes no bone texture for a piece drawn with the body's (S4).
3. **Hits.** `WornCloud`: every matching part posed with the body's matrices at the body's frame (`frames_of` and the
   per-pack stack go for matching pieces); stuck arrows, `swing_shape`, `hit_outline` follow through it.
4. **Checks.**
   - Step 1's pictures again: pixel-identical (the matrices are identical, so any difference is a bug).
   - A test: a 6-clip piece under a body with a 7th clip draws and hit-tests the 7th clip's pose (fake packs).
   - A test: a piece with other bone names keeps its own motion and warns (S1).
   - GPU: bone textures made = bodies, not bodies + pieces (count in a test with the GL calls stubbed, or logged).
   - Test suite: `sword_swing`; tests: mesh player, mesh points, hero mesh hits, armour hits, equipment.
5. **Docs.** PLAN_move_library.md storage row: "pieces share the body's matrices: built (PLAN_shared_motion.md)";
   PLAN_two_handed.md: step 3 (25 re-exports) dropped; PROCESS_weapons.md log.

## Cost and time

No paid calls, no pod, no re-export. About 1-2 hours of code and checks; one look from you (step 4 pictures, or the
game).

## Risks

- A piece that only looked identical: step 4's pixel check catches any difference on the six clips.
- Merge with `feat/mesh-wounds`: both edit `player_mesh.py`; whoever merges second resolves it (tell the user first).
- Bosses (demon packs) use the same draw code but wear no pieces: unchanged; checked by the existing boss tests.
