# Water

Still hole on the test-suite arena floor, and swimming: `Code/PLAN_swimming.md` (code `swimming.py`).

## Method

Suite: `Code/PROCESS_test_suite.md`. Test suite is the default in-game test.

From `Code` in `Pixel-Realm-water-shaft`:

```
.\sprite_venv\Scripts\python.exe test_suite.py --scenario water_hole --hold-seconds 8
```

Black floor, magenta walls. 1 flat cut, 2 beach (wade), 3 cliff (jump), 4 sloped isometric box, 5 the same diamond with the far corner straight down and the ground covering anything outside it. Close the window to finish.
A full `test_suite.py` run does not include this scene.

A scene's conditions are fields on the scene class: `GRASS = False` clears the tiles, `HOUR = 14` pins the clock. The driver applies them once in `apply_scene_conditions` before `setup`. `setup` builds the thing under test. It does not touch the clock, the grass, or the camera. `None` leaves that condition alone. A scene a full combat run must not include goes in `EXTRA_SCENARIOS`.

Swimming scenes (windowed; EXTRA_SCENARIOS), from `Code`:

```
.\sprite_venv\Scripts\python.exe test_suite.py --scenario run_stamina --scenario water_wade --scenario water_swim --scenario water_edges --scenario water_dive --scenario water_floe --hold-seconds 0
```

`water_floe` needs the snow cut (`levels/Frostreach/bitter_floe_7x6_play/export/footprints_cut/snow_cut.png`,
gitignored: hard-link it into a worktree). Unit tests: `tests/test_swimming.py`, `tests/test_sinking.py`.

Headless geometry:

```
.\sprite_venv\Scripts\python.exe -m pytest ..\tests\test_water_hole.py -q
```

## Known errors

- Snow scenes used water as the no-sink ground. Water sinks 0.70 now: snow_sink and snow_monsters lay stone over the
  middle of the water as that reference; snow_land expects a leap onto water to land at the swim sink;
  tests/test_sinking.py uses stone.
- snow_walk "sink eased 0.060 px past sink_rate": the change a tick sees was eased over the last frame's dt. Its
  check allows the larger of the two dts (shows now that the ease into water is long: 4.9 to 57.5 px).

## Log

- 2026-11-19: moved off rts_validation onto test_suite, scene `water_hole`. Branch feat/water-combat.
- 2026-11-19: pit kept as the beach. Cliff added on key 3. First cliff was a smaller pool in the same hole and read as the beach. Replaced with a face on the hero side and water at its foot. Motion still waiting.
- 2026-11-19: key 3 left as the face. Key 4 first drawn as a flat split rectangle. Replaced with an isometric rectangular pit: diamond mouth, four inner walls, water on the floor.
- 2026-11-19: key 4 left as the sloped box. Key 5 dropped each corner straight down and cut the ground around the part that hangs outside the diamond. That read inverted, with a step on the top-right corner.
- 2026-11-19: water_hole `GRASS = False` and `HOUR = 14`. Driver applies them once. Clock pin lives on Weather. Camera no longer checks for the hole.
- 2026-11-21: key 5 mouth is key 4's diamond. Corners still drop straight down, 0.70 of the half-height. Ground covers anything outside the diamond. Near wall is hidden.
- 2026-12-06: swimming built (steps 1-6), branch feat/swimming. Windowed: run_stamina PASS (run 1.01 s, spent 2.92 incl. owed), water_wade PASS (shallow sink 28.76 x0.70, deep 57.53 x0.60, walked land > shallow > deep, deepest 40.8), water_swim PASS (source on/off, tread=idle, no attack, swim fast 1.17 s spent 7.04, out on land), water_edges PASS (under 1.00, splash 24, V climbs, face never walked/swum onto, V at the face False), water_dive PASS (landing 1.00 x h, splash 24, up in 0.57 s, 0.70 after), water_floe PASS (41 dive spots, 41 low edges, first try each, water T -30). snow_classes, snow_sink, snow_walk, snow_land, snow_monsters PASS. Headless full run: plate_stops FAIL (no arrow reached bare skin; none of the swimming code runs there; not run on main to compare).
- 2026-12-06: shallow spot first at the band's top: feet reached the deep (sink 31.2, x0.69). Moved to the band's middle at the water's left end.
- 2026-12-06: swimming planned, `PLAN_swimming.md`. Survey: water does nothing yet (no sink, slow, block); V unbound; running costs no stamina. Decisions and values in the plan.

## Tried and dropped

- Standalone pygame window.
- `rts_validation.py --scenario water_hole` on the tmx map. Wrong suite. Blue disc, ground not opened.
