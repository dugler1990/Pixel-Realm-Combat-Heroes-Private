# Plan: ice fog into a level

Status: draft 2026-12-06, reviewed by three agents (read-only), decisions open. Not checked by
Douglas. Nothing built.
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

pytest 2026-12-06 (`Code/sprite_venv`): `tests/test_ice_fog_geometry.py`, `test_ice_fog_ordeal.py`,
`test_ice_fog_whisper.py`: 18 passed. `tests/test_ice_fog_play.py` opens a window; not part of a run.
Suite 2026-12-06: headless `ice_fog` no result after 280 s; control `arrows_stop` none after 100 s.

## Review findings (2026-12-06)

Three agents read the code against the first draft. Nothing was run. Lines marked (rechecked) I
read myself afterwards; the rest is as the reviewer reported it.

Core logic, to fix before anything is built on it:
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

Suite hang, most likely cause (inferred, not measured): the driver reads any frame time above 1.0
as milliseconds and divides by 1000 (`test_suite_driver.py:3039-3041`) (rechecked). A frame slower
than 1 s then counts as 0.001 s and no scene reaches its time. My run printed `[body]` 5 times in
50 s, and that line prints at most once a second when frames are fast (`mesh_boss.py:105`). Menus,
online sign-in and the two uncommitted level files were read and ruled out by the reviewer.

## Steps

One commit per step. Process doc kept as the work goes: `Code/NOTES_ice_fog_test_plan.md` becomes
the initiative's doc in step 1 (Method, Known errors, Log, Tried and dropped; it still says
`combat_validation.py`).

0. **Suite runs headless again.** Log the frame time, confirm or drop the cause above, fix.
   Done when: `python test_suite.py --scenario arrows_stop --headless` and `--scenario ice_fog
   --headless` both PASS. Steps 1 and 2 are decided by pytest and do not wait for this.
1. **Core rules right.** Escape that sticks (per decision F). The last right step walks out, no
   wrap. Only a walked exit counts as a step. Step is read per decision A. Cooldown branch fixed.
   A config with no circle is an error.
   Done when: pytest. After `escaped`, updates inside give `tangled` False and no `teleported`.
2. **One runtime, used by scene and level.** The per-frame code (update the ordeal, move the hero,
   push the whisper, drip the fog, attach on enter and detach on escape) moves out of the suite
   scene into `Code/ice_fog/`. One teleport helper that checks the landing point.
   Done when: pytest on the runtime (`teleported` moves the hitbox, whisper pushed once), and
   scene `ice_fog` passes unchanged (`wraps >= 1`).
3. **Into a level, wrap only.** A Tiled object on the layout of decision E marks the region; a new
   layer role; the handler stores the region on the layout manager; the level builds the runtime at
   the end of `start_map`, which also replaces the old one. `ice_fog_walk` is replaced by a scenario
   on that layout.
   Done when: pytest for object-to-config; headless on the layout: circle centre equals the object
   centre, hero pushed past the rim wraps at least once, a layout change leaves `level.ice_fog`
   None. Then Douglas walks it in a window.
4. **The puzzle.** Per decision A, with a sign that there is a puzzle, progress shown, a reset
   shown, and a way out if he never solves it (decision A).
   Done when: two headless scenes. Right answer: one `escaped`, no `teleported` after it, hero
   farther than `r`, `tangled` False. Wrong answer: `sequence_reset` at least 1, no `escaped`,
   wraps at least 1. Then Douglas plays it in a window.
5. **Hide the jump.** Per decisions B, C, D.
   Done when: headless: the white-out is active on the jump frame, enemies end where decision C
   says. Window: Douglas cannot see the cut.
6. **Strange things, and the look.** The picks of decision J. Fog tint and density set with the
   tuner in the real level. Yellow debug circle off outside the suite.
   Done when: window only, Douglas's eye; headless checks `ice_fog_debug` is None outside the suite.

Numbers this needs, none set yet. Each is named here with its value and checked by Douglas before
it is built: inner trap radius, wrap ring radius, fog radius, landing inset, sequence length,
hint count, release count, white-out time, fog wind scale.

## Decisions for Douglas

A. **Escape.** Recommended: the direction sequence, changed so a step is the way he is walking
   when he crosses, not the side of the circle. Clue: the fog streams with the wind, and the
   runtime holds the wind while he is trapped. Whispers hint more each time he fails; a fallback
   frees him (killing the ghost, or a count of wraps).
   Other options: ordered pads (invisible in fog, need art, land-on-pad accidents); a task only
   (clearest, no dead end, but the wrap is then just a wall).
B. **Hiding the jump.** Recommended: both. The wrap ring sits inside full fog, and a short white-out
   covers the cut.
C. **Enemies.** Recommended: ghosts that belong to the fog stay inside it and do not wrap; enemies
   from outside lose him.
D. **Shape and size.** Recommended: circle. Wrap ring wider than the view, fog reaching past the
   ring. Open risk: the fluid thins when the region is bigger than the screen; to be seen in step 5.
E. **Where.** Which Frostreach layout and which spot. On disk: `bitter_floe_07`,
   `bitter_floe_7x6_play`, `expanse`, `ice_wall_gate`, `sunspine_7x6_refined` (untracked).
F. **Start and after.** Recommended: trapped at an inner radius, not on touching the edge. After
   an escape, free until fully out. Then: gone for good, or can it trap him again?
G. **CPU renderer.** Recommended: GPU only.
H. **What it is for.** A hazard on a route, or guarding something (a reward, a second exit
   somewhere else; `EscapeRoute.layout` and `tile` exist, unused)?
I. **Death or a layout change while trapped.** Where does he come back, and still trapped?
J. **Strange things, pick any.** His own footprints met again after a wrap (`footprints.py`); fog
   thins with each right step; a whisper on each step and reset; dusk inside; ghosts that loom
   and hold off.

## Out of this plan

Multiplayer, a separate pocket level, a lying minimap, cold damage from the fog, a polygon region,
fog on the CPU renderer.
