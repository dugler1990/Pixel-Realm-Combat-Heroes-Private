# Plan: ice fog into a level

Status 2026-12-08: steps 0-4 done; step 5 half done (the white-out); step 6 started (fog thins,
two more lines). Douglas played the Expanse region in a window: "this is awesome". Moved to
Frostreach 07/02 (level 15), not yet seen there.
Douglas, 2026-12-06: the plan is on the right track; every open decision may go either way, so make
a reasonable choice and keep it open: a choice is a field of the region's config, not a rule in code.
Sprint item: `docs/PLAN_sprint_next.md` §3. Notes of the first pass: `Code/NOTES_ice_fog_test_plan.md`.

## Goal

A place in Frostreach where the hero gets trapped in fog. Leaving it puts him back at the far
side. Strange things happen inside. He can fight and move inside, and gets out by solving a puzzle.
(Douglas, 2026-12-06: "Bermuda Triangle", "a curse or a monster or a place", "work within it to a
degree", "solve a puzzle to get out", "in a map looking decent".)

## What exists (checked 2026-12-06)

| Part | Where | State |
|---|---|---|
| Wrap, circle only | `Code/ice_fog/ordeal.py`, `geometry.py` | pytest pass |
| Escape by direction sequence (N, W, S, W) | `path_state.py` `PathStateMachine` | pytest pass, in no scene |
| Escape by ordered rim pads (A, B, C) | `path_state.py` `PadSequence` | pytest pass, in no scene |
| Escape by task | `FogOrdeal.complete_escape()` | hook only, no task |
| Fog look | `fluid_fog.py` `FogFluidDrip` into `level.fluid_smoke`; tuner `python -m ice_fog.fluid_fog_tuner` | GPU only. `fluid_smoke` always exists (`Level4_tmxdev.py:485`) but does nothing on the CPU renderer |
| Whisper | `whisper.py`, `dialogue/content/wind_whispers.json` | 1 line |
| Suite scene `ice_fog` | `Code/test_suite_driver.py` `IceFog` | wrap only, yellow debug circle, snow, wind, 1 `ice_ghost` |
| Real-level scenario `ice_fog_walk` | `Code/rts_validation_driver.py` | stale: waits on `level.ice_fog_teleport_count`, which nothing writes; runs on `levels/tmx` level 6, not Frostreach |
| Level wiring | `Code/Level4_tmxdev.py` | none |

Before this plan, 2026-12-06 (`Code/sprite_venv`): pytest 18 passed (geometry, ordeal, whisper);
`tests/test_ice_fog_play.py` opens a window and is not part of a run.

## Review findings (2026-12-06)

Three agents read the code against the first draft. Nothing was run. Lines marked (rechecked) I
read myself afterwards; the rest is as the reviewer reported it.

Core logic (fixed in step 1, except the pad band: a wrap can still land him on a pad):
- After an escape he is trapped again on the next frame while still inside (`ordeal.py` `_escape`,
  then the `not self.tangled` branch) (rechecked).
- The last right step of a sequence still teleports him back inside, then reports the escape
  (`ordeal.py:72-88`) (rechecked).
- Every wrap counts as a sequence step, also a knock-back over the rim or a step back out from
  8 px inside (rechecked).
- A sequence step is the side of the circle he left by (angle from the centre, `geometry.py`
  `sector_of`), not the way he was walking. After leaving north he lands at the south rim; walking
  west from there leaves by the south side, which resets the sequence (rechecked by the maths:
  61 px west of the south point at `r` 240). In fog he cannot see the centre or the rim.
- The 250 ms cooldown branch moves the ordeal's own position and sends no event, so the hero stays
  outside for that time (`ordeal.py:63-69`).
- Pads: the hit band is 0.7 r to r and he lands at r - 8, inside it; `pad_hit` fires every frame.
- A config with no circle silently becomes 200, 200, 120 (`config.py:33-38`).

The jump:
- The camera sits on the hitbox, so the whole view cuts with him (`YsortCameraGroup.py:353-358`)
  (rechecked).
- The landing point is not checked for walls or water. There is no shared teleport helper.
- The jump is where the fog is thinnest: drip stops at 0.95 r, alpha cap 0.72 (`fluid_fog.py`).
  The circle is 480 px across; the base view is 800 x 400 (`Settings.py:9-10`) (rechecked).
- Footprints already treat a move above `teleport_px` 200 as a cut (`config/footprints.json`).
- Not known: a dash, charge or leap in progress across the jump; swimming; the mesh hero; stuck
  arrows; carried things.

Fog look:
- `FogFluidDrip.attach` recolours the one fluid that meteor smoke also uses (`meteor_strike.py:533`).
- The splat queue holds 24 and `burst` fills it; off-screen splats are dropped
  (`gpu_fluid_smoke.py`). A region bigger than the screen gets thinner fog.

Level wiring:
- A Tiled layer with an unknown name becomes solid walls (`tmx_layer_roles.py:55-64,100`). It needs
  a role in `LAYER_ROLES`; pattern to copy: `create_spawner_layer` (`tmx_layout_manager.py:1609`).
- `initialize_layout` (`Level4_tmxdev.py:436`) runs before the player, the weather and the fluid
  exist, and there is no unload hook. A layout change runs `start_map` again (`:1526`).
- Per-frame slot: `Level4_tmxdev.py:2433`, the unpaused branch beside `_tick_dialogue`.

The puzzle, as a player meets it:
- Nothing tells him there is a puzzle. `sequence_step` and `sequence_reset` events exist, unused.
- Nothing ends it if he never solves it: no hint, no count, no release.
- Wind as the clue is not free, as the first draft said. The snow overlay shows left or right only
  (`WeatherOverlay.py:68-72`), fog damps wind (`fluid_fog.py` `FOG_WIND_SCALE` 0.04), and wind
  drifts unless something pins it (`Weather.py:139`).
- "Strange things happen" and "work within it" had no step in the first draft.

Suite hang: see step 0.

## Steps

One commit per step. Process doc kept as the work goes: `Code/NOTES_ice_fog_test_plan.md`.

0. **Suite runs headless again.** DONE 2026-12-06, nothing changed. The hang did not repeat:
   headless `arrows_stop` PASS in 11 s and `ice_fog` PASS (wraps=1) in 5 s in this worktree,
   `ice_fog` PASS in 19 s in the main folder. The hang (no result after 280 s and 100 s) was while
   the machine was busy. Likely cause, not measured: the driver reads a frame time above 1.0 as
   milliseconds (`test_suite_driver.py:3039-3041`), so frames slower than 1 s stall scene time.
   Left as is; it is the suite's code, not fog.
1. **Core rules right.** DONE 2026-12-06. Escape sticks (`released`, `retrap`). The last right
   step walks out with no wrap. Only a walked exit is a step (`walked`). A step is read by
   `step_by`. The cooldown branch sends `contained`, so the hero is always moved. A config with no
   circle is an error. `trap_radius`, `release_after_wraps`, `hints`, whispers on step, reset and
   escape. A pad sends `pad_hit` once, not every frame.
   Check: `pytest tests/test_ice_fog_geometry.py tests/test_ice_fog_ordeal.py
   tests/test_ice_fog_whisper.py`: 29 passed (18 old unchanged, 11 new).
2. **One runtime, used by scene and level.** DONE 2026-12-06. `Code/ice_fog/runtime.py`
   `FogRegion(level, config, walkable=None)`: `tick(now_ms)`, `close()`. Moves the hero
   (`move_hero`), pushes whispers, turns the fluid fog on while the region is in view and off after
   an escape that clears it. The landing point is pulled toward the centre, one `inset` at a time,
   until `walkable(x, y)` says he can stand; the level passes `walkable` in step 3. Suite scene
   `IceFog` now runs on it.
   Check: `pytest tests/test_ice_fog_runtime.py`: 6 passed. `python test_suite.py --scenario
   ice_fog --headless`: PASS (wraps=1). Not checked: the scene in a window (fog look on GPU).
3. **Into a level, wrap only.** DONE 2026-12-06, headless only; not walked in a window.
   Changed from the draft: the region is declared in `fog_regions.json` in the layout folder, not
   as a Tiled object. `levels/Frostreach/expanse/map.tmx` is generated (object ids up to 153173);
   a hand-made layer would not survive that. No change to `tmx_layer_roles.py` or the layout
   manager. `Code/ice_fog/level_regions.py`: `rebuild` at the end of `Level4_tmxdev.start_map`
   (closes the old regions), `tick` in the unpaused branch beside `_tick_dialogue`.
   `ice_fog_walk` rewritten: it uses the layout's own region.
   First region, `levels/Frostreach/expanse/fog_regions.json`: centre (3682, 3781), `r` 600,
   `trap_radius` 300. Picked blind by Claude: 1400 px east of the hero's start (2282, 3781); the
   ground there was not looked at. Douglas moves it.
   Check: `pytest tests/test_ice_fog_level_regions.py`: 5 passed (file to regions, no file, no
   circle is an error, a layout change closes the old regions and gives the fluid back).
   `python rts_validation.py --scenario ice_fog_walk --layout-dir ../levels/Frostreach/expanse
   --headless`: PASS, wraps=1, hero inside after the wrap; 275 s, nearly all map load. Suite
   `ice_fog` and `arrows_stop` headless: PASS after the level change.
   Open: the landing check is off in the level. The walk grid has no entry for the hero's
   footprint (`WalkGridCache miss for footprint (58, 37)`), so `walkable` is None and he lands
   where the maths says. Settled in step 5.
   Open: two regions in view at once would both recolour the one fluid. One region per view.
   Left for Douglas: walk it. Same command without `--headless` puts him at the centre; or level
   10 from the menu and walk east.
4. **The puzzle.** DONE 2026-12-06, headless only; not played in a window.
   The clue: while he is trapped the runtime holds the wind toward the next right step
   (`wind_clue`), at `wind_clue_intensity`, and the fog is pushed by it (`fog_wind_scale`). A
   right step turns the wind and says `fog_step`; a wrong one sends the wind back to the first
   step and says `fog_reset`; hints at set wrap counts; a release after a count; the weather gets
   its own wind back on escape. `FogOrdeal.next_step()`.
   Numbers, Claude's, in `tests/fixtures/ice_fog/ordeal_puzzle.json` and the Expanse region:
   sequence N, E, N; hints at 3 and 6 wraps; release at 10 wraps; `wind_clue_intensity` 8.0 (the
   suite's pinned wind, `Settings.DEBUG_PIN_WIND_INTENSITY`); `fog_wind_scale` 0.10 (the fluid's
   own default; fog alone uses 0.04). Six whisper lines written by Claude in
   `dialogue/content/wind_whispers.json`.
   Check: pytest, all five fog files: 45 passed. `python test_suite.py --scenario ice_fog
   --scenario ice_fog_escape --scenario ice_fog_wrong --headless`: all PASS. Escape: escaped 1,
   resets 0, wraps 2, wraps after escape 0, tangled False, outside True. Wrong: escaped 0, resets
   1, wraps 2, tangled True, outside False. The Expanse file loads with every whisper line found.
   Not checked: which way the wind and the fog visibly move on screen. `runtime.WIND_TOWARD`
   (E 0, S 90, W 180, N 270 degrees) is read from `Weather.calculate_wind_force` and the fluid's
   use of it, not seen. The snow overlay shows left or right only.
   Left for Douglas: `python test_suite.py --scenario ice_fog_escape` in a window. Is the wind
   readable in the fog, and does it point the way the debug line `next=` says?
5. **Hide the jump.** PART DONE 2026-12-06, headless only.
   Done: the white-out. While he is trapped the whole view goes white by how near the ring he
   is: none inside `whiteout_from_frac` of `r`, full from the landing ring (`r - inset`) outward,
   so both ends of a jump are full white; a jump frame is always full white. Once free it clears
   over `whiteout_fade_ms`. Drawn by the level over the world and under the UI
   (`level_regions.draw`, before `ui.display`). The suite scenes now put their region in
   `level.fog_regions`, so the level's own tick and draw run them.
   Numbers, Claude's, in `ordeal_puzzle.json` and the Expanse region: `whiteout_from_frac` 0.7,
   `whiteout_fade_ms` 600.
   Check: pytest fog files: 48 passed. `ice_fog`, `ice_fog_escape`, `ice_fog_wrong`, `arrows_stop`
   headless: PASS; white at jumps 1.0 in both puzzle scenes, white 0.0 after the escape.
   Not checked: how it looks. The CPU renderer ignores the alpha, so headless shows nothing.
   Not built: enemies (fog ghosts stay inside, outsiders lose him); the landing check in a level
   (no walk grid for the hero's footprint); a dash, charge or leap across the jump; swimming; the
   mesh hero; stuck arrows; carried things.
   Left for Douglas: `ice_fog_escape` in a window: does the white hide the cut?
6. **Strange things, and the look.**
   Done 2026-12-08: fog thins with each right step (`fog_thin_per_step`; a reset brings it back);
   two more lines, `fog_turned` (1 wrap) and `fog_lore_many` (8 wraps). The fog is dripped only
   where the camera looks, so a region bigger than the screen is as thick on screen as a small
   one. Check: pytest fog files 53 passed; suite fog scenes PASS.
   07/02 headless: `rts_validation.py --scenario ice_fog_walk --layout-dir
   ../levels/Frostreach/frostreach_07_02_refined --headless`: PASS, centre (14200, 4800) r 1000,
   hero start (13032, 4831) outside, wraps 1, inside after.
   Blocked: his own footprints met again after a wrap. Footprints are on only in test-suite
   scenes; no real level turns them on yet (`surfaces.enabled`, "a level's surface.json later").
   When levels get them: the footprint map is a 2048 px window that follows the camera and clears
   what scrolls out (`footprints.py`, `map_texels`), so a wrap of 2000 px loses the old prints; the
   fog would need its prints kept.
   The look on snow, 2026-12-12: in 07/02 the fog is drawn and very thick (density texture mean
   about 5.4) but it saturates into an even wash (72% of the cool grey-blue) with no billows, so
   it reads as faded snow. Checked: bright red test fog covered 91% of the screen. New region
   options `fog_rgb`, `fog_alpha_cap`, `fog_gain`; three looks screenshotted for Douglas
   (now, light white, medium white). Yellow debug circle: drawn by the suite scenes only.
   Landing check, 2026-12-12: the hero's walk grid is built when a level has a fog region
   (`hero_walkable`), so a wrap never lands him where he cannot stand. 07/02 headless: landing
   check on, PASS, 39 s.
   Death, 2026-12-12: dead while trapped, the fog lets go (`FogOrdeal.drop`, event `dropped`):
   not trapped, nothing solved, ghosts gone; he comes back at his spawn point untrapped and can be
   trapped again. pytest. `Code/ice_lost_fog.py` deleted (Douglas OK 2026-12-12).
7. **Enemies.** DONE 2026-12-12, headless only. Douglas 2026-12-08: the fog's own ghosts stay
   inside it; enemies from outside lose track of him; go-ahead for the shared aggro check.
   - `ghosts` in the region config (type, count): spawned at 0.4-0.8 r when he is trapped, put
     back on the inner edge if they leave the ring, removed when he is free (Claude's choice: they
     belong to the fog).
   - `InteractionResolver.aggro_vetoes` (`Code/Interaction.py`): callables that refuse aggro the
     faction policy allows; never allow. The level installs one that asks its fog regions
     (`level_regions.install_aggro_veto`): a fog ghost chases nothing outside the ring; while he is
     trapped, nothing outside the ring chases him. Enemies forget their cached target when he is
     trapped or freed (`combat_unit` keeps it about 2 s).
   - The 07/02 region has 2 ice ghosts (Claude's number). Headless on 07/02: PASS, fog ghosts=2.
   Check: pytest fog files + `tests/damage/test_interaction_aggro_veto.py` + one-path guard: 70
   passed. Scene `ice_fog_ghosts` headless: PASS (2 fog ghosts, farthest 185 of r 240, a ghost
   chased him, the outsider did not and stayed outside). Control, veto switched off: FAIL, the
   outsider chased him and came inside.

## Choices

Made by Claude on Douglas's word (2026-12-06). Each is a config field per region, so another
region can choose differently. Fields: `Code/NOTES_ice_fog_test_plan.md`, "Region config".

| | Choice for the first region | How it stays open | Built |
|---|---|---|---|
| A. Escape | Direction sequence read by heading (N, E, N); the wind is the clue; hints; a release after 10 wraps | `escape_sequences`, `step_by`, `pads` + `pad_order`, `complete_escape()` for a task, `release_after_wraps`, `hints`, `wind_clue`: any mix per region | yes (steps 1, 4) |
| B. The wrap ("jump": the instant move to the far side) | Douglas 2026-12-08: any crossing of the line wraps him at once, walking, dash, leap or swim alike; nothing more to settle. A white-out near the ring is built | `whiteout_from_frac`, `whiteout_fade_ms` (off: leave them out) | yes |
| C. Enemies | Douglas 2026-12-08: the fog's own ghosts stay inside; enemies from outside lose track of him | `ghosts`; the veto is always on | yes (step 7), headless |
| D. Shape and size | Circle, r 1000, trap 500 | one entry per region in `Code/config/fog_regions/<layout folder name>.json`, any size | yes |
| E. Where | Douglas 2026-12-08: Adventure mode, Frostreach 07/02 (level 15), the open ice plain by the fishing hole: centre (14200, 4800), the hole inside the north rim. The Expanse region is gone | any layout: a file named after its folder | yes, not seen |
| F. Start and after | Trapped at an inner radius; after an escape, never again | `trap_radius` (None: the whole circle), `retrap` | yes (step 1) |
| G. CPU renderer | No fog there | none | n/a |
| H. What it is for | A hazard on the way | `escape_destinations` kept for a guarded exit, unused | no |
| I. Death or layout change while trapped | The region is rebuilt with the layout: he comes back untrapped where the level puts him | none yet | layout change yes (step 3); death not tested |
| J. Strange things | Douglas 2026-12-08: footprints met again, yes; fog thins per right step, as an option; one or two more lines | `whisper_on_*`, `hints`, `fog_thin_per_step`, `fog_after_escape` | lines and thinning yes; footprints blocked: no footprints in real levels yet |

## Out of this plan

Multiplayer, a separate pocket level, a lying minimap, cold damage from the fog, a polygon region,
fog on the CPU renderer.
