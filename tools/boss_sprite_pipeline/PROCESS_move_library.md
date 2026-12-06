# Move library: process

Plan: PLAN_move_library.md. Facts, commands, numbers.

## Method that works
From FINDINGS_kimodo_generation.md (2026-09-27); not yet re-proven for this plan.
- Prompt: one sentence, "A person ...", one behaviour, the return stated ("..., then returns to his guard").
  A style word is fine ("An angry person"). Body mechanics over character words. No creature words.
  The 112 barb `potential` clips used "A fighter / A kickboxer / A big man ..." instead; R2 keeps their prompts so
  only the pin changes.
- `Kimodo-SOMA-RP-v1` (pass it: `driver.py` defaults to SEED-v1.1), `--diffusion_steps 100`, cfg
  `separated 3.0 2.0`, fixed `--seed`, 3 samples per prompt.
- Cells: `kimodo/cells_*.json` (name, prompt, duration, samples, seed). `driver.py <cells.json> <model>` loads the
  model once (9-12 s a cell against ~80 s through the CLI, kimodo/README.md).
- A pod session in two commands (`kimodo/move_pod.py`, from the move-library worktree, HF token in the clipboard):
  `python tools/boss_sprite_pipeline/kimodo/move_pod.py go "<RunPod ssh line>" f` (upload tools / cells / poses / refs,
  install + run detached, kinref setup beside it, wait, pull to pod_sync/<date>_move_session_f), then
  `... move_pod.py post f --pod "<line>"` (snap pinned N 6, kinref -> snapshot kinref_session_f, review set). Then stop it.
- One pod session = as few `driver.py` calls as possible: every cell that needs no earlier output goes in ONE cells file
  (merge e0, e1, paths, kicks...); a second call only for cells built from the first call's takes (pass 2 pins).
  Each call reloads the model (~105 s on an A5000).
- On the barb: kinref, one command in the anim-suite worktree (feat/anim-suite, PROCESS_rigging.md "Kinematic
  Refinement"): `rigging.bake.kinref --character barb --pod "<line>" [--stage geo] --snapshot <name> <bvh_dir> <out>`;
  kick tweak on by default (share 0.5), `--off "kick tweak"` = kinref alone. Never plain `bake.one` (the live `human`).
- Judge by eye on the anim web. Peak deg/frame and hip range only rank what to look at first.

## Known errors
| Symptom | Cause | Fix |
|---|---|---|
| results overwrite each other | `--output` is a stem: text after a dot is dropped | no dots in output names (NOTES_kimodo_api.md) |
| export dies: einsum size 77 vs 30 | `model.skeleton` is somaskel30; export needs somaskel77 | `skeleton.somaskel77` (NOTES_kimodo_api.md) |
| pins land on the wrong frames | `frame_indices` are absolute | build constraints for the clip's own frame count |
| pins change nothing (16 Nov; R1 first try) | the saved constraint keeps joint rotations + root only; a joint's position is recomputed from them, so moving one joint's position is lost | pin a whole real pose (all rotations + root of one frame): `build_pins.py` |
| anchored clips go limp | FullBody pins all joints | R2 |
| ~2 model loads wasted, ~3.5 min pod (Session E, 2026-12-06) | r_session_e.sh called driver.py once per cells file (paths, kicks, e0, e1, e2) | merge the pass-1 cells into one file; mid-run fixed with r_session_e_rest.sh (e0 + e1 one call) |
| barb's kicks bent, feet flexed (2026-12-03) | baked with `bake.one` = the live `human` mapping (foot placed at ~70-80 % of his leg) | put clips on the barb with kinref / kinref_geo (anim-suite NOTES_retarget_options.md Method), never `bake.one` |

## Log
- 2026-12-02: plan written. Inventory: `index.json` 312 clips; barb tagged 214 (112 `potential`, 102
  `garbage`), 62 families among the 112. `index.json` prompt / model / duration null for all 312; prompts in
  `kimodo/cells_*.json`.
- 2026-12-02: reviewed by three agents (Sonnet; Opus medium; Opus extra high). Folded in with his answers:
  samples picked, not mixed; pose snap on every joint by rotation, position and heading kept; one current pose
  per character in the game; storage rules instead of a budget; game damage names; player hits with the mesh;
  input window and start frame; interrupt and loop kinds; R0 and R4 added; R1 measures pins from the npz.
  Out of scope by his call: two-handed grip, two-person moves, anim web naming.

- 2026-12-03: his go on the plan, D1 Muay Thai, R4. R0 written: `kimodo/build_pins.py` (pins at the control's
  middle frame F to each joint's position and rotation at its farthest frame G; built on SOMASkeleton30 and 77),
  `kimodo/pin_report.py` (distance to target at F; tested here on made-up data only), `cells_session_a.json`
  (R1 controls with and without post-processing, R2 unpinned cross / roundhouse / roll_side at their own length
  and 4 s with their own seeds, Muay Thai guard idle 4 s), `cells_r1_pins.json` (s30 / s77 x post on / off),
  `r_session_a.sh` (pod). `build_pins.py` untested: Kimodo is not installed here.
- 2026-12-03: R4 candidates: `rigfix/idle_pick.py` (feat/anim-suite copy) on the barb (`barb/rigfix/barb_final_nb.glb`,
  `barb/gear_test/barb_roles.json`), 9 clips (idle_v1, idle_v2, box_guard_v1, 3 takes each) -> 18 poses,
  `Boss/generated/bosses/anim_library/poses/_candidates/IDLE_CANDIDATES.png`. Pick -> `PICK=<n>` writes `idle_pose.json`.

- 2026-12-03: R4 candidate sheet dropped (his call): `idle_pick.py` is the demon-era preview (bone directions only),
  the barb looks wrong in it. Check instead: does kinref map the same stick pose to the same barb pose? One-off
  script (session scratchpad, not kept): 312 barb clips, every 4th frame (5,253 poses); source = kinref `_src.bvh`,
  barb = kinref output BVH (`pod_sync/20261129_kinref_ours_all/out/ours/`) and the live glb (`characters/barb/view/v1/
  clips/`, frame1 reference; live frame k+1 = kinref frame k); local rotations, root left out; nearest cross-clip
  source pairs. Barb difference (median / 90th pct) by source difference:
  2-4 deg (76 pairs): kinref 3.4 / 3.8, live 4.3 / 7.6; 4-6 (398): kinref 4.5 / 5.6, live 6.0 / 10.7;
  6-10 (1,611): kinref 7.4 / 9.1, live 9.1 / 14.9. Kinref passes the stick's difference through and adds none;
  live adds up to ~1.6x in its worst 10 %. Caveat: kinref compares 21 joints, live 27 bones.
  So with kinref, a snapped stick guard gives the same barb guard; R4 (`reference_pose`) only matters if live mapping stays.

- 2026-12-03 pod session A (A40 46 GB, no volume: Kimodo installed fresh, install + 13 cells 6 min; RP-v1).
  Outputs: `Boss/generated/pod_sync/20261203_move_session_a/runs/` (45 takes, BVH + npz, logs, pin reports).
  R1 first try (`r_session_a.sh`): pins on the 30- and 77-joint skeletons, clean-up on / off: all four land as far
  from the target as the unpinned control (hand 0.66-0.70 m, foot 1.85-1.98 m; control 0.41-0.80 / 1.93-2.08).
  Cause, read on the pod: Kimodo's saved constraint keeps `local_joints_rot` (77) + `root_positions` only; positions
  are recomputed from the rotations on load. Moving one joint's position (ours, and 16 Nov's two-hand script) is
  dropped on save. The 30 / 77 choice changes nothing (both save 77 rotations).
  R1 second try (`build_pins.py` rewritten: the joint pinned at F with the control's whole pose of frame G):
  hand 0.022 / 0.064 / 0.044 m from target (control 0.41-0.80); foot 0.060 / 0.027 / 0.416 m (control 1.93-2.08).
  Pins work when the pin is a whole real pose. Not yet seen by eye.

- 2026-12-03 Muay Thai guard: the 3 takes mapped on the barb (rigging library, anim-suite code, `--character barb`,
  `ANIM_DATA_ROOT` = Boss, scratch output; pose check: take 1 FAIL right arm 53.6 deg), every 10th frame rendered
  (`rigfix/anim_video.py`), sheet `anim_library/poses/_candidates/muaythai/GUARD_CANDIDATES.png` (36 numbered).
  His pick: #5 = take 0 frame 40 ("hands a little weird on the barb": live mapping). Saved
  `anim_library/poses/muaythai/guard.json` (npz fields at that frame + the BVH frame line).

- 2026-12-03 `kimodo/pose_snap.py` (BVH in, BVH out; every joint slerped by local rotation, Hips keeps the clip's
  heading, Hips height eases to the pose's, x / z kept; settings `kimodo/move_settings.json`: `snap_frames` unset,
  trial [6, 12], `snap_ease` smoothstep). Round trip with no pose: 0.0 deg; its forward kinematics against Kimodo's
  `posed_joints`: 0.1 mm worst. Run on session A's 18 unpinned R2 takes, guard at both ends, N 6 and 12:
  `Boss/generated/bosses/anim_library/snap_tests/20261203/` (`n6/`, `n12/`, `snap_check.txt`). Correction at the
  ends 17-62 deg (roll ends up to 103 deg, RightShin: the roll ends kneeling); feet dragged 2-31 cm (roll end to
  50 cm) by the snap. The prompts' "guard stance" is not this guard: the baseline R2's pins must beat.
- 2026-12-03 session B written: `build_guard_pins.py` (guard placed at the unpinned take's own spot and heading on
  frames 0 and T-1; `fullbody` or `endeff` = hands + feet + Root2D), `cells_session_b.json` (12 R2 pinned: cross /
  roundhouse / roll_side x fullbody / endeff x own / 4 s; 3 R3a: roundhouse "at thigh / chest / head height"),
  `jobs_session_b.txt`, `r_session_b.sh`. R3b (foot pinned at the contact frame) waits for his contact-frame pick.

- 2026-12-03 pod session B (A40, Kimodo installed fresh, 6 min in all): 12 guard pin files, 15 cells, 45 takes ->
  `Boss/generated/pod_sync/20261203_move_session_b/runs/`. Snapped (N 6) -> `anim_library/snap_tests/20261203_b/`.
  R2, median of 3 takes (guard gap = snap correction at first / last frame; feet dragged = most slide the snap adds;
  peak = most degrees moved in one frame; hip range):
  fullbody: gap 0.0 / 0.0 deg on all 6; feet 0.6-7.3 cm; peak 96-146; hip as unpinned (roundhouse own 0.14 vs 0.20).
  endeff:   gap 9-27 deg; feet 2.8-8.1 cm; peak 100-212.
  none:     gap 30-92 deg; feet 14-32 cm; peak 83-139.
  Full-body pins on 2 frames did not make clips limp (Sept's limp anchors pinned more). Not yet seen by eye.
  R3a: right foot's highest point, 3 takes each: "thigh" 1.20 / 1.54 / 1.35 m, "chest" 1.29 / 1.57 / 1.41,
  "head" 1.28 / 1.57 / 1.44. Wording does not set kick height: R3b (foot pin at contact) needed.
- 2026-12-03 session B on the barb for his eye check: take 00 of each, R2 snapped (own length, N 6) none / endeff /
  fullbody, R3a raw; rigging library (anim-suite code, `--character barb`, live mapping: pose check fails on the arms),
  every frame rendered (`rigfix/anim_video.py`), side by side with frame numbers burned in, 15 fps:
  `anim_library/snap_tests/20261203_b/videos/` (cross, roundhouse, roll_side, kick_heights; `all_four.mp4` = all four
  twice each). Waits on him: pin way, and contact frames for R3b.
  Stick versions of the same BVHs (front + side, left blue / right red) plus the raw unpinned take:
  `<group>_stick.mp4`; stick over barb, columns aligned: `all_four_stick_and_barb.mp4`.
- 2026-12-03 his eye: stick kicks extend the leg, barb's do not. Measured, kicking leg at its highest frame (stick from
  the BVH, barb from the baked blend, roles `barb/gear_test/barb_roles.json`; scratch `rb/knee_bpy.py`, `knee_cmp.py`):
  knee bend stick 11-26 deg, barb 72-93; ankle-to-hip over leg length stick 0.97-0.995, barb 0.69-0.81; foot to shin
  stick 36-55 deg (pointed), barb 84-108 (flexed). Barb's straightest knee in any frame 23-26 deg.
  So the live mapping (`human` template) puts the foot target at ~70-80 % of his leg: `reach_soft` (caps ~98 %) is not
  the main cause; the foot place (`proportion` from the root's first place, then `anchor`) is. Matches the open fault
  "Knees never straight" (anim-suite `PLAN_rigging_unfinished.md` §2).
- 2026-12-03 kinref + kinref_geo on the move clips (anim-suite NOTES_retarget_options.md Method, scripts unchanged):
  66 clips = session B's 36 snapped R2 pinned + 9 R3a raw + session A's 18 snapped (N 6) unpinned + 3 guard takes.
  Prep (`kimodo/kinref_prep.py`, removed 2026-12-04, now `rigging.bake.kinref`: `source.build` + `to_bvh.write` on files instead of index.json; worst source check 0.08 cm
  head) -> `pod_sync/20261203_kinref_moves/in/` (target `tgt_barb.bvh`, `barb.npz` from `20261129_kinref_all/in`, rig v1
  as then). Pod A40: kin 28 s, 66 / 0 failed -> `pod_sync/20261203_kinref_ours_moves/`; geo (in_geo: 22k targets
  `20261129_kinref_geo/in22`) 209 s, all whole -> `pod_sync/20261203_kinref_geo_moves/`. Keyed (back.py): snapshots
  `kinref_moves`, `kinref_geo_moves` on barb, heads vs FK 0.0 mm. Output 1 frame shorter (first frame dropped).
  Kicking leg at its highest frame, stick / kinref / kinref_geo / live: knee bend 11-26 / 13-27 / 10-23 / 72-93 deg;
  foot to shin 36-55 / 37-56 / 47-60 / 84-108. Kinref keeps the stick's leg and foot.
  Videos (same 12 clips as the live ones; stick / kinref barb / kinref_geo barb, columns aligned):
  `snap_tests/20261203_b/videos/<group>_kinref.mp4`, `all_four_kinref.mp4`.
- 2026-12-03 his eye: barb's kick lower and stiffer than the stick's. Measured, right leg, 6 roundhouse clips, at the
  stick's highest-foot frame (scratch `rb/lift_bpy.py`, `lift_cmp.py`), stick / kinref / kinref_geo:
  thigh lift above level 15-18 / 13-16 / 7-9 deg (clip max 21-26 / 18-22 / 11-15); ankle above hip, leg lengths
  0.16-0.25 / 0.12-0.20 / 0.07-0.15; trunk lean back 44-52 / 40-48 / 38-47 deg. Knee bend matches (above).
  So kinref lowers the thigh ~3-5 deg and the lean ~4 deg; geo lowers the thigh ~8 deg more (its mesh stage keeps
  the leg off his body: suspected his thick thighs / belly, not proven).

- 2026-12-04 move tree page: `move_tree/moves.json` (styles -> poses -> moves, buttons from PLAN §8 draft, status per
  move) + `move_tree/index.html` (pose map, pad that fires the move, move list). Loops: barb kinref + kick tweak 1.0
  frames (scratch `tw/s1.0/frames`, side view; cross front) -> `Boss/generated/bosses/anim_library/move_tree/clips/*.webp`.
  Published (publish_files, the 2 repo files + 7 webp): claude.ai/artifact/2rJs5ERKitWGKwez5Z4B8E. Edit moves.json, republish.
- 2026-12-06 pod session C (A40, no volume; direct scp): Kimodo install ~5 min, pass 1 (11 cells, 49 takes) 2 min,
  pass 2 (`make_session_c2.py`: 8 kicks guard-pinned whole-body on take 00's spot + `c_footpin`) 1 min, 0 failed ->
  `pod_sync/20261206_move_session_c/runs/` (94 BVH, 44 MB, pulled in 10 s). Pinned takes snapped N 6 (`pose_snap.py`)
  -> `snap_tests/20261206_c/all/`: guard gap 0.0 deg all 45; foot slide added median 1.0 cm, max 7.5.
  Foot top per take (m, BVH FK, either foot; head joint 1.51 in guard), pinned cells, median / spread of 5:
  footpin 1.75 / 0.06; axe 1.62 / 0.36; taekwondo 1.51 / 0.30; muaythai_head 1.42 / 0.43; above_head 1.36 / 0.50;
  crescent 1.30 / 0.25; jump 1.30 / 0.64; run_jump 1.54 / 0.83; movie 1.22 / 0.53 (unpinned alike).
  So: the foot pin aims a kick (all 5 takes within 6 cm); wording does not (25-98 cm spread). R3 answered: R3b's way.
  On the barb: `rigging.bake.kinref --pod` (first pod run of the command; its "DONE" bug fixed, see anim-suite log),
  94 / 0 failed, snapshot `kinref_session_c` (tweak 0.5). Video, 12 clips (take 00 of each pinned kick, footpin,
  3 guards), stick over barb at tweak 1.0: `snap_tests/20261206_c/videos/`.
- 2026-12-06 pod session D (same pod; `cells_session_d1.json`, `r_session_d.sh`): 41 Muay Thai guard moves from the
  move tree's gaps (movement, punches, elbows / knees, kicks, defense, evasion, crouch strikes), "A Muay Thai fighter
  in his guard ..., then returns to his guard.", 3 takes free + 3 guard-pinned; pass 1 4 min, pass 2 ~5 min, 0 failed
  -> `pod_sync/20261206_move_session_d/runs/` (246 BVH). Snapped: guard gap 0.0 deg all 123; slide median 1.1 cm,
  max 11.9. Kinref 246 / 0 failed; snapshot `kinref_session_d` (tweak 0.5). Not yet seen by eye.
  Pod waste: ~2 min (the DONE bug: first kinref run's results packed early, run again), ~5 min idle between sessions.
- 2026-12-06 steps width (the weapons chat's measure: feet apart / his height, start and widest; first foot to move 3 cm;
  scratch `steps.py`), session D pinned takes, guard 0.46: step_fwd 0.84 / 0.46 / 0.53; step_back 0.54 / 0.71 / 0.64;
  step_left 0.64 / 0.97 / 0.88; step_right 0.78 / 0.73 / 0.65; shuffle_in 0.73-0.84; circles 0.58-0.80. 9 of 12 step
  takes past 0.6. The first-foot rule does not hold here (the widest: back or trailing foot first). Session E retries
  with the width in the wording ("... brings his other foot the same distance, his feet staying as far apart as at the
  start"), 5 takes each.
- 2026-12-06 session E written (`cells_session_e0.json` poses to pick: crouch, down back, down front; `cells_session_e1.json`
  guard up / down stand <-> guard, 4 steps; `r_session_e.sh`; pins by the weapons chat's `make_armed_pass2.py` +
  `build_pose_pins.py`, feat/weapons, uploaded). Not run: no pod.
- 2026-12-06 review page (anim web /review, feat/anim-suite): sets session_d, session_c, armed_pass2, armed_pass1.
  Move tree: session D statuses, sword style (republished). Session C also ran on the weapons chat's pod the same day
  (`pod_sync/20261206_armed_and_session_c/`): run twice.
- 2026-12-06 sword handed over by the weapons chat (it keeps the game side: pack, clip sets by style, crossfade). Poses
  `sword_1h/carry`, `sword_1h/guard`, `neutral/stand`; snapshots `armed_pass1`, `armed_pass2` (on the review page); his
  picks and numbers: feat/weapons `PROCESS_weapons.md` Log 2026-12-06. Tools taken over unchanged from feat/weapons
  (git checkout, same paths): `build_pose_pins.py`, `make_armed_pass2.py`, `r_armed_pass2.sh`, `cells_armed.json`,
  `cells_armed_moves.json`. Sword runs measured (BVH FK; facing = hips line at its mean; travel = hips first to last):
  run_low / ready / up 20.6-33.0 deg off facing, all one side; walks -21 to +45 (theirs: runs 31-41). New
  `build_path_pins.py`: Root2D on every frame, straight from the take's start to its end spot, heading = travel; checked
  here with Kimodo and torch stubbed: reads 31.8 / 25.7 / 24.3 deg on run_low 00-02 (FK 31.6 / 26.1 / 24.5), pinned path
  ends on the take's end spot. Session E rewritten: + 9 sword step cells (two wordings: a travel-side foot first, b the
  other foot first; stance width in the wording), Muay Thai steps two wordings, sword run_low / walk_low path-pinned.
- 2026-12-06 kick heights (his landmarks: low a bit below hip, where it lands on a man; mid chest; high head). Wording
  does not set height: every roundhouse take peaks 0.92-1.73 m, `d_low_kick` ("into the thigh") 1.08-1.42. Targets from
  muaythai/guard (RightFoot y): low 0.653 (halfway RightLeg-RightShin, mid-thigh), mid 1.129 (Chest), high 1.509 (Head).
  `build_guard_pins.py --pin-height H`: the foot pin's frame moved so the foot is at H (a saved pin keeps rotations +
  root only, R1, so the whole frame moves). Checked on the pod: reloaded pins put RightFoot at 0.653 / 1.129 / 1.509.
  Refs: the 60-frame roundhouse nearest the target (d_low_kick_pin_00 1.08 for low and mid, r2_roundhouse_endeff_own_01
  1.50 for high). `cells_session_e_kicks.json`, 5 samples each, run in Session E after the paths.
- 2026-12-06 pod session E (A5000 24 GB, enough; no volume): install ~5 min (waited ~10 min more for the HF token),
  paths 2 + kicks 3 + e0/e1 22 + pass 2 19 cells, 0 failed -> `pod_sync/20261206_move_session_e/runs/` (216 BVH, 77 MB).
  Pinned + kicks snapped N 6 on their own poses -> `snap_tests/20261206_e/all/` (106: gap 0.0 deg, slide median 1.5 cm,
  max 9.6). Kick heights, right foot at the pinned frame (m): low 0.64-0.72 (target 0.65), mid 1.13-1.27 (1.13), high
  1.47-1.63 (1.51); peaks a little higher (low 0.69-0.82, mid 1.29-1.45, high 1.56-1.64). Heights now set by the pin.
  Steps, widest feet apart / height (guard 0.46, sword guard 0.50): Muay Thai 0.46-0.98, both wordings alike;
  sword 0.74-0.97, every take wide. Wording a / b does not fix the width: next try pins the feet.
  Sword run / walk on the path pin: travel 6-11 deg off facing (was 21-33 run, -21 to +45 walk).
- 2026-12-06 review page: key 0 / "none: redo prompt" (feat/anim-suite 33e93365): all takes bad, the move flagged in
  `review_notes.json` "redo" with his reason; those cells get a new prompt.
- 2026-12-06 session F drafted (not run): his 13 redo notes on session D (review page "none"). Session D's pinned
  back-out / backstep / circles ended on the unpinned take's own end spot, so a take that barely moved could not move.
  `kimodo/build_move_pins.py`: one pins spec per cell (travel, orbit around an opponent, mid-step guard, a joint at a
  height on a picked frame, extra lean back); in-place moves now end where and as they started. Checked offline (stubs):
  back_out 0.90 m, backstep 0.60, circles 0.91 m turned +-45.0 deg facing the opponent (0.1-0.2 deg), body hook hand
  1.03 (ribs: halfway Hips-Chest), low kick foot 0.65 after a 0.40 m step in, check lead knee 0.85 (hip; no take lifts
  the lead knee, frame 24 picked), elbow 1.51 (head), lean +25 deg. Steps: 0.30 m travel, with and without a mid guard.
  Every distance / angle above is his to approve before the pod. `cells_session_f.json` (28 cells), `r_session_f.sh`.

## Tried and dropped
| Tried | Result | Why dropped |
|---|---|---|
| Kimodo prompt chaining (stance. action. stance) for returns and combos | best chain 46 above unchained, inside noise; 4 of 7 forms below it (FINDINGS §3) | chains go in the game (pose graph, §4) |
| FullBody anchor on start / end | hip travel cut 34-77 % at 2-8 s (FINDINGS §2) | R2 tests looser pins plus the pose snap |
| Model, guidance, steps sweeps | no effect above noise; 50 steps worse (FINDINGS §4) | fixed: RP-v1, separated 3.0 / 2.0, 100 steps |
| Creature / "drunk" wording | lowest scores of the run (FINDINGS §1) | dropped |
