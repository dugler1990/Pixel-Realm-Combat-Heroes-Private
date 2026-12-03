# Mesh pose: process (skeleton, one pose per tick)

Rules: `ARCHITECTURE_mesh_pose.md`. Current plan: `PLAN_mesh_pose_step2.md`. Branch `feat/weapons`, worktree
`C:\Users\Douglas\Pixel-Realm-weapons`.

## Method that works

- Read a character's skeleton (parents, rest matrices) from its clips blend, read only:
  `<Boss>\tools\boss_sprite_pipeline\.venv-bpy\Scripts\python.exe dump_skeleton.py <clips.blend> <out.json>`
  (spike script, session scratchpad only, not in the repo; becomes `export_skeleton.py` in step 2.1). Barb: `generated/bosses/barb/game_clips/clips.blend`.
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
