# Armed clips in the game: plan (2026-12-06, for the user's check)

Goal: his picked armed takes play on the in-game barb. First he sees every pick moving (a reel in the test suite
window); then the game plays the armed idle, walk, run, jump and cast whenever he holds a weapon.
This is step 9 of `PLAN_armed_clips.md` and the first use of A5 (`docs/ARCHITECTURE_mesh_pose.md`: the barb's game
clips from kinref, decided clip by clip). No pod, no paid calls.

Not in this plan: the steps redo (next pod sitting), draw / sheathe, attacks from the guard (the move library's
tree), a hit reaction or step moves as game rules, crossfade (mesh pose step 6), two hands (step 5), the attack clip
(stays `sword_slash_v1_00`, the old `ik` bake).

## Facts (read or measured 2026-12-06)

- Clips reach the body pack by one proven route (`PROCESS_barb_clips.md` Method): `player_clips.py` (picks from
  `outfits/barb/character.json` `clips`; makes `clips.blend` + `clips.json`; 15 s) -> `export_mesh_runtime.py ...
  --skin --only <clips>` (2 min) -> `bake_body_capsules barb` (`body.json` holds `skin.npz`'s sha1: stale = he
  loads as a sprite) -> copy `clips.json`.
- `player_clips.py` writes exactly six actions (idle, move, run, attack, cast, jump) from one folder `clips.view`
  (`base.glb` + `clips/<clip>.glb`). Its rules: as is (idle, jump + timed parts), one stride with the travel taken
  out (move, run), cut to frame ranges (attack, cast).
- A kinref bake writes the same folder shape: `pod_sync/20261206_kinref_armed/view/` and
  `..._armed_pass2/view/` (`base.glb`, `clips/<take>.glb`). Same rig: the blend's rest and armature world against
  `skeleton.json` 0.0.
- The skeleton rule holds for kinref frames (`tests/test_skeleton.py`: every bone stays on its rest place under
  its parent, bound 1e-05 of his height): pass 1 8.0e-07, pass 2 1.9e-07; today's pack 7.8e-07.
- Worn pieces and the weapon read the body's pose since mesh pose step 2 (`piece_frames` gone,
  `PROCESS_mesh_pose.md`): A5 says "a body rebuild only". The pieces' packs still store the old six clips' frames.
  `stamp_packs.py` proves a piece by "its stored motion equals the body's on every frame".
- The game picks a clip in `PlayerMesh.update`: `clip_in(pack.ranges, choose_clip(...))`, with fallbacks
  (`CLIP_FALLBACK`). A held weapon is known there (`PlayerMesh.held`). Stride: `clips.json` `travel_per_frame`
  per clip. Jump: `clips.json` `jump.timing` (crouch, spring, air, land), read once for the pack.
- Entering or leaving any clip restarts it on frame 0 with no blend (D8, `PLAN_barb_clips.md`).
- His picks (PROCESS_weapons.md Log 2026-12-06), all pinned takes (ends 0.0 deg off the picked pose):
  jump take 4 (`armed_jump_pin_03`, 75 frames), cast take 3 (`armed_cast_pin_02`, 120), hit take 2
  (`armed_hit_pin_01`, 75), steps take 3 each (`armed_step_fwd_pin_02`, `_back_`, `_left_`, `_right_`,
  `armed_backstep_pin_02`, 60 each). Carry = `armed_idle_low_01` (120 frames). Walk and run: not picked.
- The picked jump, stick: hips lowest at f24, feet off the ground f31-f47, top f39 (0.44 m up). Today's jump
  (`jump_up_00`): crouch f1-19, spring f20-26, air holds f26, land f43-60.
- The picked cast, stick: left hand moves (over 0.5 m/s) f2-f53, highest at f24, fastest at f19. Today's cast is a
  24-frame window stretched over the attack time.
- Pack today: 285 frames. With the clips below about 960 (skin matrices: under 2 MB).

## Decisions, his call

| # | Question | Proposed |
|---|---|---|
| G1 | Which walk and run take | of the five `armed_walk_low` / `armed_run_low` takes (the row of his carry), the one whose stride closes best (`player_clips.py`'s own `loop_err`); he sees it in the reel and can name another |
| G2 | Armed idle | `armed_idle_low_01` whole, at half speed as today's idle |
| G3 | Route | the proven one, whole body pack rebuilt. Check after: the pack's mesh arrays (`rest_pos`, `indices`, `joints`, `weights`, `uv`) equal the old pack's; if not, stop and say so |
| G4 | One folder for `player_clips.py` | a new view folder `characters/barb/view/armed_v1/`: `base.glb` and the clip glbs copied in (today's six from `view/v1`, the picks from the two kinref bakes). No change to how clips load |
| G5 | More than six clips | `character.json` `clips.extra`: a list of {game clip name, source clip, rule: `as_is` / `stride` / `frames`}. `player_clips.py` builds each by the rule that exists; the six stay as they are |
| G6 | When the game plays the armed set | he holds a weapon (`PlayerMesh.held` not empty): `armed_<clip>` if the pack has it, else `<clip>`. So idle, move, run, jump, cast change; attack does not (no `armed_attack`) |
| G7 | Armed jump's timed parts | from the take, by the rule used for today's (D5, D9): crouch f1-24, spring f25-32, air holds f32, land f48-75; spring times as today (230 / 115 ms). His look; numbers move only on his word |
| G8 | Armed cast's window | f2-f53 (the whole hand motion), stretched over the attack time as today. His look |
| G9 | Hit and the five steps | in the pack for the reel only: no game rule plays them |
| G10 | Pieces' stored frames | left as they are (not read since step 2). `stamp_packs.py` could no longer re-prove them by equal motion: the stamps stay; the rule's wording is a mesh-pose matter, noted there, not changed here |
| G11 | Unarmed barb | today's six, unchanged |

## Steps

Each is one commit and leaves the game working.

1. **Clips built.** `view/armed_v1` (G4). `characters.py` + `player_clips.py`: `clips.extra` (G5), names
   `armed_idle`, `armed_move`, `armed_run`, `armed_jump`, `armed_cast`, `armed_hit`, `armed_step_fwd`, `_back`,
   `_left`, `_right`, `armed_backstep`. `--dry-run` prints the picks. Printed per clip: frames, stride window,
   `loop_err`, travel (G1 decided here from the five takes' numbers).
2. **Body pack.** The Method's four commands with the longer `--only` list. Checks: G3's mesh arrays; skeleton
   stamp unchanged; `tests/test_skeleton.py`, `test_roles.py`, `test_mesh_pose.py`, `test_wound_pose.py`; a plate
   gauntlet and the sword follow the hand on an armed clip (same pose: one check); `PlayerMesh('barb', 56)` loads.
   The fault's own measure repeated on the new pack (PROCESS_weapons.md Known errors: sword inside his body, idle
   38 %, run 88 %, jump 30 %): the armed clips, same frames rule. Pass: near 0 %.
3. **Reel.** Test suite scene `armed_reel` (`Code/PROCESS_test_suite.md`): full plate and the sword, every armed
   clip in turn with its name on screen, then today's six. Window for his look; headless passes when every clip
   named is in the pack and played to its last frame. **His look here, before step 4.**
4. **The game picks the armed set** (G6): clip name, stride and jump timing per set (`clips.json`
   `armed_jump.timing`, G7; `armed_cast` frames, G8). Tests: the choice with and without a held weapon, the
   fallback when a pack has no armed clips (every other mesh hero). Scene `sword_swing` and the full headless run
   as the baseline. His look: walk, run, leap and cast with the sword in the test suite window.
5. **Docs.** `PROCESS_weapons.md` (method, log), `PROCESS_barb_clips.md` Method (the longer clip list),
   `Code/PROCESS_test_suite.md` scene line, architecture A5 row (which clips are kinref now).

## Risks

- The export decimates the mesh again. If it does not come out identical (G3's check), the body's capsules,
  regions and the plate's fit would shift: stop there. Fallback to offer then: write only the new frames into the
  existing `skin.npz` (the bones are the same), a route not used before.
- The guard is wide (feet 0.57 of his height apart) and today's attack starts from the old upright idle: a visible
  jump of pose at every swing until crossfade (step 6) or attacks made from the guard.
- The armed jump was generated as a jump straight up from the carry; the leap stretches its parts over the charge
  and the flight. The part frames (G7) are read from the stick, not seen on him yet.
- 14 of 72 pass 1 takes failed the mapping's pose check, all walk, run or two-hand (shoulder or foot 40-46 deg).
  G1's take may be one of them: its check result is printed in step 1.
- Strides: a kinref walk was never cut to a stride before; `loop_err` tells (today's move 0.021, run 0.043).
