# Move library: plan (2026-12-02, review folded in)

Goal: every move a character can do, built as families of clips that start and end on named poses, so the
player can pick, chain and tune moves (kick height, dodge direction) and the skill trees can grow without
rework. Generated with Kimodo, mapped onto every character by the rigging library, read by the game through
tags.
Branch `docs/move-library`, worktree `C:\Users\Douglas\Pixel-Realm-move-library`. Process doc:
`PROCESS_move_library.md` (beside this file).

Not in this plan:
- facing: solved (every clip plays at any angle in game); the sideways angle of a kick is the facing;
- mapping clips onto characters: STRUCTURE_rigging.md (feat/anim-suite). This plan feeds it clips and tests one
  of its settings (R4); it does not change its layout;
- two-handed grip and off-hand IK: worked on elsewhere;
- two-person moves (clinch, grapple, throws, paired finishers): out of scope for now;
- anim web naming (`stance/kind/move`, PROCESS_anim_web.md): a separate part of the pipeline; may end up similar;
- skill-tree data: the game has no skill-tree code yet;
- the six barb clips going in now: PLAN_barb_clips.md (feat/barb-clips).

## Rules
- Every step is one named step. Every number is a declared setting in a named file; none in code.
- 3 samples per prompt, judged by eye on the anim web. Noise floor (FINDINGS_kimodo_generation.md §0): ±79 peak
  between two samples, up to 208 between seeds. A one-sample comparison is not evidence.
- A new clip replaces an old one only after he compares it with the old `potential` clip.
- Poses and pin targets come from generated frames he picks, never from numbers typed in.
- Frames are counted in source frames (Kimodo, 30 fps). The game scales them by its playback rate.

## Facts (checked 2026-12-02)
Library and generation:
- 312 clips in `Boss/generated/bosses/anim_library/index.json`. Barb tagged 214 on the anim web: 112
  `potential`, 102 `garbage` (`tags.json`, mapped/barb). The 112 are 62 families (§7, last column), wizard
  (`wz_*`) clips mapped onto the barb included.
- Provenance: `index.json` has prompt, model, duration null for all 312. Prompt, duration, samples and seed are
  in `kimodo/cells_*.json` (`cells.json` and `cells_rest.json` have no seed or samples). The model is the
  driver's command-line argument (`driver.py` default SEED-v1.1; the Sept run used RP-v1). No clip records a
  start or end pose.
- The 112 come from `cells_barb_moves.json` (44), `cells_barb_moves2.json` (35), `cells_batch3.json` (33).
  Durations: 2.0 s x49, 1.5 x30, 3.0 x17, 2.5 x13, 4.0 x2, 3.5 x1. FINDINGS best-practice item 6: 4 s; 2 s too
  short for a wind-up.
- Their prompts open "A fighter", "A kickboxer", "A big man" and similar, not the Sept-best "A person". None
  names Muay Thai.
- Prompts already carry height: `roundhouse_v1` "at chest height", `low_kick_v1` "to the thigh".
Constraints (pins):
- Classes (NOTES_kimodo_api.md, `kimodo/build_cons*.py`): FullBody (all joints), Root2D (where he stands,
  heading), EndEffector (named joints), LeftHand / RightHand / LeftFoot / RightFoot. Frame indices are absolute
  and may be any frame. Inputs from a clip's npz: `posed_joints`, `global_rot_mats`, `smooth_root_pos`.
- Pins change the motion: in Sept a full-body anchor cut hip travel 34-77 % at every length 2-8 s (FINDINGS §2);
  looser classes kept a little more (§4).
- Never measured: whether a pinned joint lands on its target. Hand travel was "not working" (BVH holds no joint
  positions); the npz does hold them (`posed_joints`).
- 16 Nov pod (`gpu_box/POD_SESSION.md:30`): hand pins "change nothing", cause noted as "stored as rotations, not
  positions". No two-hand output was synced (`pod_sync/20261116/runs`: 69 runs, none two-handed).
- Our code contradicts itself: `driver.py`'s header says constraint files are built against the 30-joint
  skeleton (`model.skeleton`); `build_cons.py:26`, `build_cons2.py:22`, `build_twohand_cons.py:25` build on
  `SOMASkeleton77`. A suspect for 16 Nov, not proven (the Sept pins were built on 77 and still acted).
- Kimodo's foot clean-up runs by default (`--no-postprocess`, NOTES_kimodo_api.md) and may move pinned feet.
Mapping:
- The rigging library lines parts up at `reference_pose`, default `frame1`: each clip's own first frame
  (`rigging/map/steps/align.py:15`, feat/anim-suite). The same stick pose therefore maps a little differently
  in different clips. The library already expects a shared idle here: PROCESS_rigging.md:63.
- A re-map moves the clip's anim web labels to history (PROCESS_anim_web.md:58).
Game:
- A pack stores finished matrices per frame: `skin_mats [frames, bones, 4, 4]` (`Code/mesh_boss.py:298`).
  Since 2026-12-04 the hero's body, worn pieces, stuck arrows and hit outlines read his one pose
  (`PlayerMesh.pose()`, `Code/mesh_pose.py`), still a whole stored frame N; bosses read frame N. `set_action` jumps to frame 0 (`mesh_boss.py:420-424`): no blend between clips.
- The bone texture is one row per frame (`render_backend.py:1160-1167`); many cards stop at 16,384 rows.
- Worn pieces carry their own copy of the body's matrices in their files; the game no longer reads it
  (2026-12-04: a piece is drawn and hit with the body's pose).
- The attack clip is stretched over the attack cooldown (`player_mesh.py:97-98`), which skips `playback_fps`.
- The player's hits come from the sprite and weapon image, not the mesh (`player_mesh.py` header). Bosses hit with
  their posed capsules; a melee hit lands where pixels touch (mask_hit_collision.plan.md, decision 1).
- Damage names: deliveries `pierce, crush, blast`; elements `fire, ice, lightning, holy, unholy`
  (`Code/config/damage/categories.json`); conditions `burning, chilled, wet, haste, hot_shell, invulnerable`
  (`conditions.json`); body bands `foot, shin, thigh, waist, torso, neck, head` (`body_regions.py:30`).
- Knockback is `Entity.apply_impulse` (`Entity.py:1184`).

## Terms
| Term | Meaning |
|---|---|
| pose | one named full-body pose on the Kimodo skeleton: local rotations of every joint, plus positions for pins. Picked from a generated frame |
| style | a way of fighting with its own guard: an unarmed style, a weapon class, a casting style. `any` = every style |
| family | one move (roundhouse, roll, fire reaction): a kind, a start pose, an end pose, zero or more axes |
| kind | `move` (start pose -> end pose), `transition` (pose -> pose, fills the graph), `interrupt` (starts from any pose: hits, deaths), `loop` (idle, walk, run) |
| axis | a setting the player or the game chooses: height, direction, distance, strength |
| sample | one point on an axis; one clip each. The game plays the nearest sample; samples are not mixed |
| clip | one generated take of one sample, after the pose snap |
| pose graph | poses are the nodes, families the edges |

## 1. Address
`<style>/<category>/<family>[@<axis>=<sample>,...]`, category = the slug in §7.
- `muaythai/offense_unarmed/roundhouse@height=high`
- `any/evasion/roll@dir=left`
- `any/hit/fire@dir=back,strength=heavy`

## 2. Family file
One per family: `Boss/generated/bosses/anim_library/families/<style>/<family>.json` (generated data, not in
git). The game reads it through the pack: the pack build copies what the game needs into the pack's
`clips.json` (the format PLAN_barb_clips.md uses for `phases`).

| Field | What | Set by |
|---|---|---|
| address, kind | §1, Terms | plan |
| start_pose, end_pose | pose names (§3); `interrupt` has no start pose; a death has no end pose | plan; checked by `snap_check` |
| axes | each axis, its samples, each sample's measured value (e.g. foot height at contact) | plan; value measured |
| prompt, duration, model, seed, samples, sample index, post-processing on/off, constraints file, driver commit | enough to regenerate one take | generation step |
| phases | wind-up, active, recovery: frame ranges | marked on the anim web |
| contact | limb and frame that lands (strikes); also where a pin target is read | marked on the anim web |
| input_window | frames in which the next input is taken | design, per family |
| start_frame | first frame the next family may start; before the clip's end it crossfades from the current pose | design, per family |
| root | in place, or travel (distance, direction): dodges, lunges | measured from the clip |
| layer | full; `added` kept for D6 | plan |
| review | not copied: `tags.json`, per character | anim web |

## 3. Pose library
Files: `anim_library/poses/<style>/<pose>.json`: one frame's local rotations (from the BVH frame he picks) and,
where the take has an npz, that frame's `posed_joints`, `global_rot_mats`, `local_rot_mats`, `smooth_root_pos`,
`global_root_heading` (pins need them); plus `<pose>.png`, front and side on the stick.
Made by: generate the style's guard idle (3 samples) -> he picks a frame on the anim web -> saved as the pose.
Never edited by number.

Proposed list (D1):
| Group | Poses |
|---|---|
| unarmed guards | boxing, muaythai, shaolin; more as styles are added |
| weapon guards | sword_1h, sword_shield, two_handed, spear, staff, dagger, dual, bow |
| casting | caster_empty, caster_staff, caster_wand |
| neutral | stand (no guard) |
| hubs (`any`) | crouch, airborne, down_front, down_back, kneel, stunned, off_balance |
Left and right lead (orthodox / southpaw): D7.

## 4. Pose graph and chains
- A `move` runs start pose -> end pose. The end may be another pose: a sweep that ends crouched, a knockdown that
  ends `down_back`.
- `transition` families fill the graph: stance switch (guard -> guard), draw / sheathe (stand <-> weapon guard),
  get-ups (down_* -> guard), crouch <-> guard, landing (airborne -> guard).
- `interrupt` families (hit reactions, heavy reactions, deaths) start from whatever pose is playing, through a
  crossfade, and end on a hub pose or (deaths) nowhere.
- `loop` families (idle, walk, run) are not snapped; entering and leaving one crossfades.
- A chain needs no clip of its own: an input inside A's `input_window` starts B at A's `start_frame` when
  B.start_pose = A.end_pose. At A's last frame the poses match exactly; before it, B crossfades from A's current
  pose over `crossfade_frames`.
- Check `graph_check`: every pose reachable from `stand` and back; every `move` and `transition` start pose has a
  way in (`interrupt` exempt; a death's missing end exempt). Lists every problem; the pack build stops on any.

## 5. Axes: moves the player tunes
- An axis has samples. The game plays the nearest sample to the value asked for; samples are never mixed, so
  their timing does not have to match.
- The samples of one family share prompt base, duration and start / end pins. Only the axis changes: the prompt
  wording (R3a) or a pin at the contact frame (R3b): foot or hand for a strike, the root path for a dodge.
- Each sample stores its measured value (foot height at contact, roll distance) in the family file.
- Practice and the skill tree unlock samples (5 heights instead of 3) and chains (D2).

Examples (samples are set per family in its file):
| Family | Axis | Samples |
|---|---|---|
| roundhouse | height | low, mid, high |
| roll | direction, relative to facing | forward, back, left, right |
| hit reaction | direction x strength | front, back, left, right x light, heavy |

## 6. Pose snap
Step `pose_snap`, in generation (`kimodo/`), on the source clip, before the rigging library maps it:
- every joint, by local rotation (slerp); positions would stretch the limbs;
- where he stands and the way he faces stay as the clip has them: the pose is matched at his current spot and
  heading, so a roll that travels keeps its travel;
- the first `snap_frames` frames blend from the start pose into the clip; the last `snap_frames` blend from the
  clip into the end pose;
- works on the BVH (local rotations); writes a snapped BVH beside the raw one (`<clip>_snap.bvh`, no dots in the
  stem) and its entry in `index.json`.
Check `snap_check`, per clip: the largest joint correction (degrees) at the first and last frame, and foot slide
over the snap frames. Over `snap_limit_deg`: the clip did not reach the pose; reported and kept out of packs;
regenerate it.

## 7. Categories
| # | Slug | Contents | Style | Kind | Barb `potential` families today |
|---|---|---|---|---|---|
| 1 | locomotion | idle, walk, run, sprint, guard steps (forward, back, sideways), turns, start / stop, crouch, sneak, jump / land, vault / climb, carry, push / pull, wounded limp | guard steps per style; rest neutral | loop, move | idle, walk, run, dash, slide, jump_up, climb_vault, wz_idle, wz_walk, wz_run |
| 2 | stance | guard idles, stance switch, draw / sheathe per weapon, weapon swap, taunts | per style | loop, transition | box_guard, roar |
| 3 | offense_unarmed | basics (light chain, heavy, charged); derivatives (directional, high / mid / low, spinning, leaping, dashing, running); aerial; on a downed enemy; skill-tree specials | per style | move | jab_cross_v2, cross, hook, body_hook, uppercut, box_combo, elbow, knee, flying_knee, front_kick, low_kick, roundhouse, kick_combo, ma_axe_kick, ma_side_kick, ma_palm_strike, jump_attack |
| 4 | offense_weapon | the same set per weapon class | per weapon | move | sword_slash, sword_thrust, sword_combo, w_sword_spin, greatsword_overhead, greatsword_sweep, dagger_stab, w_twin_daggers, dual_slash, mace_swing, w_flail, w_hammer_spin, w_axe_sweep, spear_thrust, spear_sweep, staff_spin, shield_bash, w_shield_charge |
| 5 | defense | block high / mid / low, parry by direction, guard broken, counter / riposte | per style | move | block_2h, parry, shield_block |
| 6 | evasion | roll, sidestep, backstep, slip, duck, weave, lean back, dive, jump over, slide, flip, blink (caster); direction and distance axes | per style and `any` | move | evade_dive, evade_duck, evade_lean, roll_side, sidestep |
| 7 | ranged_cast | bow draw / hold / release, walk while aiming, throws, casts (quick, channelled, directional, area slam, self-buff) | per weapon, caster | move | cast_overhead, wz_cast_beam, w_spear_throw |
| 8 | hit | direction x strength (flinch, stagger, knockback, knockdown, launch) x body band (game's: foot ... head) x damage (game's: pierce, crush, blast; fire, ice, lightning, holy, unholy; plus fall) | `any` | interrupt | barb_hit_heavy |
| 9 | fall | falls forward / back / side, collapse, tumble, lying (down_front, down_back), get-ups slow / fast / rolling, crawl, wounded loops | `any` | interrupt, transition, loop | none |
| 10 | death | per damage x direction: collapse, blown away, burnt, frozen shatter | `any` | interrupt | death, wz_death |
| 11 | status | game conditions: burning, chilled, wet; not in the game yet: stunned, dizzy, rooted, poisoned, exhausted, afraid | `any` | loop | none |
| 12 | interaction | doors, chests, pick up, drink, levers, ledges, sit | neutral | move | climb_vault (also in 1) |
| 13 | emote | wave, cheer, bow, victory, idle fidgets | `any` | move, loop | victory, roar (also in 2) |
Generated or made in code (frozen hold, lightning jitter, shatter): per damage type, after R6 (D5).

## 8. Game side
None of this exists today (§Facts). Built in phase 3.
| Piece | What |
|---|---|
| current pose | one pose per character per tick, from clip + frame (+ crossfade). Body, worn pieces, stuck arrows and hit outlines all read it instead of reading frame N themselves. Rules and build order: `docs/ARCHITECTURE_mesh_pose.md` (2026-12-03). Built for the hero 2026-12-04 from clip + frame (its step 2); crossfade is its step 6 |
| crossfade | only when a family starts before the last one's end, or an `interrupt` cuts in: per bone relative to its parent (rotation slerp; root position lerp), over `crossfade_frames`. Not on the stored finished matrices: measured 2026-12-03, joints open up to 0.45 of his height (`docs/PROCESS_mesh_pose.md`) |
| family reader | reads the pack's `clips.json`: kind, poses, phases, contact, input_window, start_frame, root, samples |
| chains | §4 |
| sample pick | the nearest sample to the asked value (§5) |
| hit shape | the player hits with the posed mesh, as bosses do, so a kick lands with the foot when it touches (mask collision) |
| attack length | the family's phases, not the cooldown stretch (`player_mesh.py:97-98`); how cooldown and clip length combine: D4 |
| root travel | recorded per family; the game moves the body, as for walk and run. Knockback stays `apply_impulse` |
| hit -> reaction | the hit's direction, strength, body band and damage name pick the `interrupt` family and sample |
| storage | worn pieces share the body's matrices (one copy: at run time since 2026-12-04, in the files at the architecture doc's step 7); compact storage (rotation + position per bone); only the equipped styles' clips are loaded; the bone texture is split so none passes the card's row limit |
| cost | measured with `Code/benchmark_runtime.py` before and after |

Controls (proposal, D3):
- stance key: switch style (plays the transition family);
- buttons: light, heavy, kick, defend, evade, skill slots; with direction relative to facing (forward, back,
  side, none) -> the family for the current style;
- loadout: per style, which family sits on each button and its axis settings;
- axis values: direction from movement at the press; height a loadout setting unlocked by practice (D2);
- armour: playback speed per armour weight (D4).

## 9. Research
In order. Logged in PROCESS_move_library.md. 3 samples per cell.
| # | Question | Test | Read out |
|---|---|---|---|
| R0 | (local) Are our pin files built right? | Pin builders on the 30-joint skeleton as `driver.py` says, with an option for 77; R1 and R2 cells written; post-processing stated per cell | files build; cells listed for his check |
| R1 | Does a pinned joint land on its target? | One prompt, unpinned control, then right foot and right hand pinned at one mid-clip frame to points the control did not reach. Ways: 30 vs 77 skeleton x post-processing on / off; position and rotation taken from the same frame. Kimodo's source read only if every way fails | distance of each pinned joint to its target at that frame (npz `posed_joints`); `pin_limit_m` set with him from the first numbers |
| R2 | Same guard every clip, motion kept | Families cross, roundhouse, roll_side, each with its `potential` clip's own prompt and seed. Ways: no pin; FullBody pin on the first / last frames; EndEffector hands + feet with Root2D on the first / last frames (the roll's end root from its unpinned take). All snapped. At the cell's own length and at 4 s (54 clips) | `snap_check`; peak deg/frame and hip range (Sept measures) against the same family's `potential` clips; his eye. Sets the pin way, `snap_frames`, `snap_limit_deg`, clip duration |
| R3 | Can a sample be aimed? | roundhouse low / mid / high: (a) prompt wording only; (b) foot pinned at the contact frame, targets read from contact frames he picks in generated takes | foot height at contact per take, spread between takes; his eye |
| R4 | (local) Does a fixed reference pose keep the guard the same on the character? | 10 `potential` clips mapped on the barb with `reference_pose` = one fixed pose file, as a separate version (labels stay on `live`), against `frame1` | pose check numbers, guard frames compared across clips; his eye. Switch only with his ok (D8) |
| R5 | Chains and crossfade | 3 chains through the graph; a test suite scene | his eye; sets `crossfade_frames` |
| R6 | Damage types | a prompt per game damage name, plus fall and collapse | his eye per type -> generated or code (D5) |

If R1 fails every way: samples by prompt only (R3a), start and end by the pose snap alone; he decides before
pod session B.

## 10. Phases
| Phase | What | Where | Gate |
|---|---|---|---|
| 0 | This plan checked; D1 and R4's go answered | here | his ok |
| 1 | R0; R4 | here | cells checked by him |
| 2 | Pod session A: R1; guard idles for the D1 style; R2's unpinned cells | pod | pins land, or the fallback agreed |
| 3 | He picks the guard frame -> pose file; `pose_snap`, `snap_check`; family files for the 112 `potential` clips (family, category); pod session B: R2 pinned, R3 | here, pod | he picks the pin way |
| 4 | Game: current pose, crossfade, family reader, chains, sample pick, hit shape from the mesh, storage; test suite scenes; R5 | here | scenes pass; his eye |
| 5 | Slice: one style whole: guard, transitions, basic offense (kicks with the height axis), defense, evasions with direction, hit reactions, chains; playable | pod, here | he plays it |
| 6 | Scale by category: more styles, weapons, hit reactions and R6, falls, deaths, status, interaction, emotes | | per category |

## Decisions (his)
| # | Decision | Recommendation | Needed by |
|---|---|---|---|
| D1 | Pose list (§3); first style for the slice | Muay Thai: it has the kick-height axis. Its guard is generated new either way | phase 2 |
| D2 | Axis control | direction from movement at the press; height a practised loadout setting; nearest sample | phase 4 |
| D3 | Buttons (§8) | the §8 proposal | phase 4 |
| D4 | Armour weight; cooldown vs clip length | playback speed only; the clip length comes from its phases | phase 4 |
| D5 | Per damage type: generated or code | after R6 | phase 6 |
| D6 | Light hits: a layer added over the playing clip, or a full `interrupt` clip | full clip first; layer later | phase 5 |
| D7 | Left / right lead: mirror clips (halves generation) or generate both | mirror | phase 3 |
| D8 | Switch the rigging library's `reference_pose` to the fixed pose | after R4 | phase 3 |

## Settings this plan adds
Declared; values come from research or from him; none in code.
| Setting | File | Set by |
|---|---|---|
| `pin_limit_m` | `kimodo/move_settings.json` | R1, with him |
| `snap_frames`, `snap_limit_deg` | `kimodo/move_settings.json` | R2 |
| `crossfade_frames` | `Code/config/animation.json` (new, phase 4) | R5 |
| phases, contact, input_window, start_frame | family file | anim web marks; design |
| samples per axis | family file | plan, per family |
| clip duration | family file | R2 |

## Later
- Mixing two samples for in-between values: needs each sample stretched so its phases line up first.
- Light-hit layer added over the playing clip (D6).
- Two-person moves; skill-tree data.
