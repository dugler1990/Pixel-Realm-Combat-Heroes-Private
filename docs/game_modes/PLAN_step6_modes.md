# Step 6: Stronghold, Arcade, match end

Part of `PLAN_game_modes.md` (step 6). Written 2026-12-08; second version after three reviews
(fact-check, coverage, judgement) the same day. Not checked by Douglas yet: decisions at the end.
Single map, played alone. Built so the same code runs on the match server in step 7.
Code read on `main` (43bb0f46) / `feat/world-map` (3364e273, the same code).

## Words
- **Mode**: the rules of a Single map match: Skirmish (free play, no mode rules), Stronghold, Arcade.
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
- Hero rule in these modes: decision 4.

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
- Level 6: at the eskimo throne, if that spot is playable ground (to check first: it lies below the
  tile layer's edge). Otherwise the nearest open ground; the place is data.

## 4. Waves
- The rules object runs the waves from data: start time, groups (enemy type, count, entry point in
  tiles). Spawned through `spawn_enemy`, laid out as the test suite's `Wave` does, each put into the
  entity tree at once, all on team "enemy" (level 6's own enemy teams fight each other).
- Counts are capped in the wave data; `spawn_enemy` applies no limit.
- Wave enemies with no target in reach walk to their goal: the heart in Stronghold, the nearest hero
  in Arcade. First version: straight line, with entry points that have a clear line to the heart.
  One branch in `CombatUnit.combat_update` where today it stands still.
- Pathfinding only if enemies get stuck on level 6 (counted headless): then fix the grid's wall bug
  (and re-run `rts_validation`, since workers use the same grid) and compute one shared route field
  from the heart, not a path per enemy.
- Arcade on level 15: enemies spawn around the hero on land at a set distance, not at fixed points
  (the map is 23,250 px wide).
- Stronghold ending: decision 1.

## 5. Score
- The hit that kills is credited to its source body, kept next to the team. Score is kept per hero
  id from the start, so co-op needs no change; online, the server will pass the hitting player.
- What scores: decision 2.
- Score table: best 10 per level, mode and hero rule, on this computer, beside the save slots,
  written the way the save store writes (its writer is made public for this).

## 6. Timer
- Mode time is the rules object's own, counted from `tick`, which does not run while paused. The top
  timer shows it in a mode: time left in Arcade, time to the next wave in Stronghold.

## 7. Match end
- One match-end function: result, score table, Carried write-back if decision 4 allows it (the hero
  revived first: a dead hero is never saved), then the result screen.
- Main2 checks the rules' result before the online end and before the hero-dead check, so a hero
  falling in a mode goes to the result screen, never the death menu.
- Result screen, in the death menu's look: Won / Lost / Time up, score, kills, waves, time, best
  score (marked if new). Choices: Play again, Choose level, Main menu.
- Online (step 7): the server sends the result; the client shows it.
- In a Match, the land-edge red lines and spawn marks are not drawn (crossing is journeys only).

## 8. Build order (one commit each; each with its check)
1. **Heart scene** in the test suite: one enemy of the shortest reach attacks the heart and it
   falls. Proves the heart is found, reached and destroyed.
2. **Rules object**, mode set by a dev flag, spawn areas off. Check: level 6 in Stronghold has no
   spawn-area enemies; Skirmish unchanged.
3. **Waves and the straight march** on level 6, headless. Check: every wave spawns on time; count of
   enemies that reach the heart and of stuck ones.
4. **Pathfinding**, only if step 3 shows stuck enemies. Check: none stuck; `rts_validation` passes.
5. **Kill credit and score.** Check: a kill by the hero scores, a kill by another enemy or a trap
   does not; per hero id.
6. **Match end and result screen.** Check by script: one Stronghold won, one lost, Play again,
   Choose level, Main menu each reach the right screen.
7. **Mode list in the menu.** Check: level 6 lists three modes, a level not in the file goes straight in.
8. **Arcade on level 15.** Check: an Arcade run to time up; the score table holds it.
- Before and after each: the tests of the files touched. Pictures looked at: the mode list, the heart
  under attack, the top bar in each mode, the result screen. Then Douglas plays one of each.

## Starting numbers (data, tuned by playing; frame time measured with the biggest wave alive)
Arcade 5 minutes. Stronghold on level 6: 5 waves 60 s apart, 8 to 24 enemies of the level's own
types (ice_ghost, raccoon, tribey_spear, demon_dog) from 2 entry points; heart health 1000.
Score table: best 10.

## Decisions for Douglas
1. **Stronghold:** a fixed set of waves you win by surviving (recommended for v1), or endless waves,
   scored by how many you hold out?
2. **Points:** only kills, worth their experience (recommended: no new table), or also other things:
   a wave cleared, time survived, the heart's health left at the end?
3. **Hero death:** in Stronghold he comes back at the heart after a short wait while the heart holds
   (recommended: the heart is what loses, and co-op needs it); in Arcade the match ends?
4. **Hero rule here:** Fresh heroes only for now (recommended), or Carried allowed, with what it
   earns written back to the save (and its own score table)?
5. **The heart:** a marked circle at the eskimo throne (recommended), or the eskimo chief?
