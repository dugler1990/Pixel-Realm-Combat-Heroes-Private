# Plan: Result tab and redraw recipes (choose, add, redraw, accept in one place)

Written 2026-12-05 for the user's request. Status 2026-12-06: steps 1-3 built and checked (RUNBOOK log); steps 4 and 6
built, their pod parts not yet run; step 5 (draw scale on the pod) not run. Recipes live in config.py RECIPES (not a
separate recipes.json: one place for the settings). Branch feat/level-upscale (this folder) and, for the page,
`sam3local-review-page` branch feat/review-page (needs the user's OK again to change that repo).

## What the user asked (his words, short)
- One interface: the redraw results are another pane of the review page; click an object to toggle it.
- Tick boxes: all of a keyword on/off (e.g. all blocks) or object by object; to view or not, to use or not; accept.
- "Redo" = change the selection: add objects not chosen before (e.g. a pyramid deselected earlier); only those go to
  the pod. Plus **free select**: draw any area (e.g. land around an object that does not match the level) and have it
  redrawn, for continuity.
- Otherwise it is only picking which version is used.
- Draw scale (the size an object is drawn at) is interesting: drawing a small object bigger and shrinking it back is
  like upscaling it. In the plan, to test, off by default.
- Later, different parts may be redrawn with different models: design it so that is an addition, not a rewrite.
- Scaling an object on the map: only if very easy and testable.

## Words
- **Item**: one thing to redraw: an object from the main tab (keeps its `main_id`, M0001...) or a free-selected
  **area** (A0001...). Has an outline in map px and a keyword (areas: `area`).
- **Recipe**: how a redraw is made, named, in `recipes.json` (this folder): which workflow (model graph) and its
  settings. Today's one recipe, `b2`: workflow `flux_jasperai_img2img`, denoise 0.7, ControlNet 0.5, steps 28,
  guidance 3.5, seed 5227, euler/simple (the values in config.py now; moved, not changed).
- **Draw scale**: how big the item is drawn compared with the map. 1 = as now. 2 = the area around the item is cut
  half size, enlarged x2, drawn at TILE, shrunk back (Flux sees it twice as big). Below 1 = drawn smaller (what
  "shrink" did). A number, per keyword (default 1) and per item when added.
- **Version**: one redraw of an item = (run, recipe, draw scale). An item can have several; plus `pass1` (no redraw).
- **Run**: one trip to the pod: the items sent, their tiles, prompts and results, kept in `work/<level>/runs/NNN/`.
- **Choice**: per item, which version goes into the map (or pass1). Saved in `work/<level>/choices.json`.

## Large objects: no fixed "bigger / shrink" pair any more
That pair was my addition on 2026-12-03, not the user's. With draw scale it is not needed: a large item gets its own
tile at draw scale 1 (= old "bigger"); anyone wanting the old "shrink" sets a draw scale below 1 for it and gets a
second version to flip to. The level file's `large` setting and the `<name>s.png` cut are removed (step 1).

## Flow (user's view)
1. **Main tab** (as now): choose objects, Export main.
2. **Result tab, Redraw**: sends everything exported to the pod (run 001). Progress shown; the tab fills in when done.
3. **Result tab**:
   - The whole map; each item drawn in place with its chosen version, pasted as paste.py does it.
   - **Click an item**: steps through its versions (pass 1 -> each redraw -> pass 1); what shows is the choice.
   - **List beside the map**, grouped by keyword: a tick per keyword (all on/off) and per item, for **show** (outline
     and redraw drawn on the map) and **use** (in the map at Accept; off = pass 1). The item's versions are listed
     with their recipe and draw scale; click one to choose it.
   - **Add**: show the objects not sent (main-tab removed ones, Qwen finds not in main) as grey outlines; click to add.
   - **Free select**: draw an area with the brush (as in the main tab); it becomes an area item.
   - **Recipe / draw scale** boxes for what is being added (default: the keyword's).
   - **Redraw new**: only the added items, and items given a new recipe or draw scale, go to the pod (next run); old
     versions stay. ~1-2 min a tile on 1 GPU.
   - **Accept**: writes choices.json, pastes -> map.png, map_q95.jpg; then **Publish** (button) -> game level.
4. Settings panel stays for Qwen detection settings.

## Design (so other models / ways fit later)
- `recipes.json`: name -> {workflow, settings}. A new model = a new workflow + a recipe. Nothing else changes.
- `workflows.py` (pod): workflow name -> function(tile image, prompt, settings) -> ComfyUI graph. `refine.py`'s graph
  moves here as `flux_jasperai_img2img`. refine.py looks the recipe up per tile; still one ComfyUI per GPU, any count.
- **Tiles are per run, per (recipe, draw scale)**: approved.py groups only items with the same recipe and draw scale.
  A tile at draw scale s cuts TILE/s map px (sides rounded so the drawn size is a multiple of 16), enlarges to TILE.
  The result is stored at drawn size; it is shrunk back at paste. Items too big for TILE/s get their own large tile.
- **results.json** (this PC, from each run's refined.tar): per item: outline, keyword, versions [{id, run, recipe,
  draw_scale, tile, file, pasted crop for the page}]. Runs only add to it; nothing is overwritten.
- **paste.py** reads results.json + choices.json: for each used item, its chosen version's tile, masked by that
  item's outline (feather as now). Overlapping items: later in the list wins (list order shown on the page).
  Everything outside used outlines stays pass 1 pixel for pixel (asserted, as now).
- **Page <-> pipeline**: the review page draws the tab from results.json/choices.json (served by the panel, port 8772,
  with CORS for 8771) and posts actions to the panel: redraw, redraw-new, status, choose, accept, publish. The pod
  work stays in this folder's code; the page only shows and sends.
- Prompts: Qwen's checklist per tile, as now, for objects and areas alike.

## Steps (each committed and checked before the next)
1. **Recipes, workflows, versions (no UI).** recipes.json (`b2` = today's values), workflows.py, refine.py by recipe,
   approved.py by (recipe, draw scale) with draw scale 1 = today, remove the shrink cut and `large` setting.
   results.py: refined.tar -> results.json (run 001 = today's Sunspine result, imported). paste.py by choices.
   Check: choices all `b2`/1 = today's paste with "bigger" pixel for pixel; all pass1 = pass 1 pixel for pixel.
2. **Result tab, view and choose.** Map + items in place, click to step versions, ticks show/use per keyword and item.
   Check on the current Sunspine result (no pod).
3. **Accept** from the page: choices.json, paste. Check: same map as step 1's check for the same choices.
4. **Add + free select + Redraw new** (pod). Check: add one removed pyramid + one drawn land area; only those two go
   to the pod (run 002); run 001's versions untouched; both flip on the page.
5. **Draw scale, tested.** On the pod: a few stone blocks at 1 and 2, flip them; numbers: time per tile, detail.
   The user decides whether any keyword gets 2 by default. Stays 1 unless he says.
6. **Redraw (first time) + Publish from the page**; RUNBOOK rewritten for the page flow (commands only as fallback).
7. *(Optional)* **Scale an item on the map**: a size slider per item; paste scales its redraw about its centre. A
   smaller object leaves the old edge visible, so it needs an area redraw around it. Only if 1-6 are done and it tests
   cleanly.

## Not changing
Detection and Qwen settings, the review main tab, pass 1, today's redraw settings (only moved into recipe `b2`),
the pod scripts' any-GPU-count behaviour, publish.py.

## Open, for the user
- Drop the bigger/shrink pair as above (draw scale covers it)?
- OK to change the review page repo again (Result tab)?
