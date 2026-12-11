# Test suite

What the user means by "the test suite". The default in-game test. Empty black floor, magenta walls, benchmark arena, mesh hero. Not `rts_validation.py` (real level, tmx map, RTS and terrain scenes only). Formerly `combat_validation.py`.

## Method

From `Code`:

```
python test_suite.py
python test_suite.py --scenario arrows_stop
python test_suite.py --list
python test_suite.py --headless
```

Visible hold after a scene is decided: 4s. Headless hold: 0. Results: `logs/test_suite_latest.json`. Exit 0 when every decided scene passed.

Scenes live in `test_suite_driver.py`. A full run is `SCENARIOS`: knockback_mass, arrows_stop, plate_shove, arrows_where_drawn, points_vs_capsules. A scene a full run must not include goes in `EXTRA_SCENARIOS` and is named with `--scenario` (e.g. `water_hole`, `ice_fog`, `wave`).

EXTRA scene `armed_play` (2026-12-06): the barb in full plate with the sword, game size; the game's own update
picks every clip. He stands, walks and runs right then left, leaps right and left (a full charge each), casts
twice, swings twice; step, clip and frame on screen; about 30 s, the same headless. Pass: each step showed the clip
his weapon's style gives its state (`clips.json` `sets`), only those clips and today's `attack` were shown, no frame
outside its clip. `python test_suite.py --scenario armed_play`.

Crossfade keys in `armed_play` and `sword_swing` (2026-12-06, `docs/PLAN_mesh_pose_step6.md`): B blend on / off;
comma, full stop: the length of every switch (67 / 133 / 200 / 267 ms); K, L: the length into a swing or cast
(0 / 33 / 67 / 100 / 133 ms). They work while the scene runs and while its result is held; with
`--hold-seconds 600` the hero is on the keyboard after the script.

EXTRA scene `blend_look` (2026-12-07): the crossfade for a look. The barb in full plate with the sword, three
times his size, from his right side, in place: stand, walk, run, walk, stand, swing, stand, cast, stand; six
passes, alternating blend OFF and blend ON, the mode as the first line. S: slow motion (a quarter of the pace);
comma / full stop, K / L: the lengths. His clip, frame and blend are `PlayerMesh.update`'s own, fed a stand-in
state at the game's walking and running speeds. Pass: switches seen in both modes, no blended tick with the blend
off, some with it on. `python test_suite.py --scenario blend_look --hold-seconds 600` (it keeps looping while held).

EXTRA scene `armed_reel` (2026-12-06): the barb in full plate with the sword, three times his size, plays every
`sword_1h_*` clip of his pack from the front and from his right side, then idle -> walk -> run -> walk -> idle,
then today's six; clip name and frame on screen; about 80 s. The scene sets his clip itself (no game rule plays
these clips). Passes when every clip was shown to its last frame and no frame lay outside its clip.

EXTRA scene `heart` (2026-12-08, `docs/game_modes/PLAN_step6_modes.md` 3): Stronghold's heart (`heart.py`, health 150
here) 300 px right of the hero, an ice ghost (reach 50, the shortest) 200 px past it. Pass: the ghost picked the heart,
came within its reach, the heart fell and left the entity tree and the groups, and never moved. Headless PASS, fell at
7.7 s. `python test_suite.py --headless --scenario heart`.

Swimming scenes (EXTRA): `run_stamina`, `water_wade`, `water_swim`, `water_edges`, `water_dive`, `water_floe`. See
`NOTES_water.md`.

EXTRA scenes `carry_cube` and `spell_hurl`:

```
python test_suite.py --scenario carry_cube
python test_suite.py --scenario spell_hurl
```

A new scene is a `Scene` subclass. Fields: `NAME`, `WATCH`, `SECONDS`, `FAST_SECONDS`. Optional: `GRASS = False` clears tiles and leaves benchmark grass off; `HOUR = 14` pins the clock (noon, light-map is a no-op). `None` leaves that condition alone. The driver calls `apply_scene_conditions` once before `setup`. `setup` builds the thing under test. It does not touch the clock, the grass, or the camera draw.

Layout: `levels/benchmark`. `layout_general_config.txt` is `False` (not a daytime map). A scene `HOUR` turns the daytime path on for that scene and restores it after.

## Known errors

- Closing the window before the scene writes results: `Main2 exited with code N and wrote no results`. The scene has to finish, or be `--headless`.

## Log

- 2026-11-19: this file. The default in-game suite.
- 2026-11-22: renamed combat_validation -> test_suite (files, `PRCH_TEST_SUITE_*` env vars, `logs/test_suite_latest.json`). Branch refactor/test-suite-name.
- 2026-11-22: carry_cube and spell_hurl, headless PASS. carry_cube: focus is cube True; pickup True; left list True; follow err px 0.0; throw right True; right px 147.0; landed right True; pickup 2 True; throw left True; left px 140.4; landed left True. spell_hurl: not in space range True; far refused True; hurl True; held True; hold err px 0.0; flight px 146.7; landed True.
- 2026-12-04: `mesh_wounds` (in the full run). Full plate and the sword, walks down. Breaks the arm that holds the sword, then `leg_r`, then `leg_l`. Pass: no swing, speed factor 1 then 0.6 then 0.35, the pose key names the sword and those three limbs, health falls (regen off for the scene). `python test_suite.py --scenario mesh_wounds`. Debug keys F9-F12 break a limb, F13 heals, with `PRCH_WOUND_DEBUG=1`. Notes: `docs/damage/NOTES_mesh_wounds.md`.

## Tried and dropped
