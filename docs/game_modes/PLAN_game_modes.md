# Master plan: game modes and adventure

Written 2026-12-07. Reworked the same day after four reviews and Douglas's answers (section 8).
Douglas has not read this version. Nothing is built.

This is the map of the change. It is adapted as we build. Each step in "Build order" gets its own
smaller plan in this folder (`PLAN_<step>.md`), checked by Douglas before any code.

Lines marked (review) come from the reviewers' reading of the code and were not re-checked.

## 1. Words

| Word | Meaning |
|---|---|
| Area | One of the 25 parts of the Frostreach world map (`levels/Frostreach/proposed_25_level_areas.csv`). The level tools call it a chunk. |
| Level | One playable map. A level is a **piece of an area**, named area/piece: 07/02. An area has several. |
| World map | The painted picture of a whole region. |
| Border | The line where one level ends and a neighbour begins. |
| Single map | Menu entry: play one level, one mode, then it is over. |
| Adventure | Menu entry: one player's saved journey across the world map. |
| Shared World | A saved Adventure world on the server that many players are in at once. Not the world map. Own plan, later. |
| Mode | The rules of a match: Skirmish, Stronghold, Arcade. |
| Hero rule | Fresh: every hero starts at the same level, set by the host. Carried: you bring your saved hero, level and gear. |
| Seat | One place in a lobby: you, an AI, an open place for a person, or closed. |
| Session | The record that describes what is being played. Two kinds: match and journey (section 4). |
| Hero record | Everything about a hero that is kept: attributes, experience, level, gold, items, gear. |
| Spawn point | A place the hero returns to on death. The last one walked on counts. |
| Gold | Money inside a game. Exists today. |
| Coin | The managed currency, kept between games, on a server ledger. Not gold. Own plan, later. |

## 2. What exists today

Read on `main`, 2026-12-07.

Menus and flow
- Title menu: `Start Game`, `Play online`, `Local co-op (dev)`, `Settings` (`Code/StartMenu.py`).
- Start Game: hero (`PlayerSelection`) → attribute points (`PlayerConfiguration`) → level cards
  (`LevelSelection`) → level. One flow in `Code/Main2.py` (`_state_*`, `start_level`).
- A level card shows when its picture exists in `Graphics/Level/`. The card grid holds 12.
- A "hero" today is a character class picked on the hero screen. Nothing of it is kept.

Hero and saving
- No save. Experience, level-up, gold and an inventory exist inside a level and end with it
  (`Player.py`, `Level4_tmxdev.py`, `Upgrade.py`).
- Dialogue flags and an NPC shop window exist (`Code/dialogue/flags.py`, `trade.py`). Flags are
  rebuilt on every level start (review).

Levels and the world map
- An area is split into pieces; each piece becomes a level. Area 07 has three: 07/01, 07/02, 07/03
  (`generated/world_levels/frostreach_frame/subs/07/plan.csv`, main folder only).
- 07/02 is built three times: level 13 (`bitter_floe_7x6_play`), 14 (`frostreach_07_02_leo`),
  15 (`frostreach_07_02_refined`, newest). The folders of 14 and 15 are only in
  `..\Pixel-Realm-leo-level`, not in the main folder.
- 07/01 and 07/03 have art in progress and no playable level folder.
- Sunspine (level 12) is 19/01.
- Nothing records where a built level sits on the world map. Built levels differ in scale: about
  103 game px per world-map px (Sunspine) against about 80 (07/02); the level studio's own figure
  is 82.6 (review).
- Level art is black outside its shape. The hero camera does not stop at the edge. 07/02 has no
  walls at its edge (review).
- One level's painted ground is about 1 GB in memory (comment in `tmx_layout_manager.py`).
- No minimap.

Crossing and level state
- `Trigger` and `Level4_tmxdev.check_triggers` reload a level through `start_map`. The loader in
  use never creates a trigger, so this path does not run today.
- That path also empties the kept enemy state, drops the hero's base stats, and leaves the game
  thinking it is in the old level (review).
- Enemy state is written every frame and never read back by the loader in use (review).
- Bases, units, resources and items have no lasting ids to save them by (review).

Online
- Sign in → Find / Create → Lobby (seats, chat, ready, hero pick) → match. Nakama; the lobby is a
  TypeScript module (`deploy/nakama/src/lobby.ts`), 4 human seats.
- The launcher starts one `Server/server.py` process per match and gives signed tickets. Only
  level 6 is allowed (`MP_MAPS`).
- The server builds the real level, art included, without a window (`Server/headless_level.py`).
- The server syncs players and enemies. Bases and units are not synced: each computer runs its own
  copy (review).
- The client tells the server its own damage, health, experience and pickups (review).
- No match end: a match stops on time or when empty; the client has only the death menu (review).
- No opponent AI. No friends or messages between players.

## 3. Target menu

```
Title
├─ Adventure       Continue · New (hero → attributes → world map → start level) · Load
├─ Single map      level → mode → hero rule → lobby (seats) → play
├─ Worlds          (greyed: own plan)
├─ Social          sign in → friends · messages · (trade greyed: own plan)
└─ Settings
```

- Today's `Start Game` becomes Single map with no opponents. Nothing is lost.
- Today's `Play online` becomes the online side of Single map: Host or Find.
- `Local co-op (dev)` stays, shown only with a dev flag.
- An entry is greyed until its step is built. Adventure is greyed after step 1 and opens at step 5.

## 4. Two kinds of session

| Kind | Holds | Used by |
|---|---|---|
| Match | level, mode, hero rule, seats | Single map, alone or online |
| Journey | world, save slot, where the save lives (this computer / server) | Adventure; later Shared Worlds |

- `Main2.start_level` takes a session instead of a bare level number. The server gets the same record.
- Hero rule exists only on a match. A journey always carries its hero.
- A mode is also usable as an event inside a journey: a Stronghold defence or an Arcade trial that a
  level can start. This is how Adventure gets game modes. Story (own plan) decides when.
- Dropped: three independent choices (where / mode / hero rule). They were not independent.

## 5. Design

### 5.1 Mode table, level table, match end
- One data file lists the modes: id, name, what it needs from a level, **how it ends** (won, lost).
- Per level: the modes it supports, start places, the defended point for Stronghold.
- Start places come from the map (the thrones already carry a faction). The lobby lists them.
- A match ends with a result screen: outcome, score, back to the lobby or the menu. Online, the
  server decides the end.
- Quitting a Single map match ends it. Nothing of a match is saved except the score table.

### 5.2 Hero record and save
- **Hero record**: one function writes it from a live hero and one builds a live hero from it.
  Saving, border crossing and later the server all use these two. Holds attributes, experience,
  level, gold, items, gear, unspent attribute points.
- The attribute screen: a new hero spends its starting points once. A Carried hero skips it. A
  Fresh hero gets it every match.
- Saved separately: the hero record; progress (visited levels, last spawn point, story flags, score
  tables); **one record per level** for level state. Never one big file.
- Behind one storage interface with two back ends: files on this computer now, the server later.
  Same JSON shape in both.
- Offline and online heroes are separate. An offline hero never goes online.
- A save slot holds one hero of one class and its journey. Several slots, so several heroes, of
  the same class or not. Each has a name.

Safety
- JSON with a version number; old saves are upgraded by small steps; one old save is kept as a test
  for each step.
- Written to a temporary file, flushed, then renamed over the old one; the previous file kept as a
  backup; a checksum so a damaged file is noticed and the backup used.
- Saves live in the user's data folder, not the game folder.
- Everything is stored by id. A rule for an id that no longer exists (an item removed from the
  game): drop it, log it, never crash.
- Each level record names the version of the map it was saved against. Map changed: drop that
  level's state, keep the hero and progress.
- Autosave on crossing, on reaching a spawn point, on quit.

### 5.3 Where a level sits on the world map
- The level tools' build step writes a placement file into each level folder: area, piece, outline
  in world-map px, game px per world-map px, offset.
- One scale per region. A level at another scale is rebuilt or stays out of Adventure.
- A tool collects the placement files into one world file per region: levels, outlines, and
  borders worked out as shared edges, with a tolerance. It reports gaps and overlaps.
- One art version per piece is the Adventure level. For 07/02: the newest.
- A border may be "by boat" in the plan csv (18 ↔ 24). Not a walking border.

### 5.4 Border crossing
- Found automatically: the hero steps over a shared edge into a neighbour that is built.
- Goes through `Main2`, not the trigger path: write the hero record, save the level being left,
  build the new level from the session, build the hero from the record, place it.
- The hero arrives a little inside the new level, so it cannot bounce on the line.
- Shown as a clear red line along a crossable border, in the level. No minimap line (there is no minimap).
- An edge with no built neighbour is a wall, on every level. No line.
- Enemies and units treat every border as a wall in the first version. Leaving while on the throne
  leaves the throne first.
- Past the edge the screen is black today. First version: left black. Drawing the neighbour's
  small picture dimmed is a later improvement, shown to Douglas as a picture before it is built.

### 5.5 Level state
- A level's state is written on leaving and read on entering. A level you are not in is frozen.
- Written as "what differs from the map": map objects removed, objects added in play.
- Everything saved has a lasting id: the map's own object id, or an id given when it is created.
  Items get an id each from the first save, so trade later needs no migration.
- Timers are stored as time remaining.
- Built as two methods on the level (write state, read state), so the server can use them unchanged.
- First version: enemies, opened chests, items on the ground. Bases, units and resources follow.

### 5.6 World map screen and unlock
- The region's painting; areas outlined, their built levels inside. Visited: lit, selectable.
  Not visited: dark. Not built: no outline.
- A hero has a starting level, set per hero in the world file. At first only that one is visited.
- Unlock: a level opens when the hero first walks into it. Story (own plan) can lock a border.
- Entering from the world map puts the hero on that level's last spawn point walked on.

### 5.7 Death in Adventure
- The hero returns to the last valid spawn point it walked on, as with the town in Diablo 2.
- The level stays as it is; no reload of an older save.
- Spawn points are marked in the level. Which points count may become more dynamic later.
- Today's death menu (restart / main menu) stays for Single map.

### 5.8 Modes in this plan
- **Skirmish** offline with no opponents: today's free play. Against AI: after the opponent AI plan.
- **Stronghold**: waves attack a point; lost when it falls. There is no wave spawner yet; the
  spawner's spawn areas and limits are the hooks (review).
- **Arcade**: score for kills and objectives; ends on death or a timer. Score table kept in progress.
- Scores, wave sizes and timers are set in the step's own plan.

### 5.9 Lobby and server
- One lobby screen for Single map. Each seat: you / AI (with a difficulty) / open / closed. The AI
  option is hidden until the opponent AI exists.
- The host picks level, mode, hero rule and the Fresh starting level.
- Alone: the lobby starts the level on this computer. With an open seat: today's online lobby.
- Online in this plan is co-op only: Stronghold, Arcade, free play. Fresh heroes only.
- The server takes any level that lists an online mode. It needs changes in the server, the
  launcher and the Nakama lobby module.
- The server skips art it never draws, then RAM is measured, Nakama and Postgres included.
- Client and server exchange a content version, so both load the same maps and items.

### 5.10 Money
- Gold: inside a game, as now. On the hero record for a journey.
- Faction resources: inside the base-building side, as now.
- Coin: separate, kept between games, server ledger. Own plan.

## 6. Build order

Each step leaves the game playable. Each gets its own plan first.

| # | Step | Needs | Done when |
|---|---|---|---|
| 0 | Measure | — | Written down: time to start level 13 and level 15 in the game; peak RAM of the server building one; whether the server loads the painted ground. Douglas says what crossing time is acceptable. |
| 1 | Menu and session | — | New title menu. Single map: hero → attributes → level cards → level, as Start Game does now. Host / Find, create, join, start work as Play online does now. |
| 2 | Hero record and save | 1 | A hero written and rebuilt is the same (attributes, experience, level, gold, items, gear). Quit and Continue returns it. Killing the game during a save loads the backup. |
| 3 | Crossing proof on area 07 | 0, 2 | 07/01 and 07/03 are playable at 07/02's scale (rough art is enough). Placement files for all three. Walk 07/01 → 07/02 → 07/03 and back; the hero keeps everything; the red line shows; no bounce; the edge is a wall elsewhere. |
| 4 | Level state, first version | 3 | Kill enemies, open a chest, drop an item in 07/02; cross and return; all three are as left. Same after quit and Continue. |
| 5 | World map, unlock, spawn points | 4 | Adventure opens the Frostreach map; only visited levels can be entered; a new hero starts on its starting level; death returns the hero to the last spawn point walked on. |
| 6 | Stronghold, Arcade, match end | 1 (score table: 2) | Each playable on one level; a result screen ends the match; score kept. |
| 7 | Lobby seats; server takes any level | 1, 0 | A co-op match on a level other than 6, hosted from the new lobby; RAM per match written down. |
| 8 | Friends and messages | 1 | Two accounts find each other by name, add each other, exchange messages in the game. |

Steps 6, 7 and 8 do not depend on steps 2-5 (except the score table) and can run beside them in
another folder.

## 7. Own plans, later

Each is too big to be a step. What this plan fixes for them now: the session kinds, the hero
record, one record per level, the storage interface, ids on items, story flags in progress.

| Plan | Needs from here | Main work found by the reviews |
|---|---|---|
| Opponent AI | 6 | Must drive the base-building side and attacks. Built in steps: build and defend, then attack. |
| Online Skirmish | 7 | Bases and units synced by the server; player against player. Neither exists. |
| Story | 5 | Objectives (today a stub), cutscenes (none), content per hero. Builds on the dialogue flags. Decides when a level starts a Stronghold or Arcade event. |
| Server owns the hero | 2, 7 | Server loads the hero record, works out damage, grants experience, items and gold, writes it back. Opens Carried heroes online. |
| Shared Worlds | 4, 7, server owns the hero | One server process per level, started on demand. Launcher: join a running level, save before stop, no time limit. One owner of a hero at a time across a crossing. RAM decides how many levels run. |
| Trade and coin | server owns the hero | Swap in one server transaction. Coin on the ledger: every change through one server function with a row (who, how much, why, when), applied once. A chain can replace the storage later. |

## 8. Decisions

Settled by Douglas, 2026-12-07:
- Coin: server ledger, a chain left possible later. **Separate from gold**; kept between games.
- Border: found automatically from the world plan; shown as a clear red line.
- Saves: one format on this computer and on the server. Offline and online heroes separate.
- Death in Adventure: back to the last valid spawn point walked on.
- Crossing is tested on area 07's three pieces, newest art of each.
- The plan is split: section 7's items get their own plans.
- Online Skirmish later; online is co-op for now.

Taken as agreed (Douglas answered "ok" to the reworked plan and its open list, 2026-12-07):
- Unlock: a level opens when the hero first walks into it.

Decided in the plan, not by Douglas; say so if wrong:
- Past the edge of a level: black in the first version.
- A hero is a named hero of a class, one per save slot, several slots.

Open:
1. **Crossing time** that is acceptable. After step 0's numbers.

## 9. Risks

- Level size. If a crossing takes many seconds, or the server needs about 1 GB per level, steps 3
  and 7 change shape. Step 0 answers this first.
- 07/01 and 07/03 are not built. Step 3 waits on them.
- Scale. Levels built at other scales need a rebuild to join Adventure.
- Saves must survive game updates. Version and upgrade steps are in from the first save.
- Two sets of rules (alone / on the server) already exist for experience, loot, pickups and death
  (review). The hero record and the level's write/read methods are shared so they do not drift further.

## 10. Not checked

- Everything marked (review).
- Whether 07/01, 07/02 and 07/03 share clean edges once placed.
- Whether enemies can attack a structure (Stronghold).
- Nakama friends and messages against our server version (3.42, from its documentation).
- Steam's rule on its live page.

## 11. Odd things seen in the code (not changed)

- `Level4_tmxdev.start_map` sets `persistent_enemy_data = {}` on every call.
- `Level4_tmxdev` defines `save_enemy_states` twice; the second replaces the first.
- `check_triggers` multiplies the trigger's own landing position by the tile size in place.
- `start_map` resets the trigger cooldown that `check_triggers` has just set (review).
- These four sit on the trigger path, which does not run today.
- Levels 14 and 15 are registered on `main` but their folders are not in the main folder.
- `register_level.py` adds a level by editing Python source with regular expressions.
- `Server/NOTES_multiplayer.md`, "Where things stand", is out of date (lobby, launcher, tickets exist).
- Level-up gives 20 attribute points; a new hero gets 10 (review).

## Log

- 2026-12-07: plan written from a read of the menu, level, trigger, server and world-plan code on `main`.
- 2026-12-07: Douglas settled coin (ledger), border look (red line), separate heroes, one save format.
- 2026-12-07: four reviews (two Sonnet, Opus medium, Opus high). Main findings: a level is a piece
  of an area, not an area; no built neighbours and no placement data; level size unmeasured; the
  server does not own the hero or sync bases; level state has no ids.
- 2026-12-07: reworked. Two session kinds; step 0 (measure); crossing proof on area 07; six items
  moved to own plans; Douglas's answers on coin, death, test area, split, Skirmish.
- 2026-12-07: open list closed except crossing time: unlock on first walk in; black past the edge;
  named hero per save slot.

## Tried and dropped

- Level = one of the 25 areas. Wrong: a level is a piece of an area.
- Three independent choices (where / mode / hero rule). Not independent; replaced by match and journey.
- Border crossing on the `Trigger` / `start_map` path. Loses hero and level state; crossing goes through `Main2`.
- Red line on the minimap. There is no minimap.
- Hand-placed triggers for doors. Interiors are already entered in place (review).
- Coin = the existing gold. Douglas: the coin is something else, kept between games.
