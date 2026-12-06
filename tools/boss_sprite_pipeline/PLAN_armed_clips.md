# Armed clips: plan (2026-12-05, for the user's check)

Goal: the barb holds his weapon clear of his body in idle, walk, run and jump, and every armed move starts and
ends on a picked key pose (a stance), as the move library does it. One pod, shared with the move library's
session C.
Fault and numbers: `PROCESS_weapons.md` Known errors (weapon inside his body: idle 38 %, run 88 %, jump 30 %).
Not in this plan: attacks from the sword guard (after the guard is picked, in the move library's tree), the
game switching clips by what he holds (own plan), crossfade (step 6).

Status 2026-12-06: steps 1-4 done (pass 1 and session C generated, pod stopped by him, sheets drawn); numbers in
`PROCESS_weapons.md` Log. Found: the six wordings gave one wide stance, no relaxed carry.
Step 5, his picks 2026-12-06: carry = the row `armed_idle_low`, guard = the row `armed_guard_point` -> pose files
`sword_1h/carry.json`, `sword_1h/guard.json` (take and frame in each file). The two are 2.6 deg apart: his call whether
they are one stance (then `armed_guard_up` / `_down` drop out). Two-handed guard and `neutral/stand` not picked.
Steps 6-8 done 2026-12-06 in the same pod sitting (his go; carry and guard kept as two files, used as one stance:
`armed_guard_up` / `_down` dropped, 10 cells; `neutral/stand` taken by the same rule): pinned ends 0.0 deg off the
poses, sheets MOVES_steps / MOVES_others drawn, not snapped (nothing to correct). Waits on: his eye on the sheets and
his pick of one take per move; then step 9 (into the game: A5's route, own plan).
His eye 2026-12-06 (PROCESS_weapons.md Log): to try: step_fwd 3, step_back 3, step_left 3, step_right 3, backstep 3,
jump 4, cast 1 or 3, hit 2. Failed: draw, sheathe. Steps over-wide when the travel-side foot goes first (13 of 15):
again with the trailing foot first. Open: steps redo (pod), the picks seen moving (step 9's plan).
Step 9's plan: `PLAN_armed_in_game.md` (2026-12-06, for his check).

## Facts (read 2026-12-05)

- Game clips now (`Graphics/Meshes/barb/clips.json`): idle_v1_00, walk_v1_02, run_v1_02, jump_up_00,
  cast_overhead_v1_00 (both hands), sword_slash_v1_00. Only the last has a weapon in its prompt
  (`kimodo/cells_barb_moves.json`: "A warrior holding a sword in his right hand slashes ..."): 0 % inside.
- The library has no armed idle, walk or run (312 barb bakes, by name).
- Key poses, the move library's way (PLAN_move_library.md §3, §4, §6 on `docs/move-library`):
  - a pose = one frame he picks from a generated guard idle, saved whole (`anim_library/poses/<style>/<pose>.json`);
  - a move runs start pose -> end pose: generated unpinned, then again with the pose pinned whole-body on its
    first and last frame at the unpinned take's own spot (`build_guard_pins.py --way fullbody`), then snapped
    (`pose_snap.py`). Measured there: pinned ends 0.0 deg off the pose, unpinned 30-92 deg;
  - loops (idle, walk, run) are not pinned or snapped: entering and leaving one crossfades;
  - a hit starts from whatever pose is playing and ends on a pose;
  - its pose list already names `sword_1h`, `two_handed` guards and a neutral `stand`. Picked so far: Muay Thai
    guard. Its tree's "sword" style: "Sword guard: not planned yet" (`move_tree/moves.json`).
- Method for prompts (PROCESS_move_library.md, FINDINGS_kimodo_generation.md): one sentence, "A person ...",
  one behaviour, body mechanics, the end stated; `Kimodo-SOMA-RP-v1`, fixed seed, 3+ samples; `driver.py`;
  judged by eye. On the barb: kinref (`rigging.bake.kinref`, anim-suite), never `bake.one`.
- Pod time there: fresh install + 13 cells 6 min (A40). Kinref on 66 clips 28 s.
- Move library session C is written and not run: `cells_session_c1.json` (8 high kicks, boxing and Shaolin
  guards, a plain stand), `r_session_c.sh`.
- A pin on one joint does nothing; pins must be a whole real pose (PROCESS_move_library.md Known errors). So
  the weapon hand is steered by the prompt in pass 1, and by the picked pose after.
- `build_guard_pins.py` takes one pose for both ends.

## Key poses for the sword (his picks)

| Pose | What | Picked from |
|---|---|---|
| `sword_1h/carry` | standing, sword in the right hand clear of his body: his armed idle | 3 carry idles x 5 takes |
| `sword_1h/guard` | the fighting stance: armed moves and attacks start and end here | 3 guards x 5 takes |
| `two_handed/guard` | both hands on a greatsword (step 5) | 2 idles x 3 takes |
| `neutral/stand` | no weapon: draw starts here, sheathe ends here | the move library's session C (`stand_neutral`) |

## Pass 1: pose candidates and loops

`kimodo/cells_armed.json`: 16 cells, 72 takes, seed 12345, no pins.
| Group | Cells | s | takes |
|---|---|---|---|
| carry idles | `armed_idle_low` (arm a little out, sword forward and down), `armed_idle_ready` (in front of the hip, forward and up), `armed_idle_shoulder` | 4 | 5 |
| guards | `armed_guard_point` (right foot forward, sword at the opponent's face), `armed_guard_high` (sword up beside the right shoulder), `armed_guard_low` (knees bent, sword low in front) | 4 | 5 |
| walk (loop) | `armed_walk_low`, `_ready`, `_shoulder` | 3 | 5 |
| run (loop) | `armed_run_low` (out to the side, pointing back), `armed_run_ready`, `armed_run_up` | 2.5 | 5 |
| two hands | `twohand_idle`, `twohand_idle_rest`, `twohand_walk`, `twohand_run` | 2.5-4 | 3 |

Wording: "A person ... holding a sword in their right hand ...", where the sword points said in each.

## Pass 2: moves between the picked poses

`kimodo/cells_armed_moves.json`: 12 cells, 38 takes; each names `start_pose`, `end_pose`. Generated unpinned,
then pinned on the unpinned take's spot, then snapped (as session C's two passes).
| Start -> end | Cells |
|---|---|
| carry -> carry | `armed_jump`, `armed_cast` (left hand casts, sword low) |
| any -> carry | `armed_hit` (end pinned only) |
| guard -> guard | `armed_step_fwd`, `_back`, `_left`, `_right`, `armed_backstep` |
| carry -> guard, guard -> carry | `armed_guard_up`, `armed_guard_down` |
| stand -> guard, guard -> stand | `armed_draw`, `armed_sheathe` |

## Open, his call

| # | Question | Proposed |
|---|---|---|
| C1 | Which carry, which guard | he picks a frame by eye from pass 1 (three wordings, five takes each); walk and run follow the carry |
| C2 | One pod sitting or two | two: pass 1 and session C, pod stopped, he picks, then pass 2 (install again, 6 min). One sitting only if he picks while the pod waits |
| C3 | The move library's cells in the same pod | session C as written; more of its "todo" moves only if that chat writes the cells |
| C4 | Who owns the sword poses and moves | the move library's tree (its "sword" style); this plan fills it. That chat checks names and pins |
| C5 | Mapping of the six game clips | new clips come on the barb by kinref; the six in game are old `ik` bakes. Replace idle, walk, run, jump, cast by the armed ones; attack stays until it is rebaked (A5) |
| C6 | Unarmed barb | keeps today's clips; the game picks the armed set when he holds a weapon (not built: own plan) |

## Steps

1. His check of the cells (this file, the two cells files). Changes go in the cells files.
2. Pod up (A40 / L40S). Kimodo install as session A. First `armed_idle_low` alone (FINDINGS item 11): BVH
   written, stick looked at. Then the rest of pass 1; then session C.
3. Pull the BVHs and npz. Stop the pod (C2).
4. Candidate sheets on the barb for his pick (kinref needs the pod: done in step 2's sitting for the idles and
   guards), numbered frames as the Muay Thai guard sheet. With each: share of the weapon's length inside his
   body (today's measure, sword and club_b). Pass: near 0 %, as the attack.
5. His picks -> pose files (`anim_library/poses/sword_1h/carry.json`, `guard.json`, `two_handed/guard.json`).
6. Tool: two poses in one pin file (start pose on frame 0, end pose on the last): `build_guard_pins.py` takes
   one today. With the move library's chat (its tool). Pass-2 builder as `make_session_c2.py`.
7. Pod up. Pass 2: unpinned, pins built, pinned. Kinref. Stop the pod.
8. Snap, `snap_check`, sheets for his eye, the inside-his-body number per take.
9. Picked takes into the game pack: not planned here. The route from a kinref snapshot to pack frames is
   A5's (not built).

## Risks

- The prompt may not turn the wrist: Kimodo makes body motion, it does not know the blade. Evidence it can:
  sword_slash only. Step 4 measures it; three wordings are asked so one may pass. After the pick, the pinned
  pose carries the wrist into every move's ends, not its middle.
- Loops do not end where they start. walk / run were cut to one stride by hand (`clips.json` notes); the same
  for the new ones.
- Whole-body pins on two frames did not make the move library's clips limp (session B); not yet seen by his eye
  there.
- Step 4 needs the take's barb bones per frame outside the game pack: read from the kinref snapshot; not done
  before.
