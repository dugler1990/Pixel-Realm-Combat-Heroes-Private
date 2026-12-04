# Two-handed weapons on the mesh barb: plan (2026-12-03, for the user's check)

> **Paused 2026-12-03, kept for reference.** Waits for `docs/ARCHITECTURE_mesh_pose.md` (step 5). Step 3 below
> (25 re-exports) is dropped; the left arm will be placed by run-time IK, not baked into one clip. The user's
> answers stand: `w_axe_sweep_01`, cut to the strike, right hand moved up the handle.

Goal: the barb holds a greatsword or war club in both hands, both fists closed on the handle, and swings it with
`w_axe_sweep_01`. Branch `feat/weapons`, worktree `C:\Users\Douglas\Pixel-Realm-weapons`. Builds on PLAN_weapons.md
(one hand, D15 closed hand). Not in this plan: spears (no drawings yet: OpenAI credit), a back slot, two-handed
idle / walk, left-handed weapons, bows.

## Facts (checked 2026-12-03)

- Clip pick (user 2026-12-03): `w_axe_sweep_01` for every two-handed weapon, the greatswords included (the
  greatsword clips are labelled garbage in the anim web).
- Hand gap in `w_axe_sweep_01` (palms 40 % along the hand bones, share of his height): median 0.28, min 0.16. No
  two-handed or spear clip brings his hands together (PROCESS_weapons.md log): the left hand needs IK in every frame.
- Game clips: `player_clips.py` builds exactly idle, move, run, attack, cast, jump from `outfits/barb/character.json`
  `clips` (attack = sword_slash_v1_00 f5-36). Body pack `Graphics/Meshes/barb` (285 frames, 8 min 22 s to build).
- Every worn pack needs every body clip (`player_mesh.piece_frames`; a missing clip plays its stand-in). Worn packs
  today: barb, barb_armour, barb_fullplate x 10, barb_loincloth, barb_weapons x 13. `export_outfit` takes its clip
  list from the body's clips (`clip_names(clips_from)`): a new body clip reaches the pieces by re-exporting them.
- 2026-12-05 (mesh pose step 4): weapons are rigid packs (`Graphics/Meshes/weapons`), the grip is a file per body
  (`Graphics/Meshes/<body>/grips/<weapon>.json`, a list of hands: one carries the socket). For step 5 the off
  hand is a second entry with fingers and no socket; its IK target is a point on the weapon in grip space.
  `barb_weapons` and `MeshBossPack.gripped` below are gone.
- Grip: `weapon_grip.py` closes one hand (`--hand r|l`); `hand_grip.json` / pack `grip.json` is a list of hands and
  `MeshBossPack.gripped` closes every hand listed. Fist matrices are relative to the hand: a left fist can be solved
  in the left hand's own pocket, away from the weapon.
- Left hand: bone_9, finger chain 10-11-12 (`barb_roles.json` arm_l).
- Greatsword and war club are installed as one-handed (right hand, sword's attack and stats; weapon_data, PIECES).
- Slots: `weapon_r` and `weapon_l` exist; only `weapon_r` takes weapons (D5).

## Decisions (proposed: the user answers)

| # | Question | Proposed |
|---|---|---|
| T1 | Which clip plays with a two-handed weapon | a 7th game clip `attack_2h` = `w_axe_sweep_01` (frames: the whole clip unless you name a cut, as attack_frames does). A one-handed weapon keeps `attack` |
| T2 | Idle / walk / run / jump with a two-handed weapon | unchanged for now: carried in the right hand, left hand free. Two-handed idle later |
| T3 | Where the left hand goes | on the handle below the right hand (towards the pommel), fists touching: the gap = the measured width of his fist, not a new number. Left knuckle line along the handle, palm facing the right palm's way round |
| T4 | How the left arm gets there | IK on the left arm (shoulder -> hand), baked into `attack_2h` when the clips are built: the target follows the right hand, so it is the same for every two-handed weapon whose handle is long enough. Elbow: kept in the plane the clip already bends it in (no pole number) |
| T5 | A frame where the arm cannot reach | the hand goes as close as it can; the miss per frame is recorded in clips.json; over a fist width on any frame: stop and show you (another clip or a cut) |
| T6 | Which weapons are two-handed | by weapon_type: `greatsword`, `warclub` (spear later), one list in `equipment.py` |
| T7 | Left hand slot | a two-handed weapon in `weapon_r` blocks `weapon_l` (nothing else fits there today; one line so it stays true) |
| T8 | Stats | unchanged (sword's attack, cooldown 100), stretched over the new clip as the slash is |

## Steps

0. This plan checked by you; answers folded in.
1. **attack_2h clip.** `character.json` gets `attack_2h` (+ frames if T1 is cut); `player_clips.py` builds it with the
   others; left-arm IK (T3-T5) applied to it only, baked, then the IK removed. Check: hand gap on `attack_2h` every
   frame (`_checks/hand_gap.py`, fixed today) = the fist width +- the recorded miss; a strip of the clip (body
   only, 4 facings) for you.
2. **Body pack.** `export_mesh_runtime` of the new clips.blend with 7 clips -> `Graphics/Meshes/barb` (~8 min),
   capsules, clips.json. Check: pack ranges 7 clips; the six old clips byte-identical to today's frames.
3. **Pieces re-exported** with the 7th clip: barb_armour, fullplate x 10, loincloth, the 13 weapons (outfit.py
   `--from export` per outfit, ~1 min each, no paid calls). Check: every pack's ranges equal the body's.
4. **Two fists.** `weapon_grip.py --hands both` (two-handed weapons): the right hand as today, then the left fist
   solved in its own pocket on the same handle radius; both into hand_grip.json. greatsword_a and warclub_a re-run
   (grip, export, install). Check: GRIP_CHECK with both close-ups; your look.
5. **Game.** `PlayerMesh` plays `attack_2h` when the held weapon is two-handed (T6) and the pack has it; T7 slot
   rule. Check: test-suite scene `greatsword_swing` (held, both hands closed, clip attack_2h, swing = mesh + blade,
   left hand on the handle: palm-to-handle distance per frame under a fist width); then you in game (level 15 floor).
6. **Tests.** equipment (two-handed list, slot block), mesh player (clip choice), grip_fit (left pocket).

Process doc: PROCESS_weapons.md (same initiative): method, known errors, log, tried and dropped.

## Cost and time

No paid calls, no pod. About 45 min of machine time (body pack 8 min, 25 re-exports ~1 min each, grips 1 min each),
plus your two looks (step 1 strip, step 4 grips).

## Risks

- The arm may not reach on the sweep's wide frames (min gap 0.16, median 0.28 of his height): T5 stops there.
- IK twists the wrist / forearm skin; seen in the step 1 strip.
- 25 packs re-exported: every one checked against the body's ranges (step 3); a pack that is not stays on 6 clips and
  shows its slash pose during the sweep.
