# Level studio: one flow, world map to playable level

The studio page (`studio_page`, 8766) walks one level from the world map to the game. Today its
Source step lists every PNG in `levels/Frostreach/` and every run, with nothing saying which world
level a picture is. This plan makes the page follow the process step by step, with a first tab for
the world map and its split.

## The process

Three sizes, always named this way on the page:

- **World map**: `levels/Frostreach/Generated_image the one.png`.
- **Level**: one of the 25 areas in `levels/Frostreach/proposed_25_level_areas.csv` (id, name, crop,
  core and generation outline, neighbours). Overview: `proposed_25_irregular_level_divisions.png`.
  This is the split in force: `IRREGULAR_WORLD_LEVEL_WORKFLOW.md` names these two files as the
  authoritative inputs. The `proposed_20_*` files are the earlier rectangular split.
- **Cell**: one piece of a level's grid (7×6 now). Cells are generated at high res one by one, then
  stitched.

Today a run's `levels/` folder holds either world levels (`frostreach_frame`: 04, 07, 19) or cells
(`bitter_floe_7x6`: 01 to 31). The page says "Level" for world levels and "Cell" for cells, never
the other way round.

Steps:

1. **World map.** Pick the world image and the plan (defaults above). The overlay shows the 25
   outlines with ids and names. Split runs `orchestrate prepare` once and makes the world run
   (crop, mask and locator per level). An existing world run made from the same image and plan is
   reused, not prepared again.
2. **Level.** Click a level on the overlay. The panel shows its name, neighbours, its cut from the
   world map and, when some run has it, its accepted art. Without accepted art: Generate level opens
   the review page on the world run at that level (generate, place, accept; accepted neighbours'
   edges are locked in). This is the existing level pass, unchanged.
3. **Style.** The current Compose step: gpt-image-2 restyles the whole level with the style prompt,
   same pixel size, outline kept (the in-between layer used for Sunspine). Accept one attempt.
4. **Grid.** The current Scale, Snap, Grid, Prepare. The cell prompt sits here, labelled "Cell pass:
   sharpen, don't invent", read-only until Edit, so it is not taken for the style prompt.
5. **Cells.** The existing review page on the cell run: Generate, Re-place, Accept, Next per cell.
6. **Build.** Build map stitches the accepted cells; Add to menu makes the playable level.

The top bar shows the chain the whole time: `World: Generated_image the one › Level 07 Bitter Floe
Coast › Cell 14/42`, with each part a link back to its step.

## Changes

- `studio.html`: six steps as above; step 1 new; step 2 replaces Source; Compose renamed Style.
- `studio.py`:
  - `list_worlds` returns only world images that have a plan (the CSV named next to them, or the
    default pair), not every PNG.
  - New `world_overlay(image, plan)`: the 25 outlines and labels, from the CSV, drawn on the image.
    Same drawing `prepare` already writes; reused, not a second copy.
  - New `split(image, plan, out)`: runs `orchestrate prepare`; refuses an existing run that was made
    from a different image or plan.
  - `list_levels(world_run)`: the 25 rows of the plan with, per level, which runs hold accepted art
    for it.
  - The chosen world, level and cell are kept in `studio.json`, so a restart opens where you were.
- `PROCESS_level_studio.md`: a "How to use" section at the top, steps 1 to 6 in the words above.
- `docs/DEV_SERVERS.md`: level studio on `main`, review page served by it at `/review`.

## Check

- Tests (`test_studio.py`, no API, no pod): split on a small fake world image and a 3-row plan makes
  3 levels; a second split reuses the run; a split into a run made from another plan is refused;
  `list_levels` reports accepted art per run; `list_worlds` leaves out a PNG with no plan.
- On the page: open 8766, pick the default world, see 25 outlines, click 07, see Bitter Floe
  Coast with the art from `frostreach_frame`, go on to Style. Screenshot each step.

## Open

- Scale of the cut: in world pixels level 07 is 343×173. Style on the bare cut would be tiny, so
  step 3 takes the accepted level art. A level with none goes through Generate level first. Confirm
  this is the order you want.
- `frostreach_frame` and `frostreach_agent_04_07` were made on the Linux machine (paths in their
  configs are `/home/fresh/...`). Whether the page can reuse them as the world run or a fresh split
  is needed: check before building step 1.
- Cell grid size stays 7×6 unless you want it chosen per level.
