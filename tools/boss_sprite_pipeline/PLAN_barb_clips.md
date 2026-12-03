# Barb clips in the game: plan (2026-12-02)

Goal: the in-game barb plays clips picked on the anim web (8768): idle, walk, run (new), sword slash,
cast (new), jump (new). Picks are the first "potential" on barb per move (`tags.json`, live mapping).
Branch `feat/barb-clips`, worktree `C:\Users\Douglas\Pixel-Realm-barb-clips`.

Not in this plan: melee (weapon or unarmed), slide, sword naming, mapping quality (rigging library),
remote players (they have no mesh).

## Picks

| Game clip | Clip | Bake | Mode | Pose check worst (limit 40) |
|---|---|---|---|---|
| idle | idle_v1_00 | 2026-11-21 | ik | 20.6 right arm |
| move | walk_v1_02 | 2026-11-21 | ik | 24.1 left arm |
| run | run_v1_02 | 2026-11-21 | ik | 36.9 neck |
| attack | sword_slash_v1_00 | 2026-11-21 | ik | 32.4 neck |
| cast | cast_overhead_v1_00 | 2026-11-23 | body | **43.6 right arm, fails** |
| jump | jump_up_00 | 2026-11-21 | ik | 26.2 left arm |

`ik` was dropped as the human mode (PROCESS_rigging.md, Tried and dropped); the current template is `human`.
Bakes: `Boss\generated\bosses\characters\barb\bakes\<clip>\run.json`. Clips: `...\barb\view\v1\clips\<clip>.glb`
(animation only), mesh: `...\barb\view\v1\base.glb`.

## Facts

Checked 2026-12-02 unless marked (reviewer: from the plan review, not checked again).
- Rig: bake rig v1 is `bosses/barb/rigfix/barb_final_nb.glb`, the game pack's `rig_game`. Same 29 bones and rest poses;
  base.glb 713,006 verts = the old export mesh (reviewer).
- fps: source BVH 30 fps (frame time 0.0333); clip glbs key one source frame per 1/24 s. Built at 24 they play 0.8x.
- Speed: walk_v1_02 root 3.13 units in 3.0 s = 1.04 u/s; run_v1_02 8.26 in 2.5 s = 3.3 u/s (reviewer). Game move:
  speed 5 px/tick x 30 FPS = 150 px/s, about 3 u/s at a 56 px figure = run pace. Today's move (jokesillyrun,
  0.0449 u/frame at 24 fps = 1.08 u/s) is as slow as walk_v1_02: his legs already cycle about 3x fast today.
- 13 skinned packs: `barb`, `barb_armour`, `barb_fullplate/` (10 slots), `barb_loincloth/loincloth`. A worn piece
  needs every body clip: without it, it is read at the body's frame index (`player_mesh.py:136`).
- `body.json` holds the skin's sha1. New `skin.npz` without `bake_body_capsules` -> ValueError -> he loads as a
  sprite, only a log warning (`mesh_boss.py:338-343`, `Player.py:774-776`).
- `export_outfit.py`: `CLIPS = "idle,move,attack"` (line 25) drops new clips; `clips_json` called with 2 args,
  needs 3 (line 96): crashes. Armour comes from character.json `clips_blend` (`swap_body.py`,
  `explode2/slot_packs.py`). `barb_armour` has no outfit file (made by hand with swap_body).
- `MeshBoss.set_action` keeps the current clip when the name is missing (`mesh_boss.py:420-424`). `idle` plays at
  half speed (`_HALF_SPEED`, line 402).
- Attack: clip stretched over attack cooldown + weapon cooldown (`player_mesh.py`, update); damage on the key press
  (`held.py:19-21`). Cast: `HeldMagicAbility` sets `attacking` + `attack_time` like the weapon (`held.py:38-39`),
  so it plays `attack` today.
- Leap: charge up to 1500 ms (`Settings.py:198`); impact is one tick, no landing time (`leap_slam.py:202-204`);
  he can walk while charging (reviewer).
- Old-clip code and tests: `characters.py:66` (idle, move, attack only), `tests/test_mesh_player.py:33-35, 63`,
  `tests/damage/test_hero_mesh_hits.py`, `tests/test_outfit_pipeline.py:77`.

Method B only (the skinned mesh pack, PLAN_mesh_skinning.md); nothing here renders sprites (method A, D2).
Everything reuses what exists: player_clips.py (new input), export_mesh_runtime.py, bake_body_capsules.py,
export_outfit.py + equip_install.py, player_mesh.py, the rigging library's glb load (read_write.load_target).
New: only the double-tap that switches move to run.

Probe 2026-12-02 (Blender, one-off): base.glb imported into an empty scene, each clip glb imported after it.
The base armature playing a clip's action poses every bone exactly as the clip's own armature (0.0 m). Each clip
import adds an armature and an `Icosphere` mesh (bone shape) and an action named `Animation`, `Animation.001`...
Factory scene is 24 fps: keys land on whole frames 1..N. Source BVHs: `generated\bosses\kimodo_new_blender\<clip>.bvh`.
Right hand (bone_16) of sword_slash_v1_00: up from f5, top f17-19, strike down to its lowest at f35-36.
cast_overhead_v1_00: little moves to f45, then up and the throw down f46-66. jump_up_00 root: crouch f1-19
(lowest f19), push f20-25, up 0.22 above stand f25-42 (top f33), land f45-46, stand up f47-60.

## Decisions

| # | Decision | Chosen / open |
|---|---|---|
| D1 | Speed: (a) today's speed is run, walk slower to match the walk clip; (b) today's speed stays walk, run faster | (a), walk 0.5 of the speed after buffs (`WALK_SPEED_FACTOR`); the leap's air steer unchanged (user: "finish the rest", 2026-12-02) |
| D2 | Re-map the six with today's `human` template, or use the mappings reviewed | the mappings reviewed (a re-map moves the "potential" labels to history, PROCESS_anim_web.md) |
| D3 | Double-tap window; run stamina cost | 250 ms (`RUN_DOUBLE_TAP_MS`); none |
| D4 | Pack fps | the source BVH's (30), read from its Frame Time |
| D5 | Jump over the leap: crouch / air / land frames; landing hold; the clip's own rise | crouch f1-19 deepens with the charge, air f20-42 spans the flight, land f43-60 at its own pace while he stands (no new hold number); rise kept (~14 px against a 64-320 px arc). Replaced by D9 |
| D9 | Jump timing (user, 2026-12-02: crouch fast then slow to the bottom at a full bar, spring faster with power, hold the extended pose in the air; structure that generalises) | timed parts in data (`jump_timing`), `Code/clip_timing.py` (frames + curve or hold), drivers in player_mesh: crouch f1-19 ease_out 3 on the charge; spring f20-26 from the crouch shown, 230 -> 115 ms over charge 0.25-1; air holds f26 (legs straight; f33 is tucked); land as D5. Reviewed by two subagents (Sonnet, Opus) |
| D6 | Attack and cast: cut a window, stretched over the attack time as today (400 ms + weapon cooldown) | slash f5-36 (32 frames), cast f44-67 (24 frames), from the hand speed above; the user sees them at step 4 |
| D7 | Idle at half speed (existing `_HALF_SPEED` rule): 4 s clip loops in 8 s | kept as is |
| D8 | Move <-> run switch restarts the clip at frame 0 (`mesh_boss.py:422-424`) | kept as is (the two strides start on unrelated poses; carrying the phase would not match feet either) |

## Steps

1. **Clip builder** (`player_clips.py`, new input). Empty scene, import `<view>\base.glb` (glTF_not_exported
   removed), then each pick's `<view>\clips\<clip>.glb`: its new action renamed to the clip, the new objects
   deleted. Scene fps from the source BVH (all six equal, else stop). move and run: one stride, root travel removed,
   `travel_per_frame` (as today). attack and cast: `attack_frames` / `cast_frames` spliced (as today's attack).
   idle and jump as is. Actions named idle / move / run / attack / cast / jump.
   Settings: `outfits\barb\character.json` `clips` {view, source, idle, move, run, attack, attack_frames, cast,
   cast_frames, jump} (`characters.clip_choice`), no defaults. Out: `Boss\generated\bosses\barb\game_clips\clips.blend`
   and `clips.json` in the pack's format (`{"move": {"travel_per_frame": ...}, ...}`).
   Check: printed per clip: frames, stride window, travel.
2. **Body pack.** `export_mesh_runtime.py clips.blend Graphics\Meshes\barb 40000 1024 --skin --only
   idle,move,run,attack,cast,jump`; `bake_body_capsules barb`; copy `clips.json`. Blender: the Boss `.venv-bpy`
   (none in this worktree). Check: pack loads with six ranges, fps 30; body.json sha matches.
3. **Game code.**
   - `player_mesh.choose_clip`: jump (leap charge or air) > cast > attack > run > move > idle.
   - The attack kind is saved when it starts (`held.py`): weapon -> attack, magic -> cast. Nothing to clear.
   - A pack missing a clip falls back (cast -> attack, run -> move, jump -> idle), in `player_mesh` and in the
     hit points (`mesh_points.py:255-264`, a piece without the clip).
   - Run stride from `clips.json` `run.travel_per_frame`.
4. **Show.** Test suite window, one scene without plate (no armour-off flag; a full run puts plate on him).
   The user looks: walk, idle, slash, cast.
5. **Armour.** `export_outfit.py`: clip list from the body pack, `clips_json` call fixed; character.json
   `clips_blend` -> the new blend; re-run fullplate and loincloth, installed by `equip_install.py`; barb_armour
   by swap_body by hand. 12 exports + 12 capsule bakes, tens of minutes. Check: each piece's ranges equal the body's.
6. **Run.** Double-tap detected before `Player.py:425`; run is a flag, not a status; speed applied at the move
   (`Player.py:640`), not in the buffs. Per D1, D3, D8. Sprite heroes unchanged.
7. **Jump.** Per D5.
8. **Tests.** Fix only what breaks (`test_mesh_player.py`, `test_hero_mesh_hits.py`, `test_outfit_pipeline.py:77`,
   `test_armour_hits.py`); no new long tests.

Process doc for the build: `PROCESS_barb_clips.md` beside this file (method, known errors, log, tried and dropped).
