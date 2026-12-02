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

## Decisions (before building)

| # | Decision | Options | Recommendation |
|---|---|---|---|
| D1 | Speed | (a) today's speed is run (double-tap); walk drops to match the walk clip, about 1/3; (b) today's speed stays walk; run goes faster | (a) |
| D2 | Bakes | re-bake the six with `human` first, or use the bakes reviewed | user's call; cast fails until re-baked |
| D3 | Run numbers | double-tap window; run stamina cost | 250 ms; none |
| D4 | Pack fps | 24 (0.8x) or 30 (as made) | 30 |
| D5 | Jump | over the leap: which frames of jump_up_00 are crouch (charge), air, land; landing hold (ms); remove the clip's own rise (the leap already lifts him) | windows read from the clip, shown before use; hold and rise: user |
| D6 | Slash | keep stretching over the cooldown (60 frames into ~500 ms), damage on the press | keep for now |

## Steps

1. **Clip builder** (`player_clips.py`, new input). Opens base.glb, imports the six clip glbs, puts each action on
   the one armature, deletes the imported armatures, scene 30 fps, sets each action's frame range, names them
   idle / move / run / attack / cast / jump. move and run: one stride, root travel removed, `travel_per_frame` kept
   (as today). Picks from `outfits/barb/character.json` `clips` (and `characters.py`), no defaults in code.
   Out: `Boss\generated\bosses\barb\game_clips\clips.blend` + `.json`.
   Check: printed per clip: frames, stride window, travel.
2. **Body pack.** `export_mesh_runtime.py clips.blend Graphics\Meshes\barb --skin`, `bake_body_capsules barb`,
   `clips.json` (move and run strides).
   Check: pack loads with six ranges; body.json sha matches.
3. **Game code.**
   - `player_mesh.choose_clip`: jump (leap running) > cast > attack > run > move > idle.
   - `held.py`: magic sets a cast flag; cleared wherever `attacking` is (`Player.py:503-511, 534-537`).
   - A pack missing a clip falls back (cast -> attack, run -> move, jump -> idle) in `player_mesh`.
   - Run stride from `clips.json` `run.travel_per_frame`.
   - Tests: `test_mesh_player.py` to the new clips.
4. **Show.** Test suite window, `--mesh-pack barb`, armour off (pieces wait for step 5). The user looks.
5. **Armour.** `export_outfit.py`: clip list from the body pack, `clips_json` call fixed; character.json
   `clips_blend` -> the new blend; re-run fullplate and loincloth; barb_armour by swap_body by hand.
   12 exports + 12 capsule bakes, tens of minutes (sources: player.blend ~160 MB, fullplate_rigged_painted.glb
   ~86 MB, reviewer). Check: each piece's ranges equal the body's.
6. **Run.** Double-tap a direction within D3's window -> running until the key is let go; speeds per D1.
   Sprite heroes unchanged. Test suite scene `run`.
7. **Jump.** Windows per D5. Test suite scene `jump` (leap).
8. **Tests.** `test_hero_mesh_hits.py`, `test_outfit_pipeline.py:77`; run every test touched.

Process doc for the build: `PROCESS_barb_clips.md` beside this file (method, known errors, log, tried and dropped).
