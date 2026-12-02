# One-hand weapons on the mesh barb: process

Plan: PLAN_weapons.md. Branch `feat/weapons`, worktree `C:\Users\Douglas\Pixel-Realm-weapons` (off feat/barb-clips).

## Method that works

Blender: the Boss `.venv-bpy` (none in this worktree).
```
$bpy = "C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss\tools\boss_sprite_pipeline\.venv-bpy\Scripts\python.exe"
$B = "C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss\generated"
& $bpy tools\boss_sprite_pipeline\explode2\weapon_grip.py "$B\pod_sync\20261115\out\trellis_sword\front_back_from_front.glb" "$B\bosses\barb\game_clips\clips.blend" "$B\bosses\barb\gear_test\barb_roles.json" "$B\bosses\barb\outfits\sword_a\grip" --length 0.45 --offset 0.12 --turn 0 --hand r --save-blend "$B\bosses\barb\game_clips\sword.blend"
```
Sheet render: minutes (body 700k verts, 6 renders).

## Known errors

| Symptom | Cause | Fix |
|---|---|---|
| sword held by the blade tip, hilt forward | grip's handle = thinner end; a pommel makes the hilt end wider | open (asked) |
| GRIP_CHECK.png shows no body | `--save-blend` deletes the body before the sheet renders | open (asked) |

## Log

- 2026-12-02: worktree off feat/barb-clips 533d8358. Grip, TRELLIS sword, defaults 0.45 / 0.12 / 0: hand bone_16,
  scale 0.450, axis handle->tip (0, 0, -1) = wrong end (handle radius 0.014 vs 0.018). Mesh profile (20 slices up
  its height): pommel 0.057, grip 0.039, crossguard 0.152 at 20-30 %, blade 0.06 -> 0.035 at the top. sword.blend saved.

## Tried and dropped

- Handle = the thinner end (weapon_grip.py, 2026-11-14): works on a box sword; picks the tip on the TRELLIS sword.
