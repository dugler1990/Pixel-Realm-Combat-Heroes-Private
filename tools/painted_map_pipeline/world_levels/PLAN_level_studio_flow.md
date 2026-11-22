# Level studio: one flow, world map to playable level

The studio page (`studio_page`, 8766) takes one level of the world map to the game. Today its Source
step lists every PNG in `levels/Frostreach/` and every run, unconnected. This plan chains the tabs:
each tab offers only what the tab before it made. Almost all of it exists; this is restructuring,
plus one new tab that calls the existing split.

## Names

- **World map**: `levels/Frostreach/Generated_image the one.png`.
- **Level**: one of the 25 areas in `levels/Frostreach/proposed_25_level_areas.csv`. This is the
  split in force (`IRREGULAR_WORLD_LEVEL_WORKFLOW.md` names these two files as the inputs); the
  `proposed_20_*` files are the earlier rectangular split.
- **Cell**: one piece of a level's grid (7×6). Generated at high res one by one, then stitched.

The page says "Level" and "Cell", never "level" for a cell.

## Flow

1. **World.** The full world map, with the 25 outlines and names drawn on it. Button: Split
   (`orchestrate prepare`). If the world folder already exists for this map and plan, it opens it
   instead.
2. **Compose.** Pick one level, from the split only. Add style (gpt-image-2, style prompt, outline
   kept), accept one attempt.
3. **Grid.** Takes the accepted compose of that level only. Scale, Snap, Grid, Prepare. The cell
   prompt is labelled "Cell pass: sharpen, don't invent" so it is not taken for the style prompt.
4. **Cells.** The existing review page on that level's cell folder: Generate, Re-place, Accept, Next.
5. **Build.** Build map stitches the accepted cells; Add to menu makes the playable level.

Top bar, all the time: `World › Level 07 Bitter Floe Coast › Cell 14/42`, each part a link to its tab.

## Folders: how the tabs connect

```
generated/world_levels/
  <world>/                      tab 1: one per world map + plan
    config.json                   world image, plan
    levels/<id>/                  one per level of the split
      composed/attempt_NNN/         tab 2 attempts
      composed/composed.png         tab 2 accepted: the input of tab 3
  <world>_<id>/                 tab 3: one per level, named from its parent
    studio.json                   back-link: world, level id
    scale/                        Scale, Snap
    plan.csv, config.json         Grid, Prepare
    levels/<cell>/                tab 4: one per cell
    assembled_world.png           tab 5
```

- The page keeps its place in `generated/world_levels/studio_state.json` (world, level, cell); a
  restart opens there.
- Tab 2 lists only `<world>/levels/*`. Tab 3 is enabled only when that level has
  `composed/composed.png`. Tabs 4 and 5 use only `<world>_<id>/`.
- Today the cell folder name is typed by hand (`bitter_floe_7x6`), so nothing links a level to its
  cells. `<world>_<id>` plus the back-link in `studio.json` (already written: `source_run`,
  `source_level`) fixes that. Existing cell folders with a `studio.json` are shown under their level.

## Changes

- `studio.html`: tab 1 World, new. Source tab removed; its level picker moves into Compose and lists
  the split only. Tabs renamed World, Compose, Grid, Cells, Build. Top bar.
- `studio.py`:
  - `split(image, plan)`: calls `orchestrate prepare`; opens the existing world folder when its
    `config.json` names the same image and plan; refuses one made from another.
  - `list_worlds`: world folders made by a split, not every PNG.
  - `list_levels(world)`: the plan's rows, each with whether it has an accepted compose and which
    cell folders point back at it.
  - `scale`: folder name defaults to `<world>_<id>`, no free text.
  - State file read and written on each step.
- Unchanged: compose, accept, scale, snap, grid, prepare, the review page, Build map, Add to menu.
- `PROCESS_level_studio.md`: "How to use" at the top, the five tabs as above.
- `docs/DEV_SERVERS.md`: level studio on `main`, review page served by it at `/review`.

## Check

- Tests (`test_studio.py`, no API): split of a small fake map with a 3-row plan makes 3 levels; a
  second split opens the same folder; another plan into it is refused; Compose lists only those 3;
  Grid refused until a compose is accepted; the cell folder is `<world>_<id>` with its back-link.
- On the page: 8766, World, Split, Compose shows the 25, pick 07, compose, accept, Grid opens on 07.
  Screenshot each tab.

## Open

- What tab 2 composes from. A level from the split is small in world pixels (07 is 343×173) unless
  `prepare` scales it up (`--scale`). Check what `prepare` writes per level before building tab 2.
- `frostreach_frame` and `frostreach_agent_04_07` were made on the Linux machine (configs say
  `/home/fresh/...`). Reuse them as the world folder or split fresh: check first.
