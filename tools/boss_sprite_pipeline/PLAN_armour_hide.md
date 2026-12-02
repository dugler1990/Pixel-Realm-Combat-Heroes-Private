# Hide the body under worn armour: plan (2026-12-02)

Goal: no skin through worn armour in any clip, for any outfit, with nothing to redo when clips change.
Branch `feat/armour-hide` (from `feat/barb-clips`: its body pack and six clips), worktree
`C:\Users\Douglas\Pixel-Realm-armour-hide`. Process doc: `PROCESS_armour_hide.md` beside this file.

## Why

- The game draws the whole body under the pieces (`player_mesh.draw`, `render_backend._draw_skinned_boss`).
  Open in `PROCESS_equipment.md` Known errors: "skin shows through the plate ... open: hide the body under worn
  pieces". `explode2/PLAN.md` step 11 "Hide the body under each worn piece": todo. Never dropped; no reason found.
- Plates are rigid (one bone, `explode2/slot_packs.py`); the skin bends over several bones. Body mesh, weights
  and pieces are unchanged by the new clips; only the poses changed (2026-12-02, scratch armour_probe.py: same
  bones, old vs new body, max 0.011 units). Drift of a piece from the skin under it, 99th percentile, worst
  frame, units (figure 1.22): gauntlets idle 0.01-0.02 old -> 0.10-0.13 new, chest jump 0.27, pants attack 0.17.
- Hiding the covered skin is the usual game way (`explode/PROCESS_explode.md`, "body hidden": no see-through gap
  in any test pose). Decided once per piece at rest, so it holds for every clip.

## Approach

Each piece pack gets the list of body triangles it covers, made when the piece is installed. The game draws the
body without the triangles of the pieces worn. The engine only reads "triangles this piece hides": regions or
exact masks are two ways of making that list, not an engine change.

Rule (reused, not new): `explode_pose.hide_under`: a body face is covered when a ray along its normal meets the
piece within 6 % h (`HIDE_OUT`), or against its normal within 3 % h (`HIDE_IN`), and one of its vertices' main
bone is a bone the piece covers (`explode_common.skin_bones`). Slot -> part: chest torso, shoulder pauldron,
pants leg, gauntlet, boot, belt, loincloth as they are.

## Steps

Phase A: prototype on the full plate, decides the approach (~2-3 h).
1. **Rule as a function.** `hide_under`'s face test moved into `explode_common.covered_faces(body verts, tris,
   main bone, piece verts, tris, bones, h)`; `explode_pose --hide-under` calls it (same faces as before:
   checked by count on one run).
2. **Masks.** `piece_hides.py` (Blender venv, for `mathutils.BVHTree`; no scene): reads the body pack and each
   piece pack (`skin.npz`: rest_pos, indices, joints, weights; same model space) -> `hides.npz` in the piece's
   folder: body pack name, body `skin.npz` sha1, triangle indices. Printed per piece: triangles hidden.
3. **Engine.** `PlayerMesh.draw` passes the worn pieces' hidden triangles; `render_backend` keeps one index
   buffer per (body, worn set), built once, and draws it instead of the full one. A `hides.npz` for another
   body skin (sha1) hides nothing and logs a warning (as `body.json`).
4. **Measure.** `_checks/skin_showing.py` (from `draw_equipment.py`): every 3rd frame of the six clips x 4
   facings; pieces alone -> armour outline; body in one flat colour + pieces -> body pixels inside the outline
   (skin through armour) and empty pixels inside it (see-through holes). Before / after, per clip, plus a sheet
   of the worst frames.
5. **Look.** The user plays the barb in full plate in the game (jump included).

Decision after Phase A: keep (Phase B) or switch to whole armoured models (`barb_armour` way).

Phase B: every outfit (~half a day).
6. `equip_install.py` runs `piece_hides.py` after copying packs; re-run for fullplate and loincloth.
7. Tests: a few asserts (hidden set is the union of worn pieces; stale sha hides nothing). Docs:
   `PROCESS_equipment.md` known error closed, `explode2/PLAN.md` step 11 done.

## Numbers

None new: `HIDE_OUT` 0.06 h and `HIDE_IN` 0.03 h from `explode_pose.py`. If Phase A shows they are wrong, I bring
the measured case and a proposal first.

## Risks

- Skin not covered at rest but covered when he bends (lower back under the chest plate) stays drawn: may still
  poke. Phase A measures it.
- At plate openings you may see into the hidden skin (dark gap). Counted in step 4. Real fix: the undergarment
  (`explode2/PLAN.md` U1-U5), not in this plan.
- Masks depend on the body mesh: a body re-export needs them rebuilt (step 6 does it; the sha1 catches misses).

Not in this plan: hits on hidden skin (`mesh_points`; armour layer by region is unchanged), stuck arrows and
wounds on hidden skin, the tuck, refitting plates, whole armoured models.
