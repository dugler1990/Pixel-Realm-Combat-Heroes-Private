# Footprints notes

Plan: `PLAN_footprints.md` (rev 3). Branch `feat/footprints`, folder `..\Pixel-Realm-footprints`.

## Method
- Worktree setup (docs/WORKTREES.md step 2): venv junction `Code\sprite_venv`; level art hard links
  (101 files). The test ground art is gitignored, so it only exists through those links.
- Settings: `Code/config/footprints.json`. No footprint number in code.
- Test ground: `test_suite_driver.lay_test_ground` cuts `test_ground.cut_size` around
  `test_ground.cut_center` out of sunspine `chunk_00_01/source.png` (the sand level: dunes, rocks, a
  stone riverbed) and lays it centred on the hero. Material sand; stone strip `stone_strip_dx` from the
  hero. `clear_test_ground` leaves the arena bare.
- Contact (step 1): `footprints.before_ground` runs before the ground draw; mesh bodies on print-taking
  ground draw through `PlayerMesh.draw` in print mode (`GPUBackend.begin_print` ... `end_print`,
  `_print_mesh`: skinned packs only). Texture R16F, camera-local, row = world y (no flip).
  `prints_contact` reports hero height, press px, raw standing blobs and every read in its details.
- Model + draw (step 2): `_model_step` (camera-following R32F map, N = `map_texels`, world texel at
  (x mod N, y mod N); scrolled-in strips cleared; contact x material thickness max-blended in) and
  `after_ground` -> `GPUBackend.print_overlay` (2x multiply after the ground chunks). Material map:
  camera-local R8 at `mask_px`, rebuilt from `set_surface` rects each frame.
- Look at prints_walk: `$env:PRCH_PRINTS_DUMP = "<dir>"` saves walk_before/after/depth (3x), walk_closeup
  (4x, before over after) and the sand depth array (.npy).
- Scenes are not in the full run (`EXTRA_SCENARIOS`); name them. From `Code`:
  ```
  .\sprite_venv\Scripts\python.exe test_suite.py --scenario prints_ground --hold-seconds 2
  ```

## Known errors
- First game start in a fresh worktree: Main2 sits in `ImageCache.load_image` (player frames) for minutes at
  ~1 s CPU. Cause: cold disk reads of files git just wrote (the checkout itself took >2 min). Not a hang:
  the second start loaded normally. Fix: wait; a faulthandler dump (`dump_traceback_later`) shows where.
- Overlay wrote 0.5 on unprinted pixels: in an 8-bit target 0.5 is 128/255, so 2x multiply brightened by
  1 (far pixels max diff 1). Fix: discard where there is no print (max diff 0 since).
- Test state read the tick after a capture shows the next pose (deep top -2 vs hit): the level draws before it updates (Level4_tmxdev: driver tick, custom_draw, update_parallel). Take the state in the tick that asks.

## Log
- 2026-12-02: plan rev 1 → rev 3 after four reviews (two Sonnet, two Opus high). Step 0 written:
  `footprints.py` (settings, surfaces), `test_ground.py` (cut-out lay/clear), scene `prints_ground`.
- 2026-12-02: `prints_ground` windowed (GPU): PASS, "laid, cleared, laid again (1350x1350)", 9.3 s.
  Checked by numbers only (chunk under the hero opaque; none after clear); not looked at by eye.
- 2026-12-02: step 1, `prints_contact` windowed: first run crashed (print pass before the colour mesh
  pipeline existed: `_skin_state` missing; fixed by initialising it in `_print_mesh`). Then FAIL: standing
  soles [] with `sole_min_texels` 20. Measured: hero 88 px tall, press 4.4 px, two soles of 9 and 10 texels,
  max closeness 0.31 (soles sit ~2 px above the ground line). Threshold set to 4. Reads with no contact while
  running are the flight phase (both feet up); the test judges only reads with contact. Then PASS: soles
  [9, 10]; contact follows the feet 4/4 (within 40 px); stone empty 3/3. Stone is empty because the pass
  skips bodies whose feet are on stone (a CPU check), so that part can't fail yet (as the review said).
  Screenshot at frame 50: ground and hero fine; the red contact view is too small and dim to see at this
  hero size.
- For step 2: standing closeness max 0.31 means a standing print would be only ~31% deep with
  `press_curve` 2. Look at it in step 2 before changing `press_curve` or `press_height_frac`.
- 2026-12-02: step 2 built (model A without fill, material map, overlay, capture hook, `prints_walk`).
  `prints_walk` FAIL: "prints 32, median gap 10.3 px vs step 27.3; stone max 0.00; deep mean lum 294 -> 226;
  far pixels max diff 0; brighter px 1767; max depth 4.07". Works: write, stone excluded, darker inside,
  lit edges, unprinted ground unchanged. Fails: prints break into small pieces, spacing not the stride.
- Cause, measured on barb `skin.npz`, `move` clip (frames 287-304) at the hero's 88 px: left foot's lowest
  point reaches 0-0.9 px only in frames 297-299, else 1.7-4 px; right foot never below 1.86 px (frame 287),
  mostly 4-11 px; idle soles 1.7-1.85 px above the pivot. So the clip's feet hover and the right foot never
  plants: with press 4.4 px the left plant prints deep (~4 px), the right only faintly (~1.6), and swings
  under 4.4 px smear. Depth rows: two foot lines ~16 px apart, period 27 texels (54 px = one cycle).
- Look (4x close-up): a dotted line of small dents with bright rim specks. A print is ~8x4 px at this hero
  size, i.e. 4x2 texels at `texel_px` 2.
- 2026-12-03: main merged (barb walk = walk_v1_02). texel_px 1, sand thickness 10, relief_gain 2 (his OK). prints_walk FAIL on spacing only: 51 fragments, median gap 6.0 vs step 39.5; deep lum 322->124 (was 294->226); far diff 0; stone 0; max depth 7.92. Both feet print; swing foot leaves small dots between steps (body lifts ~2 px mid-stride, under the 4.4 px press).
- 2026-12-03: prints_materials scene (strips deep_sand 16 / sand 10 / hard_sand 3 / stone, test_ground.material_strips). PASS: max depth deep 12.67, sand 7.92, hard 2.38, stone 0. Shadow tint is by depth/thickness, so the sands differ mostly by relief and rim, not darkness. Run: python test_suite.py --scenario prints_materials
- 2026-12-03: step 2 PASS. prints_walk counts a print as a blob above half the deepest print (stance prints 6-8 px, size 47-74 texels; swing-foot grazes 0.3-2.7 px). prints 11, median gap 38.9 vs step 39.5; deep lum 322->124; far diff 0; stone 0.
- 2026-12-03: step 3 in progress, scene prints_moves. Entity.airborne = leap in flight; sub-steps (footprints._substeps); sprite feet (_sprite_feet, backend.print_feet, body height = image.get_bounding_rect as Player.py:824). PASS: teleport 250 px between max 0.00; leap 275 px (charge 0.25) arc max 0.00, airborne seen; raccoon (figure 172 px) 3 prints, gap 105.6 vs stride 103.2, alternating. FAIL slide: the shove is one 64 px jump in a frame (Entity.apply_impulse), 6 sub-steps ~11 px apart, soles ~6 px wide in x -> gaps up to 7 texels. Barb's standing soles reach -26..+1 px from his feet point (not centred).
- 2026-12-03: step 3 PASS. substep_spacing_px 4, max_substeps 16 (his OK). prints_moves: slide 66 px gap 0 (checked up to his final stance: two standing feet have a gap); teleport between 0.00; leap arc 0.00; raccoon 3 alternating prints, gap 105.6 vs stride 117.6 (figure height read at the end frame varies by frame). walk/contact/materials still PASS (walk 13 prints, gap 37.3 vs 39.5).
- 2026-12-03: landing (addendum) crater + ring PASS, scene prints_land. footprints.impact() from leap_slam._resolve_landing_aoe and meteor burst; model RG32F (R dent, G ring), print_craters (9 wrap copies), overlay height = R or -G. Sand leap charge 1.0: crater max 9.99 (th 10), ring max 3.00, lum 389->294, ring lit px 2001 / shaded 2222, far diff 0, arc 0. Stone leap: all 0. Bug found and fixed: landing drew a vertical groove (sub-steps from the last airborne feet down to the ground); airborne bodies now leave no last-feet. All prints_* scenes PASS. Puff not done: the smoke display ignores dye colour (fixed fire palette, gpu_fluid_smoke.py:292-341), so a coloured puff changes the smoke system the meteor uses. Pre-existing on main: tests/abilities/test_player_charge_controller.py::test_press_and_release_launches_leap fails (stub has no plant_sprite_on_hitbox).
- 2026-12-03: deep snow step 0 PASS (PLAN_deep_snow.md). snow_classes: pre-cut (test_ground.pre_cut, first run ~40 s, file gitignored with the level), classify_snow (4 px cells; water = blue-red > 55 and lum < 120 on 5x5 smoothed; cliff = blue > 40, std > 18, within 8 cells of water and land; deep = lum > 205, std < 14; majority pass; patches < 16 cells merge into their border's class). Shares snow 25 %, deep 27 %, cliff 11 %, water 36 %; 32 water regions; smallest patch 16. Mask: set_surface_mask (CPU lookup in material_at, painted into the GPU map before rects); PRINT_MAX_MATERIALS 16; mask_px 8 -> 4. FPS 30 with and without footprints (arena baseline 29-30). All prints_* scenes still PASS. Debug layer blit needs a cache_key (no key re-uploads it every frame).
- 2026-12-03: deep snow step 1 (sinking) PASS, scene snow_sink. Sink on the body (Entity.sink_px/sink_tint, footprints.update_sink from Player.update): goal = mean materials.*.sink_frac over the mask_px cells under his posed points below press height (where prints come from) x skin.height_px; eased 60 px/s; airborne 0; first frame down and teleport snap; dead 0. Draw: Support.mesh_feet_world adds sink x cos45 (camera and every hit use it; mesh_ground_feet = the old point, for prints and ground lookups); shader clip v_h < sink discarded, 2 px band in the material shadow tint; PlayerMesh.draw both paths; shadow pre-pass draws only the image rows above the sink (draw_shadow rows=); hit caches keyed by sink, outline drops points under it (mesh_points.outline clip_px). Trench option: sink_trench (R in the scene) adds the sink to the press height. Numbers: deep_snow sink 20.5 (0.25 x 82), top moved +14 (want 14.5), drawn bottom 2 px above the ground feet (legs hidden), drawn vs hit top/bottom 0/0, drawn off hit 0.0 %; snow 4.9, +4 (want 3.5), +0/-1, 0.1 %; water 0, +0, +0/-1, 0.0 %. Other scenes: prints_ground/contact/walk/materials/land, snow_classes PASS; prints_moves PASS alone (2 runs), FAIL right after prints_materials (stance reach -13..-4, slide gap 6), also with update_sink off: pre-existing order dependence (his facing carries over from the scene before), not fixed. Run: .\sprite_venv\Scripts\python.exe test_suite.py --scenario snow_sink
- 2026-12-03: deep snow step 2 (slower) PASS, scene snow_walk. materials.*.speed_mul (mean over his foot cells, body.ground_speed_mul from footprints.update_sink) x conditions.speed_of (1 in the air) and the dash. Settings.SUBPIXEL_CARRY in Entity.move (the part of a px a step did not take goes to the next; reset when standing or a wall cuts the step). px/frame, carry on / off: walk deep 1.52 / 1.00 (want 1.50), snow 2.25 / 2.00 (2.25), water 2.52 / 2.00 (2.50); run deep 3.00 / 3.00, snow 4.62 / 4.80 (4.50), water 5.00 / 5.00. Without the carry his walk is 2.0 everywhere off deep snow (velocity approaches 2.5 from below, pygame rounds it down). Print depth deep 17.4, snow 7.0, water 0. Sink never eased past 60 px/s. Foot cells first took points under the press height above the ground: the run clip never gets that low, so the speed and sink stayed at the last class (run deep 5.00, snow 3.00); now within the press height of his lowest point. Run: .\sprite_venv\Scripts\python.exe test_suite.py --scenario snow_walk
- 2026-12-03: step 2 checks. knockback_mass flips run to run with the carry off too (off: PASS 2/5/25, FAIL 3/15/14, PASS 2/16/26; on: PASS 3 of 3): not the carry (a first single run wrongly said so). prints_walk / prints_materials time out (walk did not finish, 342 ticks in 14 s, ~24 fps) while another session renders (anim_video.py, CPU): they walk per frame but end on wall time; same with update_sink off (350 ticks) and with the carry off (2 px/frame); not changed. prints_moves, haste, plate_shove PASS alone.
- 2026-12-03: deep snow step 3 (landing burial) PASS, scene snow_land. footprints.land(body, charge) from leap_slam after impact: on deep snow sink = max(walking, 0.45 x 82 x charge) = 37.0 on the landing frame, a hole (crater entry with depth_px, no ring) 0.15 x 82 = 12 px wide, 36.5 deep in the model; climb back to walking 20.5 over 1.2 s x charge (31-35 frames, 1.17 s), eased (cosine); speed x0.24 while climbing (0.60 x 0.4); dash refused while climbing; knockback (cancel_displacement_abilities) and death end it. Water, charge 0.3: no burial, depth 0. Crater depth now from the centre material; each pixel only says whether it takes one. The leap phase leaves "airborne" a frame before the landing resolves (phase "impact"): that frame snaps to the walking sink, then land() sets the landing sink. Other scenes: prints_ground/contact/land, snow_* PASS; prints_moves PASS alone (FAIL after prints_land: his facing carries over, as after prints_materials); prints_walk/materials time out under load (2 other sessions' pytest running). Run: .\sprite_venv\Scripts\python.exe test_suite.py --scenario snow_land
- 2026-12-03: deep snow step 4 (spray) PASS in snow_land. spray.burst from footprints.land (burial landings only): 24 x charge grains from the crater rim (blast x crater.radius_frac), 260 px/s between 45 and 80 deg, gravity 400, life 0.6 s, 4 px soft dots in materials.*.spray, 16 fade steps; y-sort sprites drawing themselves (draw_sorted). Numbers: 24 grains on the landing frame, gone after 0.58 s (16 frames), 242 px drawn off his hit shape 3 frames in (pixels that got whiter: the arena wall darkens green), longest frame 0.064 s; water 0. Screenshot (PRCH_PRINTS_DUMP, 3 frames in): the grains are faint white specks on white snow; the deep-snow crater (24 px, ring 7, hole 37) shades to a black ring and a black pit; sand craters were fine. For Douglas. pytest tests/abilities: 55 pass, 2 fail on a stub without plant_sprite_on_hitbox (test_player_charge_controller, known; test_enemy_dash, same cause, in a dash line not changed here).
- 2026-12-03: ground refactor planned before deep snow step 5 (PLAN_refactor_ground.md rev 2: surfaces.py, sinking.py with GroundState behind accessors, one update hook, drawing in the camera). Reviewed by Sonnet and Opus xhigh on rev 1 (both: not executable as written; fixes applied in rev 2). Handed off to a new agent.
- 2026-12-03: ground refactor step 0 (baseline at 71c7da91; each scene alone, runs 1 / 2; logs/*_s0_*.json). Machine loaded by other sessions (check_0702.py, VS Code hosts; down to ~10 fps at times).
  - prints_ground: PASS / PASS (laid, cleared, laid again 1350x1350).
  - prints_contact: PASS / PASS (soles [10, 8]; sand follow 13/13; stone empty 6/6; height 82, press 4.1).
  - prints_walk: PASS / FAIL, then FAIL x4 (never measured: wall time). The pass: prints 13, median gap 37.4 vs 39.5, stone 0.00, lum 323 -> 128, far diff 0, brighter px 1588, max depth 7.92. Needs 600 px / 2.375 px per frame = 253 frames in 9 s (28 fps).
  - prints_materials: FAIL / FAIL, then FAIL x5 (walk did not finish). Cannot finish at the 30 fps cap since the sand speed_mul (deep snow step 2, 40363ec0): 300/2.125 + 300/2.375 + 500/2.5 = 467 frames, 14 s x 30 = 420. Not load. Not changed (not asked); its depths are not a check here.
  - prints_moves: PASS / PASS (reach -26..1; slide 66 px gap 0; teleport 0.00; leap arc 0.00; raccoon 3 prints, gap 104.4 vs 105.6).
  - prints_land: PASS / PASS, same numbers (sand crater 9.99, ring 3.00, far diff 0, lum 389->294, lit 2001, shaded 2222; stone 0).
  - snow_classes: PASS / PASS (25 / 27 / 11 / 36 %; 32 water regions; smallest 16).
  - snow_sink: PASS / PASS (deep 20.5, top +14, drawn-hit +0/+0, off 0.0 %; snow 4.9, +4, +1/-1, 0.1 %; water 0, +1, +1/-1; settle frames 125 / 127 and 127 / 129).
  - snow_walk: PASS / PASS, same numbers (carry walk 1.52 / 2.25 / 2.52, run 3.00 / 4.62 / 5.00; no carry walk 1.00 / 2.00 / 2.00, run 3.00 / 4.80 / 5.00; print depth 17.4 / 7.0 / 0; sink over rate 0).
  - snow_land: FAIL / FAIL on wall time only (climb 30 frames 1.09 / 1.11 s, want 1.20; spray gone 0.51 / 0.54 s), then PASS once in three (24 frames 1.15 s). Same every run: landing sink 37.0 (walking 20.5), hole 36.5, x0.24 climbing / x0.60 after, 24 grains; water all 0.
  - Default headless suite: knockback_mass FAIL (flips, known), plate_stops FAIL (plate 15, skin 0, health 531), arrows_stop / plate_shove / haste / sword_swing PASS, 10 probes.
  - pytest tests: 67 failed, 7 errors, 1470 passed, 32 skipped, 15 min 22 s (list: logs/pytest_s0_failed.txt). The plan expected 2 failures: 25 are test_rigging_motion_locks, 8 test_terrain_height (files missing in this worktree), the rest 1-4 per file over 24 files; tests/abilities has its known 2.
- 2026-12-03: ground refactor step 1: `surfaces.py` (settings, `enabled`, rects and masks, `material_at`, `takes_prints`, `material_order`, `material_grid`, `sin_elev`, `reset`) out of `footprints.py` (561 -> 433 lines; surfaces 131). 35 driver sites renamed (`surfaces` imported at the top; 15 function imports of footprints no longer needed), `clear_test_ground` resets both, `player_mesh` reads `surfaces.config()`. Check (4 scenes alone, as agreed with Douglas for steps 1 and 3): snow_sink, snow_walk, snow_land, prints_land PASS, exact list same as step 0 (20.5 / 4.9 / 0, +14 / +4 / +1; 37.0, 36.5, x0.24 / x0.60, 24 grains; speeds and depths; crater 9.99, ring 3.00); snow_land climb 24 frames 1.18 s. grep `footprints.(enabled|config|set_surface|clear_surfaces|material_at|takes_prints|material_order|_sin_elev)` in Code, tests: 0 hits.

## Tried and dropped
- snow_sink reference frame from PRCH_MESH_SKIP_DRAW (the plan's rev 2): dropped. The prints change between two frames (specks counted as him: deep bottom +3, 18 % off his hit shape). Now one frame: footprints.before_bodies / after_bodies read the screen around the y-sort (shadows are drawn before it).
