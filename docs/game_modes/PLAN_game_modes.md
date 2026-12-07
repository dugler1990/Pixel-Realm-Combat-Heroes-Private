# Master plan: game modes, adventure, worlds, social

Written 2026-12-07. Douglas settled coin, border look and hero separation the same day (section 7).
The rest is not reviewed yet. Nothing is built.

This is the map of the whole change. It is adapted as we build. Each chunk in "Build order" gets
its own smaller plan in this folder (`PLAN_<chunk>.md`), checked by Douglas before any code.

## 1. Words

| Word | Meaning |
|---|---|
| Level | One playable map: a folder under `levels/`, a number in `Code/level_layouts.py`. |
| World map | The painted picture of a whole region, cut into levels (Frostreach: 25 areas in `levels/Frostreach/proposed_25_level_areas.csv`). |
| Border | The line where one level's area ends and a neighbour's begins. |
| Single map | Play one level, one mode, then it is over. Alone, with AIs, with people, or a mix. |
| Adventure | One player's saved journey across the world map. Levels unlock. Crossing a border loads the next level. |
| World | A saved Adventure world on the server that many players are in at once. |
| Mode | The rules of play: Skirmish, Stronghold, Arcade, Story. |
| Hero rule | Fresh: every hero starts equal. Carried: you bring your saved hero. |
| Seat | One place in a lobby: you, an AI, an open place for a person, or closed. |
| Save | What is kept between sessions: the hero, the progress, the state of levels. |

## 2. What exists today

Read on `main`, 2026-12-07.

- Title menu: `Start Game`, `Play online`, `Local co-op (dev)`, `Settings` (`Code/StartMenu.py`).
- Start Game: hero (`PlayerSelection`) → attribute points (`PlayerConfiguration`) → level cards
  (`LevelSelection`) → level. One flow, in `Code/Main2.py` (`_state_*` methods).
- A level card shows when its picture exists in `Graphics/Level/`. No other meaning of "unlocked".
- No save of any kind. No experience kept between runs.
- Play online: sign in → Find / Create → Lobby (seats, chat, ready, hero pick) → match. Nakama backend
  (`Code/online/`, `Code/online_menus.py`). The launcher starts one `Server/server.py` process per
  match and gives each player a signed ticket (`Server/launcher.py`, `Server/tickets.py`).
- The server builds the real level without a window (`Server/headless_level.py`). It accepts only
  maps in `MP_MAPS`, which holds level 6 only (`Code/level_layouts.py`).
- Portal: `Trigger` (a rectangle, a destination level folder, a landing position) and
  `Level4_tmxdev.check_triggers`, which reloads the level through `start_map`. The loader in use
  (`tmx_layout_manager.py`) never creates a trigger; only the old `tmx_layout_manager_dev.py` does.
- World plan: each of the 25 Frostreach areas has a name, an outline (`core_polygon_points_px`) and
  its neighbours (`connections`) in the csv. Only the level tools read it. The game does not.
- Enemy state per level folder is kept in memory (`persistent_enemy_data`). Bases and units are not.
- No opponent AI (searched class names for AI / Opponent / Commander; not a full read).
- No friends, messages, trade or currency code (searched `Main2.py`, `online_menus.py`, `Code/online/`).

## 3. Target menu

```
Title
├─ Adventure       Continue · New (hero → attributes → world map → start level) · Load
├─ Single map      map → mode → hero rule → lobby (seats) → play
├─ Worlds          sign in → list / create / join → hero → world map → enter
├─ Social          sign in → friends · messages · trade
└─ Settings
```

- Today's `Start Game` becomes Single map with no opponents. Nothing is lost.
- Today's `Play online` becomes the online side of Single map: Host (Create) or Find.
- `Local co-op (dev)` stays, shown only with a dev flag.
- Worlds and Social appear in the menu from the first chunk, greyed out until built.

## 4. Three choices

Every game is described by three independent choices. The menu, the lobby and the server all read
the same description.

| Choice | Options |
|---|---|
| Where | one level / the world map (alone) / a World (shared) |
| Mode | Skirmish / Stronghold / Arcade / Story |
| Hero rule | Fresh / Carried |

| Where | Modes | Hero rule | Runs on |
|---|---|---|---|
| Single map, alone or with AIs | Skirmish, Stronghold, Arcade | either | this computer |
| Single map, with people | Skirmish, Stronghold, Arcade | either | match server |
| Adventure | Story, plus free roaming | Carried | this computer |
| World | free roaming, shared objectives | Carried | world server |

A level lists the modes it supports. Stronghold needs a point to defend; a level without one does
not offer it.

## 5. Design

### 5.1 Mode table and session
- One data file lists the modes: id, name, how it is won or lost, what it needs from a level.
- One data file per level (or one table) lists: supported modes, start positions per seat, the
  defended point for Stronghold.
- A **session** is one small record: where, mode, hero rule, seats, save slot. `Main2.start_level`
  takes a session instead of a bare level number. The match server gets the same record.
- Why: adding a mode or a level becomes a data change, and the server and the client cannot disagree.

### 5.2 Save
Three things are saved, separately:

| What | Holds | Belongs to |
|---|---|---|
| Hero | name, attributes, experience, gear | the player |
| Progress | unlocked levels, story flags, where the hero stands | one Adventure, or one hero in one World |
| Level state | enemies, bases, units, resources, picked-up items, per level | one Adventure, or one World |

- Format: JSON with a version number. A newer game reads older saves through small upgrade steps.
- Written to a temporary file, then renamed over the old one, so a crash cannot leave half a save.
  The previous save is kept as a backup.
- Adventure saves live on this computer. World saves live on the server (Nakama storage / Postgres).
- **Same format in both places.** A level's state is written the same way whether the computer or the
  server writes it. This is what lets Adventure code be reused for Worlds.
- A save file on a player's computer can be edited. So a hero used online (Worlds, Carried matches,
  trade) is created on the server and only the server changes it. Offline heroes and online heroes
  are separate: an offline hero never goes online, an online hero is never written to this computer.

### 5.3 World data in the game
- New file per region, built by a tool from the plan csv: for each area its id, name, outline,
  neighbours, its level number (if built), and how a world-map point converts to a level position.
- Which registered level is which area of the plan is not recorded anywhere found. This file records it.
- `LevelSelection`'s card table and `LEVEL_NAMES` stay for Single map.

### 5.4 World map screen
- The region's painting, each area outlined. Unlocked: lit, selectable. Locked: dark. Not built: no outline.
- The hero's current level is marked. Enter starts there.
- First version: keyboard moves between unlocked neighbours, as the level cards do now.
- What unlocks a level: open decision 1 (section 7).

### 5.5 Border crossing
- Automatic from the world data: when the hero steps outside the level's outline, find the neighbour
  whose outline holds that world-map point, convert the position, load that level, place the hero.
  No per-level marking.
- A border with no built neighbour, or a locked one, does not let the hero through.
- Hand-placed triggers return for doors and caves (the loader in use has to create them again).
- On crossing: the level being left is saved, then the new one is loaded behind a fade.
- A short pause after arrival before another crossing can fire, so the hero cannot bounce on the line.
- Enemies do not follow across a border in the first version.

How the border is shown:
- First version: a clear red line along every crossable border, in the level and on the minimap.
  It only has to say "the level changes here".
- A border that cannot be crossed gets no line.
- Later, if wanted: the next level's name when the hero is near. Not in the first version.
- Not checked: how much of the neighbour's art a level's picture already shows past its outline.

### 5.6 The level you leave
- Today, leaving a level and coming back rebuilds it from scratch: a base you built is gone, dead
  enemies are back.
- Target: a level's state is written to the save on leaving and read on entering.
- First version: a level you are not in is frozen. Time passing while away is later work.
- Covered in order: enemies (partly there), then bases, units and resources, then items and objectives.

### 5.7 Modes
- **Skirmish**: each seat starts at a start position; last faction standing wins. Needs opponent AI
  for AI seats. With no opponents it is today's free play.
- **Stronghold**: waves attack a point; lost when it falls. Uses the enemy spawner. No opponent AI needed.
- **Arcade**: score for kills and objectives; a run ends on death or a timer. Score table kept in the save.
- **Story**: per hero. Objectives, flags that change levels, cutscene hooks. Lives in Adventure.
- Scoring values, wave sizes and timers are set in each mode's own plan, not here.

### 5.8 Lobby and seats
- One lobby screen for Single map, alone or with people. Each seat: you / AI (with a level) / open / closed.
- Each seat picks a hero and a faction. The host picks map, mode, hero rule.
- Alone: the lobby starts the level on this computer. With any open seat: it is today's online lobby.
- Opponent AI is built in steps, each usable: first an AI that only builds and defends, then one
  that attacks. Its own plan.

### 5.9 Server
- Step 1: the match server accepts any level that lists a multiplayer mode (today: level 6 only).
- Step 2: the server reads and writes level state in the save format of 5.2.
- Before either: measure RAM and start time of one server process per level size. The Linode has
  3 GB; that number decides how many matches or world levels run at once.

### 5.10 Worlds
- A World is a named save on the server: its level states, and each member's hero and progress.
- A level of a World runs as one server process, started when the first player enters it and stopped
  (after saving) when the last one leaves. The launcher already starts processes and gives tickets.
- Crossing a border: the client asks for a ticket to the neighbour level of the same World, the
  launcher starts it if needed, the client connects there. Same border logic as Adventure (5.5);
  only who loads and who saves differs.
- A World has an owner, a member list or a password, and a member limit.
- Built last of the play chunks: it needs the save, the border crossing and the generalised server.

### 5.11 Social
- Friends (add, find by name, accept, remove, online status) and direct messages: Nakama has both
  built in (from its docs; not tested here). The game needs the screens and the calls.
- Trade: two players each offer items, both confirm, the server swaps. Server-held heroes only.
- Market (listings anyone can buy) comes after direct trade works.

### 5.12 Coin
- A ledger on our server. Every change to a player's coin goes through one server function that
  writes a row (who, how much, why, when). Nothing else touches a balance.
- Left open: a chain can later replace where the rows are kept without changing the game, for
  example for a release outside Steam.
- "Mined" is an in-game act (a mine, a process that takes time and resources) that calls that function.
- Steam's rule, as reported in October 2021 (the live page was not read): no "applications built on
  blockchain technology that issue or allow exchange of cryptocurrencies or NFTs". Issuing counts,
  not only selling.

## 6. Build order

Each chunk ships on its own and leaves the game playable. Each gets its own plan first.

| # | Chunk | Needs | Done when |
|---|---|---|---|
| 1 | Menu, session, mode table | — | New title menu; Single map plays exactly as Start Game does now; online path unchanged. |
| 2 | Local save: hero and progress | 1 | Quit and Continue returns the same hero, experience and unlocked levels. A half-written save is survived. |
| 3 | World data and world map screen | 2 | Adventure shows the Frostreach map; only unlocked levels can be entered. |
| 4 | Border crossing and level state | 3 | Walk from one built level into its neighbour and back; the first level is as it was left. |
| 5 | Stronghold and Arcade | 1 | Both playable on at least one level each; score kept. |
| 6 | Lobby seats, hero rule, server takes any level | 1, 2 | A match on a level other than 6, with Fresh or Carried chosen in the lobby. |
| 7 | Opponent AI, first version | 6 | Skirmish against one AI seat can be won and lost. |
| 8 | Story | 4 | One hero's first objective chain, with one flag that changes a level, kept in the save. |
| 9 | Friends and messages | — | Two accounts add each other and exchange messages in the game. |
| 10 | Worlds | 4, 6, 9 | Two accounts in one World, in different levels, cross to meet; the World is as left after both quit. |
| 11 | Trade, then coin | 10 | Two server-held heroes swap an item; neither can lose or copy one. |

Chunks 5 and 9 do not depend on the Adventure line and can run beside it in another folder.

## 7. Decisions

Settled by Douglas, 2026-12-07:
- **Coin**: server ledger. Kept open for a chain later (5.12).
- **Border look**: a clear red line. Nothing fancier needed (5.5).
- **Heroes**: offline and online heroes are separate (5.2).
- **Saves**: one format on this computer and on the server (5.2).

Open:
1. **What unlocks a level**: crossing into it, finishing an objective in a neighbour, or the story.
2. **Death in Adventure**: back to the last save, or a penalty. Today death offers restart or main menu.

## 8. Risks

- Size. Eleven chunks. The order keeps each one small and the game playable between them.
- Server RAM on a 3 GB Linode limits Worlds. Measured in chunk 6 before chunk 10 is planned.
- Level load time at a border. Not measured. The fade hides it; a long one breaks the feel.
- Saves must survive game updates. The version number and upgrade steps are in from the first save.
- Levels not yet built leave holes in the world map. Borders into them stay closed.
- Coin with real value brings law, bots and cheating. The ledger has no real value; this returns
  only if a chain is added.

## 9. Not checked

- Whether a built level's picture maps cleanly back to its outline on the world map (scale, offset).
  Chunk 3 starts by proving this on two neighbouring built levels.
- Which of the 25 plan areas the built Frostreach levels are.
- RAM and start time of a server process per level.
- Nakama friends, messages, storage and wallet against our server version.
- Steam's rule on its live page; other stores' rules.

## 10. Odd things seen in the code (not changed)

- `Level4_tmxdev.start_map` sets `persistent_enemy_data = {}` on every call, and a trigger crossing
  calls `start_map`. Reads as: kept enemy state is wiped on each crossing. Not run.
- `Level4_tmxdev` defines `save_enemy_states` twice with different arguments. The second replaces the first.
- `check_triggers` multiplies the trigger's own landing position by the tile size in place. Reads as:
  a trigger used twice lands the hero in the wrong place. Not run.
- `tools/painted_map_pipeline/world_levels/register_level.py` adds a level by editing Python source
  with regular expressions.
- `Server/NOTES_multiplayer.md`, "Where things stand", says no lobby code exists and the server lets
  anyone in. The lobby, the launcher and tickets are in the repo.

## Log

- 2026-12-07: plan written from a read of the menu, level, trigger, server and world-plan code on `main`.
- 2026-12-07: Douglas settled coin (ledger), border look (red line), separate offline and online
  heroes, one save format.

## Tried and dropped

- Nothing yet.
