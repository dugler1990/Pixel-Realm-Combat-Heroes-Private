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

## Tried and dropped
