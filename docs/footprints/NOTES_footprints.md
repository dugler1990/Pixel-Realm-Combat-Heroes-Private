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
- Scenes are not in the full run (`EXTRA_SCENARIOS`); name them. From `Code`:
  ```
  .\sprite_venv\Scripts\python.exe test_suite.py --scenario prints_ground --hold-seconds 2
  ```

## Known errors
- First game start in a fresh worktree: Main2 sits in `ImageCache.load_image` (player frames) for minutes at
  ~1 s CPU. Cause: cold disk reads of files git just wrote (the checkout itself took >2 min). Not a hang:
  the second start loaded normally. Fix: wait; a faulthandler dump (`dump_traceback_later`) shows where.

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

## Tried and dropped
