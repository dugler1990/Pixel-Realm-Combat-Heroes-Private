# Ice fog

A fog region that traps the hero: leaving it puts him back at the far side until he escapes.
Plan, steps, choices: `docs/PLAN_ice_fog.md`. In one level: Frostreach Expanse (level 10), with
the wind puzzle.

Code: `Code/ice_fog/`. Tests: `tests/test_ice_fog_*.py`, fixtures `tests/fixtures/ice_fog/`.
Wind lines: `Code/dialogue/content/wind_whispers.json`.

## Method

Unit tests, from the repo root (no window):

```
Code\sprite_venv\Scripts\python.exe -m pytest tests/test_ice_fog_geometry.py tests/test_ice_fog_ordeal.py tests/test_ice_fog_whisper.py tests/test_ice_fog_runtime.py
```

Suite scene (black arena), from `Code`, with the venv's python:

```
python test_suite.py --scenario ice_fog
python test_suite.py --scenario ice_fog_escape
python test_suite.py --scenario ice_fog_wrong
python test_suite.py --scenario ice_fog --scenario ice_fog_escape --scenario ice_fog_wrong --headless
```

In a cmd window add `> "%TEMP%\ice_fog.log" 2>&1`: a click in the window freezes a game that
prints to it (see Known errors).

- `ice_fog`: wrap only. Yellow circle `r` 240 around the hero, fluid fog, heavy snow, pinned wind,
  one `ice_ghost`. Headless pass: `wraps >= 1`.
- `ice_fog_escape`: the puzzle (`ordeal_puzzle.json`: N, E, N), no ghost. Window: he plays it;
  the overlay line shows `steps=`, `next=`, `resets=`, `escaped=`. Headless: a script walks the
  answer from the centre. Pass: escaped 1, resets 0, wraps 2, none after the escape, outside.
- `ice_fog_wrong`: same, the script walks N then S. Pass: resets >= 1, escaped 0, still trapped.
- `ice_fog_ghosts`: two fog ghosts (`ghosts`) and one ice ghost outside the ring. Pass: the fog
  ghosts stay inside and chase him; the outsider never targets him and stays outside.

Headless has no fog (CPU renderer).

Real level (not the suite), from `Code`. Loads the Expanse: about 4.5 minutes headless.

```
python rts_validation.py --scenario ice_fog_walk --layout-dir ../levels/Frostreach/frostreach_07_02_refined
python rts_validation.py --scenario ice_fog_walk --layout-dir ../levels/Frostreach/frostreach_07_02_refined --headless
```

Puts the hero at the centre of the layout's first fog region, heavy snow, pinned wind. Headless
pass: trapped at the centre, then put past the rim, `wraps >= 1` and he is inside again.

A region in a layout: `Code/config/fog_regions/<layout folder name>.json`, `{"regions": [ {...} ]}`,
each entry a region config with its `circle` in world px. Now: `frostreach_07_02_refined.json`.

Fog look tuner (GPU window): `python -m ice_fog.fluid_fog_tuner`. M opens the panel, Up/Down
select, Left/Right change, Space refill, Backspace clear, P print, Esc quit.

Toy playground (opens a window, not a test run): `pytest tests/test_ice_fog_play.py`. Arrows
move, 1 wrap, 2 sequence, 3 pads, Esc quit.

## How it is built

- `ordeal.py` `FogOrdeal`: the rules. No pygame, no level. Fed the hero's position each frame,
  returns event dicts (list at the top of the file).
- `runtime.py` `FogRegion(level, config, walkable=None)`: applies the events to a level. `tick(now_ms)`
  every frame, `draw(backend)` after the world, `close()` when the region is dropped. Moves the
  hero (`move_hero`), pushes whispers, holds the wind clue, turns the fluid fog on while the region
  is in view, sets the white-out. `counts`: events seen, by type.
- `level_regions.py`: reads `Code/config/fog_regions/<layout folder name>.json`. `Level4_tmxdev.start_map` calls
  `rebuild` last (old regions closed, new built); the level's unpaused frame calls `tick`, then
  `draw` before the UI. The suite scenes put their region in `level.fog_regions` too.
- `fluid_fog.py` `FogFluidDrip`: splats into `level.fluid_smoke`. `attach` recolours the one fluid
  that meteor smoke also uses; `detach` gives it back.
- `config.py`: one JSON per region.

## Region config

Every rule a region can vary on is a field. Defaults in `config.py` `FogOrdealConfig`.

| Field | Default | What it changes |
|---|---|---|
| `circle` `{cx, cy, r}` | required, or passed in by the caller | the wrap ring |
| `inset` | 8 | how far inside the ring he lands, px; also the step of the landing search |
| `cooldown_ms` | 250 | outside again within this time: put back, counts for nothing |
| `trap_radius` | none: the whole circle | he is trapped when this close to the centre, px |
| `retrap` | false | after an escape: false, never trapped again; true, re-armed once he is out |
| `step_by` | `heading` | a sequence step is the way he walked (`heading`) or the side he left by (`side`) |
| `escape_sequences` `{name: [N, E, S, W...]}` | none | walked exits in this order free him; a wrong one resets |
| `track_sequence_on_wrap` | true | false: exits are not read as steps |
| `pads` `[{id, angle_deg, half_width_deg}]`, `pad_order` | none | rim pads touched in order free him |
| `release_after_wraps` | none: never | frees him after this many wraps, solved or not |
| `hints` `[{wraps, line}]` | none | a whisper line when the wrap count reaches `wraps` |
| `whisper_on_enter` | `fog_enter` | line when trapped |
| `whisper_on_step`, `whisper_on_reset`, `whisper_on_escape` | none | lines on a right step, a reset, an escape |
| `fog_after_escape` | false | true: the fluid fog stays after an escape that does not re-arm |
| `wind_clue` | false | while trapped, the wind blows the way of the next right step |
| `wind_clue_intensity` | none: the weather's own | wind strength held while the clue is on |
| `clue_route` | none: the first route | the route the clue follows |
| `fog_wind_scale` | none: 0.04, calm fog | how hard the wind pushes the fog |
| `whiteout_from_frac` | none: no white-out | while trapped the view goes white from this fraction of `r` out to the landing ring, where it is full |
| `whiteout_fade_ms` | 0 | once free, the white clears over this time |
| `fog_thin_per_step` | none | each right step takes this fraction off the fog's thickness; a reset brings it back |
| `ghosts` `[{type, count}]` | none | the fog's own enemies: spawned inside when he is trapped, held inside the ring, removed when he is free |
| `fog_rgb` `[r, g, b]` | none: cool grey-blue | the fog's colour, 0..1 each |
| `fog_alpha_cap` | none: 0.72 | how opaque the thickest fog gets |
| `fog_gain` | none: 2.2 | how fast density turns opaque |
| `escape_destinations` | none | read into `EscapeRoute.layout` and `tile`; nothing uses them |

Escape by a task: the level calls `FogOrdeal.complete_escape()`.

## Known errors

- Fog in a level reads as faded snow (2026-12-12): the fog is there and thick; it saturates into
  an even wash with no billows. Checked with bright red fog (91% of the screen red). Tune with
  `fog_rgb`, `fog_alpha_cap`, `fog_gain`, or the drip amount.
- A look set on a region after its fog started does nothing until the fog restarts: the fog
  starts as soon as the circle is in view, trapped or not (`FogRegion.fog_wanted`).

- A wrap can land him on a pad: he lands at `r - inset`, inside the pad band (0.7 r to 1.15 r).
  Not fixed; pads are in no scene.
- Suite gives no result on a busy machine (2026-12-06: none after 280 s). Likely cause, not
  measured: `test_suite_driver.py` reads a frame time above 1.0 as milliseconds, so frames slower
  than 1 s stall scene time. Run again when the machine is free.
- No landing check in a level: `WalkGridCache miss for footprint (58, 37)`. The walk grid has no
  entry for the hero's footprint, so `walkable` is None and a wrap can land him in a wall or
  water. Open, plan step 5.
- Two regions in view at once both recolour the one fluid; the second `detach` restores the fog
  look, not the fluid's own. Keep one region per view.
- Game window frozen from the start, 0 CPU (2026-12-06, 10 minutes): the cmd window was in
  Select mode (title starts "Seleccionar"). A click in a cmd window blocks every print to it;
  the game stops on its first print (`render_backend.py`, `[GL] VENDOR=`). Esc in the cmd window
  frees it; sending the output to a file avoids it.
- System Python has no `websocket`: `Main2` will not start. Use `Code\sprite_venv`.

## Log

- 2026-11-21: core (wrap, sequence, pads), whispers, pytest. Branch feat/ice-fog.
- 2026-12-03: fluid fog, tuner, suite scene `ice_fog`. Branch feat/ice-fog-combat. Merged to main.
- 2026-12-06: plan `docs/PLAN_ice_fog.md`, reviewed by three agents. Branch feat/ice-fog-level.
- 2026-12-06: plan step 1, core rules. pytest geometry + ordeal + whisper: 29 passed (18 old, 11 new).
- 2026-12-06: plan step 2, `FogRegion`; scene `ice_fog` runs on it. pytest runtime: 6 passed.
  `test_suite.py --scenario ice_fog --headless`: PASS (wraps=1), 4 s. Window not checked.

- 2026-12-06: plan step 3, regions from `fog_regions.json`, level hooks, `ice_fog_walk` rewritten.
  pytest level_regions: 5 passed (40 fog tests in all). Expanse headless: PASS, wraps=1, 275 s.
  Region: centre (3682, 3781), r 600, trap 300, picked blind. Window not checked.

- 2026-12-06: Douglas ran `ice_fog` in a window: works.
- 2026-12-06: plan step 4, the wind puzzle; scenes `ice_fog_escape`, `ice_fog_wrong`; six whisper
  lines; the Expanse region has the puzzle. pytest fog files: 45 passed. Three scenes headless:
  PASS. Wind and fog direction on screen not seen.

- 2026-12-06: plan step 5, the white-out only. pytest fog files: 48 passed. `ice_fog`,
  `ice_fog_escape`, `ice_fog_wrong`, `arrows_stop` headless: PASS, white at jumps 1.0. Not seen in
  a window.

- 2026-12-08: region files moved to `Code/config/fog_regions/<layout folder name>.json` (painted
  layout folders are not in git). Region moved to 07/02 (level 15) by the fishing hole; Expanse
  region removed. `fog_thin_per_step`; drip only in the camera's view; lines `fog_turned`,
  `fog_lore_many`. pytest fog files: 53 passed. Suite fog scenes headless: PASS.

- 2026-12-12: merged main (Adventure). Enemies: `ghosts`, `InteractionResolver.aggro_vetoes`.
  pytest 70 passed (fog, veto, one-path guard). `ice_fog_ghosts` headless PASS; with the veto off
  FAIL (outsider chased and came in).

- 2026-12-12: 07/02 region gets 2 ice ghosts; headless 07/02 PASS, fog ghosts=2. Footprints met
  again: blocked, footprints are not on in real levels. Area 07 art (07/01, 07/03, the world map
  picture) hard-linked into the worktree for Adventure.

- 2026-12-12: death while trapped lets go (`drop`); landing check on in levels (walk grid built);
  look options; shim deleted. pytest 73. 07/02 headless PASS, landing check on.

## Tried and dropped

- A separate pocket level and `start_map` neighbour swaps: set aside 2026-11-21 for the same-map
  wrap. Not built.
- Sequence steps read by the side of the circle he left by: built 2026-11-21, kept as
  `step_by: side`, no longer the default. After a wrap he stands at the far rim, so the next side
  is not the way he walks; unreadable in fog.
- Region as a Tiled object layer (plan draft, 2026-12-06): not built. `expanse/map.tmx` is
  generated, a hand-made layer would be lost; an unknown layer name also becomes solid walls
  (`tmx_layer_roles.py`). Side file `fog_regions.json` instead.
