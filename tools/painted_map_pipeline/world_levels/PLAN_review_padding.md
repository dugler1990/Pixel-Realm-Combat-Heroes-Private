# Plan: padding sources and postpone on the review page

Written 2026-11-23, branch `feat/level-studio-source`. Built the same day. Change from the plan: colours are one per neighbour (each different within a cell), not fixed per side: land centres of edge cells are uneven, so two neighbours could point the same way. The key shows no side word for the same reason.

## Goal

On the review page, for the open cell:
- see which cells give it padding, coloured on the picture, with a colour key and a tick box;
- jump to any of them with one click;
- postpone a cell until more of its neighbours are accepted.

Why: colour align learns its correction from the padding only (the model's copy of the padding
against the real padding, same spots; `PROCESS_world_levels.md`). No padding = nothing to learn
from; padding on more sides and over more kinds of ground = more colours learned. So the order
cells are done in matters.

## What exists (no change to it)

- Padding is built when a cell is generated (`package_refresher.py`): from EVERY accepted cell that
  overlaps it, corner neighbours included, each one's strip = `masks.shared_strip(this, other)`.
  First accepted keeps the shared pixels.
- The cell's manifest records what was used: `locked_sources` (neighbour id, pixel count); the
  job keeps it as `neighbor_sources`.
- `masks/overlaps/<id>.png` is written only for accepted neighbours.
- Review page: prev / next arrows, "Next = skip" (no accept).

## Build

1. **Server, one function and two routes, inside `dispatch`** (so the standalone review page and
   the studio both get them; the black-page bug came from a route outside `dispatch`):
   - `padding_sources(level)`: every other cell whose strip overlaps this one
     (`shared_strip`, geometry only, no images, no generation), each with:
     id, colour, pixel count of its strip on this cell, and status:
     - **used**: in the shown attempt's `neighbor_sources` (its pixels are in this attempt's padding);
     - **ready**: accepted since, not in this attempt (a new generate would use it);
     - **not done**: not accepted yet (gives padding later).
   - `GET level/<id>/padding_sources` -> that list.
   - `GET level/<id>/image/padding_map` -> canvas-size PNG, transparent, each strip filled in
     its colour (half see-through), outlined.
   - Colours: one fixed list of 8 distinct colours (a cell has at most 8 neighbours), by neighbour
     direction (N, NE, E, SE, S, SW, W, NW), so the same side is the same colour on every cell.
2. **Page, Padding panel** (right side, above Placement):
   - tick box "show padding sources" (off by default): draws `padding_map` over the picture;
   - the key: one row per neighbour: colour swatch, cell id and direction, status, pixel count;
     each row is a button that opens that cell;
   - one line: "padding from N of M neighbours (P px)".
3. **Postpone**:
   - button "Postpone" next to Accept: marks the cell "later" and opens the next cell that is not
     accepted and not postponed;
   - stored in `review_marks.json` in the run folder (cell id -> "later"); nothing else changes,
     the cell stays generated and can be opened and accepted any time; postponing again removes it;
   - the level name shows "later"; a button "Best next" opens the not-accepted cell with the most
     accepted neighbours (ties: lowest id).
4. Tooltips on every new control (as the studio).

## Checks

- Tests (no model call): two- and three-cell fixtures: `padding_sources` lists the overlapping
  cells with the right status before and after an accept; corner neighbour included; the
  `padding_map` strips sit where `shared_strip` says; postpone writes and clears the mark; "Best
  next" picks the cell with most accepted neighbours. Both servers answer the routes (a test calls
  them through the studio's handler and the standalone one).
- On the real run (`frostreach_frame_07_02`), read only: headless Edge screenshot of cell 01 and a
  middle cell with the tick box on; colours on the strips, key matches.
- `PROCESS_level_review_page.md` updated.

## Not in this plan

- Changing generation order automatically, or generating several cells in a row.
- Any change to how padding is built or to colour align.
- Edge cells sent as a small box (the frame renderer): separate decision, not started.
