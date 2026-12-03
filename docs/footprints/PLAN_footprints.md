# Plan: footprints (prints in snow, sand, mud)

Branch `feat/footprints` (`..\Pixel-Realm-footprints`), from `031f765a` (main). One commit per step.
Notes: `docs/footprints/NOTES_footprints.md` (Method, Known errors, Log, Tried and dropped), from step 0.
Not tried before: nothing on footprints in `docs/` or `.cursor/plans` (checked 2026-12-02).
`docs/TRIED.md` does not exist yet.
Status: rev 3, 2026-12-02. Folds in four reviews (two on rev 1, two on rev 2) and Douglas's answers.
Order changed so something shows on screen from step 1.

## Goal
Every body leaves marks in soft ground, in the shape of what touched it: boots when walking, a groove
when sliding or rolling, a body print when knocked down, a crater from a meteor. Marks are lit like real
dents, sit on the terrain's slopes, and change with the weather. Looks only: no gameplay change, nothing
sent over the network. GPU backend only.

## Kept open on purpose
We will try more than one method. The plan fixes only what every method needs; the methods plug in
behind one switch and are judged in the same scenes with the same numbers.

Three layers, each swappable:
1. **Contact** (fixed): what touches the ground this frame, as a texture.
2. **Ground model** (`method`): how the ground remembers and changes. A and B get built; others are
   candidates.
3. **Draw** (`draw`): how the result shows on the painted ground.

Every number lives in `Code/config/footprints.json`, so trying a value needs no code change. Each method
tried gets a line in the notes (result, numbers, why kept or dropped).

## 1. Contact (fixed)
One **contact texture**, R16F, one channel. It is camera-local: its origin is the view's top-left minus
`view_margin_px`, snapped to `texel_px`. It is cleared every frame, so it needs no wrapping; the model
pass converts to the model map's coordinates. Each pixel says how close a body is to the ground,
0..1. Written by:
- **Mesh bodies.** A separate print pass runs once per frame **before** the ground draw
  (`YsortCameraGroup.py` ~363). It loops over the mesh sprites in view + margin and reuses
  `_mesh_feet_screen`, `get_facing_deg` and `mesh_height_px`. It respects `fogged` and does not write
  `_mesh_drew`. The draws themselves stay in the y-sorted loop after the ground (`:488-520`, `:743-765`).
  - `begin_print()` flushes the sprite batch first, then binds the contact framebuffer.
    `draw_mesh_boss` flushes after binding (`render_backend.py:1263`, `:1314`), so queued sprites
    would otherwise land in the contact map.
  - Print mode uses **its own shader programs**, one skinned and one packed. They are not a flag on
    the colour programs: those build screen position from `u_screen_size` = window (`:1282`, `:1317`).
    - position: map pixel = (feet − contact origin) / `texel_px` + (x, −y·sin 45°) · scale / `texel_px`.
      "Elevation 90" would make prints 1.41× too long, because world y = ground y × sin 45°.
    - `u_screen_size` = contact size. z is dropped from position and passed out as h.
    - fragment: closeness = clamp(1 − h / press height, 0, 1)^`press_curve`; discard above press height.
  - State: depth test off, no scissor depth clear (the packed path clears unconditionally, `:1296`;
    skip it), viewport = contact size, `glBlendEquation(GL_MAX)` (new in this code). Afterwards
    restore `GL_FUNC_ADD`, the default blend func, the window viewport and the default framebuffer.
  - Packed path (only the demon packs): it shares one VBO **and** one EBO across packs (`:1105-1106`,
    `:1124-1127`). Before it prints it needs per-pack VAO/VBO/EBO, like the skinned path
    (`:1182-1203`). Hero first (skinned); bosses come later.
  - Worn pieces print because the pass goes through the same piece list as `PlayerMesh.draw`. Checking
    how armour looks is in Later.
- **Sprite bodies** (no mesh): a foot shape at the feet every `sprite.stride`, alternating left and
  right, turned to the walking direction, squashed by sin 45°. Shape comes from `monster_data` `foot`:
  boot, paw, hoof, claw or none (default boot; flyers none).
- **Impacts:** meteor (`impact_radius`, `meteor_strike.py:299`) and leap slam (`radius`,
  `abilities/leap_slam.py:302-304`, stamped once next to `blast` at `:314-315`). A crater is a ground
  disc, so an ellipse on screen (height × sin 45°).
- **Fast moves:** sub-steps only when the feet moved more than `substep_above_px` in a frame, which is
  above walking and running speed (walking is about 5 px a frame). Use at most `max_substeps`. Above
  `teleport_px` there are no sub-steps (teleports, F5, scene moves).

Rules:
- **Airborne bodies don't print.** A generic `airborne` flag on the body: leap slam sets it while its
  runtime phase is `"airborne"` (`leap_slam.py:198-200`) and clears it on landing. Flyers have it always.
- Print only on material that takes prints, and only for bodies in view + margin.
- Method A may skip a body whose feet, facing and frame are unchanged. B may not: contact is cleared
  every frame, so B needs it every frame.
- **Terrain height:** h = part height − (terrain under that pixel − terrain under the feet) ×
  `height_px_per_step`. Ground without a height map counts as flat. Wired in when the height map is
  found (see Height).

## 2. Ground model (swappable: `method`)
A model map follows the camera: `map_texels` × `texel_px` world px. It is addressed by world pixel
modulo map size (REPEAT, NEAREST / texelFetch), and rows and columns that scroll in are cleared (both
textures of a ping-pong pair). Model passes run with blending off and only over the view + margin
(scissor). With no float render targets, footprints switch off; they do not fall back to 8-bit.

- **A: dent map.** R32F.
  - First version: stored = max(old, contact × material thickness), no fill.
  - Fill-in then adds **one clock per material** (snow by snowfall, sand by wind, mud and stone none).
    stored = depth + clock[material at that pixel]. The draw shows max(0, stored − clock[material]).
    R32F keeps the precision for hours; 16F lost it within about 17 to 34 minutes of snow (review).
  - Rim comes from a blur of the depth in the draw.
- **B: layer sim.** RGBA16F ping-pong pair, like `gpu_fluid_smoke.py`, but without its blending
  (`:828`), CLAMP or LINEAR (`:558-561`) and RGBA8 fallback (`:590-593`). dt is clamped to `dt_clamp`.
  - The layer is stored **relative to rest** (0 = untouched). Snowfall raises only what is below rest,
    so it fills dents and never builds up. The layer is clamped to [−thickness, `max_pile_px`].
  - Materials with thickness 0 (stone) are masked out of every pass.
  - Heights are in true px. A neighbour in x is `texel_px` away; in y it is `texel_px` / sin 45° away.
  - First version, press and settle only:
    1. Press: where contact > 0, lower the layer toward −thickness × contact. `push_out` of what was
       removed spreads to the nearest uncontacted ring, over `push_out_passes` dilation passes with
       symmetric flows; 1 − `push_out` is compaction.
    2. Settle: on the layer's own deviation from rest. Material moves where its slope is steeper than
       `repose_deg`, by `settle_rate` (the fraction of the excess moved per second). Terrain only biases
       the direction, so an untouched slope stays still.
  - After the A/B look: weather (snowfall fills, wind drifts sand above `windy_above`, rain per
    material) and packing (contact adds `pack_gain` up to `pack_cap`; packed ground draws darker and
    settles × `pack_settle_factor`).
- **Candidates, not built unless A and B fall short:**
  - C: grain particles.
  - D: maps over the whole level, so prints stay when you come back. Up to ~144 MB on a big level, plus
    seams and freeing.
  - E: puffs only, no ground change.

## 3. Draw (swappable: `draw`)
- **overlay** (first): one quad over the view, right after the ground chunk blit
  (`YsortCameraGroup.py:374`) and before the debug `height_overlay` (`:376-386`). Grass, interiors,
  floor patches, roofs and the light multiply all draw over it.
  - Blend: `glBlendFuncSeparate(GL_DST_COLOR, GL_SRC_COLOR, GL_ZERO, GL_ONE)`, then restore the default
    (`render_backend.py:236`).
  - The shader outputs exactly 0.5 where there is no print, so 2 · 0.5 · ground = ground, unchanged.
  - Limit: it can at most double the ground's brightness.
- **ground_shader** and **parallax** (the painted ground's pixels shift by depth): candidates.
- **Shading:** only the print's change is shaded: light(terrain + print) relative to light(terrain).
  Unprinted terrain is never shaded, which keeps "unchanged" true and hides the 8-bit height map's
  terraces. The slope is sampled over `terrain_shade_step_px` (cf. `GRADIENT_STEP_PX` 12,
  `terrain_height.py:17`).
  - Light: `light_dir` (−0.4, −0.5, 0.75) (`mesh_boss.py:482`, `player_mesh.py:140`) is in model
    space with +y up-screen. In world px it is (−0.4, +0.5, 0.75). A world-y slope × sin 45° is the
    true ground slope.
  - Each material has shadow, rim and packed tints. Ice draws `look: scuff` (whitened scratches, no dent).

## Where things live
- `Code/footprints.py`: which bodies print, airborne and material checks, sprite stride, sub-steps,
  impacts, method and draw choice, weather inputs. No GL.
- `Code/render_backend.py` (GPUBackend): contact and model textures, print programs, model passes,
  draw modes, readback. `CPUBackend` and `StubBackend` (`:1356`, the server's) get no-ops.
- `Code/config/footprints.json`: all numbers below.
- Material for tests: `footprints.set_surface(rect, material)`, uploaded as a camera-local material
  texture. For levels (after the look): `surface.json` next to `map.tmx`, `{"default": "snow", "mask":
  "surface_mask.png"}`. No file = no prints. The mask is optional: white snow, yellow sand, brown mud,
  cyan ice, black none, `mask_px` world px per pixel, colour within `mask_tol`.
- **Height:** `terrain_height.ChunkHeightmap` is CPU numpy, with None for void (`:85`, `:100-108`).
  - The GPU needs it as a texture plus a void mask.
  - In the arena, the cut-out is not at the level's (0, 3065) origin, so build a separate
    `ChunkHeightmap` with a translated rect. Don't touch `layout_manager.heightmap`.
  - The game hook is `Level4_tmxdev._bind_layout_heightmap` (`:554-581`).
  - **sunspine `chunk_00_01/heightmap.png` is not on this machine** (checked the main folder and every
    `Pixel-Realm-*` worktree). Every height step waits for it.
- Reset on each layout load and F5 (`tmx_layout_manager.py:2191-2192`): clear the maps, reload surface
  and height. Comes after the look.

## Test ground and scenes
- Scenes run windowed (GPU) and are named with `--scenario`. They stay out of the full run, like
  `water_hole`, via `EXTRA_SCENARIOS`. The driver counts any status that isn't "fail" as passed
  (`test_suite_driver.py:834`), so missing art or no GPU **fails, with the reason**; there is no skip.
- **Level cut-out helper** (`setup` and `teardown` belong to it):
  - Source: sunspine `chunk_00_01` `source.png` in `levels/Frostreach/sunspine_7x6_play/export/sam3_chunks/`.
    It is gitignored (`.gitignore:52`), so the worktree gets it as a hard link, per
    `docs/WORKTREES.md` step 2.
  - `cut_rect` covers the arena and stays under 4 Mpx, because `_release_composited_ground_images`
    swaps bigger images for 1×1 (`YsortCameraGroup.py:300-313`). It is re-cut at every setup.
  - Setup: call `invalidate_texture` on the old chunks (the texture cache is keyed by `id(surface)`),
    empty `ground_sprites`, set `ground_chunks = {}`, add the cut as ground sprites, rebuild the ground.
  - Teardown: the same in reverse, so later scenes get the bare arena again. `create_ground_surface`
    returns early when there are no sprites (`:316-317`) and would otherwise leave the chunks.
  - Then `set_surface`: snow, with a stone strip.
- **Pixel checks** use a capture hook right after the overlay draw, with the overlay on and off on
  consecutive frames. The final screen carries shadows, lights, weather and test text, and the driver
  ticks before `custom_draw` (`Level4_tmxdev.py:2383` vs `:2439`).
- **Weather** only runs in the arena on a daytime layout: a scene sets `HOUR`
  (`Level4_tmxdev.py:2424-2427`). There is no wind pin yet, only the `DEBUG_PIN_WIND` constant
  (`:2428-2430`); the fill scene adds a pin like the clock pin.
- **Cost** uses GL timer queries (`GL_TIME_ELAPSED`) on the print, model and draw passes. Frames are
  capped at 30 FPS (`Settings.py:14`), so frame time can't show +0.5 ms.

## Steps (one commit each)
0. **Notes + test ground.** `NOTES_footprints.md`, the cut-out helper and `set_surface`.
   Scene `prints_ground`: the cut-out under the hero, and the bare arena again after teardown
   (ground chunk count 0).
1. **Contact, hero only, shown raw.** Contact texture, print programs (skinned), the pre-ground pass, a
   debug key that draws the contact texture on screen. Scene `prints_contact`: hero standing → two
   blobs, each over `tests.sole_min_texels`; hero walking → the blobs move with the feet; nothing on
   the stone strip.
2. **First visible prints: A without fill + overlay.** Model map, max store, overlay draw with
   material tints, capture hook. Scene `prints_walk`: hero walks `tests.walk_px` on snow →
   - separate prints, spacing = the walk clip's travel per stride (`player_mesh.py:74-75`) within
     `tests.spacing_tol`;
   - darker inside and a lighter rim;
   - pixels with no print and the stone strip identical between overlay off and on;
   - the hero walks across the stone edge → nothing on stone.
3. **Sub-steps, airborne, sprites.** Scene `prints_moves`:
   - knockback slide → one groove, no gap over `tests.groove_gap_texels`;
   - a real leap slam (launch and tick) → nothing along the arc beyond `tests.leap_exclusion_px` of
     take-off and landing;
   - a sprite monster walks → alternating prints at `sprite.stride`;
   - teleport → no groove.
4. **A fill-in.** Per-material clocks. Scene `prints_fill`: forced snow + `HOUR` →
   - a print made (depth over `tests.none_below`), then gone below `tests.gone_below` within
     `tests.fill_tol` of the expected time;
   - the clock delta over `tests.fill_check_s` matches the rate (no 60 s wait).
5. **B: press + settle.** Same `prints_walk`, plus: a print in sand loses its sharp walls over
   `tests.settle_s`; a print in snow keeps them.
6. **Cost.** Timer queries: hero + `tests.cost_monsters` sprite monsters walking on snow, over
   `tests.cost_frames` frames. Prints off / A / B, mean and p95 ms per pass. Budget `budget_ms`.
7. **Look.** Scene `prints_look`: the same walk on the cut-out, with keys to switch method and draw
   live and screenshots saved. Douglas picks; what's dropped goes to Tried and dropped, with why.

**Addendum 2026-12-03** (Douglas: ground types from SAM, jump landing mark, sand thrown up). Numbers
marked *proposed* need his OK before they go into `footprints.json`.

- **Ground types per level from SAM.** Kinds of one ground are materials in `footprints.json`
  (`deep_sand` 16 px, `sand` 10, `hard_sand` 3, `stone` 0: done, scene `prints_materials`). The shader
  takes 7 materials (arrays of 8, index 0 = none); today 7 are used, so a new kind replaces one or the
  arrays grow.
  - Source: a SAM ground run per chunk, same output as `export/sam3_obstacle/<chunk>/polygons.json`
    (`class`, `prompt`, `confidence`, `points`, chunk px; tools in
    `tools/painted_map_pipeline/collision/sam3/`). Prompts for ground (e.g. dune, packed sand,
    riverbed) are Douglas's call; none exist yet (the sand level has obstacle polygons only).
  - The level's `surface.json` maps class → material; obstacle classes (boulder, block, pillar) → stone
    for free. Polygons are drawn into the material map at `mask_px`; `set_surface` rects stay as
    overrides. This replaces "masks" in the backlog below.
  - Not in this: getting stuck in deep snow (a movement mechanic; it can read the same map later).
- **Jump landing = leap slam impact.** The player's jump is leap slam (`player_controller.py:43`,
  phase `airborne`). Its landing (`_resolve_landing_aoe`, `leap_slam.py:296`) has a blast radius 40–120
  px by charge (`:302-304`). Moved up: right after step 3, which adds the `airborne` flag it needs.
  - Crater: a ground disc (ellipse on screen) stamped into the model at the landing feet, radius =
    blast radius × `crater.radius_frac` (*proposed* 0.4), depth = material thickness × charge,
    `crater.profile` cosine. The feet print inside it as usual (contact).
  - Raised ring: height = thickness × `crater.ring_height_frac` (*proposed* 0.3), from the rim out to
    rim × (1 + `crater.ring_width_frac`) (*proposed* 0.5). The model write blends with `GL_MAX`
    (`render_backend.py:1618`), which can't say "only where there is no print", so the ring goes in a
    second channel: model R32F → RG32F (R depth, G ring, both max store; 2048² = 32 MB, was 16). Ground
    height = −G where R is 0, else R: a print in the ring still cuts it. The overlay keeps pixels with
    G > 0 (today it discards depth ≤ 0 with no ring) and lights them as a bump. B (step 5) later does
    real push-out; this ring is A's stand-in.
  - Only on materials that take prints; scales with `thickness_px`, so deep sand gets a bigger mark.
  - Meteor (`meteor_strike.py:299`) uses the same stamp.
- **Sand in the air (puff).** At the landing, `gpu_fluid_smoke.queue_splat(world_pos, amount,
  radius_px, rise)` (`gpu_fluid_smoke.py:425`), next to the existing `leap_impact` particles
  (`Settings.py:228`). The dye is RGB but every splat is grey today (`:700`): add a colour argument,
  colour per material (`materials.*.puff`, *proposed* sand (0.85, 0.75, 0.55), snow (0.95, 0.97, 1.0)).
  `amount` and `radius_px` scale with charge (*proposed* amount 1.0 × charge, radius = crater radius).
  The sim is made by the level (`Level4_tmxdev.py:485`, `level.fluid_smoke`); meteor already splats
  (`meteor_strike.py:534`). Check it is made in the test arena too.
- **Scene `prints_land`:** the hero leaps on sand, deep sand and stone →
  - a crater at the landing deeper than any footprint, none on stone;
  - nothing along the arc beyond `tests.leap_exclusion_foot_lengths` of take-off and landing (step 3's
    check; the plan elsewhere says `leap_exclusion_px`, the JSON key is `leap_exclusion_foot_lengths`);
  - ring pixels brighter than before, crater pixels darker; unprinted pixels identical;
  - a puff splat queued with the material's colour (none on stone).

**Order now:** finish step 2 (the swing foot's small dots: real, keep; test counts one print per
stride) → step 3 → landing (crater, ring, puff, `prints_land`) → steps 4–7 → the rest below.

**After the pick** (in this order, unless Douglas says otherwise):
- B weather + packing.
- Mesh bosses (per-pack buffers).
- Impacts (leap slam and meteor moved up into the landing step above; other impacts here).
- Height map, once the file is found: GPU texture, translated rect, contact h, shading.
- `surface.json` from SAM ground polygons (addendum) and the layout reset.
- Ice scuff.
- Then Douglas looks in a real level (Frostreach), when he asks.

## Settings (`footprints.json`; starting guesses, Douglas approves; change without code)
| name | start | what it changes |
|---|---|---|
| `method` | `"A"` | ground model: A dent map, B layer sim |
| `draw` | `"overlay"` | overlay, ground_shader, parallax |
| `texel_px` | 1 (was 2; 2026-12-03, prints too small to see) | world px per map pixel. Lower = sharper soles, more cost |
| `map_texels` | 2048 | model map side; × `texel_px` = 2048 world px around the camera |
| `view_margin_px` | 300 | contact texture and passes reach this far past the view |
| `press_height_frac` | 0.05 | how close to the ground counts as touching, × body height |
| `press_curve` | 2 | falloff above the ground; higher = cleaner soles, less swing smear |
| `substep_above_px` | 12 | feet move per frame above this gets sub-steps (walking ~5) |
| `max_substeps` | 16 (was 6; 2026-12-03, his OK) | cap per body per frame |
| `substep_spacing_px` | 4 (2026-12-03, his OK) | one sub-step every this many px: under a sole's width (~6 px), so a slide is one groove |
| `teleport_px` | 200 | feet move per frame above this = jump cut, no sub-steps |
| `height_px_per_step` | 0.5 | world px per height-map step (0..255); not defined anywhere today |
| `terrain_shade_step_px` | 12 | slope sample distance for shading |
| `relief_gain` | 2.0 (was 1.0; 2026-12-03) | how strongly slope turns into light and shadow |
| `rim_blur_px` | 6 | A: rim width (ring radius the draw averages depth over) |
| `materials.*.rim_amount` | snow 0.5, sand 0.3, mud 0.2 (rev 1's values, dropped in rev 2, back 2026-12-02) | A: rim strength, × (ring average − depth) / thickness |
| `materials.snow` | thickness 10 px, repose 60°, settle 0.05/s, push_out 0.5, rim_amount 0.5, pack_gain 1.0, shadow (0.72, 0.80, 0.95), rim (1.06, 1.06, 1.08), packed (0.85, 0.90, 1.00) | |
| `materials.sand` | thickness 10 px (was 6; 2026-12-03), repose 34°, settle 0.5/s, push_out 0.9, rim_amount 0.3, pack_gain 0.3, shadow (0.80, 0.70, 0.58), rim (1.04, 1.02, 0.98), packed (0.86, 0.79, 0.69) | |
| `materials.deep_sand` / `hard_sand` | as sand, thickness 16 / 3 px (2026-12-03, his ask: show depth per ground) | test strips in `prints_materials` |
| `materials.mud` | thickness 6 px, repose 20°, settle 0.02/s, push_out 0.7, rim_amount 0.2, pack_gain 0.5, shadow (0.60, 0.50, 0.42), rim (1.0, 1.0, 1.0), packed (0.70, 0.62, 0.55) | |
| `materials.ice` | look scuff, scuff 0.4, tint (1.25, 1.25, 1.30) | white scratches only |
| `materials.stone` | thickness 0 | nothing |
| `max_pile_px` | 4 | B: highest a rim can stand above rest |
| `push_out_passes` | 3 | B: dilation passes that carry pushed material to the rim |
| `pack_cap`, `pack_settle_factor` | 1.0, 0.5 | B: packing limit; packed ground settles this much slower |
| `dt_clamp` | 0.05 s | B: longest step per frame (as the smoke sim) |
| `weather.snowfall_px_per_s` | 0.25 × weather intensity (1 or 2) | snow fill rate (A clock, B fill) |
| `weather.windy_above` | 1.5 | `wind_intensity` above this moves sand (base 0.6–1.8; storms reach ~6.8, `Weather.py:141`) |
| `weather.sand_drift_px_per_s` | 0.1 × (wind − windy_above) | sand fill / drift rate |
| `weather.rain_pack_per_s` | 0 | rain packs sand and mud; off at first |
| `sprite.stride` | 0.6 × hitbox width | sprite step length (the hero uses its clip) |
| `sprite.foot_len`, `foot_wid` | 0.25, 0.12 × hitbox width | boot size; paw ×0.8, hoof ×0.6, claw ×0.9 of it |
| `sprite.side_offset` | 0.15 × hitbox width | left/right foot apart |
| `sprite.min_speed_px_s` | 20 | slower leaves no new step |
| `sprite.depth` | 1.0 | stamp closeness |
| `crater.depth` | material thickness × strength (leap: charge; meteor: 1) | crater centre depth |
| `crater.profile` | cosine, 1 at centre → 0 at the crater radius | crater shape |
| `crater.radius_frac` | 0.4 (2026-12-03, his OK) | crater radius = blast radius × this |
| `crater.ring_height_frac` | 0.3 (2026-12-03, his OK) | raised ring height = thickness × this |
| `crater.ring_width_frac` | 0.5 (2026-12-03, his OK) | ring from the crater rim out to radius × (1 + this) |
| `mask_px`, `mask_tol` | 8, 24 (RGB distance) | surface mask resolution and colour match |
| `cut_rect` | arena size, ≤ 4 Mpx, centred in `chunk_00_01` | test ground cut-out |
| `tests.walk_px` | 600, starting 300 px left of centre, walking right | |
| `tests.sole_min_texels` | 4 (was 20; the 88 px hero's soles measure 9-10 texels) | "a sole" in contact |
| `tests.stand_read_s`, `walk_read_every_s` | 1.2 s, 0.25 s | contact scene: when to read standing, how often while walking |
| `tests.walk_stop_dx` | 420 | contact scene: walk right until this far from the start (past the stone strip) |
| `tests.follow_tol_px` | 40 | contact centre within this of the feet; strip edges skipped by this |
| `tests.capture_after_s` | 0.5 | walk scene: wait after stopping before the before/after screen capture |
| `tests.spacing_tol` | ±20% | print spacing vs stride |
| `tests.groove_gap_texels` | 1 | largest gap allowed in a slide groove |
| `tests.leap_exclusion_px` | 1 × foot length | around take-off and landing |
| `tests.fill_tol`, `fill_check_s` | ±10%, 5 s | fill time, clock-rate check |
| `tests.settle_s` | 10 | B settle check time |
| `tests.gone_below`, `none_below` | 0.05 of start depth, 0.02 | "filled", "no print" |
| `tests.wind_pin` | 3.0 | wind pin in the fill scene |
| `tests.cost_monsters`, `cost_frames` | 40, 600 | cost scene |
| `budget_ms` | +0.5 mean (GPU passes) | cost limit; p95 reported |

## Later (the drawer; ask before any)
- Armour and boots: check how worn pieces print, and whether boots need their own sole.
- Puffs at every fresh footprint (the landing puff moved up into the addendum; this reuses its colour
  argument).
- Grass flattened by the same contact or model map (the instanced grass shader reads it).
- Feet sink into deep snow (draw offset only).
- More things that print: dragged weapons, the dead lying in snow.
- Height maps for the other chunks (the "multi-rect bind" in `HEIGHTMAP_WORKFLOW.md`).
- Gameplay: deep snow slows; tracks show where enemies went.

## Known limits
- The ground is flat painted art: depth is light (or parallax), not geometry.
- Hero clips today: idle, move, attack. Rolls and knockdowns print by themselves once those clips exist
  (rigging library, `feat/anim-suite`).
- Prints vanish about 2 screens away (the camera map). Candidate D keeps them.
- CPU and server backends: no prints. Multiplayer: each client prints what it draws.
- Point lights don't shade the dents by direction; only the mesh light does.

**Deep snow** (sink, slower, landing burial, spray): [PLAN_deep_snow.md](PLAN_deep_snow.md).
