# Mesh pose step 2: skeleton file + one pose per tick for the hero (plan, 2026-12-03, for the user's check)

Goal: the hero's body, worn pieces, held weapon, hit shapes, capsules, footprints and stuck arrows all read one
pose made once per tick. A held weapon stops copying animation. Pieces stop reading their own animation. Nothing
looks or hits differently (until 2.5, which moves him onto his own spot).
Rules: `docs/ARCHITECTURE_mesh_pose.md` (R1, R2, R4, R5, R8, R9, R13). Process doc: `docs/PROCESS_mesh_pose.md`.
No paid calls, no pod, no pack re-export.

Not in this step: roles file and wounds (step 3), weapons as attachments (4), IK (5), crossfade (6), file split
(7), bosses (they keep stored frames), switching the barb to the kinref mapping.

## Facts (read 2026-12-03, `feat/weapons`)

- The hero plays whole frames: `MeshBoss.frame_index = lo + int(frame)` (`mesh_boss.py:497-504`). So an
  unchanged pose is exactly one stored frame, and the check can be number against number.
- Draw: `PlayerMesh.draw` draws the body at `frame_index`, each piece at `piece_frames()`
  (`player_mesh.py:223-256`); `_draw_skinned_boss` binds the pack's bone texture and sets `u_frame`
  (`render_backend.py:1811-1850`); the shader reads row `u_frame` (`:343-349`). `_print_mesh` the same (`:1689`).
- Grip: `set_pieces` swaps the body and every piece for `gripped()` copies (`player_mesh.py:196-200`,
  `mesh_boss.py:334-361`): finger matrix = hand matrix x the grip's closed matrix, on every frame.
- Hits: `PointCloud._mats(frame)` (`mesh_points.py:106`), `WornCloud._mats` stacks every pack's matrices with
  joint offsets (`:245-274`); `Player.hit_rect / swing_shape / hit_outline` key on `frame_index`
  (`Player.py:326,352,374`); `stuck_arrows.py:95`; capsules `mesh_boss._pose_capsule_ends` (`:159`),
  `posed_capsule_ends` (`:399`), `body_regions.py:92,97`.
- Shared with bosses, not changed here: `body_contact.py:201`, `YsortCameraGroup.py:797`,
  `combat_unit.py:700-791`, `MeshBoss.draw / body_mask / body_bounds`.
- The hero's size on screen comes from his rest pose's projection (`player_mesh.py:82-91`), not from the pack's
  height: the origin rule does not resize him.
- The rig's stamp exists: `rigging/rig/glb.py:48 bone_hash` (names, parents, rest), in
  `characters/barb/rig/v1/record.json` = d2281fd9771e.
- `feat/footprints` has unmerged commits in `player_mesh.py` (+26), `render_backend.py` (+198),
  `mesh_points.py` (+14).

## Decisions (user 2026-12-03: yes to all four)

| # | Question | Proposed |
|---|---|---|
| P1 | Branch | stay on `feat/weapons` (same worktree: level 15 links and venv are there) |
| P2 | Footprints | the footprints chat finishes, takes main into its branch (3 files conflict: `player_mesh.py`, `render_backend.py`, `test_suite_driver.py`) and merges to main; then main into `feat/weapons`; then 2.3. Dry run 2026-12-03: its folder also had uncommitted work |
| P3 | How a piece proves it is on the body's skeleton | `"skeleton": "<stamp>"` in the piece's `pack.json`, written by a one-off script only after its stored motion equals the body's (diff 0.0); the loader refuses a worn piece whose stamp differs; `export_outfit.py` writes it for new pieces. 25 small text files change, no `skin.npz` |
| P4 | The origin rule (2.5) shifts him 16 % of his height on screen | built last, behind the number checks; one look from you in the test suite before it is committed |

## Steps

Each sub-step is one commit and leaves the game working.

**2.1 Skeleton file.** Built 2026-12-03 (9d6c8344).
- `tools/boss_sprite_pipeline/export_skeleton.py` (Blender, read only on the clips blend): writes
  `Graphics/Meshes/<body>/skeleton.json`: bones in skinning order (name, parent index, rest matrix), armature
  world matrix, root, origin and height (R8), `stamp` = the rig's `bone_hash` (computed from `rig_game`; equals
  the rig record's). The root is the roles file's `root` (the barb has two parentless bones: `bone_0` and
  `neutral_bone`). Stops when the blend's bones or parents differ from the rig's, or its order from the pack's.
- `Code/skeleton.py`: load, `to_local(skin_mats)`, `from_local(local)` (each bone's full matrix relative to its
  parent: general, a rig whose bones also slide still round-trips), numpy only.
- `MeshBossPack` loads `skeleton.json` when present and checks its bone order against `bone_names`.
- Check: `tests/test_skeleton.py`: every barb frame -> local -> back = the pack's matrices within 2e-07; every
  non-root bone's local position constant; stamp equals the rig record's.

**2.2 The pose.** Built 2026-12-03 (a5fbaef9).
- `Code/mesh_pose.py`: `Pose` = finished skin matrices `[bones, 4, 4]` float32 + `key`. `hero_pose(body pack,
  frame, grip)`: the stored frame, then the closed fingers (hand x closed, as `gripped()` does). Key =
  (body, frame, grip id). Kept: the last pose per character.
- `PlayerMesh.pose()`: made when first read in a tick and kept until his frame or held weapon changes (`update`
  has several ways out; one lazy accessor covers them all), read by everything below.
- Check: `tests/test_mesh_pose.py`: for every frame, with and without each installed weapon's grip, the pose
  equals today's `gripped()` matrices (max difference reported; pass at 1e-06).

**2.3 Draw.** Built 2026-12-04.
- `draw_mesh_boss(..., pose=None)`: with a pose, the bones come from a one-row texture holding that pose,
  `u_frame` = 0. Without, as today (bosses). Built as one row texture per bone count, shared by the heroes
  and filled again when the pose drawn is not the one in it (per hero per frame: one fill of 120 texels), not
  one texture per character: no character identity or texture lifetime to manage. A pack's stored frames go
  to the GPU only the first time it is drawn by frame, so a hero's pieces and weapon upload none.
- `PlayerMesh.draw`: body and every piece drawn with his pose. `_print_mesh` takes it too.
- `set_pieces`: no `gripped()` copies. `piece_frames` removed. `gripped()` stays in `mesh_boss.py` until 2.4's
  checks pass, then goes with its tests.
- P3: a piece without the body's stamp is not worn (one warning). The stamps are written (2026-12-03:
  `stamp_packs.py barb`, 26 packs; `export_outfit.py` stamps new ones).
- Check: bone textures made for a dressed, armed barb = 1 pose row, none of the packs' own (counted in a test
  with the GL calls stubbed); test suite `sword_swing` and a dressed scene, headless; your look not needed
  (numbers).
- Until 2.4 his hit shape is posed from the stored frames: the fingers of the weapon hand are open in it.

**2.4 Hits, capsules, prints, arrows.** Built 2026-12-04. `gripped()` and the packs' `base` are gone
(`MeshBossPack`, the backend's shared state); the capsule functions take `pose=` beside the frame (bosses pass
none); the cloud's reach numbers are dropped with its posed points (bounded when poses stop repeating).
- `PointCloud.posed(pose)` and `outline(pose, ...)`: every part of a `WornCloud` posed with the one pose
  (`frames_of` and the per-pack stack removed; all parts index the body's bones). Caches key on `pose.key`.
- Capsules: `_pose_capsule_ends(pack, mats)` takes matrices; the hero passes his pose's, bosses pass
  `skin_mats[frame]` (one reader path, R10). `body_regions`, `hit_rect`, `swing_shape`, `hit_outline`,
  `stuck_arrows` read `skin.pose()`.
- Check: `tests/test_mesh_pose.py`: posed points of body + fullplate + sword, every frame, new against today's
  maths written out in the test (max difference reported; pass at 1e-06); capsule ends the same. Tests to
  update: `tests/test_equipment.py:189-203`, `tests/damage/test_armour_hits.py:133-140`,
  `tests/test_mesh_player.py`, `tests/damage/test_mesh_points.py:53-77`. Full `pytest`; test suite headless.

**2.5 Origin (R8).** Built 2026-12-04. The user's look (P4): the barb with a weapon looked OK.
- As built: a skinned pack with a `skeleton.json` takes the skeleton's origin as its `pivot` when it loads
  (`MeshBossPack`; the stored one stays as `stored_pivot`). Every reader already placed the model by
  `pack.pivot` (draw, print pass, hit points, capsules, contact), so they move together and none can be missed.
  The depth clear: `mesh_pose.pose_box` (body + every worn pack, from the posed bones), `PlayerMesh.clear_box`,
  `draw_mesh_boss(clear_box=)`.
- The check below was a guess and is replaced: the bounding-box centre of his idle pose is 5.7 % of his height
  off his spot (stored pivot 20.9 %), because the stance is not symmetric and the clip sways (root up to 4.5 %).
  Measured instead: his root bone on the first frame of idle, move, run, jump is 0.00 % off his spot (stored
  pivot 15.3 %).
- What changes on screen (82 px figure): he is drawn 4-5 px lower (measured in `snow_sink`: top -42 -> -37,
  bottom -2 -> +2 from the ground feet) and shifted along the ground by up to about 9 px depending on his
  facing (worked out from the 0.15 units between the two points, not measured), and turns on his spot. His soles now reach the ground (rest floor = ground; before he hung 2.7 % of his height
  above it): `prints_contact` soles [35, 31] px (before [10, 8]), contact strength 0.87 (before 0.23).
- `snow_sink`: its bottom rule is now 2 px (user 2026-12-04), the top stays 1. It failed 3 runs of 4: on
  water his drawn bottom row is 1-2 px above his hit shape's by idle frame (0-1 before), against deep snow's
  0. That rule compared two edges: sunk, picture and hit shape are cut at the same snow line; on water the
  bottom is his sole, where the hit shape is fatter than the picture. After: 6 PASS of 6 (4 with water -2).
- Open, the footprints work's: on deep snow two black hatched patches in the ground layer where his legs go
  in. On main too, smaller. Taken for the leg prints grown with the contact (0.23 -> 0.87): not confirmed.
  Pictures of both: scratch `sink/old_vs_new.png`, `sink/deep.png` (2026-12-04, not kept).
- The hero draws and is hit about the skeleton's origin (floor point under the root in the rest pose) instead
  of the pack's pivot. The depth-clear box from the posed bones (each bone's radius measured once from the
  body's rest shape), not from the stored box.
- Check: a test that his idle pose's centre is within 3 % of his height of his feet position (today: 16 %);
  hit shapes move with the draw (same origin in both, one test); then your look (P4).

**2.6 Docs.** Done 2026-12-04. `PROCESS_mesh_pose.md` log; architecture doc "what exists" table;
`PROCESS_weapons.md`; `PLAN_move_library.md` game facts, current pose and storage rows.

## Risks

- Float order: `gripped()` multiplies all frames at once, the pose one frame; last-digit differences are
  possible. The checks report the real maximum; over 1e-06 stops the step.
- A pose uploaded per tick per hero: one 30 x 4 texel row. Co-op heroes each have their own.
- The footprints merge (P2) touches the same functions; done before 2.3 so it is resolved once.
- Tests that name frames or piece frames change meaning: listed in 2.4; none deleted without its replacement.
