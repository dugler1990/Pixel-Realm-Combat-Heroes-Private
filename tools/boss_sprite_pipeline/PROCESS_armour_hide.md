# Armour over the body: process

Plan: PLAN_armour_hide.md. Branch `feat/armour-hide`, worktree `C:\Users\Douglas\Pixel-Realm-armour-hide`.

## Method that works

An armour outfit: `export_outfit <c> <outfit>` (plates bend up to the outfit's `plate_bend`; full plate 0.5), then
`equip_install <c> <outfit>`: copies the packs and builds the hide lists (piece_hides.py on the character's
`clips_from` body). By hand (~4 s for 11 pieces), Blender venv (mathutils), from the worktree:
```
$bpy = "C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss\tools\boss_sprite_pipeline\.venv-bpy\Scripts\python.exe"
$B = "C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss\generated\bosses\barb"
& $bpy tools\boss_sprite_pipeline\explode2\piece_hides.py Graphics\Meshes barb "$B\gear_test\barb_roles.json" "$B\rigfix\barb_final_nb.glb" barb_fullplate/chest ...
```
-> `hides.npz` per piece (body name, body mesh sha1 of rest_pos + indices, hidden triangle indices). Rule:
`explode_common.covered_faces` (also explode_pose `--hide-under`). Bones: skin_bones + the bones the piece rides;
gauntlets and boots also every bone below (fingers). Game: `body_hides.py`, `PlayerMesh._update_body_hide`,
`render_backend._subset_ebo` (one index buffer per worn set, 8 kept).

Hits: `mesh_points.WornCloud` leaves out body points only on hidden triangles.
Bend trial: `export_outfit barb fullplate --bend c` (`OUTFIT_DATA_ROOT`, `OUTFIT_BPY` set) -> `<run>\packs_bend<c>\`.
Limit: one body per piece list (`clips_from`); a list made for another body mesh hides nothing (logged).

Measure (scratch `armour_measure.py`, numpy z-buffer from the review's show_probe3.py): skin through armour, holes
where hidden skin is seen through, plate stretch (% of edges > 30 % off their rest length).

## Known errors

| Symptom | Cause | Fix |
|---|---|---|
| `No module named 'mathutils'` | the bpy wheel loads mathutils with bpy | `import bpy` first (piece_hides.py) |

## Log

- 2026-12-03: hide lists, full plate + loincloth: chest 5,028 hidden, pants 4,045 / 3,746, boots 3,201 / 3,345,
  gauntlets 2,333 / 2,038, shoulders 2,519 / 2,463, belt 2,385, loincloth 5,536. Full plate union 29,735 of 40,000
  (review's "plan + shins / fingers": 29,733). GPU sheet (`_checks/draw_equipment.py`): draws, no errors.
- 2026-12-03: smoke measure, rigid plate, every 60th frame: skin 1.93 % -> 0.49 % with the hide, holes 0 -> 0.49 %.
- 2026-12-03: bend trial exports, fullplate `--bend 0.25` 874 s, `--bend 0.5` 868 s (10 packs each, all load).
- 2026-12-03: measure, 96 frames (every 3rd) x 4 facings, 160 px, 571 s. % of figure pixels, all clips:

  | Plate | skin, no hide | skin + hide | holes + hide | worst image + hide | stretch mean / worst frame |
  |---|---|---|---|---|---|
  | rigid (today) | 2.07 | 0.52 | 0.57 | 7.65 (cast f53) | 2.4 / 2.8 |
  | bend 0.25 | 1.80 | 0.41 | 0.39 | 4.30 (cast f53) | 2.7 / 4.6 |
  | bend 0.5 | 1.53 | 0.29 | 0.22 | 3.62 (jump f209) | 3.7 / 8.1 |

  GPU sheets (draw_equipment, attack row, scratch armour_compare_attack.png): today orange skin on chest, hips,
  knees; with the hide mostly gone, dark patches left. Trial packs: `Graphics\Meshes\_trial_*` (not committed).
- 2026-12-03: user played bend 0.5 + hide in the game: "okay, not perfect". Chosen: `plate_bend` 0.5 (fullplate.json).
- 2026-12-03: explode_pose `--hide-under` on the shared rule: old inline loop vs `covered_faces`, barb body faces
  (every 4th, 10,000) against the chest pack: 1,648 and 1,648, all equal (scratch rule_equal.py).
- 2026-12-03: hits: tests/test_body_hides.py (3) pass; mesh_points, armour hits, hero mesh hits, mesh player,
  equipment: 67 passed. test_outfit_pipeline: 20 passed, 4 failed as on main (3 x paint_look, bind_match).
- 2026-12-03: official fullplate export at `plate_bend` 0.5 + equip_install fullplate, loincloth: 1634 s. Icons
  re-rendered (byte noise, restored); the loincloth run pack's clips.json predates the jump timing (restored).
- 2026-12-03: hide lists on the bent packs widened (chest 5,028 -> 6,616, belt 2,385 -> 3,682): bones were taken from
  the piece's weights, and a bent plate weighs on neighbours (the chest on the arms). Now the slot's rigid bones
  (`explode_common.slot_bones`, moved from slot_packs.py): the lists equal the measured ones, byte for byte.

## Tried and dropped

- Insides drawn dark (fragment shader: a skinned surface whose vertex normal faces away from the camera drawn at half
  the ambient light, 2026-12-03): black blotches on the OUTSIDE of the pauldrons and the back plate, where the
  pieces' vertex normals point inward (`scratchpad/eq_inside.png`). Dropped; the winding agrees with those normals
  (98.6-99.7 %), so gl_FrontFacing would mark the same spots. Needs the pieces' normals fixed first.
