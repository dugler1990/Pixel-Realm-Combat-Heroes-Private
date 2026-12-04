# Armour over the body: plan (2026-12-03)

Goal: no skin through worn armour, in any clip, for any outfit; nothing to redo when clips change.
Branch `feat/armour-hide` (from `feat/barb-clips`), worktree `C:\Users\Douglas\Pixel-Realm-armour-hide`.
Process doc: `PROCESS_armour_hide.md`.

## Why

The game draws the whole body under rigid plates (one bone each, `explode2/slot_packs.py`); the new clips bend
him more, so skin shows (PROCESS_equipment.md known error; explode2/PLAN.md step 11 todo). Offline, deleting the
covered skin was replaced by the tuck on 2026-11-03 (holes at openings, `PROCESS_explode2.md:482-501`).
Review (Fable, simple numpy render, full plate, % of figure pixels): now 2.09 skin; hide only 0.53 skin + 0.57
holes; armour on the skin's weights + hide 0.18 skin + 0.06 holes, but plates bend.

## Two mechanisms, both made per piece at build time

1. **Hide:** each piece lists the body triangles it covers at rest (`explode_pose.hide_under` rule: 6 % / 3 % of
   the rest height). Bones = the piece's own bones and their children (fixes boots on the shin, fingers). The
   game draws the body without the worn pieces' triangles (one index buffer per worn set). The list is checked
   against the body mesh only (vertices, triangles), not the clips. Hidden skin takes no hits.
2. **Capped bend:** piece weights = rigid x (1 - c) + the skin's weights under it x c (both already in
   `slot_packs.py`). c = 0 is today.

## Test (decides)

Full plate, c = 0, 0.25, 0.5 (test values, the user picks). Measured by depth on every 3rd frame of the six
clips x 4 facings: skin in front of armour, see-through holes, plate stretch. Then the user looks in the game.

Result (2026-12-03, PROCESS_armour_hide.md log): skin 2.07 % -> 0.29 %, holes 0.22 %, stretch worst 8.1 % at
c = 0.5; the user played it: "okay, not perfect". Chosen: c = 0.5 (`plate_bend` in the outfit file).

## Then

Every outfit through `equip_install.py`; a few tests; docs (PROCESS_equipment.md, explode2/PLAN.md step 11).

## Limits

Seams may show a dark gap: the undergarment (explode2/PLAN.md U1-U5) is the fix, later. Joint limits in heavy
armour: later, only if needed. Not here: stuck arrows, whole armoured models.
