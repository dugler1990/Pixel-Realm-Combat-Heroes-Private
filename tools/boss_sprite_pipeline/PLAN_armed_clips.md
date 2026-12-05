# Armed clips: plan (2026-12-05, for the user's check)

Goal: the barb holds his weapon clear of his body in idle, walk, run and jump. Clips generated with the
weapon in the prompt, one pod session shared with the move library's session C.
Fault and numbers: `PROCESS_weapons.md` Known errors (weapon inside his body: idle 38 %, run 88 %, jump 30 %).
Not in this plan: attacks from the sword guard (they need the picked guard pinned: a later session), the
game switching clips by what he holds (needs its own plan), crossfade (step 6).

## Facts (read 2026-12-05)

- Game clips now (`Graphics/Meshes/barb/clips.json`): idle_v1_00, walk_v1_02, run_v1_02, jump_up_00,
  cast_overhead_v1_00 (both hands), sword_slash_v1_00. Only the last has a weapon in its prompt
  (`kimodo/cells_barb_moves.json`: "A warrior holding a sword in his right hand slashes ..."): 0 % inside.
- The library has no armed idle, walk or run (312 barb bakes, by name).
- Method (`PROCESS_move_library.md` on `docs/move-library`, from FINDINGS_kimodo_generation.md): one sentence,
  "A person ...", one behaviour, body mechanics, the end stated; `Kimodo-SOMA-RP-v1`, fixed seed, 3+ samples;
  `driver.py <cells> <model>`; judged by eye. On the barb: kinref (`rigging.bake.kinref`, anim-suite), never
  `bake.one`.
- Pod time there: session A, fresh install + 13 cells, 6 min (A40). Kinref on 66 clips 28 s.
- Move library session C is written and not run: `cells_session_c1.json` (11 cells: 8 high kicks, boxing and
  Shaolin guards, a plain stand), `r_session_c.sh`. Its move tree lists a "sword" style: "Sword guard: not
  planned yet" (`move_tree/moves.json`).
- Kimodo cannot be told where a hand is by a pin on one joint (pins must be a whole real pose; POD_SESSION.md,
  PROCESS_move_library.md). So the weapon hand is steered by the prompt only.

## Cells

`kimodo/cells_armed.json`: 28 cells, 110 takes, seed 12345. 5 takes for the thirteen he must pick from, 3 for the rest.
Three wordings of each thing he picks (carry, guard, walk, run; user 2026-12-05). Steps and transitions: one wording,
they are generated again from the picked guard.

| Group | Cells | s |
|---|---|---|
| carry idles (pick one) | `armed_idle_low` (arm a little out, sword forward and down), `armed_idle_ready` (in front of the hip, forward and up), `armed_idle_shoulder` | 4 |
| guards (pick one) | `armed_guard_point` (right foot forward, sword at the opponent's face), `armed_guard_high` (sword up beside the right shoulder), `armed_guard_low` (knees bent, sword low in front) | 4 |
| walk | `armed_walk_low`, `_ready`, `_shoulder` | 3 |
| run | `armed_run_low` (out to the side, pointing back), `armed_run_ready`, `armed_run_up` (upright at the shoulder) | 2.5 |
| jump | `armed_jump` | 2.5 |
| guard steps | `armed_step_fwd`, `_back`, `_left`, `_right`, `armed_backstep` | 2 |
| transitions | `armed_guard_up`, `armed_guard_down`, `armed_draw`, `armed_sheathe` | 2.5-3 |
| other game clips | `armed_cast` (left hand casts, sword low), `armed_hit` | 4, 2.5 |
| two hands (step 5) | `twohand_idle`, `twohand_idle_rest`, `twohand_walk`, `twohand_run` | 2.5-4 |

Wording: "A person ... holding a sword in their right hand ...", where the sword points said in each.

## Open, his call

| # | Question | Proposed |
|---|---|---|
| C1 | Which carry, which guard | he picks by eye: three carries, three guards, five takes each; walk and run follow the carry |
| C2 | The move library's cells in the same pod | session C as written (its chat runs or hands over `r_session_c.sh`); more of its "todo" moves only if that chat writes the cells |
| C3 | Mapping of the six game clips | new clips come on the barb by kinref; the six in game are old `ik` bakes. Replace idle, walk, run, jump, cast by the new armed ones; attack stays until it is rebaked (A5) |
| C4 | Unarmed barb | keeps today's clips; the game picks the armed set when he holds a weapon (not built: own plan) |

## Steps

1. His check of the cells (this file, `cells_armed.json`). Changes go in the cells file.
2. Pod up (A40 / L40S). Kimodo install as session A. First `armed_idle_low` alone (FINDINGS item 11): BVH
   written, stick looked at. Then the rest of `cells_armed.json`; then session C.
3. Pull the BVHs. Stick sheet per group for his eye (`make_block.sh`).
4. Kinref on the pod for the takes worth a look (same pod session), keyed on the barb as a snapshot.
5. Measure on the barb, per take: share of the weapon's length inside his body, every frame (today's measure,
   sword and club_b). Pass: near 0 %, as the attack. Sheet with the numbers for his pick.
6. Stop the pod.
7. Picked takes into the game pack: not planned here. The route from a kinref snapshot to pack frames is
   A5's (not built).

## Risks

- The prompt may not turn the wrist: Kimodo makes body motion, it does not know the blade. Evidence it can:
  sword_slash only. That is what step 5 measures; three carries are asked so one may pass.
- Loops: generated idles and walks do not end where they start. walk / run were cut to one stride by hand
  (`clips.json` notes); the same for the new ones.
- "Guard" in a prompt is not one fixed pose (move library log: 30-92 deg apart). Guard steps and transitions
  from this run are for looking, not for chaining; pinned versions follow his guard pick.
- Step 5 needs the take's barb bones per frame outside the game pack: read from the kinref snapshot; not done
  before.
