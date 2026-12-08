# Mesh pose: process (skeleton, one pose per tick)

Rules: `ARCHITECTURE_mesh_pose.md`. Plans: `PLAN_mesh_pose_step2.md`, `_step3.md`, `_step4.md`. Branch `feat/weapons`, worktree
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
  stamped only when its bones and stored motion equal the body's; the rest are listed. New pieces are stamped
  by `export_outfit.py`. A weapon has no stamp (it is on no skeleton); a body's grip file for it has.
- A weapon (step 4): `Graphics/Meshes/weapons/<weapon>/` = one rigid shape in grip space (origin the grip
  point, +Z handle to tip); `Graphics/Meshes/<body>/grips/<weapon>.json` = that body's socket and closed
  fingers. In the pose: slot `attach_slot(body)` = the carrying hand's finished matrix x socket x size
  (`mesh_pose.hero_pose`, `Pose.attach`). Made by a weapon outfit's export + install
  (`tools/boss_sprite_pipeline/PROCESS_weapons.md`). An existing weapon for another body, from his grip run:
  `python -m tools.boss_sprite_pipeline.weapon_attach --grip <run grip folder> <body pack folder> <weapon>`.
  Check: `pytest tests/test_attachments.py tests/test_weapon_attach.py`.
- Posed bone in the world = skin matrix x bind matrix, bind = armature world x `matrix_local` x its inverse.
  Local = inverse(parent's posed) x own posed. Skin = posed x inverse(bind).
- Blend poses relative to the parent (rotation slerp per bone, root position lerp), then rebuild.
- Crossfade (step 6): a switch of the hero's clip blends from the pose shown, held still, into the new clip
  (`PlayerMesh.update`, `blend_now`; `skeleton.blend_local`; `mesh_pose.hero_pose(blend=)`, before wounds and
  grip). Walk <-> run: the new stride starts on its frame whose legs lie nearest the legs shown.
  How long (`docs/PLAN_transitions.md`): the game's table `Code/config/animation.json`, frames of 1/30 s:
  `crossfade_frames` (every switch with no row) and `transitions` rows "from>to" (a side: a family, a category
  from `categories`, or `*`; the most specific wins: `Code/transitions.py`). Families are the game's roles
  (`move` is `walk`, `jump` is `leap`). Into or out of an attack or cast the time is divided by attack speed
  (`Code/attack_speed.py`: 1 + agility x `Settings.ATTACK_SPEED_PER_AGILITY`) and rounded to whole ticks; n
  ticks show n - 1 blended poses, so 1 tick is no visible blend. `PlayerMesh.last_transition` = (from, to,
  frames, row, speed, ticks). No file, or no `skeleton.json` beside the pack: switches at once.
  Look, big and in place, blend OFF and ON by turns, S slow motion: from `Code`,
  `.\sprite_venv\Scripts\python.exe test_suite.py --scenario blend_look --hold-seconds 600`.
  In the game's own size and rules: `... --scenario armed_play --hold-seconds 600`
  (keys: B on / off; comma, full stop: one length for every switch over the table, 67 / 133 / 200 / 267 ms).
  Check: `pytest tests/test_transitions.py tests/test_crossfade.py tests/test_attack_speed.py tests/test_mesh_player.py`.
- The pack's bone order = the armature's deform bones in order, then `__identity__`.

## Known errors

| Symptom | Cause | Fix |
|---|---|---|
| A crossfade crumples an arm, joints open | blended the finished (world) matrices | blend relative to the parent |
| A held weapon is drawn at his root, or the depth box raises IndexError | a rigid pack read slot 0, or the pose's slots were indexed by his bone count | the draw passes `slot=pose.attach[name]`; `pose_box` reads his bone slots only (4.2) |
| "piece 'weapons/x' not loaded: barb has no grip for it" | no `Graphics/Meshes/<body>/grips/x.json` | `weapon_attach --grip` from that body's grip run |
| He stands and turns beside his spot | the pack's pivot is the middle of every clip's reach (`export_mesh_runtime.py`) | origin from the skeleton (R8, step 2.5) |
- `tests/damage/test_temperature.py::test_a_hot_plate_delays_the_ghosts_blue` fails when the tests before it
  in the same run take 20 s or more: a hit time from the real clock (28,345 ms) lands in its simulated 20,000 ms.
  Passes alone. From main, not fixed. Keep `tests/test_mesh_pose.py` fast (the all-frames check loads each
  pack once: 20 s -> 2.4 s).
- The footprint and snow scenes need a window (GPU print pass): headless they report "no GPU print support" or
  crash on `CPUBackend`. Run them alone, windowed (`--hold-seconds 0`). Their level art is ignored by git:
  link it into the worktree first (`docs/WORKTREES.md` step 2).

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
- 2026-12-04 step 2.4: `PointCloud.posed / outline / reach_box(pose, ...)`, `WornCloud` on the one pose (no
  per-pack stack, no `frames_of`), capsules `_pose_capsule_ends(pack, mats)` with `pose=` on
  `projected_capsules / capsule_screen_bounds / build_body_mask / MeshBoss.body_mask / body_bounds`;
  `Player.hit_rect / swing_shape / hit_outline / hit_shape`, `body_regions`, `stuck_arrows`, `sinking` read
  `skin.pose()`; `gripped()` removed. Checks:
  - Old code against new, saved before the change (scratch `baseline.py` / `after.py`), 285 frames, no weapon:
    body points (2,527), body + 10 plate pieces (5,028), capsule ends (56), reach boxes, projected capsules,
    one outline's labels: max difference 0.00e+00 on each.
  - `tests/test_mesh_pose.py`, old maths written out in the test: pose against closed copies, 13 weapons x 285
    frames, 0.00e+00; hit points of body + plate + weapon (5,192 points x 285 frames) 5.96e-08 of a body 1.215
    tall; capsule ends 0.00e+00. File runs in 4.5 s.
  - pytest (pose, skeleton, equipment, mesh player, damage, body capsules, body hides, mesh contact, sinking):
    432 pass, 3 fail, the same 3 on main's code (`test_layer_fields_are_item_properties`, 2 in
    `test_mesh_contact`).
  - Test suite, windowed, alone: `snow_sink` PASS (sink 20.5 / 4.9 / 0, drawn off hit 0.0 / 0.1 / 0.0 %, top
    moved +14 / +3 / +1), `snow_land` PASS (37.0, hole 36.5, 24 grains), `prints_land` PASS (9.99 / 3.00 / 2001
    / 2222), `prints_contact` PASS (soles [10, 8]), `prints_moves` PASS. Headless: `sword_swing` PASS; full
    run as the footprints notes' baseline (`knockback_mass`, `plate_stops` FAIL, known there; 4 PASS; 10
    probes).
- 2026-12-04 step 2.5 (the user's look: the barb with a weapon OK): stored pivot (0.137, -0.067, -0.531),
  origin (0.002, 0.007, -0.504). Root off his spot, first frame of idle / move / run / jump: 0.00 % of his
  height (stored 15.3 %); attack 0.9 %, cast 2.8 %. Inside a clip the root moves: idle up to 4.5 %, attack
  16.5 %, cast 7.4 %, jump 6.1 %, move 3.9 %, run 2.8 % (the clips' own motion). Lowest point against the floor:
  idle +0.2..+0.7 %, cast +0.1..+1.5 %, move -2.3..+0.9 %, attack +4.8..+7.5 %, run +3.5..+10.5 %, jump
  -2.7..+42.8 % (run and attack never touch the ground: the clips). Pose box: body + 10 plate + each of 13
  weapons, every 3rd frame, no vertex outside (scratch `origin.py`); volume 0.98 x the stored body box on
  average, 2.24 x at most. Tests: 12 in `tests/test_mesh_pose.py` (11 s), wider set 435 pass + the 3 known.
  Scenes windowed: `snow_land`, `prints_land` (10.00 / 3.00 / 2001 / 2222), `prints_contact`, `prints_moves`
  PASS; headless `sword_swing` PASS, full run as the baseline. `snow_sink` 1 PASS of 4, then 6 of 6 with its
  bottom rule at 2 px (the plan, 2.5). The shadow now starts at his feet (before he stood beside it).
- `tests/test_render_backend.py` in the same run as `tests/damage`: 32 fail, on main's code too (it closes
  the window the others load textures through). The GL-stub tests here open one if it is gone.
- 2026-12-04 step 3 planned (`docs/PLAN_mesh_pose_step3.md`, waits for the user's check). Read on
  `feat/mesh-wounds` (993bac39): its `arm_r` / `leg_r` are his left limbs (bones 7-12, 20-23; `regions.json`
  and the Boss roles: +X is his left), the weapon hand in all 13 `grip.json` is `bone_16` (right).
- 2026-12-04 step 3 built (3.1-3.5; numbers in `docs/PLAN_mesh_pose_step3.md` and
  `docs/damage/NOTES_mesh_wounds.md`): `roles.json` + `Code/roles.py`; `hero_pose(..., broken=)`, key =
  (body, frame, grip, broken limbs); `wounds.py` and hooks; scene `mesh_wounds`. Checks: 28 tests in the four
  wound / roles files; wider set 527 pass, 9 fail and the same 9 fail on main's code; headless suite as the
  baseline plus `mesh_wounds` PASS; windowed `mesh_wounds` PASS (health lost 26). Not done: the user's look.
- 2026-12-04 step 3, the user's look (four-panel picture: healthy, sword arm, both legs, all four): not too
  bad, will need tweaks, move on.
- 2026-12-04 step 4 planned (`docs/PLAN_mesh_pose_step4.md`, waits for the user's check). Measured for it:
  all 13 `barb_weapons` packs have every vertex weighted 1.0 to `bone_16`; moved into grip space with the
  grip runs' numbers (`outfits/<outfit>/grip/grip.json` `matrix_world_rest`, `grip_point_model`) and placed
  back by hand x socket, 13 x 285 frames: worst 1.2e-07 against today's vertices (scratch script, float32).
- 2026-12-05 step 4 built (4.1-4.5; user: yes to X1-X5; numbers in `PLAN_mesh_pose_step4.md`). 13 weapons
  converted (`weapon_attach.py`, da84d989), the pose places them (72167f1a), `barb_weapons/` removed and the
  13 items repointed (e0ef9602), pipeline export / install write the new files. Checks: against the skinned
  packs before they went, 13 x 285 frames: vertices 1.19e-07, his bones 0.0, weapon hit points 1.19e-07; GPU
  pictures old against new: 0.2 % of figure pixels differ by 1/255; gladius through the pipeline = the
  converted files, 0.0; headless suite as the baseline; windowed `prints_contact`, `sword_swing`, `snow_sink`
  PASS.
- 2026-12-05 whole `tests` folder after step 4 (18 min): 1,621 pass, 73 fail, 7 errors. The same 28 files on
  main's code (main folder): all but four of those fail there too. The four: two `test_temperature` (the
  wall-clock one above), `test_headless_level::test_server_run_skips_render_but_simulates_identically` (fails
  alone on main too; passes after `test_server_players` in one run), and
  `test_server_players::test_server_player_records_damage_without_applying`: mine, from step 3.3 (the wound
  hook read `ctx.source_kind` on a hit that cost no health); fixed b8ca27a8.
- 2026-12-06 step 6 (crossfade) planned, `docs/PLAN_mesh_pose_step6.md`; his go: "build blending". Branch
  `feat/crossfade` off main 7a0724c0. Measured for the plan: today's jump of pose on eleven switches (table in
  the plan; worst attack -> sword idle, one joint 0.97 of his height); one blended pose 0.81 ms in plain numpy.
- 2026-12-06 step 6.1, the blend: `skeleton.blend_local(a, b, weight)` (rotations the short way: quaternions'
  weighted mean, normalised; positions straight), `mesh_pose.base_local`, `hero_pose(..., blend=(locals, weight))`
  before wounds and grip; a blended pose's key holds ("blend", frame, hash of its numbers). Nothing calls it yet.
  `tests/test_crossfade.py` 26 pass: no blend = the stored frame's bytes; weight 1 and weight 0 within 5e-06 of
  the two poses; at 0.25 / 0.5 / 0.75 on the eleven switches every bone on its rest place under its parent within
  1e-06 of his height, each rotation a turn (orthogonal, det 1 to 1e-09); the blend lies on the arc between the
  two and half-way at 0.5 (within 2e-03 rad: an angle read from float32 frames is no finer, measured 5.2e-04);
  wounds, grip and weapon slot on a blended pose equal the overrides applied by hand (same bytes).
- 2026-12-06 step 6.2, the hero uses it: `PlayerMesh.update` keeps the pose shown (its locals) when the pack
  clip changes or a swing restarts and blends from it (`blend_now`, smoothstep); lengths from `clips.json`
  `blend` (`character.json` `clips.blend` {ms 133, to: attack 67, cast 67}, written by `clip_sets.py`). Whole ms
  against 33.3 ms ticks: a blend is over half a ms short of its length (67 ms = 2 ticks, 133 = 4, 267 = 8).
  - C3 as built: walk <-> run starts the new stride on its frame whose leg bones lie nearest the legs shown
    (places from the root bone), not on the same share of the stride: the clips are not in step frame for frame
    (nearest frame minus same-share frame: +0.30 of a stride walk -> run, both heroes' clip pairs). Same foot ahead
    after the switch, on every frame with the feet clearly apart (over 0.05 of his height), both directions:
    unarmed 45 of 47, sword 46 of 46; with a start at frame 0: 23 of 47, 21 of 46. Matching leg rotations
    instead of places: 41 of 47, 45 of 46 (dropped).
  - Cost, plate chest + sword, 360 blended and 600 plain ticks: update 0.20 ms (plain 0.02), pose 1.04 ms (0.06),
    depth box 0.70 ms (0.12): about 1.9 ms on a blended tick against 0.2, of a 33 ms tick. Every blended tick is a
    new pose key: whatever is keyed on the pose is built again on those ticks (4 a switch, 2 into a swing).
  - `tests/test_crossfade.py` 39 pass (13 new: lengths; no switch no blend over 200 ticks of idle and of walk;
    idle -> walk 4 ticks and idle -> swing 2 ticks with a rising weight, then the clip's own frame, no tick
    moving a joint more than 0.75 of the old jump; a switch mid-blend starts from the blended pose within 1e-05;
    a new swing blends; walk <-> run keeps the foot; `barb_armour` and a pack without `blend` switch at once).
    `test_mesh_player.py` 27 pass unchanged (frame bookkeeping as before).
  - Test suite headless, blend on: full run all PASS or PROBE (`knockback_mass`, `plate_stops` PASS this run; they
    were the two known FAILs: their arrow and shove counts differ run to run); `armed_play`, `armed_reel` PASS.
- 2026-12-06 step 6.3, the look: `test_suite_driver.blend_keys` in `armed_play` and `sword_swing` (run and
  hold): B, comma / full stop, K / L; the lengths on screen; the pack's own lengths are put back at teardown.
  Key logic checked with a stand-in input (steps clamp at both ends, B off = no `blend`, back on = the picked
  lengths, teardown = the file's). Windowed, blend on, one run, no traceback in its log: `armed_play`,
  `sword_swing`, `mesh_wounds`, `snow_sink`, `water_wade`, `water_swim`, `water_edges`, `water_dive`,
  `water_floe` PASS. `prints_walk` FAIL, "never measured": with the blend on (phase stopped) and with `blend`
  taken out of `clips.json` for one run (phase walk): not the crossfade's; not looked into, not fixed.
  - Whole `tests` folder after 6.3. First run died at 87 %: Windows access violation inside
    `test_sam3_obstacle_runtime.py::test_split_trunk_canopy_masks` (one of the 78 known failures; native crash
    this time). Second run with that test deselected, 27 min on a busy machine (75 % CPU, 4 other python
    processes): 73 failed, 7 errors, 1687 passed. By id against the 78 before the step: 77 the same; 3 more:
    `damage/test_temperature.py::test_a_fire_hit_...no_instant_burn` (passes alone x3 and in its folder x3),
    `painted_map_pipeline/test_studio.py::test_grid_route_...` (its 4 s wait; passes alone x3),
    `test_wall_collision_perf.py::test_a_hundred_walkers_...` (a timing test: median 15.9 ms against 8.3; fails
    alone x3 at that load; it imports none of the files this step changed: `mesh_pose`, `player_mesh`,
    `skeleton`, `test_suite_driver`).
- 2026-12-07 his look at `armed_play` with the keys: "literally no difference", and he did not see which mode
  was on. Checked: the mode line was on screen (frame captured), small, sixth of eight lines; key events posted
  inside the windowed game change it (B off / on, full stop 200 ms, K 33 ms); keys sent from outside with
  `WScript.Shell.SendKeys` did not arrive (the game window in front; cause not found, so his keyboard is not
  proven either way). At game size he is about 80 px tall and a blend is 2-4 frames: too little to see.
  Answer: scene `blend_look` (three times his size, in place, passes alternate OFF / ON, mode as the first line,
  S slow motion). Headless PASS (switches off 26, on 24; blended ticks off 0, on 65); windowed frame looked at.
  - Seen, not fixed (old, the initial commit): with the debug overlay on, `Main2.update_debug_info` counts the
    event queue with `pygame.event.get()` every 3 s, which empties it: a key press that arrives in that frame is
    lost (one of four posted presses in a windowed run, the one at t = 3.03 s).
- 2026-12-07 his decisions after the look: one transition value per switch, keyed from one animation to
  another; tuned on chains in the animation reviewer (the move library chat builds that), the test suite stays
  as it is; attack speed explicit, "should increase with agility and be defined by weapon". Plan
  `docs/PLAN_transitions.md` v2 (02c54a6d; v1 reviewed by two Sonnet and one Opus high). His go: "go ahead with
  the plan". The morning's change kept and committed (c3cee74f): one blend length, 267 ms, keys B and
  comma / full stop.
- 2026-12-07 `PLAN_transitions.md` step 1, attack speed: new `Code/attack_speed.py` (`attack_speed_of` = 1 +
  agility (stat + buffs, venoms) x `Settings.ATTACK_SPEED_PER_AGILITY`; `normal_attack_ms` = the hero's 400 +
  the weapon's "cooldown"; `attack_time_ms` = normal / speed). `Player.cooldowns` ends the attack on it;
  `PlayerMesh` plays the attack and cast clips over it. `ATTACK_SPEED_PER_AGILITY` is 0.0: his number is not
  given, so no attack time changes yet.
  - `tests/test_attack_speed.py` 9 pass: as shipped every weapon's time is 400 + its own at agility 0, 4, 30;
    with 0.25 a point and agility 4 (speed 2) the sword's attack is 250 ms and the lance's 400; a buff adds, a
    debuff cannot go under speed 1; `Player.cooldowns` ends the attack at 500 ms (0) and 250 ms (0.25), not one
    ms earlier; the attack and the sword cast clips are half-way at half the time and on their last frame at
    its end, at both speeds.
  - Test suite headless: `armed_play`, `blend_look`, `sword_swing`, `mesh_wounds` PASS; full run as before
    (`knockback_mass` FAIL this run, one of the two that differ run to run; 6 PASS, 10 probes).
  - Whole `tests` folder (the SAM test that crashes deselected), 10 min: 70 failed, 7 errors, 1699 passed. By
    id: the 77 that failed before (78 less the deselected one), none new.
- 2026-12-07 his number: "plus 1% per point for now": `ATTACK_SPEED_PER_AGILITY` 0.01. The barb (agility 4):
  attack speed 1.04, the sword's attack 480.8 ms (was 500), the club's 721 ms (was 750). His word on tests the
  same day: the whole folder (1,700 tests, 10 min, up to 27 on a busy machine) is not to be run per step.
  Run for this change: `test_attack_speed.py` (10), `test_crossfade.py`, `test_mesh_player.py`,
  `tests/abilities`; test suite headless `sword_swing`, `armed_play`, `blend_look`.
- 2026-12-07 `PLAN_transitions.md` step 2 (his word: "use the proposed ones", M1 and M2 as proposed, not yet
  answered by the move library's chat): the table. `Code/config/animation.json` (default 4; attack>idle 8;
  cast>idle 8; *>attack 2; *>cast 2), `Code/transitions.py` (`Transitions.frames`, `scaled`, `speed_for`,
  `family_of`), `PlayerMesh.transition_ticks` and `last_transition`; the hero keeps the family shown, whether
  it is a timed action and its speed. The per-pack `clips.json` `blend` and `character.json` `clips.blend` are
  gone (`clip_sets.py` no longer writes them). `PlayerMesh.blend` is now only a look's time over the table
  (None: the table); `blend_keys` and `blend_look` adapted to that, nothing added to them but the line naming
  the table's row in use.
  - `tests/test_transitions.py` 13 pass: each level wins over the next (5 rows taken away one by one, then the
    default); a family of a category; bad tables refused; the shipped values (run > idle 4, attack > idle 8);
    8 at speed 2 is 4, 2 is 1, 1.3 is 1, 0.4 is none; into, out of and timed-into-timed speeds; on the hero:
    idle > attack 2, attack > idle 8, run > idle 4; at attack speed 2: 1 and 4, idle > walk still 4; a swing
    started again and a cast; the leap's landing into idle as leap > idle; a weapon taken in hand idle > idle;
    treading on a pack without swim clips switches no clip; no table: at once; a look's 267 ms = 8 ticks.
    `test_crossfade.py` 39, `test_attack_speed.py` 10, `test_mesh_player.py` 27 pass (hero tests moved to the
    table's times); `test_equipment.py`, `test_swimming.py`, `test_mesh_pose.py` 44 pass.
  - Test suite headless: `armed_play`, `blend_look` (blended ticks: off 0, on 89), `sword_swing`, `mesh_wounds`
    PASS; one windowed `blend_look` run, no traceback, a frame looked at. Whole `tests` folder not run (his
    word: not per step; before the merge).
- 2026-12-07 `PLAN_transitions.md` step 3: the rule, `docs/RULE_transitions.md` (11 points: ticks, when, the
  table's order, speed, whole ticks, the held source, the weight per tick, the blend per bone, the stride
  match, a switch during a transition, grip and wounds after), and the comparison file
  `tests/fixtures/transition_fixture.json` (80 KB) from `python -m tools.boss_sprite_pipeline.transition_fixture`
  (`--check` compares). It runs `PlayerMesh.update` itself on stand-in states with its own copy of the table,
  so tuning the game's table does not change it. Five cases, every tick, each bone's place from the root in
  shares of his height: attack > idle 8 ticks (weights 0.043 .. 0.957, then none); idle > attack 2 (0.5);
  walk > run 4 (the run starts on its frame 18, not 0); idle > walk then > attack after two ticks; attack >
  idle at attack speed 1.6: 5 ticks.
  - `tests/test_transition_fixture.py` 2 pass: the file equals what the game computes now (1e-06); its weights
    are smoothstep(k / n) for k = 1 .. n - 1 and none from tick n on. With the four other files: 93 pass.
  - Not measured: the reviewer against the file (its clips are baked at 24 frames a second; the move library
    chat measures the bound when its player first runs the file).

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
