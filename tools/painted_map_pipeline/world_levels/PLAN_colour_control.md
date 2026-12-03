# Plan: colour control on the review page

Written 2026-11-23, branch `feat/level-studio-source`. Stages 1 and 2 built the same day. Stage 3 was built,
was not usable, and is planned again below (all of it built the same day). What was built differently from the text below:
- Trust: also never more than the pixel's own (smoothed 3 px), so scattered unknown pixels stay unknown.
- "padding, then map": the padding's say also fades over 600 px from it. By colour alone it would never
  hand over: on real cells 99.9 % of pixels have a colour the padding has.
- Map align is "by colour" only ("by place" was worse on all 38 cells).
- The map and real-cell pass marks were not met (numbers in `PROCESS_world_levels.md`); kept as choices on
  the page by the user's go-ahead. match stays the default.
- Preview and drift assume no warp.

## Problem

- A cell with no padding has nothing to align to: `align_to_paired_padding` refuses it.
- A cell with land its padding does not have is aligned anyway, and damaged.
- Nothing shows how far a cell's colours are from the original or from the rest of the map.

## Why align damages land it has no reference for (`colour_align.py`, read, not measured)

| Step | What it does | What goes wrong |
|---|---|---|
| Swap (`_paired_delta_lut`) | a colour the padding lacks takes a weighted mix of the 8 nearest learned shifts | no limit on how far "nearest" is |
| Brightness (`_match_lightness`) | the whole new cell's light/dark proportions are made equal to the padding's | snow beside dark forest is darkened: different land, different proportions |
| Join fix (`_join_correction`) | the difference at the join is carried to the nearest pixel, faded over 200 px | a distinct patch near the join takes another land's shift |
| Snap (`_snap_to_palette`) | every pixel becomes one of 256 padding colours | no red in the padding = no red in the cell |

## Terms

- **Original**: the cell's piece of the composed map on its canvas, before any padding
  (`levels/<id>/dense_template.png`). Same size and position as the generated cell.
- **Reference**: pixels whose right colour is known. Padding now; accepted cells in stage 2.
- **Trust**: 0 to 1 per pixel, how well the reference covers that pixel's colour.

## Order

Stages 1 and 2 are done. Next: stage 3a, then you look; 3b and 3c only if 3a is good.

---

## Stage 1: align only what has a reference (method "safe")

`match` and `swap` are not edited: old placements re-place exactly the same.

### 1a. `colour_align.py`

Same signature plus `reach`. New method `"safe"` in `COLOUR_METHODS`.

1. **Trust per colour.** For each colour group in the 32x32x32 lookup: Lab distance to the nearest
   learned group (already worked out inside `_paired_delta_lut`, not kept today). Distance
   <= `NEAR` 12 (start): 1. >= `reach` 32 (start): 0. Smooth between.
2. **Trust per pixel.** Look the model's own colour up, then smooth (Gaussian 24 px at 1/4 size, as
   the join fix), counting drawn pixels only. Without this, neighbouring pixels of one texture
   would flip between aligned and not, and speckle.
3. **Swap.** As now.
4. **Brightness, learned like for like.** Curve from the model's swapped copy of the padding to the
   real padding (same spots, so same land on both sides), applied to the new cell. Beyond the
   lightest and darkest value seen, the last shift is held, not clamped: a clamp would flatten snow
   brighter than any in the padding.
5. **Join fix.** As now.
6. **Blend.** result = model colour + strength x trust x (corrected - model colour), in Lab.
7. **Snap.** Mixed in by the same strength x trust. Trust 1 = exactly a padding colour. Trust 0 =
   untouched.

Reported and saved in `job.json` (`placement_colour_alignment`): method, strength, reach, share
aligned, share left alone.

Padding is still required in this stage.

Known limit: trust is by colour, not by land. Grey rock and grey dirty snow look the same to it.
Stage 3 is the answer to that.

### 1b. Passing it through

- `ingest_result`: `colour_strength` (1.0), `colour_reach` (32).
- `orchestrate.py ingest`: `--colour-strength`, `--colour-reach`; "safe" in `--colour-method`.
- `reingest_args`, `review_web.place`, `review_web._settings`: same two values. The method list is
  written out by hand in `orchestrate.py` and `review_web.py`; both use `COLOUR_METHODS` instead.
- `review_run` (console `a`) stays on match.

### 1c. Page (`review.html`)

- Dropdown: match / safe / swap (old).
- **Strength** 0-100 % and **Reach** sliders, active only for safe. A change turns Re-place amber,
  as feather does.
- Tick box **show what gets aligned**: blue tint = aligned, orange = left alone, see-through in
  between. Align and Result views. One line: "aligned 62 %, left alone 38 %".
  - Server: image kind `colour_trust`, for the attempt, offset and reach on screen, before any
    Re-place. Served inside `dispatch` (the black page came from a route outside it). Cached.
- The **Align colours** button stays on match until you say otherwise.
- Tooltips on all of it.
- Wording fix (mine): the padding tick box says "Same side = same colour on every cell", and so
  does a comment in `padding_sources.py`. Wrong: colours are one per neighbour.

### 1d. Tests (`test_colour_align.py`, `test_review_web.py`)

- A colour far from all padding colours comes back unchanged (safe) and changed (match).
- Known colours: safe is within the existing 0.35 x error limit.
- Snow beside dark padding is not darkened; a highlight brighter than the padding is not flattened.
- Strength 0: pixel for pixel the input. Background black stays black.
- match and swap: output identical to before (hash of the test scenes, taken before the change).
- Settings survive Re-place and reopening; the trust image is answered through both servers.

### 1e. Check on real cells

Script in scratch, not kept. Reads job folders and calls the function directly: writes nothing to
any run. Cells: 07/02 08 (attempt 2, aligned with match) and 09; Bitter Floe 06, 14, 19, 21, 22.

| Test | How | Pass |
|---|---|---|
| Land it knows | learn on half the padding (64 px checkerboard), score the other half (16 px chunk Lab error, the existing method) | safe no more than 5 % worse than match |
| Land it does not know | split the padding into 6 colour families, hide one family from learning, score align on it against the real padding | safe beats match, and is no more than 2 % worse than not aligning |
| By eye | model / match / safe side by side, joins at 100 % | yours |

If the unknown test fails at every reach between 16 and 64: stop and tell you. Numbers go in
`PROCESS_world_levels.md`, pass or fail.

**You decide:** does safe replace match on the Align colours button.

---

## Stage 2: drift, and learning from the whole map

### 2a. Drift from the original

- Generated cell against its original, both blurred (32 px, at 1/8 size) so sharpening does not
  count. Own area only (core mask), painted in both.
- But accepted cells all drift a bit the same way (the model has habits), and the map's real
  colours are the accepted ones. So two numbers:
  - **From original**: plain distance, and in words: darker 6, less blue 3.
  - **From the map**: after removing the shift accepted cells normally have for that colour (2b).
    This is the one that says "this cell will look odd".
- Amber above the 90th percentile of the accepted cells' own scores, each scored with itself left
  out. No fixed limit. Under 3 accepted cells: shows "not enough accepted cells".
- Page, **Colours** panel:
  - both numbers;
  - tick box: heat map of drift on the picture;
  - up to 8 swatch rows, one per main colour of the original: original / usual on the map / here.
    "No reference yet" when no accepted cell has that colour.
- Works without padding. Shown as soon as a cell is generated, for the raw picture and the placed one.

### 2b. Map table: "this original colour became this colour"

- New `colour_reference.py`. Pairs (original, accepted) at the same spots from every accepted cell,
  blurred as above, own area only so shared strips count once.
- Per original colour group: median shift, how many cells and pixels, how much they disagree.
  Each cell has equal weight, so one large cell does not decide.
- Cached; rebuilt when a cell is accepted or reopened. Runs of any age work: both images are always
  there.
- **Use as reference** tick per accepted cell (default on), so a cell you regret does not teach the
  rest. Saved in `colour_reference.json` in the run (own file: `set_later` rewrites
  `review_marks.json` whole).

### 2c. Align with it

- Dropdown **learn from**: padding / padding, then map / map.
- Where the padding covers a colour: stage 1. Where it does not, and the map does: the map's answer,
  scaled by its own trust (distance, cell count, agreement). Neither: left alone.
- Only average colour moves, never contrast or detail (the pairs are blurred). No snap on these.
- Two ways to apply, both tried, one kept:
  - **by place**: blurred correction across the picture. Risk: halo where land changes sharply.
  - **by colour**: one shift per colour group. No halo, coarser.
- "Map" needs no padding, so Align works on a disconnected cell. `ingest_result` currently requires
  padding for any align; only padding modes keep that.

### 2d. Tests and check

- Tests: drift 0 on an identical pair; known shift recovered; leave-one-out never reads its own
  cell; unticked cells not used; no-padding cell aligns with map and is refused with padding.
- Real check, read only: hide each accepted cell in turn (7 in 07/02, 31 in Bitter Floe), predict
  its colours from the others, compare with its accepted colours.
  - Pass: closer than the unaligned raw in at least 2 of 3 cells, and no cell more than 10 % worse.
  - Bias to know about: accepted cells were themselves aligned to their neighbours, so the test
    partly measures that. Cells accepted without align are reported separately.
- Fail: 2c is dropped and logged in Tried; 2a stays, it is only a measure.

---

## Stage 3, redone: fix a colour by hand

Built 2026-11-23 and not usable: the lasso is hidden until the method is "safe", cannot select by colour, and
can only follow another cell through the composed map. The text below replaces it. **Built.**

### What it does

One thing: **these pixels take their colours from those pixels, nothing else is touched.**

### How you use it

1. Press **Fix a colour**.
2. **Select.** Click a colour on the picture: everything like it lights up. Slider **more / less alike**.
   Or lasso an area. Or both: that colour inside the lasso only. Or **whole cell**.
3. **Choose.**
   - **Leave alone**: these pixels stay as the model drew them, whatever Align does.
   - **Match**: click the right colour, in this cell, its padding, or an accepted cell picked from a list.
   - Whole cell only: **match to cell X**, or to **all accepted cells** (no click).
4. **Look.** The picture changes at once. Hold **B** = before. **Strength** slider.
5. **Apply** (re-places the cell) or **Undo** (drops the last fix). Each fix is a row: on / off, delete.

Works with Align off, match, safe or swap, and with no padding.

### Rules

| Thing | Rule |
|---|---|
| Order | Align first, then the fixes in order, on top of it. Padding is pasted after, so it is never changed |
| Selecting by colour | Always on the colours the model drew, not the aligned ones: a red rock that Align turned grey is still found by clicking it |
| Match by click | The selection's average Lab colour moves to the average around the click. Texture and contrast stay |
| Match to a cell / all cells | The existing table, colour by colour. Colours it does not know are left alone |
| Edges | Fade, so no hard line: in colour distance for a colour, 40 px for a lasso (as now) |
| Saved | `colour_edits.json` next to the attempt, copied into `job.json` on Apply. Old `colour_regions.json` files still re-place as before |
| Accepted cell | Apply un-accepts it (as any re-place does): asks first |

### New numbers (your ok)

| Number | Start |
|---|---|
| How alike, slider | 0 to 50 Lab (min 5 until 2026-11-29), starts at 15, fades out over the next 10 |
| Averaged around a click | 32 px circle |

### Work

| Step | What | State today |
|---|---|---|
| **3a** | `colour_edits.py`: select, leave, match by click; called after any method in `result_ingest` | shift, lasso mask and fade exist; selecting by colour and click match are new |
| | Page: Fix a colour, select, choose, live picture, B, Undo, Apply | drawing and "open another cell" exist; live picture and Undo are new |
| | **Stop. You try it on one bad cell.** If it is no good, 3b and 3c are not started | |
| **3b** | Whole cell: match to cell X or all accepted cells | table exists |
| **3c** | Panel clean-up (below) | rework |

Live picture: full size on the server (1/4 size was too blurry to judge), 1 to 1.5 s a change. If Align is on, the first one after a
setting change waits for the align once.

**3c, what is left on screen:** one line, "Colours: normal" or "Colours: off, darker 6, bluer 3" (or "too few
accepted cells to say"), with the red spots on the picture; **Fix a colour**; **Align colours** as now. Numbers,
swatches, method, learn from, reach, strength, what gets aligned: folded under **Details**. Old Draw area goes.

### Checks

- Few tests: pixels outside the selection are unchanged; leave = the model's pixels; the selection's average
  lands on the clicked colour; strength 0 = unchanged; fixes reload and re-place the same; works with no
  padding; with no fixes every method's output is the same as today.
- Clicked through in headless Edge on a copy of the run, never the real one.
- Good or not: your eye, on one cell.

### Limits

- New land that no accepted cell has: you choose its colour. It is then the reference for later cells.
- It fixes drift after the fact. It does not stop the model drifting.
- Match by click is one shift. A single shift over a whole cell was tried and dropped (it cannot fix contrast,
  `PROCESS_world_levels.md`). Here it is one shift per selected colour, and the whole cell uses the table.
- The table is weak: closer than raw in 10 of 17 cells. So 3b may not be worth keeping; 3a does not use it.
- Two lands of the same colour are selected together: lasso one of them.
- 3b: matched by `_map_shift`, so a whole-cell fix cannot be limited to a lasso or a colour.
- A lasso fades over 40 px inside its edge, so one under 80 px wide never works at full strength.

### Replaced

The first stage 3 (lasso with leave / align to padding / align to an area in another cell): its code and saved
areas stay readable, its controls go in 3c.

## Stage 4: see both colours, pick from suggestions

Stage 3 is half built: the colour strip cannot be clicked, the colour to change to is a tiny square, and
nothing shows where either colour is. "Show what is selected" darkens everything else, padding too. **Built 2026-11-29.**

### How you use it

1. **From** (the colour to change). Click it on the picture, or click a row in the suggestions.
   A big swatch labelled **From** shows it.
2. **To** (the colour to change it to). Click it on the picture, its padding, or another cell, or take the
   row's suggestion. A big swatch labelled **To** shows it.
3. **Show: From / To / Off** switch. From = outline round every pixel like the From colour. To = outline round
   every pixel like the To colour, in this cell and its padding. Nothing else on the picture changes.
4. **Before / After** button (and hold B): the picture without and with the change.
5. **Strength**, then **Apply** or **Undo**.

### Suggestions

- One row per main colour of this cell: **here** (what this generation drew) → **normal** (what the accepted
  cells made of the same original colour).
- Click a row: From = here, To = normal, both filled in.
- A row with no normal yet says "no suggestion" and cannot be clicked.

### Panel, top to bottom

From [swatch] · To [swatch] · Show From / To / Off · Suggestions · Before / After · Strength · Apply / Undo ·
list of fixes. Lasso and Whole cell stay, as ways to limit From. "Show what is selected" and the swatches under
Details go.

### New numbers (your ok)

| Number | Start |
|---|---|
| Outline | 2 px, magenta |

### Work

| Step | What | State today |
|---|---|---|
| **4a** | Server: outline for any colour, over the cell and its padding | selection exists for the new cell only |
| **4b** | Page: From / To swatches, Show switch, clickable suggestions, Before / After button, panel order | suggestions already worked out; B exists |
| | **Stop. You try it on level 12.** | |

### Checks

- Few tests: the outline sits on pixels of that colour; a suggestion row fills From and To; padding is outlined.
- One click-through on a copy of the run (asks first: a few minutes).
- Good or not: your eye, on level 12.

---

## What stays open

- **First cell of a new kind of land** has no reference. Drift from the original is shown, you judge
  it by eye, and once accepted it is the reference for the next ones. So: do that cell carefully,
  or Postpone it until something beside it is accepted.
- The original is one picture, so its colours agree with each other. If the compose itself has a
  colour you do not want, none of this fixes it; that is fixed in Compose.

## Not in this plan

- References from other levels or other runs (other compose = other starting colours).
- Hand sliders for hue, brightness, saturation.
- Sending a palette to the model with the generation.
- Re-aligning cells already accepted.
- Any change to padding, match or swap.

## Already tried (`PROCESS_world_levels.md`), and what differs

- Single Lab offset and full-palette quantile match, whole cell: dropped. Here nothing is applied to
  a whole cell; every shift is per colour and limited by trust.
- Clean pairs (9x9 lightness correlation): no gain. Trust does not filter pairs, it limits where the
  result is applied.

## Docs to update as built

`PROCESS_world_levels.md` (method, numbers, Tried), `PROCESS_level_review_page.md` (panel, controls),
this file's status line. No server or port change, so no `DEV_SERVERS.md`.
