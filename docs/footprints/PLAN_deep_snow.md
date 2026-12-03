# Plan: deep snow (sink, slow, landing burial, spray)

Rev 1, 2026-12-03. Builds on [PLAN_footprints.md](PLAN_footprints.md) (prints, craters, test ground,
scenes). Numbers marked *proposed* need Douglas's OK before they go into `footprints.json`.

## Goal
In deep snow the hero sinks in (shins hidden), walks slower, and a big landing buries him to the waist,
throws snow up, and he works his way out of the crater. Snow: a little of the same. Sand: very mild. Ice:
none (scuffs and slipping are later, not here).

## What exists (reused, not rebuilt)
- Prints and craters on the GPU, material map from `set_surface` rects (`footprints.py`).
- Leap slam landing → `footprints.impact` → crater + raised ring (`prints_land` PASS).
- `Entity.airborne` (leap in flight). `Entity.move(speed, ...)` (`Entity.py:322`) is where every body moves.
- Mesh hero drawn by `PlayerMesh.draw` → `backend.draw_mesh_boss` (skinned shader).

## 1. Snow test ground and ground classes
- Source: `levels/Frostreach/bitter_floe_7x6_play/background.png` (22500 × 12300). Cut 1350 × 1350 around
  (15400, 5580): ice floes (flat white tops), rough snow edges, blue ice sea between them.
  `test_ground` gets a second entry `snow` beside the sand one; scenes pick by name.
- Classes, per `mask_px` cell (8 px), from the cut's own pixels, no SAM (SAM is the later level path):
  - **ice**: blue − red > `classes.ice_blue` (*proposed* 60) and luminance < `classes.ice_lum_below` (170);
  - **deep snow**: luminance > `classes.deep_lum` (205) and luminance std in the cell < `classes.deep_std`
    (14): bright and smooth;
  - **snow**: the rest (rough, shaded, edges).
  - Then a 3 × 3 majority filter (one pass) to remove speckle.
  - First try (2026-12-03, before the filter): deep snow 19 %, snow 40 %, ice 41 %. Floe tops → deep snow,
    floe sides and rough ground → snow, blue → ice. Picture: `docs/footprints/snow_classes.jpg`.
- Code: `footprints.set_surface_mask(world_rect, classes array, names)`: the mask is painted into the
  material map like rects (rects still override). `test_ground.classify_snow(image, cfg)` makes the array.
- Materials: `deep_snow` (*proposed* thickness 24 px), `snow` (10, exists), `ice` (0, exists). That makes 8
  materials, over the shader's 7: the uniform arrays grow from 8 to 16 (index 0 = none). One constant in
  `render_backend.py` (`_PRINT_MAX_MATERIALS`) and the padding in `_material_map`.

## 2. Sinking
- Per material `sink_frac` (*proposed*: deep_snow 0.6, snow 0.2, deep_sand 0.15, sand 0.1, hard_sand 0,
  mud 0.3, ice 0, stone 0). Target sink = thickness × sink_frac (deep snow 14 px: shins on an 88 px hero;
  snow 2 px; sand 1 px).
- The body's sink eases to the target at `sink_rate_px_s` (*proposed* 40) down and up, so stepping off a
  floe onto ice isn't a pop. Kept per body in `footprints` (like `last_feet`). Airborne: no sink.
- Draw: `draw_mesh_boss` gets `sink_px`: the body is drawn `sink_px` lower in model z (screen y + sink ×
  cos elev) and the skinned shader discards fragments below z = 0 (one uniform `u_clip_z`, 0 = off: no
  change for everything else). Worn pieces get the same value through `PlayerMesh.draw`.
- The contact pass ignores sink (prints are the dent; the sink is how the body shows in it).
- Sprite monsters: the bottom `sink_px` of the image is cut off (a subsurface draw) and the sprite moved
  down; after the mesh hero works.

## 3. Slower
- Per material `speed_mul` (*proposed*: deep_snow 0.6, snow 0.9, deep_sand 0.85, sand 0.95, hard_sand 1,
  mud 0.8, ice 1, stone 1).
- One hook: `Entity.move` multiplies `speed` by `footprints.ground_speed(self)` = speed_mul of the
  material under the feet, × the landing factor below. `footprints.enabled` off → 1.0 (no change).
- Hero first; monsters get it for free through `Entity.move` (check: knockback / dash / leap don't go
  through `move`, so they stay unchanged).

## 4. Landing burial and climbing out
- A leap landing (`footprints.impact`) on a material with sink: the body's sink jumps to
  `landing_sink_frac` × body height (*proposed* 0.45: waist) × charge, capped at the crater depth +
  the target sink.
- Then it eases back to the walking sink over `climb_out_s` (*proposed* 1.2 s × charge). While above the
  walking sink, speed × `climb_speed_mul` (*proposed* 0.4).
- Crater: as now (deep snow thickness 24 → crater 24 px deep at full charge, ring 7 px).
- Not in this: a climbing animation (needs a clip); the hero rises with his normal idle / walk.

## 5. Snow spray (own small puff, not the smoke sim)
- On a landing with sink: `spray_count` × charge particles (*proposed* 24) from the crater rim, thrown out
  and up at `spray_speed_px_s` (*proposed* 140), gravity `spray_gravity` (*proposed* 400 px/s²), life
  `spray_life_s` (*proposed* 0.6), fading; colour per material `spray` (*proposed* snow (0.95, 0.97, 1.0),
  sand (0.85, 0.75, 0.55)). Drawn as small soft quads by `footprints` through one backend call after the
  bodies. CPU list (24 particles is nothing); GPU only draws.
- Not the smoke sim (its display has a fixed fire palette, `gpu_fluid_smoke.py:292-341`).

## Test scenes (test suite, snow cut, windowed GPU)
- `snow_classes` (visual + numbers): the cut with the class tint on/off (key T); passes when each class
  covers at least `tests.class_min_share` (*proposed* 5 %) and the filter changed under
  `tests.class_filter_max` (*proposed* 15 %) of cells (a sanity bound, not a quality claim). Douglas
  judges the look.
- `snow_sink` (visual + numbers): the hero stands on deep snow, snow, ice in turn (teleports between).
  Measured: his drawn sink per class = target within 0.5 px after `sink_rate`; legs below the line not
  drawn (screen pixels under his feet band unchanged vs the ground behind him); ice sink 0.
- `snow_walk`: he walks a line crossing deep snow → snow → ice. Speed per class within `spacing_tol` of
  base × speed_mul; print depth per class ordered deep > snow > ice (0); sink eases at the edges (no jump
  over `sink_rate_px_s` × dt).
- `snow_land`: full leap onto a floe (deep snow) and a short one onto ice. Deep snow: crater, sink jumps
  to the landing sink, back to the walking sink within `climb_out_s` ± 0.1 s, slower while climbing,
  spray particles alive then gone after `spray_life_s`. Ice: nothing (no crater, no sink, no spray).
- `snow_look`: the walk and the landing for Douglas to look at, held open; screenshots with
  `PRCH_PRINTS_DUMP`.

## Steps
0. Snow cut + classes + mask in the material map; scene `snow_classes`. Douglas looks.
1. Sink and clip (mesh hero); scene `snow_sink`. Douglas looks.
2. Speed per material; scene `snow_walk`.
3. Landing burial and climb out; scene `snow_land` (without spray).
4. Spray; `snow_land` with spray; `snow_look`.
5. Sprite monsters: sink (image cut) and speed; a raccoon in `snow_walk`.

## Settings (all in `footprints.json`, *proposed*)
| Setting | Value | Note |
|---|---|---|
| `test_ground.snow` | bitter_floe_7x6_play background, centre (15400, 5580), 1350² | |
| `classes.ice_blue` / `ice_lum_below` | 60 / 170 | blue − red; luminance 0-255 |
| `classes.deep_lum` / `deep_std` | 205 / 14 | bright and smooth |
| `classes.filter` | 3 × 3 majority, 1 pass | |
| `materials.deep_snow.thickness_px` | 24 | other fields as snow |
| `materials.*.sink_frac` | deep_snow 0.6, snow 0.2, deep_sand 0.15, sand 0.1, mud 0.3, others 0 | |
| `sink_rate_px_s` | 40 | |
| `materials.*.speed_mul` | deep_snow 0.6, snow 0.9, deep_sand 0.85, sand 0.95, mud 0.8, others 1 | |
| `landing_sink_frac` | 0.45 × charge | of body height |
| `climb_out_s` / `climb_speed_mul` | 1.2 × charge / 0.4 | |
| `spray_count` / `spray_speed_px_s` / `spray_gravity` / `spray_life_s` | 24 / 140 / 400 / 0.6 | |
| `materials.*.spray` | snow (0.95, 0.97, 1.0), sand (0.85, 0.75, 0.55) | |
| `tests.class_min_share` / `class_filter_max` | 0.05 / 0.15 | |

## Open / later
- The blue in the cut looks like open water between floes; here it is "ice". Real water is a later class.
- Slipping on ice, getting stuck, snow puffs on every step, monsters' climb out: later.
- The level path: SAM ground polygons → `surface.json` (PLAN_footprints addendum) replaces the colour
  rule for real levels.

## Tried and dropped
- (none yet)
