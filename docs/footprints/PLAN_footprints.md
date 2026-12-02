# Plan: footprints (prints in snow, sand, mud)

Branch `feat/footprints` (`..\Pixel-Realm-footprints`), from `031f765a` (main). One commit per step.
Notes: `docs/footprints/NOTES_footprints.md` (Method, Known errors, Log, Tried and dropped), started at step 0.
Not tried before: nothing on footprints in `docs/TRIED.md`, `docs/`, `.cursor/plans` (checked 2026-12-02).
Status: plan rev 2 (after two reviews and Douglas's answers, 2026-12-02). Nothing built. Douglas decides
whether to run it.

## Goal
Every body leaves marks in soft ground, in the shape of what touched it: boots when walking, a groove
when sliding or rolling, a body print when knocked down, a crater from a meteor. Marks are lit like real
dents, sit on the terrain's slopes, and change with the weather. Looks only: no gameplay change, nothing
sent over the network. GPU backend only.

## Kept open on purpose
We will try more than one method. The plan fixes only the parts every method needs; the methods plug in
behind one switch and are judged in the same scenes with the same numbers.

Three layers, each swappable:
1. **Contact** (fixed): what touches the ground this frame, as a texture. Same for every method.
2. **Ground model** (swappable, `method`): how the ground remembers and changes. A and B are built;
   others are candidates.
3. **Draw** (swappable, `draw`): how the result shows on the painted ground.

Every number lives in `Code/config/footprints.json`, so trying a value needs no code change. Each method
tried gets a line in the notes (result, numbers, why kept or dropped).

## 1. Contact (fixed)
One **contact texture** that follows the camera, the same size and placement as the ground model's map.
Each pixel says how close a body is to the ground there, 0..1. Cleared every frame. Written by:
- **Mesh bodies** (hero, mesh bosses): drawn a second time in a *print mode* of the existing mesh draw,
  through the same calls (`PlayerMesh.draw`, `MeshBoss.draw`), so nothing at the call sites changes.
  `backend.begin_print(map)` / `end_print()` switch the mode. Print mode, per the reviews:
  - position: map pixel = (feet − map origin) / `texel_px` + (x, −y·sin 45°) · scale / `texel_px`.
    Not "elevation 90": that makes prints 1.41× too long, since world y = ground y × sin 45°.
  - value: closeness = clamp(1 − h / press_height, 0, 1)^`press_curve`, where h is the body part's
    height above the ground under it (see the terrain item below). Discard above press height.
  - state: depth test off, no scissor depth clear, viewport = map size, blend `GL_MAX`, then back to
    `GL_FUNC_ADD`, the window viewport and the default framebuffer. `GL_MAX` is new to this code.
  - the packed-frame mesh path shares one vertex buffer across packs: clear its frame cache when the
    pack changes, or the print pass can draw the wrong mesh.
- **Sprite bodies** (no mesh): a foot shape at the feet every stride, alternating left/right, turned to
  the walking direction, squashed by sin 45°. Shape from `monster_data` `foot`: boot, paw, hoof, claw,
  none (default boot; flyers none).
- **Impacts**: meteor (`impact_radius`, `meteor_strike.py:299`) and leap slam (`radius`,
  `abilities/leap_slam.py:302-304`, stamp once next to `blast` at `:315`). A crater is a ground disc,
  so an ellipse on screen (height × sin 45°).
- **Fast moves**: when the feet moved more than `substep_px` since the last frame, draw the body again
  at points between, so slides and knockbacks leave a groove, not dots (the game runs at 30 FPS).

Rules:
- **Airborne** bodies don't print: a generic `airborne` flag on the body. Leap slam sets it during the
  jump (it moves the hitbox through the air while model z stays 0). Flyers have it always.
- Print only on material that takes prints (CPU lookup at the feet), and only for bodies in view + margin.
- Skip a body whose feet, facing and frame didn't change (max blend gives the same result).
- One print pass per frame, **before** the ground draw (`YsortCameraGroup.py` ~363), so no frame lag.
- **Terrain height**: h = part height − (terrain under that pixel − terrain under the feet) ×
  `height_px_per_step`. The uphill foot digs deeper; prints follow dips and bumps. Where no height map
  is loaded the ground counts as flat.

## 2. Ground model (swappable: `method`)
One map that follows the camera (`map_texels` × `texel_px` world px, about 2 screens). Addressed by
world pixel modulo map size, so it never copies when the camera moves; rows and columns that scroll in
are cleared. Float format (RGBA16F): 8-bit breaks the fill timing and steps the lit slope (both reviews).

- **A: dent map.** Simplest. Depth = max(old, contact). Fill-in without a pass: each pixel stores
  depth + a weather clock at the time of the print; the draw shows max(0, stored − clock), and the
  clock runs at the weather's rate. Edges are shallower, so they go first and prints shrink as they fill.
  Rim from a blur of the depth in the draw.
- **B: layer sim.** Models the snow/sand. Each pixel: layer height (down = pressed, up = piled) and
  packing. Short GPU passes each frame, built like the smoke sim (`gpu_fluid_smoke.py`: two textures
  swapped each pass, one quad per pass):
  1. Press: where contact > 0, push the layer down (up to the material's thickness); `push_out` of the
     removed amount goes to the pixels around, so rims form by themselves.
  2. Settle: where the slope of (terrain + layer) is steeper than the material's `repose_deg`, move
     material downhill at `settle_rate`. Sand runs back into prints, snow keeps sharp walls, mud sags.
  3. Weather: snowfall adds a layer everywhere (fills prints, rounds edges); wind above `windy_above`
     drifts sand downwind; rain per material (`rain_pack_per_s`, 0 at first).
  4. Packing: contact adds `pack_gain`; packed ground draws darker and settles less, so paths walked
     often become trodden trails.
- **Candidates, not built unless A and B fall short:**
  - C: grain particles (real granular sim). Likely too costly for what this camera shows.
  - D: one map per ground chunk over the whole level instead of around the camera: prints stay when you
    come back. Costs a chunk cap, seams, freeing; up to ~144 MB on a big level (review).
  - E: puffs as particles only (see Later), no ground change.

## 3. Draw (swappable: `draw`)
Inputs: the model's map, the material map, the height map, light direction.
- **overlay** (start): after the ground chunks, one quad over the view with 2× multiply blend (0.5 =
  no change). The ground path stays untouched; unprinted pixels are exactly as before. Limit: can at
  most double the ground's brightness (on white snow, light is capped anyway).
- **ground_shader**: the ground chunks draw through their own shader instead of the plain sprite one.
  Needed for parallax.
- **parallax** (candidate, needs ground_shader): the painted ground's pixels shift by depth, so the art
  itself looks sunk, not just shaded.

Shading, all modes: slope of (terrain + print) lit from the mesh light. `light_dir` (−0.4, −0.5, 0.75)
(`mesh_boss.py:482`, `player_mesh.py:140`) is in model space with +y up-screen: in world px it is
(−0.4, +0.5, 0.75), and a world-y slope × sin 45° is the true ground slope. Material tints for shadow,
rim and packed. Ice uses `look: scuff`: no dent, whitened scratches.

## Where things live
- `Code/footprints.py`: which bodies print, airborne and material checks, sprite stride, sub-steps,
  impacts, method/draw choice, weather inputs. No GL.
- `Code/render_backend.py` (GPUBackend): contact and model textures, print mode, model passes, draw
  modes, readback for tests. `CPUBackend` and `StubBackend` (`:1356`, the server's) get no-ops.
- `Code/config/footprints.json`: all numbers below.
- Per level layout folder, next to `map.tmx`: `surface.json`, `{"default": "snow", "mask":
  "surface_mask.png"}`. No file = no prints. The mask is optional: one colour per material (white snow,
  yellow sand, brown mud, cyan ice, black none), `mask_px` world px per mask pixel, read NEAREST. Test
  scenes use `footprints.set_surface(rect, material)` instead.
- Height: `terrain_height.ChunkHeightmap` where loaded. Today the game loads only sunspine
  `chunk_00_01` (`HEIGHTMAP_WORKFLOW.md`, Runtime). **Its `heightmap.png` is not on this machine**
  (checked the main folder and every `Pixel-Realm-*` worktree, 2026-12-02): needed before the slope part.
- Reset on every layout load and F5 (`tmx_layout_manager.py:2192`, where the ground is rebuilt):
  clear the maps, reload surface and height.

## Settings (`footprints.json`; starting guesses, Douglas approves; change without code)
| name | start | what it changes |
|---|---|---|
| `method` | `"A"` | ground model: A dent map, B layer sim |
| `draw` | `"overlay"` | overlay, ground_shader, parallax |
| `texel_px` | 2 | world px per map pixel. Lower = sharper soles, more cost |
| `map_texels` | 2048 | map side; × `texel_px` = 4096 world px around the camera |
| `press_height_frac` | 0.05 | how close to the ground counts as touching, × body height (hero and 650 px boss alike) |
| `press_curve` | 2 | how sharply closeness falls off above the ground; higher = cleaner soles, less swing smear |
| `substep_px` | 4 | max feet move between drawn copies |
| `height_px_per_step` | 0.5 | world px per height-map step (0..255); not defined anywhere today |
| `relief_gain` | 1.0 | how strongly slope turns into light and shadow |
| `rim_blur_px` | 6 | A only: rim width |
| `materials.snow` | thickness 10 px, repose 60°, settle 0.05/s, push_out 0.5, pack_gain 1.0, shadow (0.72, 0.80, 0.95), rim (1.06, 1.06, 1.08), packed (0.85, 0.90, 1.00) | |
| `materials.sand` | thickness 6 px, repose 34°, settle 0.5/s, push_out 0.9, pack_gain 0.3, shadow (0.80, 0.70, 0.58), rim (1.04, 1.02, 0.98), packed (0.86, 0.79, 0.69) | |
| `materials.mud` | thickness 6 px, repose 20°, settle 0.02/s, push_out 0.7, pack_gain 0.5, shadow (0.60, 0.50, 0.42), rim (1.0, 1.0, 1.0), packed (0.70, 0.62, 0.55) | |
| `materials.ice` | look scuff, scuff 0.4, tint (1.25, 1.25, 1.30) | white scratches only |
| `materials.stone` | thickness 0 | nothing |
| `weather.snowfall_px_per_s` | 0.25 × weather intensity | snow added per second (B); clock rate for snow (A) |
| `weather.windy_above` | 1.5 | `wind_intensity` above this moves sand (base winds are 0.6–1.8, no "calm" exists) |
| `weather.sand_drift_px_per_s` | 0.1 × (wind − windy_above) | sand moved per second |
| `weather.rain_pack_per_s` | 0 | rain packs sand and mud; off at first |
| `sprite.stride` | 0.6 × hitbox width | sprite step length |
| `sprite.foot_len`, `foot_wid` | 0.25, 0.12 × hitbox width | sprite foot size |
| `sprite.side_offset` | 0.15 × hitbox width | left/right foot apart |
| `sprite.min_speed_px_s` | 20 | slower than this leaves no new step |
| `crater.profile` | cosine, 1 at centre → 0 at blast radius | crater shape |
| `tests.spacing_tol` | ±20% | print spacing vs stride |
| `tests.fill_tol` | ±10% | fill time |
| `tests.gone_below` | 0.05 of start depth | "filled" |
| `tests.none_below` | 0.02 | "no print" |
| `budget_ms` | +0.5 mean | cost limit vs prints off; p95 reported |

## Test ground
The arena has no ground of its own (`create_ground_surface` returns early with no ground sprites,
`YsortCameraGroup.py:316`), so a black floor can't show or measure anything. A scene helper cuts a piece
of a real level (default: sunspine `chunk_00_01` `source.png`, rect in the scene) into the arena's ground
sprites, rebuilds the ground, and sets materials with `set_surface` (snow with a stone patch). With the
height map present, the same cut gives slopes. Art missing → the scene reports skipped, not passed.
Scenes run in the normal windowed run (GPU). Under `--headless` (CPU backend, `test_suite.py:56`) they
report skipped.

## Steps (one commit each; each checks numbers read back from the textures or the screen)
0. **Notes + test ground.** `NOTES_footprints.md`; the level cut-out helper; `set_surface`. Scene shows
   the cut-out under the hero.
1. **Contact.** Camera-following contact texture, print mode, sprite feet, sub-steps, airborne flag.
   Scene `prints_contact`: hero standing → two sole shapes; leap slam jump → nothing along the arc;
   stone patch → nothing; knockback slide → one unbroken groove.
2. **Draw (overlay) + materials.** Scene `prints_draw`: a known stamp → darker inside, lighter rim on
   snow; stone and an unprinted frame pixel-identical to the ground without prints.
3. **Method A.** Scenes `prints_walk` (hero 600 px on snow → separate prints, spacing = stride within
   tolerance; a sprite monster the same) and `prints_fill` (forced snow, `Weather.force_weather` → gone
   within fill tolerance; clear and wind below threshold → unchanged after 60 s; needs a wind pin like
   the clock pin).
4. **Method B.** Same scenes, plus `prints_slope` (with the height map: material ends lower downhill)
   and a packing check (one path walked 5 times → darker than walked once).
5. **Impacts.** Scene: crater deepest at the centre, ellipse ratio sin 45°, radius = blast radius.
6. **Cost.** Hero + mesh boss + 40 sprite monsters walking on snow, 600 frames: off / A / B, mean and
   p95 ms per frame.
7. **Look.** Scene `prints_look`: the same walk on the cut-out, keys switch method and draw live,
   screenshots saved. Douglas picks; what's dropped goes to Tried and dropped with why.

Then Douglas looks in a real level (Frostreach), when he asks.

## Later (the drawer; ask before any)
- Armour and boots: worn pieces print through `PlayerMesh.draw` already in print mode; check how they
  look and whether boots need their own sole shape.
- Puffs: snow powder and sand dust at fresh prints, through the smoke sim's splats
  (`gpu_fluid_smoke.py` `queue_splat`); needs a colour per puff.
- Grass flattened by the same contact or model map (the instanced grass shader reads it).
- Feet sink into deep snow (draw offset only).
- More printers: dragged weapons, the dead lying in snow (anything drawn in print mode prints).
- Height maps for the other chunks (the "multi-rect bind" in `HEIGHTMAP_WORKFLOW.md`).
- Gameplay: deep snow slows; tracks show where enemies went.

## Known limits
- The ground is flat painted art: depth is light (or parallax), not geometry.
- Hero clips today: idle, move, attack. Rolls and knockdowns print by themselves once those clips exist
  (rigging library, `feat/anim-suite`).
- Prints vanish about 2 screens away (camera map). Candidate D keeps them.
- CPU and server backends: no prints. Multiplayer: each client prints what it draws.
- Point lights don't shade the dents by direction; only the mesh light does.
