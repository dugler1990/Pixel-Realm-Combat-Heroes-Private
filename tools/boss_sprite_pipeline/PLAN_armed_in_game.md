# Armed clips in the game: plan, version 2 (2026-12-06, after four reviews; for the user's OK)

Goal: his picked armed takes play on the in-game barb. First he sees every pick moving (a reel in the test suite
window); then the game plays the armed idle, walk, run, jump and cast whenever he holds a one-handed weapon.
This is step 9 of `PLAN_armed_clips.md` and the first use of A5 (`docs/ARCHITECTURE_mesh_pose.md`: the barb's game
clips from kinref, decided clip by clip). No pod, no paid calls.

Owner (user 2026-12-06): this chat builds the game side (clips into the pack, clip sets by style, later crossfade).
The move library's chat ("Structured animation library for character combat") does not start its phase 4 build; it
sends what its move families need from the pack's clip data (phases, contact, input window, start frame, chains).
Open input M1: not received yet. This plan leaves room for it (step 4: data per pack clip) and builds none of it.

Status 2026-12-06: steps 1-3 built on his go (numbers: `PROCESS_weapons.md` Log). As built: the frame bake is
`bake_clip_frames.py`, the write `add_clip_frames.py`; strides carry `cycle` (their length measured from the feet:
the search otherwise cut both to 12 frames); the pack holds 900 frames, 17 clips; `export_outfit.py` not changed.
His look at the reel: "they look okay". Step 4 built on his go ("do 2"): as planned, plus the tool `clip_sets.py`
(writes `sets`, the play fields and the grips' `style` from the character and outfit files) and the scene
`armed_play` for his look. Numbers: `PROCESS_weapons.md` Log. Waits on: his look at `armed_play` (G8 cast, G9 jump,
the run's pace can move on his word).

Version 1 (d96a3134) was reviewed by two Sonnet and two Opus (high) agents. What changed: the route (frames only,
not a pack rebuild), clip sets by style in place of a name prefix, the pieces' proof rule fixed first, the idle cut
to a clean loop, a rule for the walk and run takes, the jump's parts corrected, every step's tests named.
"(review)" marks a fact a reviewer reported with file and line that was not checked again here.

Not in this plan: the steps redo (next pod sitting), draw / sheathe, attacks from the guard (the move library's
tree), a hit reaction or step moves as game rules, chains and input windows (the move library's phase 4, on this
base), crossfade (mesh pose step 6), two hands (step 5), the attack clip (stays `sword_slash_v1_00`, the old `ik`
bake), `barb_armour` (G5), wounds with the wide stance (Risks).

## Facts

- Clips reach the body pack today by `player_clips.py` (picks from `outfits/barb/character.json` `clips`; makes
  `clips.blend` + `clips.json`) -> `export_mesh_runtime.py --skin` (decimates the mesh, bakes every frame) ->
  `bake_body_capsules barb` (`body.json` holds the sha1 of the whole `skin.npz`: any rewrite needs it rerun, else he
  loads as a sprite) -> copy `clips.json` (`PROCESS_barb_clips.md` Method).
- The exporter lays clips out in name order (`export_mesh_runtime.py:233`): any `armed_*` name sorts before
  `attack`, so a rebuild moves every existing clip's frame numbers (review, two agents). Tests that name frames:
  `tests/damage/test_mesh_points.py:59, 79`. The 2026-12-02 rebuild changed the vertex count, 107,226 to 107,237
  (review); the armour's hides are keyed on the mesh's sha1 and dropped with a warning when it changes (review).
- A frame's skin matrices come from the armature alone (`export_mesh_runtime.py:246-253`): the mesh is not needed to
  bake frames. Done here on 2026-12-06 for the pick sheets (`_checks/take_skin.py`): the blend's rest and armature
  world against `skeleton.json` 0.0; kinref frames keep every bone on its rest place under its parent (8.0e-07 /
  1.9e-07 of his height, bound 1e-05).
- `player_clips.py`: six fixed names (`GAME`, `characters.CLIP_FIELDS`), one folder `clips.view`, and each clip's
  frame rate read from `<clips.source>/<clip>.bvh` (review). Its `stride` / `splice` / `trim` edit the source action
  in place: two game clips cut from one take corrupt each other (review). The kinref takes' BVHs are in
  `pod_sync/20261206_kinref_armed/results/` and `..._armed_pass2/results/`, 30 fps (review).
- The game tests clip names literally (review, three agents): `player_mesh.py:28` (`CLIP_FALLBACK`), `:93-97`
  (stride for move and run only, jump timing from `clips["jump"]`), `:129`, `:133`, `:138`, `:153`, `:163`;
  `mesh_boss.py:462` (`_HALF_SPEED`: idle only); `test_suite_driver.py:1095, 1288`.
- `PlayerMesh.held` is filled from equipment even for a weapon he has no grip for (`Player.py:476`, review);
  `PlayerMesh.grip()` is his grip for the weapon he holds, or None (`player_mesh.py:201`). Grip files
  (`Graphics/Meshes/barb/grips/<weapon>.json`) have no style field (13 files).
- Worn pieces: the game reads no frames from a piece pack (review, two agents). A test does:
  `tests/damage/test_armour_hits.py:133-141`. `stamp_packs.same_skeleton` needs the piece's frame count and ranges
  to equal the body's, and `export_outfit.py` stops a new piece's export when they differ (review, two agents).
  `tests/test_mesh_player.py:66` asserts the barb's clips are exactly the six.
- `barb_armour` is a second body pack and a selectable hero (`Graphics/PlayerSelectionDict.json:80-83`, review).
- Attack time: 400 ms + the weapon's cooldown; sword 500 ms (review). Today's 24-frame cast plays at 1.6x its own
  pace; frames 2-53 of the picked cast would play at 3.5x.
- His picks, stick data (review, measured on `posed_joints`, his height 1.627 m):
  - idle `armed_idle_low_01`: frame 1 is 4.4 cm mean (14.4 cm sword hand) from the pinned moves' first frame; its
    seam f120 -> f1 moves the sword hand 17.6 cm. Frames 33-95: seam 2.2 cm, start 1.7 cm from the picked pose.
  - jump `armed_jump_pin_03`: hips still until f15, lowest f24; both legs straight first at f32; touchdown f47-48;
    landing dips deeper than the crouch and takes 0.93 s (today 0.6 s). Its ends are within 1.2 cm of each other.
  - cast `armed_cast_pin_02`: left hand rises from f8, top f23-24, back down by f42; f2 and f53 are 1.1 / 3.9 cm
    from the picked pose.
  - walks `armed_walk_low_00..04`: all hold one full stride (27-32 frames); turn inside the stride 04 0.5 deg, 01
    1.0, 00 6.9, 03 8.2; travel against his facing 04 13 deg, 01 20, 00 37, 02 40, 03 49.
  - runs `armed_run_low_00..04`: only 01 (21 frames) and 03 (20) hold a full stride; turn 03 1.9 deg, 00 21;
    every run travels 31-41 deg off his facing.
  - with no blend, idle <-> walk / run is the worst switch: the sword hand is 26-54 cm from its guard place on any
    walk or run frame; 9.4-9.6 cm mean at the nearest phase.
- Tried and dropped: searched `PROCESS_weapons.md`, `PROCESS_barb_clips.md`, `PROCESS_rigging.md` (review): no
  repeat. Writing frames into an existing pack was not done before.

## Decisions (proposed; none is the user's yet)

| # | Question | Proposed |
|---|---|---|
| G1 | How the game picks armed clips | a table of clip sets by style in `clips.json`: `sets: {"sword_1h": {"idle": <pack clip>, "move": ..., "run": ..., "jump": ..., "cast": ...}}`. `choose_clip` returns the role as today; the set maps it to a pack clip; a role the set lacks uses today's clip (so attack needs no special case). Style names are the move library's (`sword_1h`, `two_handed`, `neutral`) |
| G2 | Which weapons use `sword_1h` | every one-handed weapon he has a grip for: a `style` field in his grip file (`grips/<weapon>.json`), written by the grip tool. `greatsword_a`: no style, today's clips, until step 5. Armed = `grip()` is not None and its style has a set |
| G3 | Route into the pack | frames only: bake the new clips' matrices from `clips.blend`'s armature and append them after today's last frame in `skin.npz`; mesh arrays untouched; today's 285 frames stay where they are |
| G4 | Pieces' proof rule | `stamp_packs.same_skeleton` compares the clips a piece has, by name, with the body's clips of the same name; the test reads the pose. New pieces are exported with `idle` only. Existing pieces untouched |
| G5 | `barb_armour` | no armed clips now: it has no set, plays today's clips with a sword. Stated, tested |
| G6 | Armed idle | frames 33-95 of `armed_idle_low_01` (63 frames), at half speed as today's idle |
| G7 | Walk and run takes | the take must hold one full stride and turn under 3 deg inside it; then the least sideways travel; then `loop_err`. On the stick data: walk `armed_walk_low_04`, run `armed_run_low_03`. Each loop starts on its frame nearest the guard. If the runs look sideways in the reel, runs join the steps on the redo list |
| G8 | Cast | frames 2-53, stretched over the attack time (3.5x its own pace): joins the idle at both ends. His look in step 5. If it reads as a flick: let it play out past the attack time, a new game rule, asked then |
| G9 | Jump's timed parts | crouch f13-24, spring f25-32 in 267 -> 133 ms (today's pace rule on 8 frames), air holds f32, land f48-75 |
| G10 | Clip builder's input | one list in `character.json` `clips`: the six entries as today plus `more`: [{name, clip, view, source, rule: `as_is` / `stride` / `frames`, frames, start}]. Each entry names its own folders, so nothing is copied; one source take feeds one game clip |
| G11 | Hit and the five steps | in the pack for the reel only: no set names them, no game rule plays them |
| G12 | Unarmed barb, every other mesh hero | today's six, unchanged (no `sets` in their `clips.json`) |

## Steps

Each is one commit, leaves the game and the tests working, and updates its own docs (`PROCESS_weapons.md`;
`PROCESS_barb_clips.md` Method in step 2; `Code/PROCESS_test_suite.md` in step 3; architecture A5 row in step 4).
Gate for every step: the wider test run's failing set equals the one before the step (the 9 known today).

1. **Pieces' proof rule** (G4). `stamp_packs.same_skeleton` by clip name; `export_outfit.py` exports pieces with
   `idle`; `tests/damage/test_armour_hits.py` `_truth` reads `skin.pose()`. Check: `stamp_packs barb --dry-run`
   lists the same packs as before as proven; `test_skeleton.py`, `test_armour_hits.py` pass. Nothing in the game
   changes.
2. **Clips into the pack** (G3, G6, G7, G9, G10, G11).
   - `characters.py` + `player_clips.py`: the `more` list; `--dry-run` prints the picks. Printed per clip: frames,
     stride window, turn inside it, `loop_err`, travel, the kinref pose check's result for the take.
   - New `tools/boss_sprite_pipeline/add_clip_frames.py` (Blender for the bake, numpy for the write): bakes every
     action of `clips.blend` from the armature; stops unless its bones are `skeleton.json`'s (stamp) and its bake of
     today's six equals the stored frames within 2e-07; appends the new clips; writes `ranges` in `skin.npz` and
     `pack.json`; `clips.json` gains each new clip's data. Then `bake_body_capsules barb`.
   - Pack clip names: `sword_1h_idle`, `sword_1h_move`, `sword_1h_run`, `sword_1h_jump`, `sword_1h_cast`,
     `sword_1h_hit`, `sword_1h_step_fwd`, `_back`, `_left`, `_right`, `sword_1h_backstep`.
   - Tests changed in this commit: `tests/test_mesh_player.py:66` (the six are present, not the whole set).
   - Checks, with numbers: mesh arrays (`rest_pos`, `indices`, `joints`, `weights`, `uv`) byte-equal the old pack's;
     the six clips' frames and frame numbers unchanged (0.0); pack fps 30 and the new clips' frame counts equal
     their takes' (no 0.8x: `PROCESS_barb_clips.md` Known errors); `test_skeleton.py`, `test_roles.py`,
     `test_mesh_pose.py`, `test_wound_pose.py`, `test_mesh_points.py` pass; plate gauntlet and sword against the
     body's hand on every new frame within `test_mesh_pose.py`'s bound; `PlayerMesh('barb', 56)` loads; sword inside
     his body per new clip, mean over the clip at most 1 % and the worst frame printed (today's idle 23 %, by the
     2026-12-06 measure). Nothing plays the new clips yet.
3. **Reel.** Test suite scene `armed_reel`, in `EXTRA_SCENARIOS`: full plate and the sword; each `sword_1h_*` clip
   alone with its name on screen, then the switches idle -> walk -> run -> idle, then today's six. The scene sets
   the clip after `Player.update` (order checked when built). Headless passes when every clip named is in the
   pack, was shown to its last frame, and the shown frame lay inside that clip's range on every tick.
   **His look here, before step 4.** Walk, run (G7), idle loop (G6) can change on his word; the pack is rebuilt by
   step 2's command.
4. **The game plays the set** (G1, G2, G5, G8, G9, G12).
   - `clips.json`: `sets`, and per pack clip its data: `travel_per_frame`, `timing` (jump parts), `speed` (0.5 for
     the idle), `loop`, `stretch` (over the attack time). `PlayerMesh` reads stride, timing, speed, loop and
     stretch by pack clip, not by the names idle / move / run / attack / cast / jump; `_HALF_SPEED` stays for
     bosses. This is the place M1's fields (phases, contact, input window) will join; none is added here.
   - `grips/<weapon>.json` `style` for the 12 one-handed weapons (grip tool + the files).
   - Tests: the role -> clip choice with a sword, with the greatsword, with empty hands, for `barb_armour`, for a
     hero whose pack has no sets; the frame shown lies inside the chosen clip's range; the jump's parts come from
     the armed jump's timing; the armed idle advances at half speed; `test_suite_driver.py:1095, 1288`.
   - Scene `sword_swing` and the full headless run as the baseline; one game launch from the worktree, closed
     with no errors in the log.
   - His look: walk, run, leap and cast with the sword in the test suite window (G8, G9 numbers move on his word).

## Risks

- The guard is wide (feet 0.57 of his height apart) and today's attack starts from the old upright idle: a visible
  jump of pose at every swing, and at every stop from a walk, until crossfade (step 6) or attacks made from the
  guard. Starting each loop on its guard-nearest frame (G7) shrinks it; it does not remove it.
- Every run take travels 31-41 deg off his facing: his legs may step to the side of where he moves. The reel shows
  it; the fix is new run takes (pod).
- The armed landing dips deeper than the crouch and is 0.3 s longer than today's; at the air hold his hips are
  0.26 m above standing and drop 0.18 m in one tick at the impact (review).
- Wounds: a broken leg locks straight under the hip; with the wide stance the foot goes 4-20 cm under the ground
  (review). Not solved here.
- Frames-only is a route not used before: step 2's two stops (bones, and today's six reproduced) are what make it
  safe. If the six do not reproduce within 2e-07, stop and say so.
- M1 may ask for clip data this layout does not fit; step 4 is the place to hear it before it is built.
