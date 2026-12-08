# Master plan: game modes and adventure

Written 2026-12-07. Third version: after two review rounds and Douglas's answers (section 8).
Douglas answered the review points in chat; he has not read this document. Nothing is built.

This is the map of the change. It is adapted as we build. Each step in "Build order" gets its own
smaller plan in this folder (`PLAN_<step>.md`), checked by Douglas before any code.

Lines marked (review) come from a reviewer's reading and were not checked a second time.

## 1. Words

| Word | Meaning |
|---|---|
| Area | One of the 25 parts of the Frostreach world map (`levels/Frostreach/proposed_25_level_areas.csv`). The level tools call it a chunk. |
| Level | One playable map. A level is a **piece of an area**, named area/piece: 07/02. An area has several. |
| Art build | One picture of a level. 07/02 has three (levels 13, 14, 15). A level has one art build in use. |
| World map | The painted picture of a whole region. |
| Border | The line where one level ends and a neighbour begins. |
| Single map | Menu entry: play one level, one mode, then it is over. |
| Adventure | Menu entry: one player's saved journey across the world map. |
| Shared World | A saved Adventure world on the server that many players are in at once. Not the world map. Own plan, later. |
| Mode | The rules of a match: Skirmish, Stronghold, Arcade (section 5.8). |
| Hero rule | Fresh: every hero starts at the same hero level, set by the host. Carried: you bring your saved hero. |
| Seat | One place in a lobby: you, an AI, an open place for a person, or closed. |
| Hero | A named hero of a class, kept in a save slot. |
| Hero record | Everything about a hero that is kept (section 5.2). |
| World file | One tracked file per region: every level, where it sits, its borders (section 5.3). |
| Spawn point | A place the hero returns to on death. The last one walked on counts. |
| Gold | Money inside a game. Exists today. |
| Coin | The managed currency, kept between games, on a server ledger. Not gold. Own plan, later. |

## 2. What exists today

Read on `main` and in the level folders, 2026-12-07.

Menus and flow
- Title menu: `Start Game`, `Play online`, `Local co-op (dev)`, `Settings` (`Code/StartMenu.py`).
- Start Game: hero (`PlayerSelection`) → attribute points (`PlayerConfiguration`) → level cards
  (`LevelSelection`) → level. One flow in `Code/Main2.py` (`_state_*`, `start_level`).
- A level card shows when its picture exists in `Graphics/Level/`. The card grid holds 12.
- A "hero" today is a character class picked on the hero screen. Nothing of it is kept.

Hero
- No save. Experience, level-up, gold and an inventory exist inside a level and end with it.
- The hero's state is spread out: `Player`, a second attribute object on the player, a stats dict
  shared with `Main2`'s attribute screen, the upgrade cost (review).
- Every level build hands out start gear and lays the floor items again (review).
- Dialogue flags and an NPC shop window exist (`Code/dialogue/`). Flags are rebuilt on every level start.
- No objective system; the dialogue's quest commands are stubs.

Levels
- Area 07 has three pieces: 07/01, 07/02, 07/03
  (`generated/world_levels/frostreach_frame/subs/07/plan.csv`, main folder only). In that plan the
  pieces share exact edges (review).
- All three went through the same pipeline (`tools/painted_map_pipeline/level_upscale/` on
  `feat/level-upscale`, its `RUNBOOK.md`): Leonardo ×4, then the open-source pass 1 (Flux), same
  map size 23250×12750, same scale 82.6 game px per world-map px.
  - 07/02: finished and published as level 15 (`frostreach_07_02_refined`).
  - 07/01 and 07/03: pass 1 run 2026-12-06, level files written. No published level folder found.
- Level 13 (`bitter_floe_7x6_play`) is an older 07/02 at another size. It stays out of Adventure.
- The folders of levels 14 and 15 are in `..\Pixel-Realm-leo-level`, not in the main folder.
  Level folders are not in git.
- Sunspine (level 12) is 19/01, at the same scale 82.6.
- Nothing records where a built level sits on the world map. The numbers to work it out are on
  disk in the level tools' files (review).
- A built level's land stops short of the plan's shared edge: between two neighbours' land there is
  a black band, up to about 1,000 px (review).
- No level has a wall at its land edge. The hero camera does not stop there either.
- One level's painted ground is about 1 GB in memory (comment in `tmx_layout_manager.py`).
- No minimap.

Crossing and level state
- `Trigger` and `Level4_tmxdev.check_triggers` reload a level through `start_map`. The loader in
  use never creates a trigger, so this path does not run today.
- That path empties the kept enemy state, drops the hero's base stats, and leaves the game thinking
  it is in the old level.
- Enemy state is written every frame and never read back by the loader in use.
- Enemy spawn areas refill on timers near the player (review).
- Bases, units, resources and items have no lasting ids to save them by (review).

Online
- Sign in → Find / Create → Lobby (seats, chat, ready, hero pick) → match. Nakama 3.42; the lobby is
  a TypeScript module (`deploy/nakama/src/lobby.ts`), 4 human seats.
- The launcher starts one `Server/server.py` process per match and gives signed tickets. Only
  level 6 is allowed (`MP_MAPS`).
- The server builds the real level without a window (`Server/headless_level.py`).
- The server decides deaths, drops and who gets a pickup. The client reports its own hit damage and
  its own health. Experience and gold are worked out on each client.
- The same rule exists twice in places: once for playing alone, once for the server
  (`is_server` / `mp_client` appear 45 times in `Level4_tmxdev.py`, `Main2.py`, `Spawner.py`).
- Bases and units are not synced (review).
- No match end: a match stops on time or when empty.
- No opponent AI. No wave spawner. No friends or messages between players.

## 3. Target menu

```
Title
├─ Adventure       Continue · New (hero → attributes → world map → start level) · Load (save slots)
├─ Single map      hero → level → mode → hero rule → play        (lobby with seats from step 7)
├─ Worlds          (greyed: own plan)
├─ Social          sign in → friends · messages · Trade (greyed: own plan)
└─ Settings
```

- Today's `Start Game` becomes Single map with no opponents. Nothing is lost.
- Today's `Play online` becomes the online side of Single map: Host or Find.
- `Local co-op (dev)` stays, shown only with a dev flag (a change: it is always shown today).
- An entry is greyed until its step is built. Adventure opens at step 5. Until then a dev flag
  loads a save slot straight into a level, for steps 2-4.

## 4. Two kinds of session

| Kind | Holds | Used by |
|---|---|---|
| Match | level, mode, hero rule, seats | Single map, alone or online |
| Journey | world, save slot, where the save lives (this computer / server) | Adventure; later Shared Worlds |

- Both start a level the same way: level, hero record, entry place, rules. `Main2.start_level`
  takes those instead of a bare level number. The server gets the same.
- A level is named by its piece ("frostreach/07/02"), not by a number. Saves are keyed by piece.
- Entry place: a start place (match), a spawn point, or a border arrival (journey).
- Rules can be set by either kind: a journey level can start a Stronghold defence or an Arcade
  trial as an event. This is how Adventure gets game modes. Story (own plan) decides when.
- Hero rule exists only on a match.

## 5. Design

### 5.1 Mode table, level table, match end
- One data file lists the modes: id, name, what it needs from a level, how it ends (won, lost).
- Per level: the modes it supports, start places, the defended point for Stronghold.
- Start places come from the map (each faction's throne is one). The lobby lists them.
- A match ends with a result screen: outcome, score, back to the lobby or the menu. Online, the
  server decides the end.
- Quitting a Single map match ends it. The level is not saved. The hero is (5.2).

### 5.2 Hero record, hero rules, save
The hero carries everything, everywhere. This needs a contained refactor, done in step 2.

Hero record
- One function writes it from a live hero; one builds a live hero from it. Saving, crossing,
  match start and later the server all use these two.
- Holds: class, name, attributes, experience, hero level, unspent points, upgrade cost, gold,
  items, gear, belt, health, energy, wounds, "start gear given", an id and a revision number.
- The record is a copy, never a shared object. Start gear is given once, by the flag.
- **Carried**: a Single map match played with a saved hero writes the hero back at match end.
  Everything carries: experience, hero level, gold, items, gear.
- **Fresh**: the hero is built at the host's hero level for the match and thrown away after.
- The attribute screen: a new hero spends its starting points once. Level-up points are spent
  when earned. A Fresh hero gets the screen every match.

Hero rules in one place (the refactor)
- Everything that changes a hero (experience, level-up, gold, pickups, gear, death) moves into one
  module that playing alone and the server both call. Today parts exist twice.
- The stat formula moves out of the attribute screen into a plain function.
- Not in this plan: the server working out damage itself. That is "Server owns the hero" (section 7).

Save
- Three kinds of record: the hero; progress (visited levels, last spawn point, story flags, score
  tables, the world's clock); one record per level for level state.
- One save slot = one hero and its journey. Several slots.
- Behind one storage interface with two back ends: files on this computer now, the server later.
  Same JSON shape in both. The interface writes several records as one change (hero and level at a
  crossing), so a crash cannot copy or lose an item.
- Offline and online heroes are separate. An offline hero never goes online.

Safety
- JSON with a version number; old saves are upgraded by small steps; one old save kept as a test
  for each step.
- Written to a temporary file, flushed, renamed over the old one; previous file kept as a backup;
  a checksum so a damaged file is noticed and the backup used.
- Saves live in the user's data folder, not the game folder.
- Everything is stored by id. An id that no longer exists: drop it, log it, never crash.
- Each level record names the version of its level (a hash of the map file and its placement).
  Level changed: drop that level's state, keep the hero and progress.
- In Adventure: autosave on crossing, on reaching a spawn point, on quit.

### 5.3 Where a level sits, and where its files live
- The world file (tracked in git) holds, per level: piece id, the art build in use, map size, the
  numbers that convert a level position to world-map px, the piece's outline from the split plan,
  and the land outline traced from the built ground.
- Borders come from the split plan's shared edges, not from the built pictures.
- One scale per region: 82.6 for Frostreach. A level at another scale stays out of Adventure.
- A border may be "by boat" in the area plan (18 ↔ 24). Not a walking border.
- Not checked: whether pieces of neighbouring **areas** share exact edges, since each area is split
  on its own. Checked when a second area joins.
- Level folders: one central place, to decide (section 8). Recommended: the main folder's `levels\`;
  the publish step writes only there; the world file lists each level's folder and hash, so a
  missing or stale level is reported at start, not found by a crash.

### 5.4 Border crossing
- Found automatically: the hero enters a crossing strip, the part of the land edge near a border
  whose neighbour is built.
- Goes through `Main2`, not the trigger path: write the hero record, save the level being left,
  **release the old level**, build the new one, build the hero from the record, place it. Behind a fade.
- Arrival: the hero's position is converted to the neighbour, moved onto the neighbour's land,
  then a little inward. The strip cannot fire again until the hero has left it.
- Shown as a clear red line along the crossing strip, in the level.
- Everywhere else the land edge is a wall: at load, an invisible ring of blocking tiles along the
  land outline. Stops the hero, enemies and units, and works unchanged on the server.
- Enemies and the hero's units do not cross in the first version. Leaving while on the throne
  leaves the throne first.
- Past the edge the screen is black in the first version.
- The world's clock and weather are kept across a crossing (they reset on a level build today).

### 5.5 Level state
- A level's state is written on leaving and read on entering. A level you are not in is frozen.
- **Killed enemies stay dead.** So spawn areas' counts and timers are saved too.
- Written as "what differs from the map": map objects removed, objects added in play.
- Everything saved has a lasting id: the map's own object id, or an id given when it is created.
  Items get an id each from the first save.
- Floor items are map objects in level state, so they are not laid again on each build.
- Timers are stored as time remaining.
- Built as two methods on the level (write state, read state), so the server can use them unchanged.
- First version: enemies, spawn areas, opened chests, items on the ground. Bases, units and
  resources follow.

### 5.6 World map screen and unlock
- The region's painting; areas outlined, their built levels inside. Visited: lit, selectable.
  Not visited: dark. Not built: no outline.
- A hero class has a starting level, set in the world file. At first only that one is visited.
- A level opens when the hero first walks into it. Story (own plan) can lock a border.
- Entering from the world map puts the hero on that level's last spawn point walked on; if none,
  the place it last arrived; if none, the map's own start.

### 5.7 Death in Adventure
- The hero returns to the last valid spawn point it walked on, as with the town in Diablo 2. If
  that is in another level, that level is loaded.
- The level stays as it is; no reload of an older save.
- Spawn points are marked in the level. Which points count may become more dynamic later.
- Today's death menu (restart / main menu) stays for Single map.

### 5.8 Modes in this plan
- **Skirmish** with no opponents: today's free play. Against AI: after the opponent AI plan.
- **Stronghold**: waves attack a point; lost when it falls. Needs a wave spawner (none today) and
  enemies that attack a structure (not checked).
- **Arcade**: score for kills and objectives; ends on death or a timer. Score table kept in progress.
- Scores, wave sizes and timers are set in the step's own plan.

### 5.9 Lobby and server
- One lobby screen for Single map, from step 7. Each seat: you / AI (with a difficulty) / open /
  closed, and picks its hero and its start place. The AI option is hidden until the AI exists.
- The host picks level, mode, hero rule and the Fresh hero level.
- Alone: the lobby starts the level on this computer. With an open seat: today's online lobby.
- Online in this plan is co-op only: Stronghold, Arcade, Skirmish with no opponents. Fresh heroes only.
- The server takes any level that lists an online mode. Changes in the server, the launcher and the
  Nakama lobby module.
- The server skips art it never draws, then RAM is measured, Nakama and Postgres included.
- Client and server exchange a content version, so both load the same levels and items.

### 5.10 Money
- Gold: inside a game, as now; on the hero record.
- Faction resources: inside the base-building side, as now.
- Coin: separate, kept between games, server ledger. Own plan.

## 6. Build order

Each step leaves the game playable. Each gets its own plan first.

| # | Step | Needs | Done when |
|---|---|---|---|
| 0 | Measure | — | In this plan's Log: time to start level 15 in the game; RAM after one build and after three restarts from the death menu; peak RAM of the server building it, and whether it loads the painted ground. |
| 1 | Menu and session | — | New title menu. Single map plays as Start Game does now, started through the new session. Host / Find, create, join, start work as Play online does now. Greyed entries show. |
| 2a | Hero record and hero rules in one place | — | A hero written and rebuilt has the same fields, compared field by field. Start gear is given once. The single-player and server paths call the same hero functions; the test suite passes as before. |
| 2b | Save files, slots, Continue | 1, 2a | Quit and Continue returns the hero. Several slots. Killing the game between the temporary write and the rename loads the backup. A damaged file is noticed. A Carried Single map match writes the hero back. |
| 3a | Area 07 levels and the world file | — | 07/01 and 07/03 published as playable levels from their pass 1 pictures. All three in the central levels place. World file for area 07. One overview picture for Douglas: the three plan outlines, land outlines and the gaps along each border. |
| 3b | Crossing | 0, 2a, 3a | Walk 07/01 → 07/02 → 07/03 and back. The hero record is the same before and after each crossing. Red line shows. The hero lands on land. No second crossing fires until the hero leaves the strip. The land edge is a wall everywhere else. RAM does not grow over ten crossings. |
| 4 | Level state, first version | 2b, 3b | In 07/02: kill enemies, open a chest, drop an item; cross and return; enemies stay dead, the chest is open, the item is where it was. Same after quit and Continue. (Needs test enemies and a chest placed in the level.) |
| 5 | World map, unlock, spawn points, death | 4 | Adventure opens the world map with area 07's three levels; only visited ones can be entered; a new hero starts on its class's starting level; death returns the hero to the last spawn point walked on, in another level too. |
| 6 | Stronghold, Arcade, match end | 1 (score table: 2b) | First: check enemies can attack a structure. Then each mode playable on one named level; a result screen ends the match; score kept in progress. |
| 7 | Lobby seats; server takes any level | 0, 1, 6 | A co-op match on a named level other than 6, hosted from the new lobby; RAM per match in the Log, Nakama and Postgres running. |
| 8 | Friends and messages | 1 | First: check Nakama's friends and messages on our server. Then two accounts find each other by name, add each other, exchange messages in the game. |

- 0, 1, 2a and 3a can start now, side by side.
- 6, 7 and 8 do not depend on 3-5 and can run beside them in another folder.

## 7. Own plans, later

Each is too big to be a step. What this plan fixes for them now: starting a level from (level,
hero record, entry place, rules); the hero record with id and revision; hero rules in one module;
one record per level; the storage interface that writes several records as one; ids on items;
story flags and the world's clock in progress; levels named by piece.

| Plan | Needs from here | Kept from Douglas's brief and the reviews |
|---|---|---|
| Opponent AI | 6, 7 | Drives the base-building side and attacks. Built in steps: build and defend, then attack. Runs on the match server too. |
| Online Skirmish | 7 | Bases and units synced by the server; player against player. Each seat picks a hero and a faction; AIs and people mixed. |
| Story | 5 | Per hero. Objectives that set flags which change a level; small cutscenes; kept in the save. Decides when a level starts a Stronghold or Arcade event. Builds on the dialogue flags. |
| Server owns the hero | 2a, 7 | Server loads the hero record, works out damage, grants experience, items and gold, writes it back. Opens Carried heroes online. |
| Shared Worlds | 4, 7, server owns the hero | Menu: sign in, list / create / join, hero, world map. Owner, members or password, limit. One server process per level, started on demand; join a running level; save before stop; no time limit; one owner of a hero at a time across a crossing. RAM decides how many levels run. |
| Trade and coin | server owns the hero | Trade: two players offer, both confirm, one server change. Market after that. Coin: earned by an in-game mining act; every change through one server function with a row (who, how much, why, when), applied once; a chain can replace the storage later, for a store other than Steam (Steam's reported rule bans games that issue or allow exchange of cryptocurrencies or NFTs). |

## 8. Decisions

Settled by Douglas, 2026-12-07:
- Coin: server ledger, a chain left possible later. Separate from gold; kept between games.
- Border: found automatically from the world plan; shown as a clear red line.
- Saves: one format on this computer and on the server. Offline and online heroes separate.
- The hero carries everything, across a crossing and out of a Carried match.
- Death in Adventure: back to the last valid spawn point walked on.
- Killed enemies stay dead.
- Crossing is tested on area 07's three pieces, in their newest art (Leonardo, then pass 1).
- Release the old level before building the next.
- The plan is split: section 7's items get their own plans. Online Skirmish later; co-op for now.
- A level opens when the hero first walks into it (his "ok" to the recommended list).
- A crossing shows a loading screen; its length is not a blocker (after step 0's 25 s). The memory
  that grows on every level build still has to be fixed in the crossing step.
- Greyed menu entries cannot be selected until built: as intended.

Decided in the plan, not by Douglas; say so if wrong:
- Past the edge of a level: black in the first version.
- A hero is a named hero of a class, one per save slot, several slots.
- Enemies and the hero's own units do not cross a border in the first version.


Open:
1. **Central place for level folders** (and other big assets not in git). Recommended in 5.3.

## 9. Risks

- Level size. If a crossing takes many seconds, or the server needs about 1 GB per level, steps 3b
  and 7 change shape. Step 0 answers this first.
- The gap between neighbours' land. Step 3a's picture shows how wide it is before 3b is planned.
- The hero-rules refactor (2a) touches the level's core loop. It is checked with the test suite,
  before and after.
- Saves must survive game updates. Version and upgrade steps are in from the first save.

## 10. Not checked

- Lines marked (review).
- Whether level 15's picture sits on the map exactly as 07/02's plan outline says. Step 3a's picture settles it.
- Whether enemies can attack a structure.
- Nakama friends and messages on our server.
- Steam's rule on its live page.

## 11. Odd things seen in the code (not changed)

- The trigger path (does not run today): `start_map` empties `persistent_enemy_data` and resets the
  trigger cooldown just set; `save_enemy_states` is defined twice; `check_triggers` multiplies the
  trigger's own landing position in place.
- Levels 14 and 15 are registered on `main`; their folders are not in the main folder.
- `register_level.py` adds a level by editing Python source with regular expressions.
- `Server/NOTES_multiplayer.md`, "Where things stand", is out of date.
- Level-up gives 20 attribute points; a new hero gets 10.

## Log

- 2026-12-07: plan written from a read of the menu, level, trigger, server and world-plan code on `main`.
- 2026-12-07: Douglas settled coin (ledger), border look (red line), separate heroes, one save format.
- 2026-12-07: review round 1 (two Sonnet, Opus medium, Opus high). A level is a piece of an area;
  no placement data; level size unmeasured; the server does not own the hero or sync bases; level
  state has no ids. Reworked: two session kinds, step 0, crossing proof on area 07, six own plans.
- 2026-12-07: review round 2 (two Sonnet, Opus high). Built neighbours' land does not touch;
  borders from the split plan; no walls anywhere; hero record gaps; steps 2 and 3 split.
- 2026-12-07: Douglas: everything carries; killed enemies stay dead; release the old level first;
  all three 07 pieces are already through Leonardo and pass 1; a central place for assets is needed.

- 2026-12-07: step 0 measured (level 15, this PC, GTX 1050; scratch scripts, one run each; other
  game windows were open at the time, so times are upper bounds):

  | What | Seconds | RAM after (MB) | Peak (MB) |
  |---|---|---|---|
  | Game, level 15, first build | 25 | 2,836 | 4,057 |
  | Game, level 15, 2nd / 3rd / 4th build in the same run | 24 / 59 / 66 | 3,754 / 4,439 / 5,796 | 6,120 / 6,120 / 6,991 |
  | Game, after dropping the level and collecting | – | 3,699 | – |
  | Server, level 15 | 43 | 2,698 | 3,829 |
  | Game, level 6 | 12 | 784 | 845 |

  - A crossing as built today is about 25 s. Douglas to say what is acceptable (section 8).
  - The old level is held while the new one builds, and about 3.7 GB is never given back.
    Releasing the old level first (5.4) is needed, and what still holds the memory must be found.
  - The server loads the painted ground (no server check in the loader; `painted.png` 23250×12750
    = 1.19 GB decoded). One level does not fit the 3 GB Linode until the server skips the art (5.9).
  - Level 15 does not build in a new folder: 12 `Graphics/Standard_Items/outfits/barb_weapons_*.png`
    floor-item pictures are missing there (the scripts used placeholders).
- 2026-12-07: step 1 built on `feat/menu-session` (`..\Pixel-Realm-menu-session`): new title menu,
  Single map → Play alone / Play online, level start from `game_session.Match`.
  `tests/test_m5_polish.py` 6 passed; framebuffer pictures of the main list and Single map's list
  looked at; level 6 started and restarted through the session by a scratch script.

- 2026-12-07: step 2a built on `feat/hero-record` (on top of `feat/menu-session`), four commits:
  `Code/hero_rules.py` (experience, level-up, points, upgrades, gold, pickups),
  `Code/hero_record.py` (write / apply), start gear by flag, `start_level` builds the hero from a
  record with his own copy of the stats.
  - The record also carries conditions, venoms and warmth, as time left.
  - Fixed: level-up applied an old copy of the stats and counted strength and agility twice
    (attack 102 where 62 is right, in the new test); upgrades survived a death restart through a
    shared dict.
  - Not done: one shared loot roll. The four copies give different results (chest scatter draws
    random numbers between the item roll and the gold roll; the server keeps unknown item ids).
  - Not done: `Server/headless_level.py` still builds the hero the old way.
  - Checks: 8 pytest files, 4 failed / 46 passed before and after each commit (the 4 fail on the
    unchanged code); new `test_hero_rules.py` 6 passed, `test_hero_record.py` 5 passed.
    `test_suite.py --headless`: 2 FAIL (`knockback_mass`, `plate_stops`), 5 PASS, 10 PROBE; the
    same 2 FAIL with the same numbers on unchanged `main` code (run in `..\Pixel-Realm-area07`).
- 2026-12-07: step 3a on `feat/area07-levels` (`..\Pixel-Realm-area07`): 07/01 and 07/03 published
  from their pass 1 pictures as levels 16 and 17 (about 2 min each); each started once in the game
  (22 s, 20 s). Draft world file `levels/Frostreach/world_frostreach_07.draft.json`.
  - Each built picture sits exactly on its piece's canvas (best fit: scale 1.000, shift 0; land
    overlap with its compose 0.995-0.999). The shift between neighbours has no residual on the
    shared vertices: 01→02 (−280, +6796), 02→03 (−9840, −2034), 01→03 (−10121, +4762) game px.
  - Border with land within 300 game px on both sides: 01|02 67 % (07/02's land sits back
    160-520 px), 02|03 99 %, 01|03 88 % (07/01's east tip stops up to 776 px short).
  - Not done: the tool that builds the world file (scratch scripts so far); the card pictures of
    16 and 17 (a small folder does not stage pictures).
  - Clash at merge: number 16 and cell row 3 column 2 are also used by the uncommitted Sunspine
    Refined in the main folder.

- 2026-12-07: assets rule added to `docs/WORKTREES.md`; levels 14-17 hard-linked into the main
  folder's `levels\Frostreach\`.
- 2026-12-07: step 3b built on `feat/crossing` (`..\Pixel-Realm-area07`; `feat/area07-levels` plus
  `feat/hero-record`), seven commits: `Code/world_file.py`, wall ring along the land outline,
  crossing strips, red line, the crossing through `Main2` with a `Journey` session and the gate as
  loading screen (destination's name on it), `PRCH_START_LEVEL`, GPU textures freed with the level.
  - Try: from `Code`, `$env:PRCH_START_LEVEL='16'` then `.\sprite_venv\Scripts\python.exe Main2.py`;
    in level 16 stand at (5560, 4750) and walk up into the red line.
  - Checked by scratch scripts through pygame's event queue: all three borders cross and land on
    land 150 px inside; no bounce back while standing 180 frames; back across after leaving the
    strip; the ring stops the hero away from a strip; hero record equal field by field over ten
    crossings except warmth (still changing during the build, by up to 0.05); clock and weather
    carried. Build time per crossing 13-35 s (115 s once, right after a cold start).
  - Memory over six crossings: before the fix 4.0 → 7.3 GB (peak 9.8); after, 4.0 GB every hop
    (peak 6.8, flat). Cause: GPU textures were never deleted.
  - Server path: level 15 built headless has the ring (19 of 19 edge points blocked).
  - Tests: 26 passed (17 before, plus `test_world_file.py` 7 and `test_land_edge.py` 2).
  - Numbers chosen, to confirm: `CROSSING_REACH` 300, `CROSSING_ARRIVAL_MARGIN_PX` 150,
    `LAND_WALL_THICKNESS_PX` 40, `LAND_WALL_PIECE_PX` 200, `STRIP_SAMPLE_PX` 20,
    `CROSSING_TOUCH_SLACK_PX` 8, line (230, 30, 30) 10 px wide.
  - Not done: leaving the throne on crossing (crossing is blocked while seated); the level timer
    still resets on a build; no play-through by hand yet.
  - Seen, not fixed: an obstacle added after the map is built can be missed by the quad tree when
    it straddles a boundary; the pathfinding grid ignores the map's own walls (same id −1); the
    quad tree's sub-areas are built the wrong size; the spray module holds the old camera group
    until the next level's first frame.

- 2026-12-08: step 2b built on `feat/save` (on top of `feat/crossing`), four commits:
  `Code/save_store.py` (slots, checksummed JSON, all-or-nothing commit, backup, upgrade steps,
  newer saves refused), the world's start in the world file, the weather's clock as plain data,
  Adventure on the title menu (Continue / New / Load), autosave after a crossing, on leaving to the
  menu and on window close, Restart after death loads the last save.
  - Change to the plan: Adventure opens now, not at step 5. The world map screen is still step 5.
  - Saves: `%APPDATA%\Pixel Realm Combat Heroes\saves\slot_NNN\`; `PRCH_SAVE_DIR` overrides.
  - Checked by scratch scripts: New → cross → leave → new process → Continue: same place, 52 hero
    fields and the clock equal; killed mid-commit, Continue loads the whole earlier save; Restart
    after death returns the saved hero; window close saves. Tests 45 passed (26 before).
  - Chosen in the build, to confirm: a dead hero is never saved; a save standing in a level no
    longer in the game resumes at the world's start; a new hero is named after its class.
  - Not done: a way back to the menu while alive (`leave_to_menu()` exists, nothing calls it);
    the Load list does not scroll; a saved hero in a Single map match.
  - Seen, not fixed: the attribute screen's Ready needs all 10 points spent.

- 2026-12-08: step 4 built on `feat/level-state` (on top of `feat/save`), two commits:
  `Code/level_state.py` and `Level4.write_state` / `read_state` (enemies, spawn-area timers,
  opened chests, ground items, floor items; lasting ids `map:` / `floor:` / `run:`; version = hash
  of `map.tmx` + world entry); Main2 writes the left level in the same commit as hero and progress.
  - Checked in the game by scratch script: 5 enemies spawned in 15, 2 killed, 1 hurt, chest opened,
    item taken, coin dropped; after 15 → 16 → 15 and after Continue in a new process, all as left.
    `_cross` called directly, not by walking. Tests 52 passed (45 before), `test_level_state.py` 4.
  - Open (Douglas): spawn areas keep their timers, so killed enemies never return by id, but an
    area still spawns new enemies when its timer fires. Stopping that is a new rule.
  - Left out: bases, units, resources, neutrals, flyers, traps, enemy facing / conditions.
- 2026-12-08: Douglas played it by hand: works. Settled: spawn areas keep refilling on their timer
  (as now); crossing numbers (300 / 150 / 10 px) fine; a save in a removed level resumes at the
  start. Wanted: an in-game way to exit to the menu; death counts and other hero stats kept.
- 2026-12-08: correction: a minimap exists, on branch `feature/minimap-fog` (81a9271c, 7 Nov,
  `Code/minimap.py` with fog of war, a Map page in settings, tests), never merged into `main`.
  Section 2's "No minimap" was read on `main` only. Step 5's plan: `PLAN_step5_world_map.md`.
- 2026-12-08: minimap merged on `feat/minimap` (d369bfb4, from `feat/level-state`). Checked it is
  the only and newest minimap: one commit on any branch, remote or stash (an unreferenced
  ea1e7f76 has the same files); no minimap file in any checkout's `Code`; the Cursor plan
  `minimap_fog_of_war_3ec5cf5d` has every todo done and the branch has its last step (no level-select
  picture). Conflicts: Settings menu restyled since, so the Map page was rebuilt in today's look;
  one level release frees the minimap's textures; `is_dead` is a flag now (the minimap called it).
  - Tests: 62 run; `test_headless_level::test_server_run_skips_render_but_simulates_identically`
    fails in the group and passes alone (failed on unchanged code before too). `test_minimap.py`
    passes.
  - In the game (level 16): the minimap draws its ground picture of 07/01; the fog shows only a
    small patch around the hero (6-tile sight on a 23,250 px level); Settings → Map page works.
  - Seen, not fixed: with Settings open in a level, the page under it is not redrawn (the old
    root panel shows through the Map page).

- 2026-12-08: step 5 built on `feat/world-map` (on top of `feat/minimap`), seven commits: hero
  counters (deaths, kills, time played, levels visited); spawn points, class starts and the world
  map in the world file, rules in `Code/journey.py`; spawn mark on the ground; death on a journey
  (gate "You died", back at the last spawn point, wounds kept, health and energy full); Esc menu
  (Resume / Settings / Exit to menu); world map after Continue / Load (`WorldMap.py`); minimap
  shows red line and spawn points, explored fog kept per level.
  - Fixed on the way: the screen under the settings overlay was never redrawn in a level
    (`_draw_screen_only` tested for a `display_surface` the level does not have).
  - Checked by scratch scripts through Main2's own loop: spawn set by walking onto it; cross; die
    in 15 → back in 16 at 0.5 px from the spawn point, wounds equal, deaths 1, 15's record kept;
    Esc → Exit to menu; Load → world map → 07/02 → arrives 0.6 px from the last arrival; fog of 16
    identical (265 cells) after leaving and coming back. Tests 80 passed (59 before).
  - Chosen in the build, to confirm: spawn point radius 75 px; world map arrows go to the nearest
    lit level within 45°; a kill = an enemy death that gives experience; time played counts only
    while not paused; no spawn point yet → the class's start level; no Esc menu in online matches.
  - Seen, not fixed: the Load line can show the wrong class name for heroes sharing
    `Graphics/barb/` ("Barbarian (armour, mesh)"); the paused frame has no lighting; timers keep
    running while paused.

- 2026-12-08: step 6 built on `feat/modes` (`..\Pixel-Realm-area07`, from `main` e0f370dc), plan
  `PLAN_step6_modes.md`, nine commits: Sunspine Refined = level 18; `Code/heart.py` and the test suite's
  `heart` scene; `Code/match_rules.py` + `Code/config/level_modes.json` (Stronghold, Endless, Arcade);
  straight march (`CombatUnit._march`); kill credit (`last_hit_by`, set in `Interaction.land`); match end,
  revives, `Code/score_table.py` (`<saves>/scores.json`), `Code/MatchResult.py`, `Code/mode_hud.py`;
  `Code/ModeList.py` after the level cards; `PRCH_START_MODE`.
  - Try: from `Code`, `$env:PRCH_START_LEVEL='18'; $env:PRCH_START_MODE='endless_stronghold'` then
    `.\sprite_venv\Scripts\python.exe Main2.py`; or Single map → Play alone → level 15's card → mode.
  - Checked: `test_suite.py --headless --scenario heart` PASS (ice ghost, heart fell at 7.7 s, moved 0 px).
    Level 15 headless, rules clock run ahead: waves at 20/80/140/200/260 s, 8-24 bodies, all on land;
    73 of 80 reached the heart, 7 raccoons held back by the crowd (133-432 px), none stuck; 80 alive:
    37 ms median frame (headless, no draw). Through Main2's loop: Stronghold won, lost by the heart, lost
    after 3 revives (back 0.0 px from the revive point), Endless lost at wave 6, Arcade time up and death;
    Play again / Choose level / Main menu reach their screens; the mode list on 15-18, level 6 straight in.
    Tests 104 passed (80 before, `test_match_rules.py` 24).
  - Level 18's text files hard-linked from the main folder (only its pictures were linked here).
  - Chosen in the build, to confirm: first wave at 20 s; wave make-up (ghosts, spirits, raccoons, one
    or two ice mages from wave 4); entry 2000 px; hearts 300 px west of each player spawn; Endless cap 60
    per wave; revive 120 px below the heart; Arcade uses the same waves round the hero.
  - Not done: cards for 16, 17, 18 (no pictures in a small folder); online (step 7).
  - Seen, not fixed: `tests/abilities/test_enemy_dash.py::test_enemy_update_ticks_dash_without_move` and
    `tests/damage/test_bodies.py::test_layer_fields_are_item_properties` fail (the first also on `main`).

## Tried and dropped

- Level = one of the 25 areas. Wrong: a level is a piece of an area.
- Three independent choices (where / mode / hero rule). Replaced by match and journey.
- Border crossing on the `Trigger` / `start_map` path. Loses hero and level state.
- Borders as shared edges between built levels' outlines. The land stops short of the plan's edge.
- Red line on the minimap. There is no minimap.
- Hand-placed triggers for doors. Interiors are already entered in place (review).
- Coin = the existing gold. Douglas: the coin is something else, kept between games.
- "Nothing of a match is saved." Wrong: a Carried hero keeps everything.
- "103 against 80 px per world-map px" as a scale problem. Only the old level 13 is off.
- Building 07/01 and 07/03 by stretching their Leonardo pictures. Wrong: both already have pass 1
  from the level-upscale pipeline; they need publishing.
