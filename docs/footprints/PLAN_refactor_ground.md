# Plan: ground refactor (before deep snow step 5) — hand-off

Rev 2, 2026-12-03. Rev 1 + reviews by Sonnet and Opus (xhigh), same day (summaries at the end). Written to be
executed by a new agent with no memory of the session that built deep snow: everything needed is here or
linked. **No behaviour change.** It comes before [PLAN_deep_snow.md](PLAN_deep_snow.md) step 5 (sprite
monsters), so that step is plugging in, not new wiring. Log and numbers: [NOTES_footprints.md](NOTES_footprints.md).

**Done 2026-12-03:** steps 0-4, one commit each on `feat/footprints` (numbers per step in the NOTES log).
Where the work differs from the text below, the text is corrected in place and marked *(as built)*.

## Hand-off: where things stand
- **Work here:** worktree `C:\Users\Douglas\Pixel-Realm-footprints`, branch `feat/footprints`. Don't make a
  new worktree: the level art is hard-linked here and the snow cut (`levels/Frostreach/bitter_floe_7x6_play/
  export/footprints_cut/snow_cut.png`) is a gitignored file made on the first snow run (~40 s).
- **State at hand-off:** last commit `f26863f6` (rev 1 of this plan), then this rev. 17 commits ahead of
  `origin/feat/footprints`, **nothing pushed**. Don't push, merge or stash without asking Douglas.
- **Built and passing:** footprints steps 1-3 + landing crater (PLAN_footprints.md); deep snow steps 0-4
  (PLAN_deep_snow.md): ground classes, sinking, slower, landing burial + climb, spray.
- **Repo rules:** [AGENTS.md](../../AGENTS.md). One commit per step below; a NOTES log line per step with
  numbers; `git status` clean at the end; end with branch, commits, pushed, uncommitted.
- **Douglas:** terse answers, quote his key question, plain words, numbers before claims, no unplanned
  constants (ask first), don't fix bugs he didn't ask about (flag them).

### Commands
- Test scenes, from `Code`, windowed GPU only (headless says "no GPU print support"):
  `.\sprite_venv\Scripts\python.exe test_suite.py --scenario <name> --hold-seconds 0 --output ..\logs\<name>_s<step>_<n>.json`
  (`--output` defaults to `../logs/test_suite_latest.json`; `logs/` is gitignored). The footprint scenes are
  in `EXTRA_SCENARIOS` (`test_suite_driver.py`): they run only when named.
- Scenes: `prints_ground prints_contact prints_walk prints_materials prints_moves prints_land snow_classes
  snow_sink snow_walk snow_land`. `PRCH_PRINTS_DUMP=<dir>` saves pictures from several of them.
- Default suite (the rest of the game): `.\sprite_venv\Scripts\python.exe test_suite.py --headless`.
- pytest, from the repo root: `Code\sprite_venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider`.

### Known test conditions (not regressions)
- Run each footprint scene **alone**: `prints_moves` fails after `prints_materials` or `prints_land` (his
  facing carries over between scenes).
- `prints_walk` walks per frame but ends on wall time: it times out under machine load (it needs 253 frames
  in 9 s, 28 fps). Check load (`Get-Process python`) before calling a timeout a regression; rerun alone.
- `prints_materials` *(as built)* cannot finish at the 30 fps cap, load or not, since the sand `speed_mul`
  (deep snow step 2): its 1100 px walk is 467 frames, 14 s is 420. Failed 7 of 7 at step 0. Not changed.
- `snow_land` judges the climb and the spray on wall time: under load it fails on those two (1.09 s, want
  1.20) with every other number right.
- `prints_contact` standing soles read [10, 8], [10, 7] or [10, 6] run to run (the idle frame at the read).
- `knockback_mass` (default suite) passes or fails run to run, with or without changes.
- pytest: `tests/abilities` has 2 failures from stubs without `plant_sprite_on_hitbox`
  (`test_player_charge_controller`, `test_enemy_dash`). Record the full `pytest tests` result at step 0.
  *(as built)* Step 0, full run in this worktree: 67 failed, 7 errors, 1470 passed, 15 min (25 in
  `test_rigging_motion_locks`, 8 in `test_terrain_height`: files missing here). `test_charged_leap_slam.py::
  test_charge_ratio_tracks_hold_time_smoothly` fails when the clock moves 1 ms inside it (passes alone).

### Open decisions for Douglas (not needed for this refactor)
- Sub-pixel carry (`Settings.SUBPIXEL_CARRY`, on): keep? With it his walk is 2.5 px/frame, without 2.0.
- Landing burial on deep snow only (snow and sand keep their walking sink): OK?
- Spray: faint (4 px near-white dots on white snow). Deep-snow crater: shades to a black ring and pit.
- Sprite ground point (deep snow step 5, below).

## Why
Deep snow steps 1-4 were built around the mesh hero, inside the prints module:
- `footprints.py` (561 lines) does four jobs: ground materials (what is where), the GPU print passes,
  sink / speed / burial gameplay, test screen captures.
- Sink state is loose on the body: `Entity` declares `sink_px`, `sink_tint`, `ground_speed_mul`, `_climb`
  (`Entity.py:101-104`); `_sink_goal`, `_sink_feet` are set ad hoc (`footprints.py:174, 183, 431`).
- Updated only from `Player.update` (`Player.py:700`).
- Drawn in four places: `Support.mesh_feet_world` (shift), `PlayerMesh.draw` (clip; imports `footprints` for
  one setting, `player_mesh.py:229-250`), `YsortCameraGroup` shadow pre-pass (`:495-515`), the shader.
- Writers outside the sink code: `Entity.cancel_displacement_abilities` (`_climb = None`, `Entity.py:1197`),
  `Player.update` dead branch (`Player.py:683-686`). Readers: `conditions.py:158-165`, `abilities/dash.py:52,
  113-116`, `Player.py:328, 354, 357, 376, 379` (hit caches, outline clip), `Support.py:103`,
  `YsortCameraGroup.py:507`, `player_mesh.py:230`, `footprints.py:300` (trench), the test scenes.
- `land` reaches into the print module (`footprints._impacts`, `contact.group`, `footprints.py:433-438`).

## Target
| Module | Owns | Imports at top |
|---|---|---|
| `surfaces.py` (new; not `ground`, which collides with locals in `leap_slam.py:315`, `spray.py`) | the settings (`config()`, the one `config/footprints.json`); `enabled`; rects and painted masks, `set_surface`, `set_surface_mask`, `clear_surfaces`, `reset`; `material_at`, `takes_prints`, `material_order`; `material_grid(origin, size, mask_px)` (CPU uint8 array the print module uploads); `sin_elev()` | stdlib, json, pygame, numpy, `Settings` |
| `sinking.py` (new) | `GroundState` (sink px, band tint, speed mul, climb, goal, last feet); `update(body, dt)`; `land(body, charge)` → landing info or None; accessors taking any object, neutral when absent: `sink_px`, `drawn_offset`, `speed_mul`, `goal` *(as built: the scenes read it)*, `climbing`, `mesh_clip`, `end_climb`, `clear` | stdlib, `surfaces`, `Settings`; `Support`, `mesh_points` inside functions |
| `footprints.py` | prints only: contact pass, model, `impact`, `hole(feet, radius, depth)`, overlay, debug views, `read_contact` / `read_model`, the overlay and bodies screen captures; `contact.last_feet` / `contact.walked` stay (draw-pass print state) | `surfaces`; `sinking` accessors for the trench |
| `spray.py` | the grains (as now); its own `group`, set by the camera each frame | |
| `YsortCameraGroup.py` | the one place a sunk body is drawn: `backend.set_mesh_clip(*sinking.mesh_clip(body))` around `skin.draw`, reset in try/finally; shadow crop from `sinking.sink_px`; sets `spray.group` | |
| `abilities/leap_slam.py` | the landing sequence: `footprints.impact(...)`; `info = sinking.land(entity, charge)`; if info: `footprints.hole(...)` (after the impact: a second stamp over the crater), `spray.burst(...)` | |

Rules:
- `sinking` imports neither `footprints` nor `spray`; `surfaces` imports neither.
- Nothing outside `sinking.py` writes ground state. `Entity.cancel_displacement_abilities` calls
  `sinking.end_climb(self)` (import inside the method: `Entity` imports `Support` at the top, `Support` will
  import `sinking`).
- `Entity.ground_state = None` (class attribute). `sinking` creates the state on the first update with the
  ground on (a mesh body, on the ground) or the first burial *(as built: not "the first non-zero write": the
  state holds the last feet, which decide snap or ease, also at sink 0)*;
  clear = `body.ground_state = None`. The disabled path allocates nothing (it runs for every body, every
  frame, also on the headless server). Readers never `getattr` a field: they call the accessors (works for
  stubs, `BasePlayer.__new__` in `tests/damage/test_armour_hits.py:56`, non-Entity sprites).
- Opt-in: `Entity.sinks = False`; the local hero class sets `True`. Check `RemotePlayer` (`RemotePlayer.py:24`,
  subclass of `BasePlayer`) does not get it: remote puppets don't sink today. Other Entity subclasses
  (`Trap`, `NeutralCharacter`, `EnemyPuppet`, `RtsTribeMember`, monsters) stay `False` until deep snow step 5.
- `surfaces.enabled` is read as a module attribute (`surfaces.enabled`), never `from surfaces import enabled`:
  9 scenes set it (`test_suite_driver.py` `footprints.enabled = True` lines).
- `RenderBackend` base gets a no-op `set_mesh_clip` (`CPUBackend`, `render_backend.py:91`, and `StubBackend`,
  `:1998`, lack it; headless runs use the CPU backend and the sink now runs in update there).

## Steps (one commit each; checks after each)
0. **Baseline.** Each footprint scene alone, **twice**; the default headless suite; full `pytest tests`.
   Numbers into NOTES (one line per scene: both runs).
1. **`surfaces.py`.** Move `config`, `enabled`, `set_surface`, `set_surface_mask`, `clear_surfaces`,
   `material_at`, `takes_prints`, `material_order`, `_sin_elev` (as `sin_elev`); `_masks` / `_surfaces`
   become private to it and `footprints._material_map` calls `surfaces.material_grid(...)`.
   `footprints.reset()` resets prints; `surfaces.reset()` surfaces; `clear_test_ground`
   (`test_suite_driver.py:792-797`) calls both. Callers: `grep -rn "footprints\." Code --include=*.py`
   (driver ~40 sites incl. `footprints._sin_elev()` at `:1719`; `spray.py` docstring).
2. **`sinking.py` + `GroundState` + accessors.** Move `update_sink` (as `update`), `land`,
   `_foot_materials`, `_mean`, the climb. Every reader and writer listed under Why goes through the
   accessors now (so step 4 only moves the clip). `land` returns `(feet, depth, hole_radius, spray_colour)`;
   `leap_slam` runs the sequence (Target table); `footprints.hole` replaces the push into `_impacts`;
   `spray.group` replaces `contact.group`. `Player.update` still calls `sinking.update` (moved in step 3).
   Add `tests/test_sinking.py` (CPU, stub bodies, `foot_cells`/`_foot_materials` patched): dash refused
   while climbing; `cancel_displacement_abilities` ends the climb; dead clears; disabled path leaves
   `ground_state` None; accessors neutral on a plain object.
3. **One update hook.** `sinking.update` from `YsortCameraGroup._update_single_sprite` (`YsortCameraGroup.py:
   931`), after an `Entity`'s update, when `body.sinks`; out of `Player.update`; the dead branch's clears go
   into `sinking.update` (`is_dead` → `clear`). Edit `YsortCameraGroup.py` only: the `YSortCameraGroup` copy
   in `Level4_tmxdev.py:2704` / `:2924` is dead (`tmx_layout_manager.py:26` imports the other). Timing is
   unchanged (don't "fix" it): today `update_sink` is the last thing in `Player.update` before energy /
   stamina / health recovery, after `action_controller.tick` (landing → `land`, the climb's `fresh` flag)
   and `mesh_skin.update`; same frame, same `dt`; `speed_of` reads the previous frame's value either way.
   The update pass is single-threaded (`num_threads` defaults to 1, `YsortCameraGroup.py:191`; no caller
   passes more). Anything calling `Player.update` directly (pytest, driver) no longer updates the sink:
   `grep -rn "\.update(" tests Code/test_suite_driver.py` and check none relied on it.
4. **Drawing in one place.** `Support.mesh_feet_world` uses `sinking.drawn_offset`; the camera sets the clip
   from `sinking.mesh_clip(body)` around `skin.draw` (out of `PlayerMesh.draw`; `player_mesh.py` stops
   importing `footprints`); shadow crop from `sinking.sink_px`. The contact pass doesn't depend on the clip:
   in print mode `draw_mesh_boss` returns through `_print_mesh` first (`render_backend.py:1883-1884`); its
   `skin.draw(..., wearer=)` calls (`footprints.py:303`) are unaffected. Check other `PlayerMesh.draw`
   callers (`grep -rn "skin.draw(\|mesh_skin.draw(" Code`).

Dropped from rev 1 (reviews): the sprite ground point (was step 5: a behaviour change, now deep snow step 5
below); `frame_capture.py` (was step 6: cosmetic, split the captures); the settings split (was step 7: keys
shared by both halves, `teleport_px`, `press_height_frac`, `crater.radius_frac`, `materials.*.shadow`,
`sink_trench`, `tests.*`; scenes edit the one dict in place).

## Checks (every step)
*(as built, agreed with Douglas 2026-12-03 for time: steps 1 and 3 ran the four scenes on the moved code,
`snow_sink`, `snow_walk`, `snow_land`, `prints_land`; steps 2 and 4 all ten. pytest after steps 2 and 3 was
the files that touch the changed code, 2.5 min; the full run, 15 min, at step 0 and after step 4.)*
- Footprint scenes alone. **Exact** match with step 0: `snow_sink` sinks, top moved, drawn-vs-hit;
  `snow_land` landing sink, hole depth, climb speed multiplier, spray count; `snow_walk` per-class speed
  multipliers and print-depth order; `prints_materials` depths; `prints_land` crater and ring. Everything
  else (frame counts, climb frames, print counts, strides: wall-clock `dt`) within step 0's two-run spread.
- After steps 2 and 3 also the default headless suite and full pytest: same as step 0.
- `tests/test_sinking.py` passes (from step 2).
- greps, expected hits only in `sinking.py` / `surfaces.py`:
  `grep -rnE "\.(sink_px|sink_tint|ground_speed_mul|_sink_goal|_sink_feet|_climb)\b" Code tests`,
  `grep -rnE "footprints\.(enabled|config|set_surface|clear_surfaces|material_at|takes_prints|material_order|update_sink|land|_sin_elev)\b" Code tests`.
- Docs: PLAN_deep_snow §2-4 and NOTES Method name the new modules (stale: `footprints.update_sink`,
  `footprints.land`); a NOTES log line per step. Line counts per module at the end.

## Then: deep snow step 5 (sprite monsters), for Douglas first
**Done 2026-12-04** (PLAN_deep_snow.md step 5): Douglas chose (c); `warrior_03` sinks, `ice_ghost` does not.
As built: the hit shape goes through `CombatUnit.hit_shape` -> `sinking.sunk_shape`, not `hit_core.shape_of`
(hit_core takes no game imports); who sinks is `"sinks"` in `monster_data`, per monster, not per class.
- **Decision:** a sprite's ground point. The contact pass uses `hitbox.midbottom` (`footprints.py:285`);
  `mesh_ground_feet` would give the mask's midbottom (raccoon has no anchor, `combat_unit.py:108-111`), which
  moves every animation frame; the leap crater centres on `hit_core.foot_shape` (`leap_slam.py:314-317`)
  while the hole uses `mesh_ground_feet`. Options: (a) mask midbottom (jitters; idle could leave prints, the
  walk threshold is ~0.7 px/frame); (b) `hitbox.midbottom` (as now); (c) `foot_shape` centre = hitbox +
  `anchor_offset` (stable, matches walls and the crater). Recommended: (c). Mesh bodies keep
  `mesh_ground_feet`.
- Then: sprite branch of `foot_cells` (cells under `foot_shape`), sprite crop in the camera (the texture
  crop `draw_shadow(rows=)` uses), `hit_core.shape_of` reading `sinking.drawn_offset` for sprites, one
  multiply by `conditions.ground_speed_mul` in the monster move (`combat_unit.py:844`), `sinks = True` on the
  monster classes Douglas names.

## Not in this
- Monster speed through `speed_of`; flyers; any tuning; renaming settings keys.

## Reviews (2026-12-03, read-only, on rev 1)
**Sonnet.** Verdict: not executable as written; sound once tightened. Blockers: (1) the hook in
`_update_single_sprite` would make remote hero puppets sink (new behaviour) → opt-in flag; (2) "six Entity
fields" wrong (four declared, two ad hoc) and lazy "first use" state makes every reader a `getattr` →
accessors; (3) two `_update_single_sprite` copies, say which is live → `YsortCameraGroup.py`. Should-fix:
dead bodies reach the hook (`is_dead`); "monsters for free" untrue (no `mesh_skin`); clip move must check the
print pass and other `draw` callers, keep CPU guard and try/finally; import rules to avoid cycles; step 5 is a
behaviour change → out; run instructions, scene list, art, `EXTRA_SCENARIOS`; flaky scenes and tolerances.
Nits: incomplete caller list (give the grep); settings split risky → drop; `frame_capture` cosmetic → drop;
per-step process (commit, NOTES, end report).

**Opus (xhigh).** Verdict: structure mostly right; not executable as written. Top changes: (1) sprite ground
point out of the refactor, framed as three options, (c) `foot_shape` centre recommended; (2) dependency graph
and state lifecycle: `leap_slam` runs the landing sequence so `sinking` imports neither `footprints` nor
`spray`; state on first write behind accessors; `end_climb` for `Entity`; opt-in `sinks`; no-op
`set_mesh_clip` on the base backend (CPU/Stub would crash headless); (3) checks: two-run baseline, exact list
vs within spread, default headless suite, full pytest, a small CPU `test_sinking.py`, exact greps. Also:
timing of the hook verified unchanged and single-threaded (write it down so it isn't "fixed");
`material_grid` instead of the print module reading `_masks`; `enabled` read as a module attribute;
`clear_test_ground` resets both; settings keys shared by both halves → keep one file; `ground` name collides
→ `surfaces`; `contact.last_feet` / `walked` stay in `footprints`.

All of the above is applied in this rev.

## Tried and dropped
- Rev 1 steps 5-7 (sprite ground point, `frame_capture.py`, settings split): see "Dropped from rev 1".
