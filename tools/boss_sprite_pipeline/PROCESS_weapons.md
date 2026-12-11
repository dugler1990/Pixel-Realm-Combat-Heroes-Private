# One-hand weapons on the mesh barb: process

Plan: PLAN_weapons.md. Branch `feat/weapons`, worktree `C:\Users\Douglas\Pixel-Realm-weapons` (off feat/barb-clips).

## Method that works

A weapon in the game (since 2026-12-05, `docs/PLAN_mesh_pose_step4.md`) is two things:
- `Graphics\Meshes\weapons\<weapon>\`: one rigid shape in grip space (`pack.json` format rigid, `shape.npz`,
  `albedo.png`, `body.json`). No bones, no clips, no character: made once.
- `Graphics\Meshes\<body>\grips\<weapon>.json`: that body's grip (the socket = where the weapon sits in the
  hand, the closed fingers, the skeleton's stamp). Without it that body cannot hold the weapon.
Both come from a weapon outfit's `export` and `install` (below). A new clip needs nothing done to a weapon.

Blender: the Boss `.venv-bpy` (none in this worktree). From the worktree root:
```
$bpy = "C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss\tools\boss_sprite_pipeline\.venv-bpy\Scripts\python.exe"
$B = "C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss\generated"
# grip + closed hand by hand (~1 min with the sheet): handle = the bottom end of the drawing
& $bpy tools\boss_sprite_pipeline\explode2\weapon_grip.py "$B\pod_sync\20261115\out\trellis_sword\front_back_from_front.glb" "$B\bosses\barb\game_clips\clips.blend" "$B\bosses\barb\gear_test\barb_roles.json" "$B\bosses\barb\outfits\sword_a\grip" --length 0.45 --offset 0.12 --hand r --handle bottom --save-blend "$B\bosses\barb\game_clips\sword.blend"
# an existing weapon for another body, from that body's grip run (no shape export)
Code\sprite_venv\Scripts\python.exe -m tools.boss_sprite_pipeline.weapon_attach --grip <run>\grip Graphics\Meshes\<body> <weapon>
# look (GPU): six clips, and the slash frame by frame
Code\sprite_venv\Scripts\python.exe tools\boss_sprite_pipeline\_checks\draw_equipment.py <out.png> --pieces weapons/sword --px 64 --clips idle,move,run,attack,cast,jump
Code\sprite_venv\Scripts\python.exe tools\boss_sprite_pipeline\_checks\draw_equipment.py <out.png> --pieces weapons/sword --px 200 --strip attack
```
Grip code: `explode2/weapon_grip.py` (Blender steps: load, fit, close_hand, attach, sheet) + `explode2/grip_fit.py`
(the geometry, numpy only; tests/test_grip_fit.py). Fingers: the chain curls, every finger bone the same angle, until
a finger's skin would enter the handle or a finger past its first bone enters the palm (FIST_STEPS, FIST_MAX_BEND).
grip.json `measures`: each finger bone's and the palm's gap to the handle surface (negative = inside).
hand_grip.json: `{"hands": [{hand, fingers, bend_deg}], made_by}` (a list: two-handed later). The body's grip file
(`weapon_attach.write_grip`) is that plus the socket from the run's grip.json, the hand named by role.
Several grips on one sheet: `python tools\boss_sprite_pipeline\_checks\grip_sheet.py <out.png> <run>\grip ...`.
Check: `pytest tests\test_attachments.py tests\test_weapon_attach.py`; the grip file's `bend_deg`. Pictures:
`$B\bosses\barb\outfits\sword_a\grip\GRIP_CHECK.png` (with hand close-ups), `...\sword_a\draw\` (game draw: the
fingers there come from grip.json at draw time). One-off close-up test: `...\sword_a\grip\fist_test.py`.

Pipeline (step 4), a weapon outfit (kind weapon; outfit `pack`, `weapon`, `weapon_length`, `trellis_models`):
```
$env:OUTFIT_DATA_ROOT = "C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss"; $env:OUTFIT_BPY = $bpy
Code\sprite_venv\Scripts\python.exe -m tools.boss_sprite_pipeline.outfit barb <outfit>        # stops at each gate
Code\sprite_venv\Scripts\python.exe -m tools.boss_sprite_pipeline.outfit barb <outfit> --only grip --accept 1
```
grip (clips blend, closed hand, grip/weapon.blend + hand_grip.json + grip.json) -> export (packs/<weapon>/ = the rigid
shape, packs/grips/<weapon>.json = the holder's grip, packs/<weapon>.blend) -> install (Graphics/Meshes/weapons/<weapon>,
Graphics/Meshes/<clips_from>/grips/<weapon>.json, icon, item). Export 62 s (gladius, 2026-12-05). The item id and
icon keep the outfit's `pack` (`barb_weapons_<weapon>`); its `mesh_piece` is `weapons/<weapon>`.
A TRELLIS model already made: put it in `<run>/trellis/<model>_from_front.glb`; the step records it, no pod.
install re-renders the icon (byte noise only) and moves the outfit's entry to the end of outfit_items.json:
`git restore` both when nothing else changed.

Game (step 3): item `barb_weapons_sword` (`weapon_equip` {weapon, side r, mesh_piece}, no base) made by
`equip_install barb sword_a --items-only` (outfit `pack` barb_weapons, `weapon` sword); icon: `piece_icons.py
<game_clips> <abs out dir> sword` -> `Graphics\Standard_Items\outfits\barb_weapons_sword.png` (give an absolute out dir).
The mesh barb starts wearing it (PlayerSelectionDict barb_mesh). Worn: `player.weapon` = its weapon_data key, Q switch
off for mesh heroes, its piece out of his hurtbox (`PlayerMesh.held`). Look: from `Code`,
`.\sprite_venv\Scripts\python.exe test_suite.py --scenario sword_swing` (window; `--headless` for the check only).

### Armed takes: pod run and pick sheets (2026-12-06, `PLAN_armed_clips.md`)
1. Pod: `gpu_box/pod.py address "<RunPod line>"` -> ip, port (key `ppp`). HF token from the clipboard to
   `/workspace/hf/token` (PROCESS.md 7; check 37 bytes, whoami 200). Up: `kimodo/` tools to `/workspace/kimodo_tools`,
   `bash install_kimodo.sh` (4 min), then `python driver.py <cells>.json Kimodo-SOMA-RP-v1` (model load 109 s, then
   9-13 s a cell). One cell alone first. Start long runs with `setsid nohup ... &` and poll the log.
2. Pull `/workspace/runs` (BVH + npz) by `scp` on the direct line -> `Boss/generated/pod_sync/<date>_<name>/runs/`.
3. On the barb: all the takes' BVHs flat in one folder, then in the anim-suite worktree, `ANIM_DATA_ROOT=<Boss>`:
   `python -m tools.boss_sprite_pipeline.rigging.bake.kinref --character barb --pod "<line>" --snapshot <name> <bvh_dir> <out>`
   (see Known errors: its pod step). Local bake of 72 takes about 12 min -> `<out>/animated.blend`.
4. Bones per frame in the game pack's order: `.venv-bpy python -u _checks/take_skin.py -- <out>/animated.blend
   Graphics/Meshes/barb <skin.npz>` (1 min; prints the blend's rest against `skeleton.json`: must be 0.0).
5. Sheets with the game's renderer: `sprite_venv python _checks/take_sheets.py <repo> <skin.npz> kimodo/cells_armed.json
   <out dir> sheets` (`probe`: heading and root of each take against the game idle). The take's frames replace the
   loaded pack's `skin_mats` / `ranges` in memory; travel is taken out (root x, y held). Weapon yellow, hidden part
   pink; per take the share of the weapon's centre line inside his body capsules (sword arm not counted).
6. Moves between picked poses (pass 2): poses in `anim_library/poses/<style>/<pose>.json` (one frame of a take, the
   Muay Thai guard file's fields); cells with `start_pose` / `end_pose`; on the pod `bash r_armed_pass2.sh` (poses in
   `/workspace/kimodo_tools/poses/`): unpinned, `make_armed_pass2.py` -> `build_pose_pins.py` per cell, pinned.
   Then steps 2-5 (`take_sheets.py ... moves`).

### Clips added to the barb's pack, frames only (2026-12-06, `PLAN_armed_in_game.md` steps 2-3)
The mesh and the pack's first clips are not touched; new clips' frames are appended. From the repo, PowerShell:
```
$env:OUTFIT_DATA_ROOT = "C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss"
$bpy = "C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss\tools\boss_sprite_pipeline\.venv-bpy\Scripts\python.exe"
$g = "C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss\generated\bosses\barb\game_clips"
& $bpy tools\boss_sprite_pipeline\player_clips.py $g\clips_sword_1h.blend --character barb --more      # picks: character.json clips.more
& $bpy -u tools\boss_sprite_pipeline\bake_clip_frames.py -- $g\clips_sword_1h.blend Graphics\Meshes\barb $g\clips_sword_1h_frames.npz
& $bpy -u tools\boss_sprite_pipeline\bake_clip_frames.py -- $g\clips.blend Graphics\Meshes\barb $g\clips_frames.npz   # the proof: the pack's own blend
Code\sprite_venv\Scripts\python.exe -m tools.boss_sprite_pipeline.add_clip_frames Graphics\Meshes\barb $g\clips_sword_1h_frames.npz $g\clips_sword_1h.json --prove $g\clips_frames.npz
Code\sprite_venv\Scripts\python.exe -m tools.boss_sprite_pipeline.bake_body_capsules barb --mesh-root Graphics\Meshes
Code\sprite_venv\Scripts\python.exe -m tools.boss_sprite_pipeline.clip_sets barb      # sets, play fields, grip styles
```
`add_clip_frames` stops unless the proof bake equals the pack's stored six (bound 2e-07; got 0.0) and replaces a
clip of the same name, so a changed pick is the same five commands. `--dry-run` shows the frame numbers first.
A stride needs `cycle` [shortest, longest] in its `clips.more` entry, measured from the take's feet (Known errors).
Look: from `Code`, `.\sprite_venv\Scripts\python.exe test_suite.py --scenario armed_reel` (window, about 80 s).
Check: `_checks/weapon_inside.py <repo> sword` (the sword inside his body, per clip of the pack).

### Which clips he plays with a weapon: clip sets by style (2026-12-06, `PLAN_armed_in_game.md` step 4)
- His state asks for a role (idle, move, run, attack, cast, jump: `player_mesh.choose_clip`). The pack clip for a
  role: the set of his held weapon's style gives it, else the role's own clip (`PlayerMesh.clip_for`).
- Data, all in `outfits/barb/`: `character.json` `clips.sets` ({style: {role: pack clip}}), `clips.more[].play`
  ({speed, loop, stretch}: how the clip plays), and each weapon outfit's `style` (`sword_a.json`: `"sword_1h"`).
- `python -m tools.boss_sprite_pipeline.clip_sets barb [--dry-run]` writes them into the game's files: `sets` and
  the play fields in `Graphics/Meshes/barb/clips.json`, `style` in `grips/<weapon>.json`. Json only, seconds.
  Run it again after `add_clip_frames` (that rewrites the added clips' entries).
- A new weapon: `style` in its outfit file; its export writes it into the grip (`weapon_attach.write_grip`).
  No `style`: he moves as with empty hands (`greatsword_a`).
- A new style: its clips into the pack (the section above), a set under `clips.sets`, `clip_sets`.
- Look: from `Code`, `.\sprite_venv\Scripts\python.exe test_suite.py --scenario armed_play` (window, about 30 s).

## Known errors

| Symptom | Cause | Fix |
|---|---|---|
| "piece 'weapons/x' not loaded: <body> has no grip for it" | no `Graphics/Meshes/<body>/grips/x.json` | the outfit's export + install, or `weapon_attach --grip` |
| weapon_attach: "hand_grip.json has no hands list" | a grip run from before 2026-12-03 (sword_a's) | run the grip step again (the fingers then curl the new way: a look) |
| sword held by the blade tip, hilt forward | grip's handle = thinner end; a pommel makes the hilt end wider | `--handle bottom` (default): the end at the bottom of the drawing (user 2026-12-02) |
| GRIP_CHECK.png shows no body | `--save-blend` deleted the body before the sheet rendered | sheet renders first, then the body goes (user 2026-12-02) |
| sword passed through an open hand | no fist; grip point on the hand bone (inside the hand) | closed hand (D15): handle in the palm pocket, finger bones bent round it, applied at draw time |
| finger bones 17 / 19 stop at 120, 18 at 0 (fixed fist, any handle) | each bone alone bent until its own skin touched; 17's skin never reaches the pocket handle (about 131 deg away), so it stopped at the cap | the chain curls together until any finger skin touches (2026-12-03) |
| fingers curl only 6 deg | palm check on all finger skin: the first bone's knuckle skin folds under the palm surface | palm check only on the bones past the first |
| hand_gap.py: same gap, spread 0, every clip | action set without its slot (Blender 4.4+): rest pose measured | slot set (2026-12-03) |
| palm gap to the handle about -1 radius (sword_a) | the pocket puts the handle on the palm surface measured mid-hand; other palm skin sits higher | open: recorded in grip.json measures |
| sword pack 33,355 tris, not 3,500 | COLLAPSE decimate stops at the TRELLIS mesh's seams (759,200 tris, 534,845 verts) | open: first test runs at 33k |
| pod.py address: "no public IP / TCP 22" | ssh refused the key (stderr swallowed) | try the repo's `ppp` key; read ssh's own error first |
| TRELLIS setup "no CUDA torch", then the run waits forever | the pod's GPU: cuInit 999 with nvidia-smi fine (host fault) | new pod, documented image |
| a pod log line crashed the local driver (UnicodeEncodeError) | plain print to a cp1252 pipe | pod.py / outfit.py print UTF-8 (step 1) |
| the held weapon runs through his body in idle, run and jump; hard to find in the picture (user 2026-12-05) | measured 2026-12-05, 200 px, full plate, middle frame of each clip (idle: first): share of the weapon's centre line (past the hand, to the tip) inside his bare-body capsules, sword arm not counted: sword idle 38 %, run 88 %, jump 30 %, move / attack / cast 0 %; club_b 45 / 82 / 35 %, cast 28 %. Weapon pixels his body hides: idle facing up 93 % (sword), 97 % (club_b). The weapon is fixed in the hand, so it points where the clip turns the hand. Also: the sword's blade is 2-3 px wide at 200 px. Same before step 4 (old packs: same pictures) | open: the user's call |
| `rigging.bake.kinref --pod` dies at `tar: .: file changed as we read it` with part of the clips done (2026-12-06, 59 of 72) | it waits for `DONE` in the pod's run.log; line 2 is `load model from : ... DONE`, so it packs while the run is still going. Fixed in anim-suite c601c8f9 (2026-12-06, the move library's chat): the workaround is only for an older checkout | let the pod finish (`DONE <n> failed <m>` in `/workspace/kr/logs/run.log`), `tar` `/workspace/kr/out`, unpack into `<out>/results`, run the same command without `--pod` (its rebake path) |
| reading bone matrices from a baked blend takes over 25 min | every `frame_set` re-evaluates the 107k-vertex mesh | remove every object that is not the armature first (nothing is saved): 7,290 frames in about 1 min (`_checks/take_skin.py`) |
| a stick joint read from the npz is the wrong joint | the BVH lists 78 joints (`Root` first), `posed_joints` has 77 | drop `Root` from the BVH's names, or use `SOMASkeleton77().bone_order_names` on the pod |
| `player_clips.py` cuts a walk or run to 12 frames (2026-12-06, the armed takes) | its stride search takes the window that closes best, and a short window can close better than the real stride (its lower bound is 12) | give the entry `cycle`: the stride's length measured from the take's feet (a foot passing under the hips: walk_04 31-32 frames, run_03 18-22) |
| the frame dump `PRCH_SHOT_PATH` crashes a `--headless` test suite run (`glFinish` 1282) | headless has no GL window | use it on a windowed run |

## Log

- 2026-12-02: worktree off feat/barb-clips 533d8358.
- 2026-12-02: step 1: pipe check, plain print of a block / tick line: exit 1, UnicodeEncodeError; reconfigured: exit 0,
  line intact.
- 2026-12-02: grip, TRELLIS sword, defaults 0.45 / 0.12 / 0, thinner end: hand bone_16, scale 0.450, axis handle->tip
  (0, 0, -1) = wrong end (handle radius 0.014 vs 0.018). Mesh profile (20 slices up its height): pommel 0.057, grip
  0.039, crossguard 0.152 at 20-30 %, blade 0.06 -> 0.035 at the top.
- 2026-12-02: grip again, `--handle bottom`: axis (0, 0, +1), hilt in his right hand, pointing forward at rest, follows
  the raised arm (sheet, with body). 56 s.
- 2026-12-02: pack: 33,355 tris, 86,695 verts, 1024 albedo, 285 frames x 30 bones, skin error 0.0, 47 s; 1 capsule;
  bones / frames / ranges equal barb and gauntlet_r. draw_equipment: six clips at 64 px, slash strip at 64 and 200 px
  (4 facings x 32 frames): in his hand on every frame. No older picture to compare (the 2026-11-15 box-sword images
  were not kept); body alone: `sword_a\draw\body_strip.png`.
- 2026-12-02: user: the sword sits in an open hand, the hand must grip. Rig has finger chains (right 17-18-19, each
  bone thousands of verts; every clip keys them). Close-ups: palm faces the thigh, back of hand out; handle went
  front-to-back through the top of the hand. Test 1 (one-off): handle 0.033 in front of the finger base (palm surface
  measured on the thumb pad, 0.0266): 17 bent to 120 without touching. Hand measured: palm mid-hand 0.0124, thumb side
  0.0243, finger skin 0.0101. Test 2: handle in the pocket (on the palm, behind the folded first finger): fist round
  the hilt at rest, slash top, strike (FIST_TEST.png). User: go.
- 2026-12-02: built: weapon_grip.py closed hand (bends 120 / 0 / 120, grip point = test 2's), hand_grip.json ->
  pack grip.json; MeshBossPack.gripped (finger = hand x grip, every frame), gripped copies share the body's GPU buffers
  (own bone texture); PlayerMesh.set_pieces applies a worn piece's grip. Pack re-exported: 33,393 tris, skin error 0.0.
  Game draw at 400 px: fist round the hilt at idle and slash top. Tests: test_mesh_player, test_equipment,
  test_new_character 38 passed; test_outfit_pipeline + test_hero_mesh_hits 40 passed, 4 failed = the known ones
  (3 x paint_look, bind_match; PROCESS_barb_clips.md).

- 2026-12-02: step 3: equipment `weapon_equip` (weapon slot takes weapons only: D5; held_weapon / held_pieces), Player
  sets his weapon from the hand slot and keeps the piece out of _worn_cloud, Q switch off for mesh heroes, item + icon +
  start gear, scene sword_swing. Headless: PASS (held, hand closed, out of hurtbox, weapon sword, 8 swings, 107 attack
  frames). Tests: test_equipment (weapon fits test updated to D5, sword test added), test_inventory_nav,
  test_mesh_player 38 passed; hero mesh hits + abilities + armour hits + outfit + new character: 90 passed, 6 failed =
  the known ones (enemy dash, charge controller launch, 4 x test_outfit_pipeline; PROCESS_barb_clips.md).
- 2026-12-02: piece_icons with a relative out dir (PowerShell Set-Location): the icon did not land there; absolute path works.
- 2026-12-02: user: his hit should be his whole mask. Found: unarmed = his drawn mesh (Weapon.hit_shape ->
  Player.hit_shape); a weapon with a picture = that picture at fixed offsets; step 3's start sword had moved him from
  the first to the second. Now Player.swing_shape (worn cloud with the held weapon, same cache rule as hit_outline)
  for Weapon.hit_shape. sword_swing checks it: 107 attack frames, 99 with the blade past his body, 0 on the picture
  (first try counted blade-inside-outline frames as picture: 8, one per swing; check fixed). Tests touching Weapon /
  hit_shape / swing: 108 passed.
- 2026-12-02: step 4: weapon kind export / install built (export_outfit.export_weapon, WEAPON_TRIS 3500;
  install_outfit: weapons need no armour base; grip on clips_blend with --save-blend; rig_fit no longer read by the
  grip). sword_a: 2026-11-15 model put in trellis/, sides skipped (front_back), trellis recorded, grip = the approved
  one (grip point, bends, finger matrices equal), export + install 91 s. Installed pack byte-identical to the hand-made
  one (skin.npz, pack.json, body.json, grip.json); clips.json made_by changed; icon restored. First grip run: OSError
  writing GRIP_CHECK.png while the photo viewer had it open; second run fine. Tests: outfit pipeline + new character
  + equipment 41 passed, 4 known failures; two field-list tests updated (grip reads clips_blend, not rig_fit).
- 2026-12-02: step 5, club_a (pack barb_weapons, weapon club, length 0.4, front_back): concept prompt with "heavy ...
  iron studs" refused by OpenAI's safety system (400, illicit; no image); as "a wooden club prop for a ... video game,
  an inventory item icon, not a real weapon", no studs: 4 candidates PASS, user picked 1; back PASS (IoU 0.971);
  sides skipped. Pod 1: no public IP / TCP 22 (address failed); user redeploys. Weapon.py: a weapon with no picture
  folder uses Unarmed's (blank); hit_shape tries the swing shape first. Tests touching Weapon / hit_shape / swing +
  equipment: 121 passed; sword_swing PASS.
- 2026-12-03: pod 1 (RunPod line with -i ~/.ssh/id_ed25519): that key does not exist here; pod.py address showed it
  as "no public IP". Direct line + the repo's ppp key: logged in (RTX 4090, Ubuntu 24.04, Python 3.12, torch 2.8 cu128:
  not the documented image). TRELLIS setup: "no CUDA torch"; cuInit(0) = 999 (CUDA unknown) with nvidia-smi fine:
  host fault. trellis_outfit.sh then waits forever for the venv (no SETUP_FAILED). Pod to be replaced.
- 2026-12-03: batch (user: all 4 clubs, a few swords): weapon variants: outfit `weapon` = piece name, new
  `weapon_type` = weapon_data / PIECES row (equip_install). club_b/c/d = club_a's candidates 2-4 as images.front;
  sword_falchion / gladius / scimitar / cleaver, concept_count 1, length 0.45, weapon_type sword. 4 concepts PASS,
  7 backs PASS (sword backs mirrored right), all accepted; all 8 ready for trellis. Batch sheet:
  `<data>/generated/bosses/barb/outfits/WEAPONS_BATCH_1.png`. Tests: outfit + new character + equipment 49 passed,
  4 known failures.
- 2026-12-03: batch 2: longsword_a/b (sword, 0.55), greatsword_a/b (greatsword, 0.7), warclub_a (warclub, 0.65),
  spear_a/b (spear, 1.0, grip_offset 0.35). 5 concepts + 5 backs done (longsword_a back FAIL IoU 0.936, thin blade, fine
  by eye: accepted). spear_a back, spear_b concept: OpenAI 429 "credit_balance_exhausted". greatsword / warclub / spear
  have no PIECES / weapon_data rows yet (install will stop there).
- 2026-12-03: hand gap (one-off scratch: base.glb + view/v1 clip glbs; palms 40 % along the hand bones; gap / height).
  _checks/hand_gap.py gives 0.543 with spread 0 for every clip: it sets the action without its slot (Blender 4.4+), so
  it measures the rest pose. With the slot: block_2h x3 median 0.48-0.50 (min 0.37); greatsword_overhead_v1_02 0.52
  (min 0.24); greatsword_sweep_v1_02 0.52 (min 0.42); spear_thrust x3 0.49-0.56 (min 0.41); spear_sweep x3 0.49
  (min 0.13-0.44); w_spear_throw_00 0.55 (17/60 frames under 0.15); sword_slash_v1_00 (one-handed) 0.52. No two-handed
  or spear clip brings the hands together on the barb: the off hand needs IK in every one.

- 2026-12-03: grip quality pass (user go): weapon_grip.py split into steps, geometry in grip_fit.py (4 tests), finger
  chain curls together, measures in grip.json, hand_grip.json as a hands list (mesh_boss.gripped loops hands; installed
  sword grip.json rewrapped, same numbers; sword_swing PASS), _checks/grip_sheet.py, hand_gap.py slot fix. sword_a
  (scratch, same model / settings): curl 58 deg each, gaps 17 +2.1r, 18 +0.6r, 19 +0.1r, palm -1.0r (r 0.0067);
  close-ups: fingers wrap the hilt, tips over it (old: fixed fist 120/0/120). 115 s per grip with the sheet.
- 2026-12-03: 12 grips run (new curl 50-59 deg, tip on the handle each; 22-28 s each); sheet
  `<data>/generated/bosses/barb/outfits/WEAPONS_GRIPS_2.png`; user: install them. Accepted, export + install 26-71 s each:
  packs 18,629-47,376 tris (not 3,500, decimation open), 39 MB in Graphics/Meshes/barb_weapons; items barb_weapons_<weapon>.
  weapon_data club (sword attack, cooldown 350, D10), greatsword / warclub (sword's numbers, user: for testing); PIECES
  greatsword / warclub (right hand until the two-handed plan). Floor items: Graphics/Standard_Items/floor_items.json
  (level number -> item ids; Level4._lay_floor_items: 6 a row, 90 px apart, 100 px right of the spawn, rows centred on it;
  first try, two tiles below, was off screen: user saw nothing); level 15
  lists the 11 armour pieces and 13 weapons. Level 15's files are git-ignored: hard-linked from Pixel-Realm-leo-level
  (docs/WORKTREES.md). Check: all 24 ids resolve (scratch, fake level); test suite headless on level 15 (sword_swing
  PASS, no floor-item warning). Tests: 87 passed, 8 failed = 4 known + 4 a01_plate outfit files from main (no concept).
- 2026-12-03: ground items: ItemVisual draws pictures at their own size; the 256 px outfit icons lay 256 px wide (screenshot).
  Now a picture over a tile shrinks to half a tile (75 px); the hand-made item pictures (all under 150 px) unchanged.
  Screenshot, test suite window on level 15: 24 items right of the hero, armour rows then weapons.
- 2026-12-03: two-handed paused (`PLAN_two_handed.md` marked). Order now set by `docs/ARCHITECTURE_mesh_pose.md`:
  one pose per tick first (step 2), weapons as rigid attachments at a hand socket (step 4: a weapon made once,
  the grip per character), two-handed by run-time left-arm IK (step 5).
- 2026-12-04: mesh pose step 2 done (`docs/PLAN_mesh_pose_step2.md`). `MeshBossPack.gripped` is gone: the worn
  weapon's grip.json closes his fingers in his one pose (`Code/mesh_pose.py hero_pose`: finger = hand x grip,
  the frame drawn only), read by the draw and the hit shapes. Against the old copies, 13 weapons x 285 frames:
  0.00e+00. A weapon pack is worn only with the body's stamp in its pack.json (`stamp_packs.py barb`;
  `export_outfit.py` writes it for new packs).
- 2026-12-05: mesh pose step 4 (`docs/PLAN_mesh_pose_step4.md`): weapons are rigid attachments. The 13 packs in
  `Graphics/Meshes/barb_weapons` (skinned to bone_16, each with his 285 frames) converted by
  `weapon_attach.py` to `Graphics/Meshes/weapons/<weapon>` + `Graphics/Meshes/barb/grips/<weapon>.json`, checked
  on every frame (vertices 1.19e-07), then deleted; the 13 items point at `weapons/<weapon>`. Export / install
  write the new files: gladius run again = the converted files, 0.0. The installed sword keeps its old fixed
  fist (120 / 0 / 120): its fingers came from the pack, not from a new grip run.
- 2026-12-05: weapon inside his body measured (Known errors). Clips in game: only attack has a weapon in its prompt. Blade to forearm 99-129 deg in idle / move / run / jump / attack (a fist hold): no grip fault found. Plan for armed clips: PLAN_armed_clips.md, key poses first (carry, guard: his picks), then moves pinned between them, the move library's way; cells `kimodo/cells_armed.json` (pass 1: 16 cells, 72 takes), `cells_armed_moves.json` (pass 2: 12 cells, 38 takes), for his check; pod not started.
- 2026-12-06 armed pass 1 on the pod (A40 46 GB, 300 GB disk, fresh; his go). `cells_armed.json`: 16 cells, 72 takes,
  0 failed, 2 min; the move library's session C run as written after it (`r_session_c.sh`: 11 cells 49 takes, pins
  built, 9 pinned cells 45 takes, 0 failed). All 166 takes (BVH + npz, logs, `c_cons`, `cells_session_c2.json`) ->
  `Boss/generated/pod_sync/20261206_armed_and_session_c/runs/`. Kinref kin on the pod: armed 72 / 0 failed ->
  `pod_sync/20261206_kinref_armed/` (baked, snapshot `armed_pass1` on barb; pose check FAIL 14 of 72: walk, run and
  two-hand takes, worst LeftShoulder / RightShoulder / RightFoot 40-46 deg; 0 of the 30 idles and guards); session C
  94 / 0 failed -> `pod_sync/20261206_kinref_session_c/results/` (not baked: the move library's). Pod up about 35 min.
  Same rig: the blend's rest and armature world against `skeleton.json` 0.0; takes start facing as the game idle
  (hip line 0.2-2.2 deg off).
  Sheets -> `Boss/generated/bosses/anim_library/poses/_candidates/sword/` (PICK_1_carry, PICK_2_guard,
  PICK_3_twohand, LOOK_walk, LOOK_run, LOOK_twohand_moves, `inside_body.txt`).
  Weapon inside his body, mean over each take: sword 0 % on all 60 one-handed takes (idles, guards, walks, runs; worst
  frame 0 %); today's idle by the same measure 23 %. Greatsword (right hand only): idles 0-32 %, `twohand_run_02` 31 %.
  The wording did not set the pose: on the stick at frame 59, takes 0-2, all three carry idles and all three guards
  are one wide stance (feet 0.46-0.78 of his height apart; `stand_neutral` 0.21-0.24) with the sword hand out to the
  side (0.27-0.51 of his height from the hips) and above them (+0.00 to +0.20; `stand_neutral` -0.10). No relaxed
  carry among them.
- 2026-12-06 his picks: carry = the row `armed_idle_low`, guard = the row `armed_guard_point`. The five takes of a row
  are 2.3-3.6 deg apart at frame 59 (mean over joints, hips left out), so the take nearest the other four, frame 59:
  `armed_idle_low_01`, `armed_guard_point_02` -> `Boss/generated/bosses/anim_library/poses/sword_1h/carry.json`,
  `guard.json` (the Muay Thai guard file's fields). Carry against guard: mean 2.6 deg, most LeftArm 24, LeftHand 19,
  RightArm 17: nearly one pose. Carry against `stand_neutral_00`: mean 8.8, RightArm 74, RightLeg 65.
  Pass 2 tools written: `kimodo/build_pose_pins.py` (a pose on the first frame, another on the last, or one end
  free), `make_armed_pass2.py`, `r_armed_pass2.sh`. Checked here without Kimodo, the placing only: the carry placed
  on its own take and frame 7e-09 m off; on a walk's last frame rigid (4e-07 m), height kept.
- 2026-12-06 armed pass 2, same pod (his go; the two as one stance: `armed_guard_up` / `_down` dropped; `neutral/stand`
  = `stand_neutral_01` frame 59 by the same rule, takes 2.2-2.8 deg apart). `r_armed_pass2.sh`: 10 cells unpinned (32
  takes, 1 min), 10 pin files, 10 cells pinned (32 takes, 1 min), 0 failed -> `pod_sync/20261206_armed_pass2/runs/`
  (`armed_cons/`, `cells_armed_moves_pin.json`, `pass2.log`). Kinref kin 64 / 0 failed -> `pod_sync/20261206_kinref_armed_pass2/`
  (baked, snapshot `armed_pass2`; pose check FAIL 7 of 64: cast 2, jump 3, hit_pin 2; local bake 64 takes about 50 min).
  Ends against the picked pose, stick, median of the takes, mean over joints (worst joint), unpinned -> pinned:
  jump 6.7 (116) -> 0.0; step_fwd 8.7 (130) -> 0.0; step_back 2.4 (25) -> 0.0; step_left 6.2 (84) -> 0.0; step_right
  6.0 (82) -> 0.0; backstep 2.7 (23) -> 0.0; draw start 6.6 (86) / end 3.0 (29) -> 0.0 / 0.0; sheathe 7.5 / 8.5 -> 0.0;
  cast 8.9 (85) -> 0.0; hit end 5.6 (90) -> 0.0 (start free). A different pose on each end works (draw, sheathe).
  Motion kept: peak deg / frame unpinned / pinned 77-197 / 85-206 (draw 15 / 98: the unpinned draw barely moves);
  travel within 0.1 m of the unpinned take on every cell.
  Sword inside his body, pinned takes on the barb, mean over the take (worst frame): 15 steps 0 % (0); jump 0-1 (0-15);
  draw 0-6 (10-65); sheathe 0-1 (10-12); cast 0-10 (0-75); hit 0 (0). Draw and sheathe start / end on the plain stand,
  where the fist holds the sword as in today's idle.
  Sheets -> `anim_library/poses/_candidates/sword/` MOVES_steps.png, MOVES_others.png, `inside_body_moves.txt`
  (`take_sheets.py ... moves`). Not snapped (`pose_snap.py`): pinned ends are already 0.0.
- 2026-12-06 his eye on the pass 2 strips (pinned takes, numbered 1-3 within a move; jump 1-5):
  picks to try: step_fwd 3, step_back 3 (or 1), step_left 3, step_right 3, backstep 3, jump 4 (2 "pretty cool", 3 reads
  as a parry: kept), cast 1 or 3 (2 bad), hit 2. Steps "not great", "hard to tell" from strips: to be tested moving.
  step_fwd: the front foot goes first from a stance that is already wide, so he gets too wide; wants the back foot
  first, or a tiny front step then the back foot. draw: reads as another idle. sheathe: he does nothing. Both failed.
  Measured after (stick, pinned takes; feet apart as a share of his height, start 0.57 on all): 13 of the 15 step takes
  move the foot on the travel side first and reach 0.83-0.98 at their widest (step_fwd 1, 2: 0.83, 0.84; step_back
  0.96-0.98; step_right 0.89-0.97; backstep 0.95-0.97; step_left 1, 2: 0.85). The two that move the other foot first stay
  narrow: step_fwd 3 (0.61), step_left 3 (0.64): the two he liked. Open: steps again with the trailing foot first in
  the wording (next pod sitting); draw / sheathe need the sword to leave the hand in game (not built).
- 2026-12-06 plan for the picks in the game written for his check: `PLAN_armed_in_game.md` (decisions G1-G11).
  Measured for it: kinref frames keep every bone on its rest place under its parent (8.0e-07 / 1.9e-07 of his
  height, pass 1 / 2; bound 1e-05; today's pack 7.8e-07). Picked jump, stick: hips lowest f24, feet off the ground
  f31-f47, top f39 (0.44 m). Picked cast: left hand over 0.5 m/s f2-f53, highest f24. Nothing built.
- 2026-12-06 the plan reviewed by four agents (2 Sonnet, 2 Opus high; findings in the chat, to be folded into the
  final plan with his decisions). Overlap read from the move library's chat ("Structured animation library for
  character combat", branches docs/move-library dd25b978, feat/anim-suite ff4c167f): it ran session C itself today
  (`pod_sync/20261206_move_session_c`, snapshot `kinref_session_c`: my copy `20261206_armed_and_session_c` c_* and
  `20261206_kinref_session_c` is a duplicate) and session D (41 Muay Thai guard moves incl. steps, 246 takes,
  snapshot `kinref_session_d`); built a review page on the anim web (8768 `/review`: a move's takes side by side,
  stick over barb, keys to pick, `P` = this frame as a pose); asks him to pick a `stand` pose (mine by rule:
  `poses/neutral/stand.json`). Its phase 4 (game: current pose, crossfade, the pack's `clips.json` read per style /
  family, chains, input window) is not started and overlaps PLAN_armed_in_game.md and mesh pose step 6. Open, his
  call: who builds the game side.
- 2026-12-06 `PLAN_armed_in_game.md` steps 1-3 built (his go: "piece 1"). Commits f43e4172 (pieces' proof by clip
  name: `stamp_packs barb --dry-run` 13 proven, as before), then the clips and the reel.
  Clips (`character.json` `clips.more`, pack names `sword_1h_*`): idle `armed_idle_low_01` f33-95 (63 frames); move
  `armed_walk_low_04` one stride f31-61 (31 frames, loop_err 0.0179, travel 0.0335 a frame; today's move 0.021 /
  0.0365), starts on its frame 20 (nearest the idle's first, 0.0535 against 0.0793); run `armed_run_low_03` f25-43
  (19 frames, 0.0278, 0.0616 a frame: half of today's run, 0.129), starts on 18; jump `armed_jump_pin_03` whole
  (75) with its timed parts; cast `armed_cast_pin_02` f2-53 (52); hit `armed_hit_pin_01` (75); steps and backstep
  take 3 each (60). 615 frames.
  Pack: 285 -> 900 frames, 6 -> 17 clips. Proof bake of the pack's own `clips.blend` against the stored six: 0.0.
  After: `rest_pos`, `rest_nrm`, `uv`, `indices`, `joints`, `weights`, box, pivot, fps array-equal the pack before;
  frames 0-284 and the six ranges equal. `body.json` rebaked (28 capsules).
  Sword inside his body per clip of the pack, mean over the clip (worst frame), every 2nd frame: all 11 `sword_1h_*`
  0.0 % (0.0); today's idle 23.4 (37.5), run 40.6 (87.5), attack 26.7 (92.5), jump 16.1 (92.5), cast 0.4 (5.0),
  move 0.0.
  Tests: 10 files on the pack, pose, hits and attachments 164 pass (two changed: `test_mesh_player.py` lists the six
  as present in frames 0-284; `test_mesh_pose.py` compares the old per-pack maths on the frames the pieces store).
  Whole `tests` folder: 71 failed, 7 errors, 1623 passed. In the 11 files on the hero, pack, outfits and co-op the
  failing set is the same 24 on f43e4172 and after (run both ways). The other failing files (rigging locks 25,
  terrain, SAM, painted map, entity, library rules) were not compared.
  Reel: scene `armed_reel` (EXTRA), headless PASS (17 clips shown to their last frame, 0 frames outside their clip,
  33 parts); window run PASS, one frame captured and looked at (figure 3x, clip name and frame on screen).
  Not done from the plan's step 1: `export_outfit.py` still asks for every clip of the body for a new piece (the
  blend holds six, so six are exported; read, not run). Waits on his look at the reel.

- 2026-12-06 `PLAN_armed_in_game.md` step 4 built (his go: "do 2"). The game plays the sword set: `PlayerMesh`
  keeps role and pack clip apart (`clip_for`, `style`, `timing_of`; stride, timing, speed, loop, stretch read from
  the pack clip's `clips.json` entry); `grips.read` returns `style`; new `clip_sets.py`; outfit field `style`.
  Set `sword_1h`: idle, move, run, jump, cast -> `sword_1h_*`; attack stays `attack`. 12 grips `sword_1h`,
  `greatsword_a` none; `barb_armour` has no grips and no sets: today's six.
  - Strides at game size (figure 56 px, his speed 5 px / tick, 30 ticks / s; walk at half speed): walk 70.1 px a
    stride, 1.07 strides / s (today's 79.0, 0.95); run 79.1 px a stride, 1.90 strides / s (today's 148.2, 1.01).
  - `tests/test_mesh_player.py`: 7 new (set with the sword, greatsword, empty hands, `barb_armour`, a pack with no
    sets, a set without a role, frames inside the chosen clip over 200 ticks a state, idle at half speed, walk on
    its own stride, cast over the attack's 500 ms, the leap's parts from the armed jump); file 27 pass.
  - Test suite: new EXTRA scene `armed_play` PASS headless and windowed (one frame captured and looked at: plate,
    sword, `sword_1h_idle`; no error or traceback line in the window run's log). Full headless run as the baseline
    recorded in `docs/PLAN_mesh_pose_step4.md` (`knockback_mass`, `plate_stops` FAIL, known; `sword_swing`,
    `mesh_wounds`, `arrows_stop`, `plate_shove`, `haste` PASS; 10 probes). `armed_reel` PASS.
  - Whole `tests` folder: 73 failed, 7 errors, 1628 passed (before, at 97719d7c: 71 / 7 / 1623). Failing ids
    compared by name: the 78 before all still fail; 2 more, both the map pipeline's 4 s wait ("the command never
    finished", `test_review_web.py::test_blend_colour_step_seam_pass_and_use`,
    `test_studio.py::test_grid_route_writes_a_plan_and_does_not_snap_or_prepare`) in a run that took 22 min on a
    busy machine (9 min before); the two pass when run alone.
  - Seen, not changed: every switch of clip is a jump of pose (no blend yet); the swing starts from today's
    upright attack out of the wide guard.
- 2026-12-06 main (fc5688ca, swimming) merged into feat/weapons, cd0806c8 (his go: "resolve"), then feat/weapons
  into main. 8 conflict spots in 4 files. `player_mesh.py`: swim states join the role / pack clip split; the
  rules go by what the role plays as (`clip_in`: a pack without swim clips treads as it idles), the frames by
  `clip_for`; swimming with a weapon plays main's clips (no set names a swim role). `Player.py`: swimming's
  dive / climb out and stamina, with the broken leg's speed factor and the bleed. `snow_sink`: against stone
  (main), bottom within 2 px (this branch). Seen, not decided by anyone: a broken leg's speed factor now also
  slows swimming (it multiplies every `move`).
  - Checked on the merged code: 4 hero files + `test_swimming`, `test_stamina`, `test_water_hole` 91 pass; one
    windowed run, 10 scenes PASS (`run_stamina`, `water_wade`, `water_swim`, `water_edges`, `water_dive`,
    `water_floe`, `snow_sink`, `armed_play`, `sword_swing`, `mesh_wounds`), no traceback in its log; whole
    `tests` folder 71 failed, 7 errors, 1651 passed: the same 78 ids as before the merge, none new.

## Tried and dropped

- Club concept prompt "A heavy wooden club ... with iron studs" (2026-12-02): refused by OpenAI's safety system
  (illicit). The prop wording passed.
- Handle = the thinner end (weapon_grip.py, 2026-11-14): worked on a box sword; picked the tip on the TRELLIS sword.
- Grip point at the palm, 40 % along the hand bone, blade forward + `--turn` (2026-11-14): the handle ran through an
  open hand. Replaced by the closed hand (D15).
- Each finger bone bent alone until its own skin touched the handle (D15 first build, 2026-12-02): 120 / 0 / 120 for
  swords, 120 / 0 / 0 for clubs, the look came from the cap. Replaced by the chain curling together (2026-12-03).
- Palm check on every finger bone's skin (2026-12-03): stopped the curl at 6 deg (knuckle skin). Only the outer bones.
- Handle in front of the finger base by the palm surface measured as a maximum (test 1, 2026-12-02): that was the
  thumb pad; the first finger could not reach the handle.
