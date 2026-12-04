# One-hand weapons on the mesh barb: plan (2026-12-02)

Goal: the barb holds a sword or a club (one-handed) in his right hand, put on from the inventory, drawn on his mesh in
every clip. Sword first, then club.
Branch `feat/weapons` off `feat/barb-clips` (needs the slash attack; not merged), worktree
`C:\Users\Douglas\Pixel-Realm-weapons`. Replaces route A of `.cursor/plans/held_weapon.plan.md` for one-handed
weapons; route B (held), two-handed and bows stay there.

Not in this plan: per-weapon attack clips (mace_swing); a grip turn per clip (needs
a weapon bone); a thumb wrap (no thumb bone); left hand / dual wield; two-handed; bows; remote players.

## Facts

Checked 2026-12-02 unless marked (reviewer: from the Sonnet / Opus review, not checked again).
- Sword: concept, front, back in `Boss\generated\bosses\barb\outfits\sword_a\`. run.json stops at back; sides failed
  (`logs\sides.log`). 3D model `Boss\generated\pod_sync\20261115\out\trellis_sword\front_back_from_front.glb`
  (37 MB, from front + back only), not in run.json: the local driver crashed printing a pod log line
  (`gpu_box\pod.py` wait_for, plain print to the cp1252 console); the pod finished.
- Grip (`explode2\weapon_grip.py`): long axis by PCA; handle = the thinner end (mean radius over the end 15 %); grip
  point `--offset` from the handle end (verts within 3 % of the length); sized `--length` x his height; at the palm
  (40 % along the hand bone); points where his feet point; `--turn` about the hand bone. `--save-blend`: one mesh,
  100 % hand bone, on his clips armature, body removed. 0.4 / 0.15 / 0.03 are in code, not settings. Holder = the
  mesh with the most verts.
- Grip on the TRELLIS sword (2026-12-02, first run): the thinner-end rule picked the blade tip as the handle
  (handle end 0.014 vs 0.018: the pommel makes the hilt end wider). Mesh profile along its height: crossguard
  (0.152 wide) at 20-30 % from the bottom, so the handle is the bottom end, as `view_prompts/weapon.json` asks
  ("the handle at the bottom"). With `--save-blend` the check sheet renders after the body is deleted: no body in it.
- Pipeline: kind `weapon` steps concept front back sides trellis grip export install; export / install not built
  (`outfit.py` NOT_BUILT); `s_grip` passes no `--save-blend`. Barb roles: `character.json` `roles` =
  `generated/bosses/barb/gear_test/barb_roles.json`.
- Box sword 2026-11-15: in his hand idle / move / attack, 4 facings, 64 px; read as a sword; the old overhead chop
  held it sideways overhead. Pictures not kept. Attack is now sword_slash_v1_00 f5-36: that result does not carry over.
- Clips: game pack has six (idle move run attack cast jump, feat/barb-clips). One-hand clips "potential" on barb
  (anim web tags.json): sword_slash v1_00 v1_02 v2_00 v2_01, sword_thrust v1_00 v1_02, sword_combo v1_00 v1_01,
  mace_swing v1_00 v1_01, w_sword_spin_00.
- Packs: a worn piece needs every body clip, else it is read at the body's frame index (`player_mesh.py`).
  `export_mesh_runtime` takes every action in the blend without `--only` (reviewer). A skinned pack needs
  `bake_body_capsules` (body.json sha), else dropped with a warning. Texture: the node named "Image Texture" is
  exported; a TRELLIS glb with several images may give the wrong map (reviewer).
- Equipment: hand slots `weapon_r`, `weapon_l` exist (`equipment.py:40-41`). `fits("weapon")` accepts anything not
  worn; `mesh_piece` only for wearable items; `PIECES` has no weapon; `equip_install` stops on a piece not in PIECES
  (reviewer).
- Hits: worn pieces join his hurtbox (`Player._worn_cloud` -> `hit_outline`); a piece with an item base gets an armour
  layer (reviewer, `defence_profile`). His own hit: the `Weapon.py` sprite mask at fixed offsets from his rect; that
  sprite is not drawn while the mesh draws (`YsortCameraGroup._draw_sorted_sprite`), its mask still hits.
- Weapon stats: `player.weapon` = a `weapon_data` key, start `unarmed` (cooldown 50), switched by a key through every
  key (`Player.py:91-92`, `weapon_index`); sword 100, axe 300 (`Settings.py`). Not linked to the inventory. Attack clip
  stretched over attack_cooldown + that cooldown (`player_mesh.py`).
- Draw: pieces about the body's pivot, at its scale, clip and frame; depth cleared over the body's box + 15 %
  (`PIECE_CLEAR_PAD`). A blade past that box may be hidden by other meshes' depth (reviewer; untested).
- `_checks\draw_equipment.py`: idle / move / attack, one frame each, 4 headings; `--pieces` default = all fullplate.

## Decisions

User answers 2026-12-02 in D4, D7-D11.

| # | Decision | Chosen |
|---|---|---|
| D1 | Route | A: weapon drawn alone, gripped by its shape. B stays in held_weapon plan |
| D2 | Weapon in his hurtbox / armour layers | out of both |
| D3 | His hit | his drawn mesh with the held weapon in it, the whole swing (mask_hit_collision.plan.md decision 1; user 2026-12-02 after step 3 moved his hit to the invisible sword picture): `Player.swing_shape`, used by `Weapon.hit_shape`; the capsules path keeps the picture. His hurtbox stays without the weapon (D2) |
| D4 | Item -> stats | the item names its `weapon_data` key; worn in `weapon_r` sets `player.weapon`; empty hand = `unarmed`. Mesh hero: the switch key does nothing (he has only what he wears). Later (user, not in this plan): one weapon on his back he can switch to; the rest in the inventory |
| D5 | Slot rule | weapon items only; `weapon_r` only for now |
| D6 | Club attack clip | shares the slash |
| D7 | Weapon pack size | as the armour pieces: 3,500 tris, 1024 px texture (gauntlet_r 3,470 / boot_r 3,525, both 1024). First test |
| D8 | Grip start values | broad defaults, refined by eye as we go: length 0.45 of his height, offset 0.12 (the 2026-11-15 values); club length set at its grip. `turn` dropped: the closed hand sets the angle (D15) |
| D9 | Grip numbers in code (palm 0.4, ends 0.15, grip window 0.03) | left as they are |
| D10 | Club speed | `weapon_data` `club` cooldown 350 (heavier than the axe's 300) |
| D11 | Weapon kind views | front + back for now; the setting already exists: the outfit's `trellis_models` (`front_back`: the sides step skips itself; `front_back_sides` / `eight_views` add them) |
| D12 | Pack place | `Graphics\Meshes\barb_weapons\<weapon>` (sword, club), as armour slots. Since 2026-12-05 (mesh pose step 4): `Graphics\Meshes\weapons\<weapon>` (a rigid shape for any character) + `Graphics\Meshes\<body>\grips\<weapon>.json` |
| D13 | Grip: which end is the handle | the bottom end of the drawing (`--handle bottom`; `top` for one drawn the other way up), not the thinner end (user 2026-12-02) |
| D14 | Grip sheet with `--save-blend` | rendered with the body, before it is removed (user 2026-12-02) |
| D15 | Closed hand (user 2026-12-02: "the hand needs to grip the sword"; test FIST_TEST.png, then go) | his finger chain (right: bones 17-18-19, one chain bends all four fingers) bends around the handle. Hand frame from the hand's verts (along / knuckle line / palm normal, palm facing his body's middle). Handle along the knuckle line, blade towards his feet's forward, flat along the hand; grip point in the pocket: on the palm (palm surface mid-hand over the first finger bone's length) and behind the folded first finger (its skin towards the palm). The finger chain curls about the handle, every finger bone by the same angle, until a finger's skin would enter the handle or the palm: `FIST_STEPS` 4 then 1 deg, `FIST_MAX_BEND` 120 deg (weapon_grip.py; user go 2026-12-03; was each bone alone until its own skin touched). Not baked in the clips: per finger bone one matrix (closed hand at rest) in the weapon pack's `grip.json` (a list of hands); the game draws the body and the other pieces with finger = hand x that matrix while the weapon is worn (`MeshBossPack.gripped`, `PlayerMesh.set_pieces`). Thumb: no bone, stays |

## Steps

Done: 0, 1, 2, D15 (closed hand), 3 (sword in the game; scene `sword_swing`), D3 (swing = mesh + weapon), 4 (weapon kind exports and installs; sword_a run through it). Next: 5.

0. **Branch.** Worktree per docs/WORKTREES.md (venv junction). This plan + `PROCESS_weapons.md`, committed.
1. **Pod print fix.** `pod.py` log lines printed without crashing on the console's code page. Check: a non-cp1252
   line printed.
2. **Sword look (free, ~5 min).**
   - `weapon_grip.py <trellis sword> game_clips\clips.blend barb_roles.json <out> --save-blend game_clips\sword.blend`
     (D8). Never over clips.blend. Out: GRIP_CHECK.png, grip.json.
   - `export_mesh_runtime.py sword.blend Graphics\Meshes\barb_weapons\sword <D7> --skin --only
     idle,move,run,attack,cast,jump`; `bake_body_capsules`; clips.json from barb's.
   - `draw_equipment.py`: `--clips` (any of the six) and an attack strip (every frame of the clip, 4 headings);
     `--pieces barb_weapons/sword`.
   - Check: the user looks: handle in the palm, blade through the slash, six clips, 4 sides, 64 px. Wrong angle
     everywhere: `--turn` (D8), re-run. Wrong only in some clips: stop (weapon bone, out of plan).
3. **Sword in the game.** D2-D5: weapon entry in `PIECES`; weapon items give `mesh_piece`; `worn_pieces` includes
   `weapon_r`; hurtbox and armour layers skip weapons; wearing sets `player.weapon`; `equip_install` makes the item
   and icon; sword in his start gear. Check: test-suite scene `sword_swing` (barb with the sword slashes; passes when
   the piece is loaded and drawn on every attack frame); beside another mesh for the depth case, by eye.
4. **Pipeline.** Kind `weapon` export + install = step 2's chain in `outfit.py`; D11. `sword_a` records the existing
   3D model as its trellis output (a `--use` for that step, as views have), no paid rerun.
5. **Club (paid: concept, front, back image calls + one pod TRELLIS; cost said before the run).** Outfit page,
   kind `weapon`, `club_a`; grip (D8, club length): GRIP_CHECK must show the handle end, not the head; export,
   install, item, `weapon_data` `club` (D10). Check: step 2's strip, then in game. Pod stopped after TRELLIS.
6. **Tests.** Fix only what breaks. Equipment tests: a weapon fits `weapon_r` only, `worn_pieces` includes it, the
   hurtbox does not.

Process doc for the build: `PROCESS_weapons.md` beside this file (method, known errors, log, tried and dropped).

## Changed from the first draft (review 2026-12-02, Sonnet + Opus)

- Hand slots exist: wiring only (was "no hand slot").
- Step 2: capsule bake, `--only` clip list, new blend (not over clips.blend), roles file named.
- Draw check extended: it drew 3 clips, one frame each.
- Pod print fix first: the club's paid run would crash.
- Game decisions before the paid club.
- Weapon out of the hurtbox.
- sword_a's failed sides noted (D11); its 3D model recorded without a paid rerun (step 4).
- Not taken: "the old sprite is drawn beside the mesh sword" (Opus): it is hidden while the mesh draws; its mask still hits (D3).
