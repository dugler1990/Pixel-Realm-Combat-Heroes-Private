# Plan: swimming

Status: built 2026-12-06, steps 1-6 (branch feat/swimming); scenes pass (NOTES_water.md log). Decisions: Douglas 2026-12-06. Values: proposed by Claude, accepted "for now, tweak
later". Log and method: `Code/NOTES_water.md`.

## Goal
The hero wades in at a beach, swims (slow, or fast for stamina), dives off a cliff with V, climbs out at a low
edge, not at a cliff. Cold water pulls on his temperature harder than air. No attacks while swimming.

## What exists (survey 2026-12-06, citations checked)
- Ground: `surfaces.material_at(x, y)` (`surfaces.py:87`) gives a material name; materials in
  `Code/config/footprints.json`. `water` and `cliff` are there with `thickness_px` 0 only: no sink, no slow, no block.
- Ice level classes: `test_ground.classify_snow` (`test_ground.py:56`) gives snow, deep_snow, cliff, water from the
  `bitter_floe` cut. Test suite only (`lay_snow_ground`, `test_suite_driver.py:758`). Cliff is only classed next to water.
- Sinking: `sinking.update` and `GroundState` (sink, speed_mul, climb); mesh clip and band; hits follow;
  `conditions.speed_of` / `ground_speed_mul` (`conditions.py:155-167`); the dash uses `ground_speed_mul`.
- Leap slam landing calls `sinking.land` (burial) and `spray.burst` (`abilities/leap_slam.py:320-328`).
- Stamina: `stamina.pay(entity, cost, now)`, one-shot (slide 20, leap 8); every point spent is heat. Running costs nothing.
- Temperature: `temperature.add_source` / `remove_source(body, key, T, k, now)`; `AIR_K` 0.02, `LAVA_K` 0.2
  (`damage_rules.py:96-97`). Ice field air -30.
- `water_hole.FloorHole`: draw only. `layout_at` gives the opening and water ellipses and the cliff waterline.
- Hero: `status` string, no swim states; `Entity.move` (`Entity.py:326`) has no medium; no fall or edge logic;
  `airborne` only in a leap slam.
- Real levels: no water. The live `tmx_layout_manager.py` reads none; `WaterTile` only in `tmx_layout_manager_dev.py`,
  which nothing imports.
- Keys: V unbound. C evasion, Space weapon, LCtrl magic.

## Decisions (Douglas 2026-12-06)
- Dive: V, an interact, at a dive edge.
- Climb out by edge height: cliffs no; low edges yes (V); a beach: walk out.
- Swim and swim fast, like walk and run (double tap). Swim fast pays stamina every frame through `stamina.pay`, like
  the evades. Running pays stamina too (new).
- Water temperature acts on him more than air while he swims.
- No attacks while swimming.

## Rules
Depth, as two ground materials (`footprints.json`, sunk and slowed by `sinking.py` like the snows):
- `shallow_water`: wading. Sinks to the knees, slower. Attacks and evades as on land.
- `water` (deep): swimming, `body.swimming` (`swimming.update`). Sinks to the shoulders. No attacks, magic, slide or
  leap (`abilities/player_controller.py`). Mesh clips `tread` / `swim` / `swim_fast` (`player_mesh.choose_clip`);
  the sprite statuses are unchanged (the sprite hero has no swim frames).

Ground kinds (`swimming.kind_at`): deep, shallow, cliff, land (anything else). A cliff cell is the face itself
(the ice level's cliff class is the floe's side; the water hole's cliff is its face). Walking (`swimming.hold_edges`,
in `Entity.move`, per axis so he slides along an edge):
- onto a cliff: never, from anywhere.
- deep to land: no; V climbs out (a low edge). deep to shallow: yes (the beach).
- land to deep: yes, he drops in (entry: under, up, splash).
- V on land: the first non-land ahead within reach is cliff and deep water lies past it (out to 400 px: a drawn
  face is screen px tall): he dives, landing 24 px into the water.
- V in deep water: the first non-deep ahead within reach is land: he climbs out onto it. Cliff: nothing.
- Facing: the mesh hero's heading, else his 4-way direction.

## Values (proposed, accepted for now)
| Name | Value | Where |
|---|---|---|
| `shallow_water.sink_frac` | 0.35 | footprints.json |
| `shallow_water.speed_mul` | 0.7 | footprints.json |
| `water.sink_frac` | 0.70 | footprints.json |
| `water.speed_mul` | 0.6 | footprints.json |
| beach shallow band | 40 px from the water's edge | water_hole pit |
| swim fast cost | 6 stamina / s | stamina.pay per frame |
| run cost | 3 stamina / s | stamina.pay per frame |
| `WATER_K` | 0.1 (5 x `AIR_K`) | damage_rules.py |
| water T | the level's air (ice field -30); default 0 | |
| edge reach | 16 px | |
| V reach (dive, climb out) | 24 px | |
| dive | 0.25 s + distance / 500 px/s, a 40 px rise mid-arc (own arc, not the leap: no slam) | swimming.py |
| dive reach past the cliff | 400 px; lands 24 px into the water | swimming.py |
| dive entry, drop in | sink to 1.0 x height, back to 0.70 over 0.6 s (sinking.plunge) | swimming.py |
| splash | the snow spray, water colour, 24 grains, 12 px ring | swimming.py, footprints.json |
| climb out | feet 16 px onto the land past the edge, up from the swim sink over 0.8 s (sinking.rise) | swimming.py |

## Movements and animations (built in the animation pipeline)
1. Tread water: idle in deep water. Head and shoulders up, slow arm sweeps, a bob. Loops.
2. Swim: stroke toward the heading, body more level, head up. Loops; stride matched to ground covered.
3. Swim fast: harder, faster stroke (crawl). Loops.
4. Dive takeoff: at the edge, crouch, spring out and forward. May reuse leap windup and jump.
5. Dive in the air: head first, arms together, tilting down along the arc.
6. Entry and surface: under, then up into treading water. ~0.5 s.
7. Climb out at a low edge: hands on the edge, pull up, knee up, stand. ~0.8 s.
8. Drop in from a low edge: step off, feet first, into 6.
Wading is the walk: the water hides the legs. Mesh clip names: `tread`, `swim`, `swim_fast`, `dive`, `climb_out`.
Until a pack has them (`player_mesh.CLIP_FALLBACK`): tread = idle, swim = move, swim fast = run, dive = jump,
climb out = idle. 8 (drop in) plays as 6 for now: there is no separate drop clip.
Effects, not clips: splash on entry, a wake or ripples around the body, the waterline band (the deep-snow band,
water tint).

## Steps (each: code, a test-suite scene with pass/fail, a log line in NOTES_water.md)
1. Running pays stamina. Scene `run_stamina`: stamina falls 3/s (within 10 %) while running, not while walking.
2. Wading and depth: the two materials; the `water_hole` pit marks its ground (shallow band, deep core) through
   `surfaces`. Scene `water_wade`: sink 0.35 / 0.70 x height, speed x 0.7 / 0.6. The snow scenes' water checks
   (no sink, speed 2.52) change with this and are updated in the same step.
3. Swimming: on deep water he swims; swim fast on double tap pays 6/s; attacks and evades off; a `water` temperature
   source on entering, off on leaving. Scene `water_swim`.
4. Edges: beach, low edge and cliff from the ground; cliff a wall from the water and at its land edge; drop in at a low
   edge; V climbs out. Scene `water_edges`.
5. Dive: V at a cliff edge facing water: the arc, entry, splash, surface into treading. The `water_hole` cliff.
   Scene `water_dive`.
6. Ice level: on the `bitter_floe` cut, water deep, snow next to water a low edge, cliff a cliff. Scene `water_floe`.

Later: water in real levels (saved classes, `surfaces.enabled` per level), monsters in water (sprite monsters sink
0.70 in deep water today, nothing else), drowning, a leap slam into deep water (lands at the swim sink, no splash),
the climb out as a move along the edge (now a 16-40 px step then rising), a beach on a generated level (Douglas to
supply).
