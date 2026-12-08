# Step 6: Stronghold, Arcade, match end

Part of `PLAN_game_modes.md` (step 6). Written 2026-12-08; second version after three reviews
(fact-check, coverage, judgement); third version the same day with Douglas's decisions (end).

**Levels: only the new ones.** Area 07's three levels (15 = 07/02, 16 = 07/01, 17 = 07/03) and
Sunspine Refined. Level 6 and the older levels are not used for these modes.
- Sunspine Refined (`levels/Frostreach/sunspine_7x6_refined`, 22,500 × 12,300 px, built 2026-12-06
  by the level-upscale pipeline) is in the main folder but registered nowhere in git: only
  uncommitted lines in the main folder (another chat's) list it, as level 16, which main now uses
  for 07/01. This step registers it in git as level 18. Those uncommitted lines then become stale.
- None of these four levels has objects (no throne, no spawner, no inside walls): only the painted
  ground, the player spawn, and the land-edge ring from step 3b. So the heart's place and the wave
  entry points are data, chosen on the land and shown to Douglas in a picture.
Single map, played alone. Built so the same code runs on the match server in step 7.
Code read on `main` (43bb0f46) / `feat/world-map` (3364e273, the same code).

## Words
- **Mode**: the rules of a Single map match: Skirmish (free play, no mode rules), Stronghold (a fixed
  set of waves, won by surviving), Endless Stronghold (waves never stop; the main idea), Arcade.
- **Heart**: the point the hero defends in Stronghold. A new object.
- **Wave**: a group of enemies the mode sends at a set time.
- **Rules object**: the one place a mode's rules live (section 2).
- **Heroes**: the hero alone; on the server, every connected player's hero.

## What exists, what is missing
| Need | Today |
|---|---|
| Spawn enemies on demand | `Spawner.spawn_enemy({"type", "pos" in tiles, team})` (Spawner.py:620). Applies no enemy limits (only spawn areas do, Spawner.py:447). Returns nothing on an online client. The test suite's `Wave` scene spawns groups (test_suite_driver.py:1498). |
| Enemies hit a non-hero body | Any body with health > 0, a team hostile to them, in the entity tree with `owner` set, and in `visible_sprites` (Interaction.py:327, combat_unit.py:531, Level4:2704). "friendly" is hostile to enemies and an ally of the hero (faction_policy.json). |
| Something to defend | None. Thrones and buildings have no health or team. The chief is never put in the entity tree. |
| Enemies march on a point | None. With no target an enemy stands still (combat_unit.py:876). They chase in straight lines. Pathfinding is RTS-only, its grid ignores the map's own walls (both use id −1, QuadTree.py:238), covers only 6000×6000 px (tmx_layout_manager.py:121), and exists only for worker sizes. |
| Who killed an enemy | Only the last attacker's team is kept (Interaction.py:349), and it is written after the death runs. The server drops which player hit. |
| Spawn areas off | Only by the test suite's global flag (Level4:2695). |
| Score | None. |
| Mode in the menu | `Match` has a `mode` field and the three names (game_session.py), but every call leaves it at Skirmish. |
| Result screen | None. Death menu and Esc menu are the look to copy. |
| Level timer | Real time since the build, pause included (tmx_layout_manager.py:204). |

## 1. Choosing a mode
- Single map → Play alone → hero → attributes → level cards → **mode list** → play.
- The list shows Skirmish plus the modes `level_modes.json` gives that level. A level not in the
  file offers Skirmish only, and the list is skipped.
- The mode goes into `Match(level, mode)`; Restart and Play again reuse it.
- Hero rule in these modes: Fresh only for now. Saved heroes come later on their own leaderboard
  (the score table is already keyed by hero rule).

## 2. One rules object per mode
- `Code/match_rules.py`, no pygame. A base `MatchRules`: `spawn_areas` (off for both modes),
  `start(level)`, `tick(level, dt)`, `on_kill(enemy, killer)`, `on_hero_down(hero)`, `result`,
  `view()` (what the screen shows: heart health, wave, time, scores). `Stronghold` and `Arcade`
  extend it. Looked up from the match's mode.
- The level holds `rules` (none for Skirmish) and calls it from three places. Main2 checks its result
  in one place. No `if mode == ...` elsewhere.
- It runs only where enemies are simulated: playing alone, or on the server. It reads the heroes,
  never only `level.player` (on the server that is a parked stand-in). An online client only shows
  `view()`, sent by the server (step 7).
- The same object later runs a Stronghold or Arcade **event** inside a journey level (parent
  section 4). Its wave enemies are tagged and left out of the level's saved state.

## 3. The heart
- An `Entity` with health, team "friendly", a unit-sized body (so enemies reach it with their normal
  attack range), not pushed by hits, not hurt by heat areas. The large marked circle and its health
  bar are drawn only, in code; no new picture.
- Put in `visible_sprites` and once in the entity tree (it never moves, so it must be inserted by
  hand). Falling to 0: Stronghold lost.
- Its place is data per level, on open land (first proposal: near the level's player spawn), shown
  to Douglas in a picture before the waves are tuned.

## 4. Waves
- The rules object runs the waves from data: start time, groups (enemy type, count, entry point in
  tiles). Spawned through `spawn_enemy`, laid out as the test suite's `Wave` does, each put into the
  entity tree at once, all on team "enemy" (level 6's own enemy teams fight each other).
- Counts are capped in the wave data; `spawn_enemy` applies no limit.
- Wave enemies with no target in reach walk to their goal: the heart in Stronghold, the nearest hero
  in Arcade. Straight line: these levels have no walls inside the land, and the land-edge ring keeps
  enemies on land. One branch in `CombatUnit.combat_update` where today it stands still.
- No pathfinding in this step. If a later level has inside walls, the grid's wall bug and its
  6000 px limit are fixed then (and one shared route field from the heart, not a path per enemy).
- Entry points: Stronghold, at a set distance from the heart on land, in the directions the level
  data gives; Arcade, around the hero on land at a set distance (the maps are 22,500 px wide).
- Enemy types: the Frostreach maps' own (ice_ghost, ice_mage, raccoon, spirit).
- **Stronghold**: the data's waves; won when the last wave is dead.
- **Endless Stronghold**: the data's waves, then they repeat, each round larger by the data's step,
  until the heart falls. Score and waves held are the result.

## 5. Score
- The hit that kills is credited to its source body, kept next to the team. Score is kept per hero
  id from the start, so co-op needs no change; online, the server will pass the hitting player.
- Points come from a table of point sources in the data, so more sources are added without code
  changes. Version 1: a kill is worth its experience; a wave cleared is worth a set number of points.
  The full point system is still to be designed with Douglas.
- Score table: best 10 per level, mode and hero rule, on this computer, beside the save slots,
  written the way the save store writes (its writer is made public for this).

## 6. Timer
- Mode time is the rules object's own, counted from `tick`, which does not run while paused. The top
  timer shows it in a mode: time left in Arcade, time to the next wave in Stronghold.

## 7. Match end
- Hero death: in Stronghold he comes back at the heart after a short wait, a limited number of times
  (revives, in the data); with none left his death ends the match. In Arcade his death ends the run.
  Losing the heart always loses.
- One match-end function: result, score table (a Carried write-back joins it later), then the
  result screen.
- Main2 checks the rules' result before the online end and before the hero-dead check, so a hero
  falling in a mode goes to the result screen, never the death menu.
- Result screen, in the death menu's look: Won / Lost / Time up, score, kills, waves, time, best
  score (marked if new). Choices: Play again, Choose level, Main menu.
- Online (step 7): the server sends the result; the client shows it.
- In a Match, the land-edge red lines and spawn marks are not drawn (crossing is journeys only).

## 8. Build order (one commit each; each with its check)
1. **Sunspine Refined registered** as level 18 (ignore line, level table, name). Check: it starts.
2. **Heart scene** in the test suite: one enemy of the shortest reach attacks the heart and it
   falls. Proves the heart is found, reached and destroyed.
3. **Rules object**, mode set by a dev flag, spawn areas off, red lines and spawn marks hidden in a
   Match. Check: Skirmish unchanged.
4. **Waves and the straight march** on level 15, headless. Check: every wave spawns on time and on
   land; enemies reach the heart; none stuck. Picture of the heart and entry points per level for
   Douglas.
5. **Kill credit and score.** Check: a kill by the hero scores, a kill by anything else does not;
   a cleared wave scores; per hero id.
6. **Match end, revives, result screen.** Check by script: Stronghold won; Stronghold lost by the
   heart; revives used up; Endless to the heart's fall; Play again, Choose level, Main menu each
   reach the right screen.
7. **Mode list in the menu.** Check: the four levels list their modes; another level goes straight in.
8. **Arcade.** Check: a run to time up and a run ended by death; the score table holds both.
- Before and after each: the tests of the files touched. Pictures looked at: the mode list, the heart
  under attack, the top bar in each mode, the result screen. Then Douglas plays one of each.

## Starting numbers (data, tuned by playing; frame time measured with the biggest wave alive)
- Accepted by Douglas: Arcade 5 minutes; 5 waves 60 s apart, 8 to 24 enemies; heart health 1000;
  score table best 10.
- Chosen here, to tune: 2 entry directions; revives 3, back after 5 s; a cleared wave worth 100
  points; Endless rounds 25 % larger each time.

## Decided by Douglas (2026-12-08)
1. Both: Stronghold (fixed waves) and Endless Stronghold. Endless is the main idea.
2. Points from many things; version 1: kills (their experience) and waves cleared. The point
   system is to be designed further.
3. Stronghold: back at the heart after a short wait, a limited number of revives, then death ends
   it; losing the heart loses. Arcade: death ends the run.
4. Fresh heroes only in these modes; saved heroes later, on their own leaderboard.
5. Only the new levels: area 07's three and Sunspine Refined. The heart is a marked circle placed by
   data on each level's land.
