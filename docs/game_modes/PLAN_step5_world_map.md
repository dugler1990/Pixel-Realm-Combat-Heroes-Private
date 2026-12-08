# Step 5: world map, unlock, spawn points, death, in-game menu

Part of `PLAN_game_modes.md` (step 5 in its section 6). Written 2026-12-08. Not checked by Douglas yet.
Builds on `feat/minimap` (`..\Pixel-Realm-area07`; `feat/level-state` plus the minimap).

## 1. In-game menu
- Esc in a level opens a small menu over the paused level: Resume, Settings, Exit to menu.
- Exit to menu on a journey saves first (hero, progress, the level), then the title menu. In a
  Single map match it just ends the match.
- Esc is checked free in the level first (inventory, dialogue, RTS, targeting use keys of their own).
  If something already uses it, that screen keeps it and the menu opens only when nothing is open.

## 2. Hero stats kept in the save
- The hero record gets counters: deaths, kills, time played, levels visited. Shown on the Load
  list line. Kept for the server later, same JSON.

## 3. Spawn points
- Listed per level in the world file (position, name), not in the level folders (shared assets).
- Drawn in code as a marker on the ground; a picture can replace it later.
- Walking onto one makes it the hero's last spawn point and autosaves.
- Area 07 for the test: one per level, at each level's own player spawn.

## 4. Death on a journey
- No death menu. The gate shuts ("You died"), the level he died in is written as it is, and the
  hero comes back at his last spawn point, loading that level if it is another one.
- Comes back with full health and energy; keeps experience, gold, items, gear, wounds and
  conditions. No penalty for now.
- Deaths +1. The save is written after he is back, never while he is dead.
- A Single map match keeps today's death menu.

## 5. World map screen
- After picking a slot (Continue or Load), the world map opens with his current level selected.
- The Frostreach world map picture (`levels/Frostreach/Generated_image the one.png`); the 25 areas
  outlined from the area plan csv; the built levels drawn inside their area from the world file.
- Visited levels: lit, selectable. Built, not visited: dark. Not built: area outline only.
- Arrows move between visited levels; Enter starts.
  - On his current level: resumes where he stood (as Continue does today).
  - On another visited level: enters at that level's last spawn point walked on; if none, where he
    last arrived; if none, the level's own start.
- New journey: hero, attributes, then straight into the world's start (no map first).

## 6. Unlock
- A level is unlocked the first time he walks into it (already kept as "visited" in progress).
- Starting level per hero class in the world file. Today every class starts at 07/01 (the only built area).

## Checks
- Unit tests: spawn point reached, death respawn target (same level / other level), world map
  choice of entry point, counters, the Esc menu's rows.
- In the game by scratch script (saves in a scratch folder): walk onto a spawn point in 16, cross to
  15, die there → back in 16 at the spawn point, 15 written as left, deaths 1; Exit to menu → Load
  → world map → pick 15 → enters at its last arrival point. Pictures of the world map, the Esc menu,
  the spawn marker; looked at.
- Hero-related tests before and after.

## 7. Minimap (merged on `feat/minimap`)
- The red line (crossing strips) and the spawn points show on the minimap.
- On a journey the explored part of each level's map is kept in that level's record, so the fog
  does not start black again after a crossing or a Continue.

## Decided by Douglas (2026-12-08)
- On respawn wounds and conditions stay. (Health and energy: full, as section 4 says.)
- One spawn point per level, at the level's own player spawn, for now.
- The minimap and its fog of war are merged first (done: `feat/minimap`, d369bfb4).
