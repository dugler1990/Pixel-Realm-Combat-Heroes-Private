# Clip viewer

## Method that works

From the Boss folder. `generated/bosses/barb` is gitignored and lives there, not in Private.

```
cd C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss
python tools/boss_sprite_pipeline/viewer/serve.py 8777
```

Latest barb bake (2026-11-15 19:46, IK, `anim_test/retarget_ik2` → `viewer/ik_test2`, 8 clips):

```
http://localhost:8777/tools/boss_sprite_pipeline/viewer/?base=/generated/bosses/barb/viewer/ik_test2&src=/generated/bosses/barb/anim_test/bvh_fixed_test
```

`?base=` split glTF (`base.glb` + `clips.json` + `clips/`). `?src=` directory of matching `<clip>.bvh` (Kimodo/SOMA, centimetres). One clip list drives both panes. Omit `?src=` for retarget only.

Same-day earlier tries: `viewer/ik_test` (19:39, also IK), `viewer/fixed_test` (19:18, rot). Source BVH dir is in that bake's `run.json` `bvh_dir`.

## Known errors

| Symptom | Cause | Fix |
|---|---|---|
| 404 / empty barb | serve.py root is the folder you launched it from; Private has no barb clips | run serve.py in Pixel-Realm-Combat-Heroes-Boss |
| source pane "no matching .bvh" | `?src=` is not the bvh dir of that bake | use `run.json` `bvh_dir` |
| source figure huge or lying in Blender-scale | BVH is centimetres | viewer scales 0.01, same as `kimodo/mannequin.py` |

## Log

- 2026-11-15: ik_test2 is the latest barb viewer folder. serve.py used to print `demon/picks/approved9`; nothing in PROCESS named the barb bake.
- 2026-11-15: `?src=` second pane, THREE.BVHLoader mannequin, no retarget.
- 2026-11-16: ik_test2 also lists icewiz_walk, swordsman_base_walk, swordsman_base2_walk. Those clip glbs carry their own mesh; the page shows that mesh instead of the barb. Stick pane still uses `<name>.bvh` in bvh_fixed_test.
- 2026-11-16: character pane no longer fits the box to the window. Fixed span STAND_HEIGHT 1.3 / STAND_FILL 0.22 (barb pack height_units). Stick pane still auto-fits.
- 2026-11-16: stick-only list. `?src=/generated/bosses/kimodo_new_blender` (no base) reads that dir's clips.json (312 names) and plays each `<name>.bvh`. Arrow keys step the list.

## Tried and dropped
