# Plan: footprints (prints in snow, sand, mud)

Branch `feat/footprints` (`..\Pixel-Realm-footprints`), from `031f765a` (main). One commit per step.
Notes: `docs/footprints/NOTES_footprints.md` (Method, Known errors, Log, Tried and dropped), started at step 1.
Not tried before: nothing on footprints in `docs/TRIED.md`, `docs/`, `.cursor/plans` (checked 2026-12-02).
Status: plan only, waiting for Douglas's check. Nothing built.

## Goal
Every body leaves marks in soft ground, in the shape of what touched it: boots when walking, a groove
when sliding or rolling, a body print when knocked down, a crater from a meteor. Marks are lit like
real dents and fill back in with snowfall or blow flat with wind. GPU backend only. Looks only: no
gameplay change, nothing sent over the network.

## How it works
One **print map**: a texture laid over the world (world px, same as the ground art) that stores how
deep the ground is pressed at each spot.

Written by:
- **Mesh bodies** (hero, mesh bosses): each is drawn a second time into the print map, seen from
  straight below: the same `draw_mesh_boss` draw (skinned and packed-frame paths), camera pointing
  down instead of 45°. Each pixel writes how close that part of the body is to the ground: 0 at
  `press_height_px`, 1 at the ground. Blend = max, so a part that moves while touching leaves a
  groove. Whatever touches prints in its own shape. No animation needs setup.
- **Sprite bodies** (no mesh): a foot shape stamped at the feet every stride, alternating left/right.
- **Impacts** (meteor, leap slam): one crater stamp at the hit.

Read by the **ground draw**. Ground chunks get their own shader (today they go through the plain
sprite shader, texture × tint): print depth × ground material → relief lit from the mesh light direction.
Where nothing is printed the ground draws exactly as before.

Erased by **fill-in**: a slow pass, rate from the weather. It lifts shallow parts first and softens
edges, so prints round off and fill like snow covering them, not a fade.

## Look
1. Real shapes from the mesh, any pose: boot sole, knee, hand, hip, roll groove, slide streak.
2. Lit relief: slope of the print gives the light, from the same direction that lights the meshes
   (`light_dir` (-0.4, -0.5, 0.75), fixed, in `mesh_boss.py` and `player_mesh.py`). Dents are dark on
   the side away from the light, bright on the side facing it.
3. Raised rim: ground pushed up around a print. Computed in the ground shader from a wider blur of
   the depth; no extra stamps.
4. Per material: snow, blue shadow inside and a bright rim; sand, darker damp inside and a soft rim;
   mud, dark and wet; ice, no dent, a white scuff instead (slides scratch the frost).
5. Fill-in follows the weather: falling snow fills prints; wind smooths sand; calm keeps them.

## Where things live
- `Code/footprints.py`: which chunks exist, sprite stride, impact stamps, fill timing. No GL.
- `Code/render_backend.py` (GPUBackend): print chunks (R8 render targets, made on first print),
  stamp draws, the below-view mesh draw, ground shader, fill pass, readback for tests.
  CPUBackend: no-ops, as for instanced grass and lights.
- `Code/config/footprints.json`: every number in the table below and the material table.
- Per level, in the layout folder: `surface.json`, `{"default": "snow", "mask": "surface_mask.png"}`.
  No file = no prints on that level.
- `surface_mask.png` (optional): small image over the level, one colour per material (white snow,
  yellow sand, brown mud, cyan ice, black none). Only for levels that mix ground, e.g. rock in snow.

## Settings (all in `footprints.json`; starting values, Douglas to approve)
| name | start | what it changes |
|---|---|---|
| `texel_px` | 2 | world px per print-map pixel. Lower = sharper boot shapes, more memory |
| `chunk_px` | 4096 | print chunk side in world px, same as `GROUND_CHUNK_SIZE`. 2048² × 1 byte = 4 MB per chunk, made only where something prints |
| `press_height_px` | 8 | how close to the ground (true height) a body part must be to print |
| `depth_px` | 6 | how deep a full print looks (light only; the ground stays flat) |
| `materials.snow` | depth 1.0, rim 0.5, blue shadow | |
| `materials.sand` | depth 0.6, rim 0.3, damp dark | |
| `materials.mud` | depth 0.8, rim 0.2, dark wet | |
| `materials.ice` | scuff 0.4 | white scratch, no dent |
| `materials.stone` | 0 | nothing |
| `fill_s` | snowing 40, windy 90 (sand), calm never | seconds for a full print to fill |
| `fill_tick_s` | 0.25 | how often the fill pass runs; only chunks with prints |
| `sprite_stride` | 0.6 × hitbox width | sprite step length, from its size |
| `sprite_foot` | 0.25 × hitbox width; `monster_data` `foot`: boot, paw, hoof, claw (default boot) | sprite foot shape |
| crater radius | the blast radius the attack already has | |

## Steps
One commit each. Each has a test_suite scene (`Code/test_suite.py`) that reads numbers back from
the print map or the screen. The scene lays its own snow patch in the black arena.
1. **Print map + stamps.** Chunks, `stamp(world_rect, shape, depth)`, max blend, readback.
   Scene `prints_stamp`: 3 known shapes → depth where stamped, 0 elsewhere; no chunk made where
   nothing was stamped.
2. **Ground shader + materials.** `surface.json` and mask loading; ground chunks draw through the
   new shader. Scene `prints_ground`: stamped ring on snow → screen pixels darker inside, rim
   lighter; the stone part and an unprinted frame are pixel-identical to the old ground draw.
3. **Mesh prints.** Below-view draw for the hero mesh and mesh bosses. Scene `prints_walk`: hero
   walks 600 px on snow → separate prints along the path, spacing = stride ± 20%; none on stone.
   Same for a mesh boss.
4. **Sprite prints.** Scene `prints_sprite`: a sprite monster walks → alternating prints at the set
   stride.
5. **Fill-in by weather.** Scene `prints_fill`: snowing → a full print gone in `fill_s` ± 10%;
   calm → unchanged after 60 s.
6. **Impacts.** One call each in `meteor_strike.py` and `abilities/leap_slam.py`. Scene: crater
   deepest at the centre, radius = blast radius.
7. **Cost.** Same scene with prints off and on: hero + 1 mesh boss + 40 sprite monsters walking on
   snow, 600 frames, mean and p95 ms per frame. Budget: +0.5 ms mean. Numbers in the notes.

Then Douglas looks at it in Frostreach (real level run, when he asks).

## Later (ask after seeing steps 1-7)
- Snow and sand puffs kicked up at each new print.
- Grass flattened by the same map (the instanced grass shader reads it).
- Feet sink into deep snow (draw only; the gameplay body stays).
- Gameplay: deep snow slows; tracks show where enemies went.

## Decisions for Douglas
1. Ground material on painted levels: level default + optional mask PNG (recommended) / Tiled
   property per tile (150 px tiles, coarse) / guessed from the ground colour.
2. How long prints last: the whole level visit until weather fills them (recommended) / only near
   the camera (fixed memory, prints vanish when you walk away).
3. Monster feet: 4 shared shapes picked in `monster_data` (recommended) / one generic shape.
4. The settings table: starting values OK?

## Known limits
- The ground is flat painted art: depth is light, not geometry.
- Hero clips today: idle, move, attack. Rolls and knockdowns print by themselves once those clips
  exist (rigging library, `feat/anim-suite`).
- CPU backend: no prints.
- Multiplayer: each client prints the bodies it draws; nothing sent.
- Point lights (braziers, the player's light) darken and light the ground but don't shade the dents
  by direction; only the fixed mesh light does.
- Crater radius: meteor has `impact_radius` (`meteor_strike.py:299`); leap slam uses the `radius` of
  its landing hit (`abilities/leap_slam.py:343`).
