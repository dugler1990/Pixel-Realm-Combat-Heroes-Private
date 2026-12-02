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

## Tried and dropped
