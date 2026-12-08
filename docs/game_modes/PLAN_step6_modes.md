# Step 6: Stronghold, Arcade, match end

Part of `PLAN_game_modes.md` (step 6). Written 2026-12-08. Not reviewed, not checked by Douglas.
Single map only. Played alone; co-op comes with step 7. Facts below were read on `main` (43bb0f46).

## What exists, what is missing

| Need | Today |
|---|---|
| Spawn N enemies of a type at a place | Works: `Spawner.spawn_enemy` (Spawner.py:620); the test suite's `Wave` scene loops it (test_suite_driver.py:1482). No timed or wave spawning in play. |
| Enemies attack a non-hero body | Works for any body with health and a hostile team in the entity tree (combat_unit.py:531, Interaction.py:327). |
| Something to defend | Missing. Thrones and buildings have no health and no team; the chief has both but never enters the entity tree, so enemies cannot find it. |
| Enemies march on a point | Missing. With no target an enemy stands still (combat_unit.py:876); it walks in straight lines; pathfinding (`navigation.find_path`) is used by RTS workers only, and its grid ignores the map's own walls (bug found in step 3b). |
| Score | Missing. One place counts a kill: `CombatUnit.on_death` → `Level4.add_exp` → `hero_rules.count_kill`; it counts every enemy death, whoever killed it. |
| Mode chosen in the menu | Missing. `Match(level=…)` is always built without a mode (Main2.py:727, 741). |
| Result screen | Missing. Death menu (`DeathMenu.py`) and Esc menu (`GameMenu.py`) are the look to copy. |
| Level timer | Exists (tmx_layout_manager.py:204): real time since the build, pause included. |

## 1. Choosing a mode
- Single map → Play alone → hero → attributes → level cards → **mode list** (only the modes this
  level supports; skipped when it supports one) → play.
- The mode goes into `Match(level, mode)`. Death-menu Restart and "Play again" reuse it.
- Free play is the existing play with no mode rules, kept as "Skirmish" for every level.

## 2. Mode and level data
- `Code/config/modes.json`: each mode's id, name, what it needs from a level, how it ends.
- `Code/config/level_modes.json` (tracked; level folders are not): per level number, the modes it
  supports and their data: the heart's place, wave entry points (game px), the waves, Arcade's
  length. Positions are in game px of that level.
- First levels: **level 6** for both modes (it has thrones, open ground, enemy types, and is the
  co-op map for step 7). **Level 15** (07/02) for Arcade only, to prove a painted level works.

## 3. The heart (the point to defend)
- A new structure: a body with health and team "friendly", in the entity tree, so enemies already
  find and hit it with today's targeting and damage. Drawn in code (a marked circle and a health
  bar), no new picture yet.
- Placed from `level_modes.json`. On level 6: at the eskimo throne.
- Falls at 0 health → Stronghold lost.

## 4. Waves (both modes use them)
- One wave director in the level, plain data in, no pygame: a list of waves, each with a start time
  and groups (enemy type, count, entry point). Spawns through `spawn_enemy`, in a small grid at the
  entry point, each enemy put into the entity tree at once (the RTS check found targeting misses a
  unit until it moves).
- Wave enemies are tagged with the mode's goal. With no target in reach, a wave enemy walks to the
  goal (the heart in Stronghold, the hero in Arcade) along a path from `navigation.find_path`, the
  path re-planned when blocked. Its normal targeting takes over when the hero or the heart is near.
- First, fix the pathfinding grid so it sees the map's own walls (the -1 id bug). Contained; tested.
- Wave enemies obey the level's existing enemy limits. The level's own spawn areas are off in
  Stronghold and Arcade, so only waves bring enemies.
- Stronghold ends **won** when the last wave is dead. Arcade's waves repeat, each round harder by the
  data's own step, until time runs out.

## 5. Score (Arcade; shown in Stronghold too)
- A kill scores only when the hero dealt the last hit (the last attacker's team is already
  recorded, Interaction.py:349).
- Points per kill: decision 2. Shown at the top during the match.
- Score table: best 10 per level and mode, on this computer, written with the save store's safe
  writer, in a file beside the save slots. A Single map match still saves nothing else.

## 6. Timer
- The top timer counts game time, not real time: it stops while paused (Esc menu, Settings).
- Arcade shows the time left; Stronghold shows the time to the next wave.

## 7. Match end and result screen
- A new state `match_result`, in the death menu's look: outcome (Won / Lost / Time up), score, kills,
  waves survived, time, and the best score for this level and mode (marked when it is new).
- Choices: Play again (same match), Choose level (back to the level cards), Main menu.
- The hero dying ends the match as decision 1 says; then the result screen, not the death menu.
- Online later (step 7): the server decides the end and sends the result; the director, the heart
  and the score live in the level, which the server already runs, so nothing here is client-only.

## 8. Build order (one commit each, checks per piece)
1. Pathfinding grid sees the map's walls. Test on a small map.
2. Mode and level data files, mode list in the menu, mode passed in `Match`.
3. The heart. Test: an enemy near it attacks it; it falls; Stronghold lost.
4. Wave director and march to the goal. Tests on level 6 headless: waves spawn on time, enemies
   reach the heart along a path, the last wave dead → won.
5. Score and score table; the timer on game time.
6. Result screen; hero death in a mode.
7. Arcade on level 15.

## Checks
- Unit tests as listed per piece; the tests of the files touched before and after.
- In the game by scratch script: one Stronghold won, one lost (heart falls), one Arcade to time up;
  pictures of the mode list, the heart under attack, the score at the top, the result screen.
- One look by Douglas: play one Stronghold and one Arcade.

## Decisions for Douglas
1. **Hero death in Stronghold and Arcade:** match over (recommended: simple, arcade-like), or he
   comes back at the heart after a delay while the heart holds?
2. **Points per kill:** the kill's experience value (recommended: no new table to keep), or a
   points table per enemy type?
3. **Numbers to start from**, in `level_modes.json`, tuned later by playing: Arcade length 5
   minutes; Stronghold on level 6: 5 waves, 60 s apart, from 8 to 24 enemies of the level's own
   types (ice_ghost, raccoon, tribey_spear, demon_dog), from 2 entry points; heart health 1000.
4. **The heart:** a marked circle drawn in code at the eskimo throne for now (recommended), or the
   eskimo chief as the thing to defend (needs the chief fixed into the entity tree)?
