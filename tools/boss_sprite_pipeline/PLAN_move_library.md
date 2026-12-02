# Move library: plan (2026-12-02)

Goal: every move a character can do, built as families of clips that start and end on named poses, so the
player can pick, chain and tune moves (kick height, dodge direction) and the skill trees can grow without
rework. Generated with Kimodo, mapped onto every character by the rigging library, read by the game through
tags.
Branch `docs/move-library`, worktree `C:\Users\Douglas\Pixel-Realm-move-library`. Process doc:
`PROCESS_move_library.md` (beside this file).

Not in this plan: facing (solved: every clip plays at any angle in game); mapping clips onto characters
(STRUCTURE_rigging.md, feat/anim-suite: this plan feeds it clips and does not change it); weapon grip and
off-hand IK (`.cursor/plans/held_weapon.plan.md`); the six barb clips going in now (PLAN_barb_clips.md,
feat/barb-clips).

## Rules
- Every step is one named step. Every number is a declared setting in a named file; none in code.
- 3 samples per prompt, judged by eye on the anim web. Noise floor (FINDINGS_kimodo_generation.md §0): ±79
  peak between two samples, up to 208 between seeds. A one-sample comparison is not evidence.
- A new clip replaces an old one only after he compares it with the old `potential` clip.
- Poses come from generated frames he picks, never from numbers typed in.

## Facts (checked 2026-12-02)
- Library: 312 clips in `Boss/generated/bosses/anim_library/index.json`. Barb tagged 214 on the anim web:
  112 `potential`, 102 `garbage` (`tags.json`, mapped/barb). The 112 are 62 families (§7, last column).
- Provenance: `index.json` has prompt, model, duration null for all 312. Prompts, durations, samples, seeds
  are in `kimodo/cells_*.json` (8 files). No clip records a start or end pose.
- Durations: barb move cells use 1.5-2.0 s (`cells_barb_moves.json`); the Sept run found 4 s best and 2 s too
  short for a wind-up (FINDINGS §6).
- Prompts already carry height: `roundhouse_v1` "at chest height", low kick "to the thigh"
  (`cells_barb_moves*.json`).
- Game (main): `MeshBoss.set_action` jumps to frame 0 of the new clip (`Code/mesh_boss.py:420-424`): no blend
  between clips, no layers, no root travel from clips. `playback_fps` sets speed per clip (`idle` half,
  `:402`, `:426`). feat/barb-clips (not merged) adds idle, walk, run, sword slash, cast, jump.
- Kimodo constraints (NOTES_kimodo_api.md, `kimodo/build_cons*.py`): FullBody (all 77 joints), Root2D (where
  he stands, heading), EndEffector (named joints), LeftHand / RightHand / LeftFoot / RightFoot. Frame indices
  are absolute and may be any frame. Inputs from a clip's npz: `posed_joints`, `global_rot_mats`,
  `smooth_root_pos`.
- Sept run (FINDINGS): a full-body anchor halved hip travel at every length 2-8 s. Kimodo prompt chaining did
  not beat single clips. One sentence starting "A person", the return stated in the prompt, scored best.
- 16 Nov pod (`gpu_box/POD_SESSION.md`): hand constraints "change nothing", cause noted as "stored as
  rotations, not positions". Not settled whether ours (`kimodo/build_twohand_cons.py`) or Kimodo's. The pose
  plan rests on R1.
- Barb clips hold the hands 0.4-0.9 of his height apart (held_weapon.plan.md, `_checks/hand_gap.py`).

## Terms
| Term | Meaning |
|---|---|
| pose | one named full-body pose on the Kimodo skeleton (SOMA 77): joints, rotations, root. Picked from a generated frame |
| style | a way of fighting with its own guard: an unarmed style, a weapon class, a casting style. `any` = every style |
| family | one move (roundhouse, roll, burn reaction): a start pose, an end pose, zero or more axes |
| axis | a setting the player or the game varies: height, direction, distance, strength, damage type |
| sample | one point on an axis; one clip each |
| clip | one generated take of one sample, after the pose snap |
| pose graph | poses are the nodes, families the edges |
| chain | clip B starts inside clip A's chain window when B's start pose is A's end pose |

## 1. Address
`<style>/<category>/<family>[@<axis>=<sample>,...]`
- `muaythai/offense/roundhouse@height=high`
- `any/evade/roll@dir=left`
- `any/hit/fire@dir=back,strength=heavy`

## 2. Family file
One per family: `Boss/generated/bosses/anim_library/families/<style>/<family>.json`. `index.json` keeps
clip -> bvh and maps; the family file adds what generation and the game need.

| Field | What | Set by |
|---|---|---|
| address | §1 | plan |
| start_pose, end_pose | pose names (§3) | plan; checked by `snap_check` |
| axes | each axis, its samples | plan |
| prompt, duration, model, seed, constraints | enough to regenerate | generation step |
| phases | wind-up, active, recovery: frame ranges | marked on the anim web |
| contact | limb and frame that lands (strikes); also the frame a mid-clip pin goes on | marked on the anim web |
| chain_window | frames in which the next input is taken | design, per family |
| root | in place, or travel (distance, direction): dodges, knockbacks, lunges | measured from the clip |
| layer | full, upper, or added (light-hit flinch) | plan |
| review | not copied: read from `tags.json` | anim web |

## 3. Pose library
Files: `anim_library/poses/<style>/<pose>.npz` (one frame: `posed_joints`, `global_rot_mats`,
`smooth_root_pos`) and `<pose>.png` (front and side on the stick).
Made by: generate the style's guard idle (3 samples) -> he picks a frame on the anim web -> saved as the pose.
Never edited by number.

Proposed list (D1):
| Group | Poses |
|---|---|
| unarmed guards | boxing, muaythai, shaolin; more as styles are added |
| weapon guards | sword_1h, sword_shield, two_handed, spear, staff, dagger, dual, bow |
| casting | caster_empty, caster_staff, caster_wand |
| neutral | stand (no guard; walk and run start and end here) |
| hubs (`any`) | crouch, airborne, down_front, down_back, kneel, stunned, off_balance |

## 4. Pose graph and chains
- Every family runs start pose -> end pose. The end may be another pose: a kick that lands in the other
  lead, a sweep that ends crouched, a knockdown that ends `down_back`.
- Transition families fill the graph: stance switch (guard -> guard), draw / sheathe (stand <-> weapon guard),
  get-ups (down_* -> guard), crouch <-> guard, landing (airborne -> guard).
- A chain needs no clip of its own: B plays inside A's chain window when B.start_pose = A.end_pose.
- Check `graph_check`: every pose reachable from `stand` and back; no family whose start pose has no way in.
  Reports; blocks building a pack.
- The game crossfades between clips even when poses match (speeds differ). Length: setting
  `crossfade_frames`, value from R5.

## 5. Axes: moves the player tunes
- An axis has samples; the game blends the two nearest samples by the value asked for.
- The samples of one family share prompt base, duration, start and end pins, and contact frame. Only the axis
  changes: the prompt wording (R3a), or a pin at the contact frame (R3b): the foot or hand position for a
  strike, the root path for a dodge or knockback.
- Same pins and same contact frame keep the samples in time with each other: that is what lets them blend (R4).
- Practice and the skill tree unlock a sample, widen the allowed range, or unlock a chain (D2).

Examples (samples are set per family in its file):
| Family | Axis | Samples |
|---|---|---|
| roundhouse | height | low, mid, high |
| roll | direction, relative to facing | forward, back, left, right |
| hit reaction | direction x strength | front, back, left, right x light, heavy |

## 6. Pose snap
Step `pose_snap`, in generation (`kimodo/`), on the SOMA clip, before the rigging library maps it:
- the first `snap_frames` frames blend from the start pose into the clip; the last `snap_frames` blend from
  the clip into the end pose;
- every guard comes out identical whatever Kimodo did; the pins (R2) only have to land close.
Check `snap_check`: per clip, the largest joint distance between the unsnapped frame and the pose. Reported,
never hidden: a big correction means the clip did not reach the guard; regenerate it.
Setting `snap_frames` in `kimodo/move_settings.json`, value from R2.

## 7. Categories
| # | Category | Contents | Style | Made by | Barb `potential` families today |
|---|---|---|---|---|---|
| 1 | Locomotion | idle, walk, run, sprint, guard steps (forward, back, sideways), turns, start / stop, crouch, sneak, jump / land, vault / climb, carry, push / pull, wounded limp | guard steps per style; rest neutral | generated | idle, walk, run, dash, slide, jump_up, climb_vault, wz_idle, wz_walk, wz_run |
| 2 | Stance and handling | guard idles, stance switch, draw / sheathe per weapon, weapon swap, taunts | per style | generated | box_guard, roar |
| 3 | Offense, unarmed | basics (light chain, heavy, charged); derivatives (directional, high / mid / low, spinning, leaping, dashing, running); clinch, grapple, throw; aerial; on a downed enemy; finishers; skill-tree specials | per style | generated | jab_cross_v2, cross, hook, body_hook, uppercut, box_combo, elbow, knee, flying_knee, front_kick, low_kick, roundhouse, kick_combo, ma_axe_kick, ma_side_kick, ma_palm_strike, jump_attack |
| 4 | Offense, weapons | the same set per weapon class | per weapon | generated; grip by held_weapon.plan.md | sword_slash, sword_thrust, sword_combo, w_sword_spin, greatsword_overhead, greatsword_sweep, dagger_stab, w_twin_daggers, dual_slash, mace_swing, w_flail, w_hammer_spin, w_axe_sweep, spear_thrust, spear_sweep, staff_spin, shield_bash, w_shield_charge |
| 5 | Defense | block high / mid / low, parry by direction, guard broken, counter / riposte | per style | generated | block_2h, parry, shield_block |
| 6 | Evasion | roll, sidestep, backstep, slip, duck, weave, lean back, dive, jump over, slide, flip, blink (caster); direction and distance axes | per style and `any` | generated | evade_dive, evade_duck, evade_lean, roll_side, sidestep |
| 7 | Ranged and casting | bow draw / hold / release, walk while aiming, throws, casts (quick, channelled, directional, area slam, self-buff) | per weapon, caster | generated | cast_overhead, wz_cast_beam, w_spear_throw |
| 8 | Hit reactions | direction x strength (flinch, stagger, knockback, knockdown, launch) x body zone (head, torso, legs) x damage type (blunt, slash, pierce, fire, ice, electric, poison, explosion, crush, fall) | `any` | light: added layer; heavy: full clip; some by code (R6) | barb_hit_heavy |
| 9 | Falls, downed, recovery | falls forward / back / side, tumble, lying (down_front, down_back), get-ups slow / fast / rolling, crawl, wounded loops | `any` | generated | none |
| 10 | Deaths | per damage type x direction: collapse, blown away, burnt, frozen shatter | `any` | generated; shatter by code | death, wz_death |
| 11 | Status loops | stunned, dizzy, burning, frozen, rooted, poisoned, exhausted, afraid | `any` | generated or code (R6) | none |
| 12 | World interaction | doors, chests, pick up, drink, levers, ledges, sit | neutral | generated | climb_vault (also in 1) |
| 13 | Emotes | wave, cheer, bow, victory, idle fidgets | `any` | generated | victory, roar (also in 2) |

## 8. Game side
None of this exists today (§Facts). Built in phase 3.
| Piece | What |
|---|---|
| family reader | loads the family files for a pack's clips |
| crossfade | old clip blends into the new over `crossfade_frames` |
| axis blend | two samples play together, weighted by the axis value |
| added layer | light-hit flinch added on top of the playing clip, by direction |
| chain window | an input inside A's window starts B when B.start_pose = A.end_pose |
| root travel | dodges, knockbacks, lunges move the body by the clip's root (walk and run stay in place; the game moves him) |
| hit -> reaction | the hit carries direction, strength, damage type, body zone -> family and samples |

Controls (proposal, D3):
- stance key: switch style (plays the transition family);
- buttons: light, heavy, kick, defend, evade, skill slots; with direction relative to facing (forward, back,
  side, none) -> the family for the current style;
- loadout: per style, which family sits on each button and its axis settings; the skill tree unlocks families,
  samples, chains;
- axis values come from input at the press (dodge direction from movement) or from a loadout setting (a
  practiced kick height) (D2);
- armour: playback speed per armour weight, through `playback_fps` (D4).

## 9. Research
In order. Each logged in PROCESS_move_library.md; 3 samples per cell.
| # | Question | Test | Read out |
|---|---|---|---|
| R1 | Do position pins move the body? | Read Kimodo's EndEffector code: positions or rotations. One clip, right foot and right hand pinned at one mid-clip frame to points the unpinned clip did not reach. Rerun the 16 Nov two-hand case | distance of each pinned joint to its target at that frame (npz `posed_joints`), pinned vs unpinned; his eye |
| R2 | Same guard every clip, motion kept | 3 families (jab, roundhouse, roll), one guard. 4 ways: FullBody pin on the first / last frames; EndEffector hands + feet with Root2D; no pin + snap; loose pin + snap. Each at 4 s and at the cell's own length (72 clips). Then mapped on the barb | `snap_check` size; peak deg/frame and hip range (Sept measures) against the same family's `potential` clips; his eye. Sets the pin way and `snap_frames` |
| R3 | Can a sample be aimed? | roundhouse low / mid / high: (a) prompt wording only, (b) foot pin at the contact frame | foot height at the contact frame per sample, spread between samples; his eye |
| R4 | Do samples blend? | low + high at 0.5, on SOMA and mapped on the barb; a test suite scene | foot slide, mush; his eye |
| R5 | Chains and crossfade | 3 chains through the graph; a test suite scene | his eye; sets `crossfade_frames` |
| R6 | Damage types | a prompt per type: fire, ice, electric, poison, explosion, crush, fall | his eye per type -> generated or code (D5) |

R1 gates the rest. If pins do not move the body: variants by prompt only (R3a) plus the pose snap, and he
decides before phase 2. R1's result goes to held_weapon.plan.md (two-hand grip, off-hand IK).

## 10. Phases
| Phase | What | Where | Gate |
|---|---|---|---|
| 0 | This plan checked; D1-D6 answered | here | his ok |
| 1 | R1 | pod | pins work, or the fallback agreed with him |
| 2 | Pose library for the slice style; `pose_snap`, `snap_check`; anim web marks pose frame, phases, contact; family files for the 112 `potential` barb clips (family, category; poses once they exist); R2, R3 | pod + here | he picks the guard and the pin way |
| 3 | Game: family reader, crossfade, axis blend, chain window, root travel, added layer; test suite scenes; R4, R5 | here | scenes pass; his eye |
| 4 | Slice: one style whole: guard, transitions, its basic offense (kicks with the height axis), defense, evasions with direction, light-hit layer, chains; playable | pod + here | he plays it |
| 5 | Scale by category: more styles; weapons (after the two-hand grip); hit reactions and R6; falls, downed, deaths; status; interaction; emotes | | per category |

## Decisions (his)
| # | Decision | Recommendation |
|---|---|---|
| D1 | Pose list (§3); first style for the slice | Muay Thai: it has the kick-height axis; the 112 already hold its punches, kicks, knees, elbows |
| D2 | Axis control: live (input at the press), loadout setting (unlocked by practice), or both | both: direction live; height and angle a loadout setting |
| D3 | Buttons (§8) | the §8 proposal |
| D4 | Armour weight: playback speed only, or also heavy walk / run / idle | speed only |
| D5 | Per damage type: generated or code | after R6 |
| D6 | Light hits as an added layer over the playing clip, heavy hits as a full clip | yes |

## Settings this plan adds
Declared; values come from research; none in code.
| Setting | File | Set by |
|---|---|---|
| `snap_frames` | `kimodo/move_settings.json` | R2 |
| `crossfade_frames` | game pack settings | R5 |
| contact frame, phases, chain window | family file | anim web marks; design |
| samples per axis | family file | plan, per family |
| clip duration | family file | R2 (Sept best 4 s; barb cells use 1.5-2.0 s) |
