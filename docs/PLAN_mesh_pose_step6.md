# Mesh pose step 6: crossfade (plan, 2026-12-06; user 2026-12-06: "build blending")

Status: steps 1-3 built; waits on his look and his pick of the lengths (step 3). Steps 1 and 2 built (numbers: `docs/PROCESS_mesh_pose.md` Log). As built, C3: the new stride starts on
its frame whose legs lie nearest the legs shown, not on the same share of the stride (the walk and run clips are
about 0.3 of a stride out of step); the same foot stays forward, 91 of 93 measured frames.

Goal: when the hero switches clip (idle to walk, walk to swing, swing back to idle) his pose eases from the one
shown to the new clip over a short time, in place of today's jump of pose.
Rules: `docs/ARCHITECTURE_mesh_pose.md` (R4 step 2, R5, R9, R13). Process doc: `docs/PROCESS_mesh_pose.md`.
Branch `feat/crossfade` (off main 7a0724c0). No pod, no paid calls, no Blender, no pack re-made.

Not in this step: the old clip still playing while it fades out (C1), blend times per move, chains and input
windows (the move library's phase 4; its input M1 not received), feet locked to the ground during a blend,
bosses (R10: stored frames), two hands (step 5), the file split (step 7), new or redone clips.

## Facts (read and measured 2026-12-06, main 7a0724c0)

- Built in step 2 and unused since: `Skeleton.to_local` / `from_local` (`Code/skeleton.py`): a frame's skin
  matrices to each bone relative to its parent, and back. A blend of two poses relative to the parent keeps
  every joint closed (spike: joint opening 0.000; a blend of finished matrices opens them up to 0.45 of his
  height).
- `mesh_pose.hero_pose(pack, frame, grip, broken)` starts from a stored frame's skin matrices, then wounds, grip,
  weapon (R4 steps 3-5). R4 step 2 (crossfade) is the missing step, before those.
- `PlayerMesh.update` picks the pack clip (`clip_for`) and calls `skin.set_action(clip)`, which starts the new
  clip at frame 0: the switch. `PlayerMesh.pose()` keeps one pose until (body, frame, grip, broken) change.
- The game ticks 30 times a second (`Settings.FPS`): 33 ms a tick. A swing lasts 500 ms (sword).
- Only `barb` has a `skeleton.json`. `barb_armour` has none: it cannot blend, it keeps today's jump.
- The jump today, joints' distance between the pose shown and the new clip's first frame, share of his height
  (mean joint / worst joint; from the middle of the first clip, from the last frame of the attack):

  | Switch | mean / worst |
  |---|---|
  | idle -> move | 0.120 / 0.264 |
  | move -> run | 0.170 / 0.422 |
  | idle -> attack | 0.172 / 0.416 |
  | attack -> idle | 0.295 / 0.755 |
  | sword idle -> sword walk | 0.157 / 0.424 |
  | sword walk -> sword run | 0.073 / 0.410 |
  | sword idle -> attack | 0.169 / 0.457 |
  | attack -> sword idle | 0.304 / 0.970 |
  | sword idle -> sword cast | 0.035 / 0.061 |
  | sword idle -> sword jump | 0.033 / 0.046 |
  | sword run -> sword idle | 0.165 / 0.392 |

- One blended pose in plain numpy, not tuned (to locals, blend 29 rotations, back): 0.81 ms, only on the ticks of
  a blend. Mid-blend each bone stays on its rest place under its parent (1.3e-07 of his height).
- Readers of the pose (draw, pieces, weapon, hit shapes, capsules, footprints, stuck arrows) take `Pose.mats` and
  key their caches on `Pose.key`. Wounds and the grip already give poses no stored frame has.

## Decisions (proposed; the user's where marked)

| # | Question | Proposed |
|---|---|---|
| C1 | What it blends from | the pose shown on the tick of the switch, held still; the new clip plays under it from its start. The old clip does not keep playing. A switch during a blend starts from the blended pose shown |
| C2 | How long (user, by eye in step 3) | one length for every switch, 133 ms (4 ticks) to start; a switch into the attack or the cast 67 ms (2 ticks), so the swing keeps its snap. Keys in the scene: off / 67 / 133 / 200 / 267 ms. The numbers he picks go in `character.json` `clips.blend` |
| C3 | Walk <-> run | the new stride starts at the share of the stride the old one was at (left foot forward stays left foot forward), then blends as C1 |
| C4 | Hits | read the blended pose, as everything does (R5): on the first ticks of a swing the blade is between the old pose and the swing. Hit timing and damage rules do not change |
| C5 | Order in the pose | sample, blend, then wounds, grip, weapon (R4): a broken limb and the closed hand are as today during a blend |
| C6 | The leap | the charge's crouch blends in; spring, air and landing frames are set by the timing as today; landing to idle blends |
| C7 | Who | every mesh hero with a skeleton file (today the barb, with and without a weapon); a hero without one, and bosses, as today |
| C8 | Weight over the blend | smooth start and end (smoothstep) |

## Steps

Each is one commit, leaves the game and tests working, updates `docs/PROCESS_mesh_pose.md`. Gate for each: the
`tests` folder's failing ids equal the ones before (78 on main 7a0724c0, to be listed first); test suite full
headless run as the baseline (`knockback_mass`, `plate_stops` FAIL, known).

1. **The blend.** `skeleton.py`: blend of two local poses by a weight (rotations the short way, root position
   straight). `mesh_pose.hero_pose` takes an optional (locals to blend from, weight) before wounds and grip; the
   key of a blended pose is a hash of its numbers (R9). Nothing calls it yet.
   Tests, numbers (R13): weight 1 gives the stored frame's pose (no blend, same bytes as today); weight 0 the
   source within 5e-06; at 0.25 / 0.5 / 0.75 on the eleven switches above every bone on its rest place under its
   parent within 1e-06 of his height; wounds, grip and weapon slot on a blended pose equal the same overrides
   applied by hand.
2. **The hero uses it.** `PlayerMesh`: on a change of pack clip it keeps the locals of the pose shown and a
   clock; `pose()` blends while the clock runs; lengths from `clips.json` `blend` (written by `clip_sets.py` from
   `character.json` `clips.blend`; no entry: no blend); C3's stride share; C6.
   Tests: no switch, no blend (pose keys as today); a switch gives poses that move from the old pose to the new
   clip with no step larger than the unblended jump / ticks x 2; a second switch mid-blend starts where the
   first was; walk -> run keeps the stride share; attack and cast use their own length; `barb_armour` and a
   pack with no `blend` entry behave as today; frame bookkeeping (`skin.frame`, clip ranges) unchanged.
   Measured and logged: ms per blended tick in the game; hit-shape and box cache misses per switch.
3. **His look.** Scenes `armed_play` and `sword_swing` with keys: B blend on / off, 1-5 the length (C2); the
   length and on / off on screen. Headless: both PASS with the blend on; `mesh_wounds`, `snow_sink`, the
   swimming scenes and `prints_walk` as before (windowed where they need the GPU).
   **His pick of the lengths here**; they are written to `character.json` and the commit records them.

## Risks

- Feet slide in place for the ticks of a blend (walk to idle: the feet glide to the idle stance). Short blends
  hide it; locking feet is not in this step.
- The swing's start is softer and its first hit ticks read a blade between two poses (C4). If a swing feels late
  or misses what it hit before: shorten the attack's length (C2) to 33 ms or 0.
- Every tick of a blend is a new pose: the caches keyed on the pose miss on those ticks (hit points 0.87 ms a
  posing, measured in step 2 of the architecture work). Step 2 measures it in the game.
- C1 holds the old pose still: from a run to a stop the legs freeze and ease to the idle. If that reads wrong,
  the old clip playing on during the blend is the next thing to add (asked then).
- The move library's phase 4 may want blend times per move pair: `clips.blend` is one table, room for pairs; none
  built here.
