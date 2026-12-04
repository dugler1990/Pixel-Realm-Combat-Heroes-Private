# Mesh pose: process (skeleton, one pose per tick)

Rules: `ARCHITECTURE_mesh_pose.md`. Current plan: `PLAN_mesh_pose_step2.md`. Branch `feat/weapons`, worktree
`C:\Users\Douglas\Pixel-Realm-weapons`.

## Method that works

- A character's skeleton file (parents, rest matrices, stamp, origin), from the weapons worktree; the clips
  blend is opened, never saved (~10 s):
  ```
  $env:OUTFIT_DATA_ROOT = "C:/Users/Douglas/Pixel-Realm-Combat-Heroes-Boss"
  $bpy = "C:/Users/Douglas/Pixel-Realm-Combat-Heroes-Boss/tools/boss_sprite_pipeline/.venv-bpy/Scripts/python.exe"
  & $bpy tools/boss_sprite_pipeline/export_skeleton.py Graphics/Meshes/barb --character barb
  ```
  Check: `pytest tests/test_skeleton.py tests/test_mesh_pose.py` (the stamp test needs `OUTFIT_DATA_ROOT`).
- Mark the packs on a body's skeleton (after a new skeleton file, or to check):
  `Code/sprite_venv/Scripts/python.exe -m tools.boss_sprite_pipeline.stamp_packs barb [--dry-run]`. A pack is
  stamped only when its bones and stored motion equal the body's; the rest are listed. New pieces and weapons
  are stamped by `export_outfit.py`.
- Posed bone in the world = skin matrix x bind matrix, bind = armature world x `matrix_local` x its inverse.
  Local = inverse(parent's posed) x own posed. Skin = posed x inverse(bind).
- Blend poses relative to the parent (rotation slerp per bone, root position lerp), then rebuild.
- The pack's bone order = the armature's deform bones in order, then `__identity__`.

## Known errors

| Symptom | Cause | Fix |
|---|---|---|
| A crossfade crumples an arm, joints open | blended the finished (world) matrices | blend relative to the parent |
| He stands and turns beside his spot | the pack's pivot is the middle of every clip's reach (`export_mesh_runtime.py`) | origin from the skeleton (R8, step 2.5) |

## Log

- 2026-12-03: five reviews of the direction (2 Sonnet, Opus medium / high / extra high): right direction, with
  changes; folded into the architecture doc.
- 2026-12-03: spike on the barb. 29 deform bones, order = the pack's. Local rotations rigid (det 1.00000, orth
  5e-06). Non-root local positions constant over 285 frames (0.00000 of height). Skin matrices rebuilt from
  locals: 1.8e-07 (float32). Crossfade half-way, joint opening / height: world blend idle->attack median 0.117,
  max 0.450 (hand, bone_16); parent-relative 0.000 on all five clip pairs. Pivot (0.137, -0.067, -0.531) against
  rest centre (0.000, 0.002), floor -0.504; per clip centre from (-0.019, 0.017) idle to (0.134, -0.212) attack.
- 2026-12-03: which mapping the game's barb uses: `characters/barb/view/v1/clips` (live mapping, baked
  2026-11-21; `player_clips.py` header), not `snapshots/kinref` (2026-11-29). Same clips (`walk_v1_02`,
  `run_v1_02`); the game cuts one stride (walk f27-58, run f22-38) and removes travel.
- 2026-12-03 step 2.1 (9d6c8344): `export_skeleton.py`, `Code/skeleton.py`, `Graphics/Meshes/barb/skeleton.json`
  (29 bones, stamp d2281fd9771e = the rig record's, root bone_0, origin (0.002, 0.007, -0.504), height 1.004).
  First run stopped: two parentless bones (`bone_0`, `neutral_bone`); the root now comes from the roles file.
  `tests/test_skeleton.py` 6 pass: all 285 frames to parent-relative and back within 2e-07; bones below a root
  keep their rest place.
- 2026-12-03 step 2.2 (a5fbaef9): `Code/mesh_pose.py` (`Pose`, `hero_pose`), `PlayerMesh.pose()`.
  `tests/test_mesh_pose.py` 4 pass: the pose against today's gripped copies, 13 weapons x 285 frames: max
  difference 0.00e+00. Nothing reads the pose yet (2.3, 2.4). Mesh / equipment / damage tests (8 files +
  tests/damage): 403 pass, 2 fail, neither from this step (`club` has no attack def in `attacks.json`: from the
  weapons-in-game commit cebb74d1; `catches` layer field: from main). Test suite `sword_swing` headless: PASS.
- 2026-12-03 trial (scratchpad, nothing in the repo): the game on the kinref clips by baking bones only (a
  bones-only bake of the live clips blend reproduces the pack's `skin_mats` exactly, difference 0.0) and
  swapping the motion into every barb pack at load. Kinref clips lack the source's first frame: cut frames one
  earlier.
- 2026-12-03 stamps (P3): `stamp_packs.py barb`: 26 stamped (barb, barb_armour, fullplate x 10, loincloth,
  weapons x 13; motion equal to the body's, difference 0.0), 2 left alone (demon, demon_backup: other bones).
  `pack.json` only: +2 / -1 lines each.
- 2026-12-03 footprints merge, dry run (`git merge-tree`): main <- feat/footprints conflicts in `player_mesh.py`,
  `render_backend.py`, `test_suite_driver.py`; the footprints folder had uncommitted work. Not merged; 2.3 waits.
- 2026-12-04: footprints on main (0652e821, pushed); main merged into `feat/weapons` (4e2d75dc), no conflicts.
- 2026-12-04 step 2.3: `draw_mesh_boss(..., pose=)`, `GPUBackend._pose_row` / `_bones_texture`, `PlayerMesh.draw`
  body + pieces with `pose()`, print pass too; `set_pieces` makes no gripped copies and refuses a piece without
  the body's stamp; `piece_frames` gone. Checks: `tests/test_mesh_pose.py` GL stubbed, barb + 10 plate pieces +
  weapon drawn twice: 24 draws, bone textures made = [(120, 1)], 1 fill, the texels = the pose's matrices; a
  new frame: 1 more fill; the body drawn by frame: its (120, 285) texture then. Pose, skeleton, equipment,
  mesh-player, armour-hit tests: 54 pass. Test suite headless: `sword_swing` PASS (hand closed True, swings 8),
  `stuck_arrows` ran. Full run: all PASS or PROBE except `plate_stops` FAIL (plate 15, skin 0); alone, twice,
  PASS (plate 14, skin 1): no arrow reached the bare head in the full run; the hit code is not touched by
  this step; not compared with a full run before the change.
- Not checked: the footprint and snow scenes in this worktree (`prints_walk`, `prints_land`, `snow_sink`: "art
  missing", their level art is ignored by git and only in the main folder), so the print pass with a pose has
  run in no scene yet.

## Tried and dropped

- Pieces drawn with the body's stored matrices (`PLAN_shared_motion.md`, 2026-12-03): planned, reviewed, not
  built. Fixes pieces only; grip copies, export and blending stay. Superseded by one pose per tick.
- Blending the stored finished matrices per bone (rotation slerp + position lerp), 2026-12-03: measured, joints
  open up to 0.45 of his height. Needs parents and rest pose.
- Parents and joint pivots recovered from the motion alone (no skeleton file), 2026-12-03 (review, Sonnet):
  least squares residual 0.56 against a height of about 1.2; two bones got the same pivot. `feat/mesh-wounds`
  does a version of this (`_nearest_parent`).
- One shared skeleton per body type, 2026-12-03: not planned. It does not remove per-character outfit fitting
  or clip review; a shared role vocabulary gives the portability the game code needs.
- Merging `feat/mesh-wounds` first as the base, 2026-12-03: dropped. Its pose patch is draw-only and names barb
  bone numbers; its rules and tests are kept and its pose part is redone in step 3.
