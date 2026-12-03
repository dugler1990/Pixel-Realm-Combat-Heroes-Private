# Plan: ground refactor (before deep snow step 5)

2026-12-03. No behaviour change. Comes before [PLAN_deep_snow.md](PLAN_deep_snow.md) step 5 (sprite
monsters), so that step is plugging in, not new wiring. Log and numbers: [NOTES_footprints.md](NOTES_footprints.md).

## Why
Deep snow steps 1-4 were built around the mesh hero, inside the prints module:
- `footprints.py` (561 lines) does five jobs: ground materials (what is where), the GPU print passes,
  sink / speed / burial gameplay, spray spawn, test screen captures.
- "Where a body touches the ground" exists twice: the contact pass (mesh: `mesh_ground_feet`; sprite:
  `hitbox.midbottom` + `_sprite_feet`) and the sink (`_foot_materials`, mesh points only).
- Sink state is six loose `Entity` fields: `sink_px`, `sink_tint`, `ground_speed_mul`, `_climb`,
  `_sink_goal`, `_sink_feet`.
- Updated only from `Player.update` (`Player.py:700`); monsters never run it.
- Drawn in four places: `Support.mesh_feet_world` (shift), `PlayerMesh.draw` (clip; imports `footprints`
  for one setting), `YsortCameraGroup` (shadow crop), `render_backend` (shader).
- Hits follow the sink only in `Player.py` (cache keys, outline clip).

## Target
| Module | Owns | Does not |
|---|---|---|
| `ground.py` (new) | the settings file; surfaces (rects, painted masks), `material_at`, `material(name)`, `takes_prints`, `material_order`, `enabled`; where a body touches the ground: `ground_point(body)`, `foot_cells(body)` | GPU, body state |
| `sinking.py` (new) | `GroundState` (one object per body: sink, band tint, speed mul, climb, last feet); `update(body, dt)`, `land(body, blast_radius, charge)`, `drawn_offset(body)` (screen px the body is drawn lower) | GPU, drawing |
| `footprints.py` | prints only: contact pass, model, craters (`impact`), overlay, debug views, `read_contact` / `read_model` | materials, body state |
| `spray.py` | the spray grains (as now); `burst` called by `sinking.land` | |
| `frame_capture.py` (new) | test screen reads around the bodies (`before_bodies` / `after_bodies`, now in `footprints`) | |
| `YsortCameraGroup` | the one place a sunk body is drawn: mesh clip set around `skin.draw`; shadow crop; (step 5: sprite crop) | sink rules |
| `hit_core.shape_of` | (step 5) a sunk sprite's mask moved down and cut | |

Rules:
- Nothing outside `sinking.py` writes sink state; readers use `sinking.drawn_offset(body)` or
  `body.ground` fields, never the settings.
- One update hook for every body: `YsortCameraGroup._update_single_sprite`, after an `Entity`'s update
  (the update pass, not the draw pass). Monsters get it for free.
- `player_mesh.py` stops importing `footprints`.
- Monster speed still goes its own way (`combat_unit.py:844`, `self.speed`, not `speed_of`): one multiply
  by `conditions.ground_speed_mul` in step 5. Unifying monster speed with `speed_of`: not here.

## Steps (one commit each; every step: the checks below give the baseline numbers)
0. **Baseline.** Run each `prints_*` / `snow_*` scene alone (not in a row: `prints_moves` fails after
   `prints_materials` / `prints_land`, his facing carries over; `prints_walk` / `prints_materials` time out
   under load) and `pytest tests` from the repo root. Numbers into NOTES.
1. **`ground.py`.** Move `config`, `set_surface`, `set_surface_mask`, `clear_surfaces`, `material_at`,
   `takes_prints`, `material_order`, `enabled` out of `footprints.py`. Callers: `test_suite_driver.py`,
   `footprints.py`, `sinking` code. `footprints.reset()` keeps resetting the prints;
   `ground.reset()` the surfaces.
2. **`sinking.py` + `GroundState`.** Move `update_sink`, `land`, `_foot_materials`, `_mean`, the climb;
   six `Entity` fields become `Entity.ground` (a `GroundState`, made on first use). Readers move to it:
   `conditions.ground_speed_mul`, `abilities/dash.py`, `Player.py` hit caches, `Support.mesh_feet_world`,
   `YsortCameraGroup` shadow, `player_mesh.py`, the test scenes. `leap_slam` calls `sinking.land`.
3. **One update hook.** `sinking.update` from `_update_single_sprite` for every `Entity`; out of
   `Player.update` (its dead branch's two clears go into `sinking.update`: dead = clear).
4. **Drawing in one place.** `sinking.drawn_offset(body)` = sink × cos(elev); `Support.mesh_feet_world`
   uses it. The camera sets `backend.set_mesh_clip(...)` around `skin.draw` (out of `PlayerMesh.draw`);
   the shadow crop reads `body.ground`.
5. **Where a body touches the ground: one source.** `ground.ground_point(body)` (one rule for mesh and
   sprite) used by the contact pass and the sink; `ground.foot_cells(body)`: mesh = posed points within the
   press height of his lowest (as now); sprite = the cells under `hit_core.foot_shape(body)` (the footprint
   walls stop). **Decision for Douglas:** the contact pass uses `hitbox.midbottom` for sprites,
   `mesh_ground_feet` uses the mask's midbottom; one rule changes where raccoon prints fall (by the
   hitbox-to-mask gap). Proposed: `mesh_ground_feet`'s rule (anchored hitbox, else mask, else hitbox),
   `prints_moves` raccoon numbers re-taken.
6. **`frame_capture.py`.** `capture_bodies_*`, `before_bodies`, `after_bodies` out of `footprints.py`;
   the overlay capture (`capture_request`, before/after the overlay) stays in `footprints.py` (it is about
   the overlay).
7. **Settings split.** `config/ground.json`: materials (one row each, print and sink fields together),
   `mask_px`, `classes`, `test_ground`, `snow_ground`, sinking, climb, spray. `config/footprints.json`:
   the print pipeline and its `tests`. Docs point at the right file.

Then deep snow step 5 is: the sprite branch of `foot_cells` (step 5 above), the sprite crop in the
camera, `hit_core.shape_of` reading `drawn_offset` for sprites, one multiply in the monster move.

## Checks (every step)
- Each `prints_*` and `snow_*` scene alone: same pass/fail and same numbers as step 0 (exceptions only
  where a step says so: step 5's raccoon).
- `pytest tests`: same results as step 0 (known: 2 fail on a stub without `plant_sprite_on_hitbox`).
- `grep`: no reader of the old names left (`footprints.update_sink`, `footprints.land`,
  `footprints.material_at`, `sink_px`, `_climb`, ...).
- Line counts per module reported at the end.

## Not in this
- Monster speed through `speed_of`; flyers; sprite sink drawing (deep snow step 5).
- Renaming `footprints.json` keys or values; any tuning.

## Tried and dropped
- (none yet)
