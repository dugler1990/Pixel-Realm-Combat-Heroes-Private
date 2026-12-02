# Barb clips in the game: process

Plan: PLAN_barb_clips.md. Branch `feat/barb-clips`, worktree `C:\Users\Douglas\Pixel-Realm-barb-clips`.

## Method that works

Picks and windows: `outfits\barb\character.json` `clips`. Blender: the Boss `.venv-bpy` (none in this worktree).
```
$env:OUTFIT_DATA_ROOT = "C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss"
$bpy = "C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss\tools\boss_sprite_pipeline\.venv-bpy\Scripts\python.exe"
$clips = "C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss\generated\bosses\barb\game_clips"
& $bpy tools\boss_sprite_pipeline\player_clips.py $clips\clips.blend --character barb          # ~15 s
& $bpy tools\boss_sprite_pipeline\export_mesh_runtime.py $clips\clips.blend Graphics\Meshes\barb 40000 1024 --skin --only idle,move,run,attack,cast,jump   # ~2 min
Code\sprite_venv\Scripts\python.exe -m tools.boss_sprite_pipeline.bake_body_capsules barb --mesh-root Graphics\Meshes
Copy-Item $clips\clips.json Graphics\Meshes\barb\clips.json
```
Check: `PlayerMesh('barb', 56)` from `Code` loads (a stale body.json raises, and the game falls back to the sprite).

Armour (every worn piece needs every body clip), ~8 min, `OUTFIT_BPY` = `$bpy`:
```
Code\sprite_venv\Scripts\python.exe -m tools.boss_sprite_pipeline.export_outfit barb fullplate     # then loincloth
Code\sprite_venv\Scripts\python.exe -m tools.boss_sprite_pipeline.equip_install barb fullplate     # then loincloth
& $bpy tools\boss_sprite_pipeline\swap_body.py $clips\clips.blend <Boss>\generated\bosses\barb\explode2\v9_fb\paint\result\fullplate_rigged_painted.glb $clips\armour_body.blend
& $bpy tools\boss_sprite_pipeline\export_mesh_runtime.py $clips\armour_body.blend Graphics\Meshes\barb_armour 40000 1024 --skin --only attack,cast,idle,jump,move,run
Code\sprite_venv\Scripts\python.exe -m tools.boss_sprite_pipeline.bake_body_capsules barb_armour
```
then each pack's clips.json from barb's (`export_outfit.clips_json(<pack>, <its made_by>, "barb")`).
equip_install re-renders the item icons: byte noise only; restore them (`git restore Graphics/Standard_Items/outfits`).

Game: walk / run `Settings.WALK_SPEED_FACTOR` 0.5, `RUN_DOUBLE_TAP_MS` 250 (`Player._update_running`), no stamina
cost. Jump: `clips.json` jump `phases` (crouch with the charge, air over the flight, land after; `player_mesh._jump_pose`).

## Known errors

| Symptom | Cause | Fix |
|---|---|---|
| Clips play at 0.8x | clip glbs key one source frame per 1/24 s; importing into a 30 fps scene keeps the gap | import at the factory 24 fps, then set the source rate (player_clips does) |

## Log

- 2026-12-02: probe (one-off, scratch): base armature playing each clip = the clip's own armature, 0.0 m. Windows from
  right-hand speed: slash f5-36, cast f44-67.
- 2026-12-02: player_clips: move f27-58 (32 frames, loop error 0.021, 0.0365 units/frame), run f22-38 (17, 0.043,
  0.129). Pack: 285 frames, 107,237 verts (old 107,226), 40k tris, skin error 0.0197 (old 0.0252), fps 30,
  deform check ok (old: `cs` after the armature); albedo.png byte-identical. 28 capsules.
- 2026-12-02: tests (test_mesh_player, test_hero_mesh_hits, test_outfit_pipeline, test_armour_hits): 63 passed,
  6 failed. Mine until step 5: barb_armour clip set, armour hit at move step 8 (plate still on the old walk).
  Already failing on main: 3 x outfit files `paint_look`, barb rows `bind_match`.
- 2026-12-02: game launched from the worktree (Main2, level art hard-linked per docs/WORKTREES.md); closed with no
  errors in its log.
- 2026-12-02: armour rebuilt: fullplate 10 slots, loincloth, barb_armour (164,191 verts, skin error 0.022, 27 capsules);
  all 285 frames, six clips. 8 min 22 s.
- 2026-12-02: jump phases from the probe's root height: crouch f1-19, air f20-42, land f43-60. The clip's own rise
  (0.22 units, ~14 px at the 82 px hero) kept: the leap's arc is 64-320 px.
- 2026-12-02: walk at 2.5 px/tick steps 2 px on an axis (whole-pixel steps round; diagonals already did).
- 2026-12-02: tests (abilities, damage, equipment, mesh player, walk phasing, outfit pipeline, status): two pose tests
  moved to the new clips (body_regions: idle frame 10, idle frame 0 has the right forearm in front of him;
  mesh_points: frame 295 -> 244, move step 8). Then 9 failed, 468 passed; main, same set, same 9 (15 min run):
  test_bodies layer fields, enemy dash, charge controller launch, 4 x test_outfit_pipeline, 2 x test_temperature
  (those two pass alone and in tests/damage: order-dependent).

## Tried and dropped
