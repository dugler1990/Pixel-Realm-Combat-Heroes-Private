# Level studio: one flow, world map to playable level

Built on `feat/level-studio-source`; how to use it is in `PROCESS_level_studio.md`. The studio page
(`studio_page`, 8766) used to list every PNG in `levels/Frostreach/` and every run, unconnected.
Now each tab offers only what the tab before it made. Restructuring of what existed, plus the
World tab, which calls the existing `split_run`.

## Names

- **World map**: `levels/Frostreach/Generated_image the one.png`.
- **Chunk**: one of the 25 areas in `levels/Frostreach/proposed_25_level_areas.csv`. This is the
  split in force (`IRREGULAR_WORLD_LEVEL_WORKFLOW.md` names these two files as the inputs); the
  `proposed_20_*` files are the earlier rectangular split. A world run (`frostreach_frame`) holds
  the chunks' art.
- **Level**: one part of a chunk after Split (`orchestrate split`). This is what is styled and
  becomes a playable level.
- **Cell**: one piece of a level's grid (7×6). Generated at high res one by one, then stitched.

## Flow

1. **World.** Pick the world run; the map with its chunks is shown. Pick a chunk: its art, or its
   division overlay once split. Split (needs the chunk's accepted art) cuts it into levels and
   prepares them as their own run. Refused when the chunk is already split.
2. **Compose.** Pick one level, from that split only. A level without accepted art: Generate level
   (review page on the split). Add style (gpt-image-2, style prompt, outline kept), accept.
3. **Grid.** Takes that level's accepted compose only. Scale, Snap, Grid, Prepare. The cell prompt
   is labelled "Cell pass: sharpen, don't invent", read-only until Edit.
4. **Cells.** The existing review page on the level's cell folder: Generate, Re-place, Accept, Next.
5. **Build.** Same page: Build map stitches the accepted cells; Add to menu makes the playable level.

Bar under the tabs: `World frostreach_frame › Chunk 07 Bitter Floe Coast › Level 02 Region 2 ›
Cells frostreach_frame_07_02`, each part a link to its tab.

## Folders: how the tabs connect

```
generated/world_levels/
  studio_state.json             world, chunk, level, tab: a restart opens there
  <world>/                      the world run (25 chunks)
    levels/<chunk>/accepted/      chunk art: the input of Split
    studio_split_config.json      written by Split: the world config with this machine's paths
    subs/<chunk>/                 tab 1 Split: its own run
      levels/<level>/accepted/      level art (Generate level)
      levels/<level>/composed/      tab 2: attempts; composed.png = accepted, the input of tab 3
  <world>_<chunk>_<level>/      tab 3: cell folder, name fixed from its parent
    studio.json                   back-link: source_run <world>/subs/<chunk>, source_level
    scale/, plan.csv, config.json Scale, Snap, Grid, Prepare
    levels/<cell>/                tab 4
    assembled_world.png           tab 5
```

## Left as is

- `bitter_floe_7x6` was made before the back-link, so it is not shown under 07/02. Writing a
  `studio.json` into it would link it; not done, it is existing data.
- Runs made on the Linux box keep their `/home/fresh/...` configs; the studio maps those paths to
  this repo when it reads them and writes its own config for Split.
