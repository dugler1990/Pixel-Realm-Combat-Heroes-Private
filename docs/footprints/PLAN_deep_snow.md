# Plan: deep snow (sink, slow, landing burial, spray)

Rev 2, 2026-12-03. Builds on [PLAN_footprints.md](PLAN_footprints.md) (prints, craters, test ground,
scenes). Numbers marked *proposed* need Douglas's OK before they go into `footprints.json`.
Rev 2 = rev 1 + the review of 2 Sonnet + 1 Opus (xhigh), 2026-12-03 (what changed: end of file).

## Goal
In deep snow the hero sinks in (shins hidden), walks slower, and a big landing buries him to the waist,
throws snow up, and he works his way out of the hole. Snow: a little of the same. Sand: very mild. Ice /
water: none (slipping, blocking: later, not here).

## Decisions (Douglas, 2026-12-03)
- Sub-pixel carry in movement (below, 3): OK for now, **kept open**: he is not certain. It changes how
  every body moves; revisit after `snow_walk`.
- Floe cliff sides: their own class, no prints, no sink.
- The blue between floes: `water`, no prints, no sink. Blocking movement is not this plan's job.
- 2026-12-04: a sprite body's ground point = the centre of `hit_core.foot_shape` (option (c): hitbox +
  `anchor_offset`; `Support.ground_feet`). Who sinks: per monster, `"sinks": True` in `monster_data`;
  for now `warrior_03` only (the beast-headed swordsman). `ice_ghost` does not.

## What exists (reused, not rebuilt)
- Prints and craters on the GPU; material map from `set_surface` rects (`footprints.py`).
- Leap slam landing → `footprints.impact` → crater + raised ring (`prints_land` PASS).
- `Entity.airborne` (leap in flight). Movement: `Entity.move` → target velocity `input × speed`
  (`Entity.py:412`), each frame's step rounded to whole px with no carry (`Entity.py:62-67`, `:439`).
- Slows already go through `conditions.speed_of` (`conditions.py:155`, called at `Player.py:690`).
- Mesh hero: `PlayerMesh.draw` → `draw_mesh_boss` (skinned), or `skin.draw` with no pieces
  (`player_mesh.py:231`). Skinned and packed programs share one fragment shader (`render_backend.py:1326`,
  `:1363`). The shadow is the sprite image (`YsortCameraGroup.py:486-510`). Hits use the posed mesh at
  the feet (`Player.py:297-392`, `body_regions.py:220`).
- Material arrays are hardcoded at 8 (`render_backend.py:466, 560-562, 1685, 1784-1786`,
  `footprints.py:228-229`); 7 materials + none fill them today.

## 1. Snow test ground and ground classes
- **Pre-cut once.** `background.png` is 22500 × 12300 (277 Mpx; one crop took 41 s). A script cuts 1350 ×
  1350 around (15400, 5580) to `levels/Frostreach/bitter_floe_7x6_play/export/footprints_cut/snow_cut.png`
  and writes the class map beside it (`snow_classes.png`, one byte per cell). `test_ground.snow` points at
  the cut; scenes load only that.
- **Classes**, per cell of `classes.cell_px` (*proposed* 4 px; 8 px edges were stairs), from the cut's
  pixels, no SAM (SAM is the later level path):
  - **water**: blue − red > `classes.water_blue`, judged on a 5 × 5-cell smoothed image, then kept as
    connected regions; regions under `classes.min_region_cells` (*proposed* 16) merge into their
    neighbour. Threshold *proposed* 55 (50 / 60 / 70 gave 56 / 41 / 13 % on the raw rule: pick on the
    smoothed image and record the curve in the notes).
  - **cliff**: steep, dark, streaked floe sides: luminance gradient across the cell over
    `classes.cliff_grad` (*proposed*: from the data, step 0) next to water or deep snow.
  - **deep snow**: bright (luminance > `classes.deep_lum`, *proposed* 205) and smooth (std <
    `classes.deep_std`, 14).
  - **snow**: the rest.
  - One 3 × 3 majority pass after. No pass/fail bound on how much it changes (rev 1's 15 % failed on the
    data: it is not a quality measure).
- **Grid:** the cut is laid centred on the hero, and 1350 is not a multiple of the cell, so the class map
  is resampled onto the world grid (mask cells start at multiples of `cell_px` in world px).
- **Code:** `surfaces.set_surface_mask(world_rect, classes, names, cell_px)`. It keeps the array on the
  CPU and `material_at(x, y)` reads it (rects still win over it), so contact, sink and speed see it; the
  GPU material map paints it first, then rects.
- **Materials:** `deep_snow` (*proposed* thickness 24 px), `snow` (10, exists), `cliff` (0), `water` (0).
  Ten materials: one constant `MAX_MATERIALS` = 16 shared by every shader array, every upload and the
  padding in `_material_map` (index 0 = none). A material index past it is an error, not a silent read.

## 2. Sinking
- **Sink is a share of body height**, not of snow thickness: `materials.*.sink_frac` × `skin.height_px`
  (*proposed*: deep_snow 0.25 → 22 px on 88 px: shins; snow 0.06 → 5 px; deep_sand 0.04, sand 0.02,
  mud 0.08, hard_sand / ice / cliff / water / stone 0). Snow and sand at 1-2 px would not show (the
  draw is rounded at 0.5 px), so they are at least a few px or 0.
- **Target over the body, not a point:** the average `sink_frac` of the `mask_px` cells under his posed
  points within the press height of his lowest point (his feet), so a floe edge every ~27 px doesn't bob
  him. From the lowest point, not the ground: the run clip's feet never come within the press height.
- **Ease:** walking changes ease at `sink_rate_px_s` (*proposed* 60). Airborne: sink 0, and the first
  frame down snaps to the target (step 3 replaces that with the landing sink), no frame at full height.
- **State lives on the body** (`body.ground_state`, a `sinking.GroundState`; only `sinking.py` writes it),
  advanced by `sinking.update` right after the body's own update (the camera group's update hook, bodies
  with `sinks = True`), not in the draw pass: bodies off screen sink too, and a CPU backend gets the same
  gameplay. Teleport (> `teleport_px`): snap. Death: clear. Everything else reads it through the
  `sinking` accessors (`sink_px`, `drawn_offset`, `speed_mul`, `climbing`, `mesh_clip`).
- **Draw:** shift the body's origin down by sink × cos(elev) and discard fragments whose height (true px,
  as the print shader computes it) is < sink. Depth and pivot unchanged. Along any view ray the first
  surface hit is the highest, so the cut never shows the inside. A `sink_line_px` (*proposed* 2 px) darker
  band just above the cut so it reads as snow, not a stencil.
  - Set in one place: the camera sets the clip (`backend.set_mesh_clip(*sinking.mesh_clip(body))`) around
    `skin.draw` in `_draw_sorted_sprite`, so both paths of `PlayerMesh.draw` take it (with pieces,
    `draw_mesh_boss`, and without); worn pieces get the same value.
  - The skinned and packed programs share a fragment shader: the new uniform has a default (0 = off)
    and the packed vertex shader passes the same varying, so the packed link doesn't break.
  - The print pass ignores sink (`_print_mesh` returns first).
- **Shadow:** cropped by the sink (the hidden part casts no shadow).
- **Hits follow the drawn body:** one helper, `Support.mesh_feet_world(body)` = ground feet + sink ×
  cos(elev) (`sinking.drawn_offset`), already used by the camera and all hit code (`Support.mesh_ground_feet` = the ground point,
  for prints and ground lookups); outline points under the sink are dropped; sink is part of the
  hit-cache keys (`Player.py:326, 352, 374`). Hidden legs can't be hit.
- **Walking trench (option, try in step 1):** contact from (height − sink) so the shins, which stay under
  the surface while he walks (the swing foot lifts 4-11 px, under 22), cut a trench. Douglas picks after
  seeing it. Built as `sink_trench` (off; R in `snow_sink`): the sink is added to the press height.
- Sprite monsters (step 5, built): a body with a hitbox and an image and no mesh. Height = its figure's
  height on screen (opaque rows of the frame it shows when the ground first acts on it) / cos(elev), so
  `sink_frac` hides the same share of it as of the hero. Ground cells: those under `foot_shape`'s box.
  Drawn `round(sink × cos(elev))` px lower with the rows under its ground point left out
  (`sinking.sprite_cut`; `backend.blit_top` crops the resident texture, no upload); its shadow cropped by
  the same rows; hit there (`CombatUnit.hit_shape` -> `sinking.sunk_shape`: the frame mask's top rows,
  kept per mask and row count). No band above the cut (mesh only). No burial on landing (mesh only).

## 3. Slower
- `materials.*.speed_mul` (*proposed*: deep_snow 0.6, snow 0.9, deep_sand 0.85, sand 0.95, mud 0.8, others
  1). Applied in `conditions.speed_of` (where slows already live), × the climb factor (4.); 1 in the air.
  The mean `speed_mul` over the same foot cells as the sink, kept on the body (`sinking.speed_mul(body)`,
  set in `sinking.update`).
- **Sub-pixel carry (open, see Decisions):** without it the multipliers vanish at walking speed (5 × 0.5 =
  2.5 → 3 px; 1.5, 2.25, 2.375 → 2). Each body carries the leftover fraction to the next frame
  (`Entity.py:62-67`). Measured first in `snow_walk`; if Douglas drops it, the multipliers are chosen so
  the rounded steps still differ.
- Who goes through it: player (`Player.py:690`), monsters (`combat_unit.py:844`), NPCs
  (`NeutralCharacter.py:81`), RTS units (`tribe_member.py:138`). Hero and monsters only at first
  (opt-in attribute); NPCs and RTS later.
- Dash (`dash.py:127`, `entity_speed`) takes the same multiplier; no dash start while climbing out.
  Knockback (`apply_impulse`) and leap air steer stay unslowed: a shove is a shove.

## 4. Landing burial and climbing out
- The burial hook is in `leap_slam` (the landing), not `footprints.impact` (the meteor shares that and
  doesn't bury). `impact` stays the crater.
- Landing sink = max(walking sink, `landing_sink_frac` × body height × charge) (*proposed* 0.45 →
  waist at full charge), set the same frame as the crater. Built per material
  (`materials.deep_snow.landing_sink_frac`; none elsewhere: snow and sand keep their walking sink, his "in
  sand very mild"). `sinking.land(body, charge)`, called after `footprints.impact` in
  `_resolve_landing_aoe`; it returns what the landing needs and `leap_slam` runs the rest
  (`footprints.hole`, `spray.burst`).
- **Hole:** the crater gets a body-sized hole at the feet: radius `hole_radius_frac` × body height
  (*proposed* 0.15 → 13 px), depth = landing sink, so he stands in his own hole and doesn't sink through
  the crater floor. (Crater depth override: a second stamp in the same pass.)
- **Climb out by time only:** from the landing sink back to the walking sink over `climb_out_s`
  (*proposed* 1.2 s × charge), eased; walking `sink_rate` does not apply while climbing. Speed ×
  `climb_speed_mul` (*proposed* 0.4; in deep snow 0.6 × 0.4 = 0.24 of normal while climbing).
- Knockback ends the climb (`cancel_displacement_abilities`); death clears it.
- **Craters on mixed ground:** depth comes from the material at the centre; the per-pixel material only
  says whether the pixel takes a crater (no stepped floor, no holes where a cell is water).
- Not in this: a climbing animation (needs a clip).

## 5. Snow spray (own small puff, not the smoke sim)
- On a burial landing: `spray_count` × charge particles (*proposed* 24) from the crater rim, thrown out and
  up at `spray_speed_px_s` (*proposed* 260: about head height; 140 only reached the knees), gravity
  `spray_gravity` (*proposed* 400 px/s²), life `spray_life_s` (*proposed* 0.6), fading. Colour per
  material `spray` (*proposed* snow (0.95, 0.97, 1.0), sand (0.85, 0.75, 0.55)).
- CPU list on the body's level (24 particles is nothing); drawn as small soft quads **in the y-sort**
  (each with its ground y), so the ones in front of him cover him and the ones behind don't.
- Built (`spray.py`): each grain a sprite in the camera group, sorted by its ground point and drawn at its
  height by its own `draw_sorted` (one hook in `_draw_sorted_sprite`); updated by the group's
  `update(dt=)`. Launch angles spread evenly between `spray_angle_deg` (*proposed* 45-80°, new), dots
  `spray_size_px` (*proposed* 4, new), 16 fade steps.
- Replaces PLAN_footprints addendum's smoke-sim puff (the smoke display has a fixed fire palette,
  `gpu_fluid_smoke.py:292-341`); that plan's `prints_land` puff check is retired.

## Test scenes (test suite, snow cut, windowed GPU)
- **Capture around the bodies:** `footprints.capture_bodies_request` reads the screen just before and just
  after the y-sorted bodies in one frame (shadows are drawn before), so the difference is the bodies. A
  `PRCH_MESH_SKIP_DRAW` frame was tried and dropped (prints change between two frames). The level draws
  before it updates: a scene takes the state it measures against in the tick that asks.
- **Timing by frames,** not wall time (climb, ease).
- `snow_classes` (visual + numbers): cut with the class tint on/off (key T). Numbers: share per class,
  water found as at most `tests.water_regions_max` (*proposed* 6) regions, no class patch under
  `min_region_cells`, the water-threshold curve. Douglas judges the look; no smoothing bound.
- `snow_sink`: he stands on deep snow, snow, water in turn (teleports to the cell deepest inside each
  class, clear of other sprites). Measured from pixels: his top row moved down by sink × cos(elev) ± 1 px
  from the same frame's unsunk outline; his drawn top and bottom rows minus his hit shape's match water's
  within 1 px (hits follow, legs hidden); sink = `sink_frac` × height. Then he walks the deep snow.
- `snow_walk`: he walks deep snow → snow → water. Speed per class from `hitbox.midbottom` over a window
  after the velocity ramp, within `spacing_tol` of base × speed_mul (with carry; without it, records
  what rounding gives). Print depth per class ordered. Sink change per frame ≤ `sink_rate` × frame dt.
- `snow_land`: full leap onto a floe and a short one onto water. Floe: crater + hole, sink = landing sink
  the landing frame, back to walking sink after `climb_out_s` (frame count), speed × climb factor
  meanwhile, spray list alive then empty after `spray_life_s`, spray drawn (final capture). Water:
  nothing.
- `snow_look`: the walk and the landing, held open; screenshots with `PRCH_PRINTS_DUMP`.
- `snow_monsters` (step 5): `warrior_03` (sinks) and `ice_ghost` (does not), one at a time. Standing, AI
  held, on deep snow and water: a bodies capture; top moved down by sink × cos(elev) ± 1 px against the
  frame it shows, nothing drawn under its ground point, drawn rows minus hit shape rows as on water ± 1.
  Then each walks at the hero: px per frame within `spacing_tol` of speed × `speed_mul` (the ghost: × 1).
  The cut's deep snow is 56 px across, too narrow to walk: for the walks the whole cut is laid as the class.

## Steps
0. Pre-cut + classes (water, cliff, deep snow, snow) + CPU mask lookup + `MAX_MATERIALS` 16; scene
   `snow_classes`. Douglas looks.
1. Sink on the body, clip + line, both draw paths, shadow crop, hits follow; final capture; scene
   `snow_sink`. Trench option shown. Douglas looks. **Built 2026-12-03, PASS** (NOTES_footprints.md).
2. Speed in `speed_of` (+ dash); sub-pixel carry measured with and without; scene `snow_walk`. Douglas
   decides the carry. **Built 2026-12-03, PASS.** Carry: `Settings.SUBPIXEL_CARRY` (on). Without it his
   normal walk is 2.0 px/frame, not 2.5 (the velocity approaches 2.5 from below and rounds down), and snow
   walks like normal ground; with it 2.5 (25 % faster than the game now).
3. Burial in `leap_slam`, hole, climb out, crater depth from the centre; scene `snow_land` (no spray).
   **Built 2026-12-03, PASS.**
4. Spray in the y-sort; `snow_land` with spray; `snow_look`. **Built 2026-12-03, PASS** (`snow_look`: the
   `snow_land` window held open is the look; screenshot with `PRCH_PRINTS_DUMP`).
5. Sprite monsters: sink (image cut) and speed. [PLAN_refactor_ground.md](PLAN_refactor_ground.md) (no
   behaviour change) came first: **done 2026-12-03**. **Built 2026-12-04, PASS**, scene `snow_monsters`
   (its own scene, not a raccoon in `snow_walk`: that scene is at its time limit, and Douglas named the
   warrior and the ghost).

## Settings (all in `footprints.json`, *proposed*)
| Setting | Value | Note |
|---|---|---|
| `test_ground.snow` | pre-cut of bitter_floe_7x6_play, centre (15400, 5580), 1350² | |
| `classes.cell_px` | 4 | |
| `classes.water_blue` / `water_lum` | 55 / 120 (luminance below), on a 5 × 5-cell smoothed image | at 170 the floe cliff faces came out water; smoothed curve 50/55/60/70 → 56/50/38/11 % (lum < 170) |
| `classes.min_region_cells` | 16 | smaller patches merge |
| `classes.cliff_blue` / `cliff_std` / `cliff_near_cells` | 40 / 18 (3 × 3 smoothed) / 8 | bluish, textured, within 8 cells of water and of land (step 0 data) |
| `mask_px` | 4 (was 8) | the GPU material map matches the class cells |
| `classes.deep_lum` / `deep_std` | 205 / 14 | |
| `materials.deep_snow.thickness_px` | 24 | other fields as snow |
| `materials.cliff`, `materials.water` | thickness 0 | |
| `materials.*.sink_frac` (× body height) | deep_snow 0.25, snow 0.06, deep_sand 0.04, sand 0.02, mud 0.08, others 0 | |
| `sink_rate_px_s` | 60 | walking changes only |
| `sink_line_px` | 2 | darker band above the cut, in the material's `shadow` tint |
| `sink_trench` | false | option: sunk shins print a trench |
| `materials.*.speed_mul` | deep_snow 0.6, snow 0.9, deep_sand 0.85, sand 0.95, mud 0.8, others 1 | |
| `Settings.SUBPIXEL_CARRY` | on | open decision |
| `tests.speed_ramp_within` / `tests.speed_frames` | 0.01 / 40 | snow_walk: speed counted once the velocity is within 1 % of its target, over 40 frames |
| `materials.deep_snow.landing_sink_frac` | 0.45 × charge (min: walking sink) | of body height; only deep snow has one |
| `hole_radius_frac` | 0.15 | of body height |
| `climb_out_s` / `climb_speed_mul` | 1.2 × charge / 0.4 | |
| `spray_count` / `spray_speed_px_s` / `spray_gravity` / `spray_life_s` | 24 / 260 / 400 / 0.6 | |
| `materials.*.spray` | snow (0.95, 0.97, 1.0), sand (0.85, 0.75, 0.55) | |
| `spray_angle_deg` / `spray_size_px` | 45-80 / 4 | new in step 4, not in rev 2 |
| `tests.water_regions_max` | dropped: the cut has 32 water regions after cleaning (channels between floes); the scene reports the count | |
| `MAX_MATERIALS` (code constant) | 16 | |

## Open / later
- Sub-pixel carry: kept open (Decisions).
- Water blocks movement; slipping on ice; getting stuck; puffs on every step; monsters climbing out.
- Sprite bodies: a band above the cut; the sunk shins cutting a trench (`sink_trench` is mesh only); the
  baked pale ground disc under the warrior sprites is part of the figure (it is what gets cut first);
  online: `EnemyPuppet` takes `sinks` from `monster_data` too, and the server has no ground, so client
  and server hit shapes differ once a real level has surfaces.
- Real levels: SAM ground polygons → `surface.json` (PLAN_footprints addendum) replaces the colour rule.

## Rev 2 changes (review 2026-12-03: 2 Sonnet, 1 Opus xhigh)
- Speed: per-frame rounding hides the multipliers → sub-pixel carry (open); hook moved to `speed_of`; dash
  included; hero and monsters only.
- Classes: water leaked into snow (27 %), threshold on a knife edge, cliffs got prints, classes flipped
  every ~27 px → smoothed water regions, cliff class, 4 px cells, sink target over the body; the 15 %
  smoothing bound dropped (failed on the data).
- CPU `material_at` ignored the mask → mask kept on the CPU.
- Draw: both draw paths, shared fragment shader, shadow crop, hits and hit caches follow the sink, a line
  at the cut; rev 1's "lower in model z" replaced by an origin shift + height discard.
- Sink sized by body height (rev 1's thickness × frac hid only ankles); landing sink = max with walking;
  body-sized hole; climb by time only (rev 1 had two rules); crater depth from the centre material.
- State on the body, updated in update, not in the draw pass; burial hook in `leap_slam`, not `impact`.
- Tests: capture after the bodies, frame timing, speed from positions, skip-draw reference frames.
- Spray 140 → 260 px/s; drawn in the y-sort.
- Pre-cut the 277 Mpx image. `_PRINT_MAX_MATERIALS` in rev 1 did not exist: 8 was hardcoded.
- PLAN_footprints addendum's smoke puff and "slow-down: ask first" reconciled here.

## Tried and dropped
- Rev 1 class rule (raw blue − red > 60 at 8 px cells + one majority pass): 27 % of water cells came out
  snow, cliff sides came out snow; replaced in rev 2.
