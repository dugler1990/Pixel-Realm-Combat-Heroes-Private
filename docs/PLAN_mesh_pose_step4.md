# Mesh pose step 4: weapons as attachments (plan, 2026-12-04; user 2026-12-05: yes to all five)

Goal: a weapon is one rigid shape, made once, with no animation and no body bones in it. The hero's pose gets
one more matrix per held thing: the hand's matrix x a placement (the socket). A new clip or a new character
needs no weapon re-export.
Rules: `docs/ARCHITECTURE_mesh_pose.md` (R4 step 5, R5, R7, R9, R13). Process doc: `docs/PROCESS_mesh_pose.md`.
No paid calls, no pod. Blender (the Boss `.venv-bpy`) only in 4.4.
Nothing changes on screen in this step: the checks are numbers.

Not in this step: two-handed and the off hand (5), crossfade (6), file split of bodies and armour (7), weapon
triangle counts (18.6k-47k against 3,500), the palm sitting about one handle radius inside the handle, the
sword pointing down from a broken arm (a tweak of the socket, easy after this step), shields, a sheath on the
back or hip, renaming item ids.

## Facts (read and measured 2026-12-04, `feat/weapons`)

- 13 packs in `Graphics/Meshes/barb_weapons/` (39 MB). Each is a skinned pack on the barb's 30 bones with all
  285 frames of his animation inside (`skin_mats`), exported per character and per clip set
  (`export_outfit.export_weapon` -> `export_mesh_runtime.py --skin --only <clips>`, 26-71 s each).
- Every vertex of every one of the 13 is weighted 1.0000 to one bone, `bone_16`, his right hand (measured:
  51,772-142,653 vertices a pack). So today a weapon already is: hand matrix x a fixed shape. The bones, the
  weights and the animation in the pack add nothing.
- The game since step 2 reads none of a weapon pack's animation: it is drawn and hit with the hero's pose row.
  It still loads it and needs the body's stamp in `pack.json` (P3).
- The grip step (`explode2/weapon_grip.py`) records per run, in the Boss data folder
  (`bosses/barb/outfits/<outfit>/grip/grip.json`): the weapon model's placement at rest (`matrix_world_rest`),
  the grip point on the model (`grip_point_model`), the scale, the handle radius, the handle-to-tip axis. All
  13 installed weapons have it.
- Measured on all 13, every frame: the shape moved into grip space (origin = the grip point, +Z = handle to
  tip within 2 degrees, real size) and placed back by hand x socket equals today's vertices within 1.2e-07.
  So the 13 convert by a script, no re-export.
- `grip.json` in the pack: the closed fingers, by bone name, for the barb only. It names the hand by bone
  (`bone_16`); the roles file has that hand as `arm_r`'s (step 3.1).
- Weapon length today = a share of the holder's height (`weapon_length` 0.4-0.7 of the barb's 1.0).
- The grip (how far the fingers curl, where the handle sits in the palm) depends on the character's hand and
  the handle's radius (0.006-0.015 on the 13). The grip tool takes 22-28 s a weapon, no look needed.

## Decisions (user 2026-12-05: yes to all five)

| # | Question | Answer |
|---|---|---|
| X1 | Where a weapon lives | the shape, once: `Graphics/Meshes/weapons/<weapon>/` (shape, picture, its hit capsule; no bones, no clips, no character). Per character and weapon, one small text file: `Graphics/Meshes/<body>/grips/<weapon>.json` (the socket placement and the closed fingers, with the skeleton's stamp). A character without that file cannot hold that weapon (one warning) |
| X2 | The 13 installed weapons | converted by a script from the packs and the grip runs' numbers, checked against today's on every frame (pass at 1e-06); no Blender, no re-export. The old `barb_weapons/*` packs are deleted in the same step, after the check |
| X3 | Size of a weapon on another character | the same true size whoever holds it (a small hero holds a relatively bigger sword). The socket file carries one size number per character, 1.0 by default, for an exception. Only the barb exists today, so nothing changes now |
| X4 | Item ids (`barb_weapons_sword`, icons, `weapon_data`, floor items) | kept as they are; only the pack an item points at changes. A rename is its own tidy-up |
| X5 | Sockets other than the hands (back, hip, shield arm) | the file format takes a named socket; only the two hands are built now |

## Steps

Each sub-step is one commit and leaves the game working.

**4.1 Rigid pack and grip file.** Built 2026-12-05 (da84d989). As built: the tool is
`tools/boss_sprite_pipeline/weapon_attach.py` (the pipeline uses the same functions, 4.4), not
`convert_weapons.py`. The shape is float32 (the old packs' float16, moved into grip space, would be 1e-4 off):
`weapons/` is 43 MB on disk against 40 MB, the pictures are most of it. A rigid pack loads as "skinned to one
slot" (joints 0, weight 1), so the draw and the hit points keep one path. 13 weapons x 285 frames, every vertex:
worst 1.19e-07; normals within 1 degree (int8); capsule ends 1e-7. Some source vertices have no normal (0):
kept 0.
- `tools/boss_sprite_pipeline/convert_weapons.py` (numpy and json): for each `barb_weapons/<weapon>`: writes
  `weapons/<weapon>/` (`pack.json` `format: "rigid"`, `shape.npz`: positions, normals, uv, triangles in grip
  space; the picture; the capsule in grip space; handle radius and length) and `barb/grips/<weapon>.json`
  (stamp; per hand: the role, the socket matrix, the closed fingers).
- `MeshBossPack` loads a rigid pack (no skeleton, no frames). `Code/grips.py`: a body's grip for a weapon,
  refused on another stamp.
- Check (`tests/test_attachments.py`): 13 weapons x 285 frames, hand x socket x shape against today's posed
  vertices (max reported; pass at 1e-06); capsule ends the same; a grip with another stamp is refused.

**4.2 The pose, the draw, the hits.** Built 2026-12-05 (72167f1a). As built: `Pose.attach` = {weapon pack:
slot}, the slot is the first one past his bones (`mesh_pose.attach_slot`); the pose places one weapon (the
first held piece with a grip). Shaders: `u_slot` is added to every joint (0 for a body or a worn piece).
Found by the tests: the depth box indexed the pose by his bone count (fixed). Against the skinned packs, 13
weapons x 285 frames: his bones 0.0, weapon hit points 1.19e-07. GPU pictures (`draw_equipment.py`, sword,
club_b, greatsword_a, six clips x four facings, and with arm_r + leg_l broken), old pack against new: 0.2 %
of figure pixels differ, by 1/255 (two pixels by more).
- `hero_pose`: after the limbs and the fingers, one slot per socket in use = the hand's finished matrix x the
  socket (R4 step 5). A broken arm's weapon follows by itself. Key unchanged (the grip's id names it).
- Draw: a rigid pack goes through the same shader and the same pose row; one number tells it which slot to
  read. Print pass the same.
- Hit points, capsules, swing shape, stuck arrows: a rigid part reads its slot of the pose.
- Check: posed points of body + full plate + each weapon, every frame, against step 2's (pass at 1e-06);
  bone textures for a dressed, armed barb still = 1 pose row (GL stubbed); test suite `sword_swing`,
  `mesh_wounds`, full headless run against the baseline.

**4.3 The game's data.** Built 2026-12-05 (e0ef9602). No branch touched `barb_weapons/` (checked every local
and remote branch against its merge base). `MeshBossPack.grip` removed. Test suite headless: as the baseline
(`knockback_mass`, `plate_stops` FAIL, known; `sword_swing`, `mesh_wounds` and three more PASS); windowed
`prints_contact`, `sword_swing`, `snow_sink` PASS (the print shader with `u_slot` on the real GPU).
Items point at `weapons/<weapon>`; `barb_weapons/*` deleted; the P3 stamp check
moves from the weapon pack to the grip file; `stamp_packs.py` no longer lists weapons. Check: all 13 item ids
resolve and are held (the level 15 floor items list); `pytest`; test suite.

**4.4 The pipeline.** Built 2026-12-05. As built: `export_outfit.export_weapon` writes
`<run>/packs/<weapon>/` (the rigid shape) and `<run>/packs/grips/<weapon>.json` with `weapon_attach.py`'s
functions; `equip_install.py` copies them to `Graphics/Meshes/weapons/<weapon>/` and
`Graphics/Meshes/<clips_from>/grips/`. `weapon_grip.py` is unchanged (its `grip.json` already holds the
placement). The mesh exporter still wants the weapon skinned and one clip: the body's shortest (`run`, 17
frames), thrown away. Another character: `weapon_attach --grip <his grip run> <his pack> <weapon>` writes his
grip file alone. Check, gladius, `--only export` then `--only install`: shape, grip and capsule equal the
converted files, difference 0.0 (`made_by` aside); 62 s (the Blender mesh export is 36 s of it), so one
export is no faster than before (26-71 s): the gain is that it is not repeated per clip or per character.
`tests/test_weapon_attach.py` 4 pass (a made-up weapon).
Plan was: `weapon_grip.py` writes the grip file for a character; `export_outfit.export_weapon`
writes the rigid shape once (no clips, no `--only`); install copies both. Check: `sword_a` run again from its
TRELLIS model equals the converted files (socket and vertices, max difference reported); time per weapon
against today's 26-71 s.

**4.5 Docs.** Done 2026-12-05. `PROCESS_mesh_pose.md` log; `PROCESS_weapons.md` method and commands; architecture table rows
(grip solver, weapons skinned to the hand); `PLAN_two_handed.md` note for step 5.

## Left open

- The pose places one held weapon. A second thing in the other hand (shield, second weapon) needs a second
  slot: `Pose.attach` and the grip file already allow it, `PlayerMesh.grip()` and `attach_slot` take the first.
- `size` in a grip file scales the weapon's draw and hit points; its capsule's radius is not scaled (nothing
  reads a held weapon's capsule today).
- A second mesh hero: characters are about one model unit tall whatever their size on screen, so "the same
  true size" (X3) needs his `size` set from the two figures' pixel heights. Not built: no second mesh hero.
- Graphics memory: a rigid pack still uploads a weight and a joint per vertex (constant for all). Part of the
  separate cleanup job with the triangle counts.

## Risks

- 13 tracked binary packs are deleted and 13 written: any branch that touches `barb_weapons/` conflicts.
  Known: none open (footprints is merged). Checked again before 4.3.
- The pipeline run in 4.4 decimates again: its vertices may differ from the converted ones in the last
  digits or in count. Then the check compares the socket and the shape's size and axis, and says so.
- A weapon vertex is float32 in grip space and multiplied by one more matrix: last-digit differences. The
  measured worst is 1.2e-07; over 1e-06 stops the step.
- Normals: converted with the same turn as the positions; checked in the 4.1 test.
- `Settings.weapon_data` pictures and `Weapon.py` still exist for the non-mesh heroes: not touched.
