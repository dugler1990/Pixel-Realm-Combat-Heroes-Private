# Mesh wounds

Branch `feat/mesh-wounds`, worktree `C:\Users\Douglas\Pixel-Realm-mesh-wounds`, from `main` at `745fbda1`. Not pushed.

## Method

Player only, and only when `mesh_skin` is set. Four limbs, `ok` or `broken`. Rules in `Code/wounds.py` (no pygame, no numpy). Pose in `Code/wound_pose.py`. `pack.skin_mats` is never written.

Limb map, labels as written (not swapped). `_r` = +x was a guess. Facing the camera (heading 90), F9 hangs the arm on the viewer's right. `Graphics/Meshes/barb/regions.json` calls +X his left, so that arm is his left. No mesh weapon is parented to a hand, so the weapon side was not visible. Labels stay, so capsule 8 stays `arm_r`.

```
arm_r  7 8 9 10 11 12     weapon arm (can_swing)
arm_l  14 15 16 17 18 19
leg_r  20 21 22 23
leg_l  24 25 26 27
```

Bones 0-6 and 13 are torso, head, shoulders. 28 and 29 are never touched.

`LIMB_HP` 40. Bleed hp/s: arms 1, legs 2, for 20000 ms, overlap of `[last_ms, now_ms]` with the bleed window only. Speed: 1.0 / 0.6 / 0.35 for 0 / 1 / 2 broken legs. A hit on an already broken limb does nothing to that limb.

Hooks, adapted to `main` (see Known errors):

- `BasePlayer.receive_interaction` calls `Entity.receive_interaction` (that calls `take_damage`). Contact is `ctx.contact` when set, else the centre of `source.rect` clipped to `hitbox`. Environment, temperature, and stamina do not wound. A mesh player whose health fell calls `pick_limb` and `wounds.hit`. Log: `wound_hit limb=%s broke=%s limb_hp=%.1f source=%s contact=%s`.
- Move: `speed_of(self) * wounds.speed_factor()`. `speed_multiplier` is unused.
- Bleed in `Player.update`, subtracted from `health`, not through `take_damage`. At `health <= 0`, `die()`.
- `HeldWeaponAbility.try_start` returns False before any assignment when `not can_swing()`. Magic is a different class and still starts.
- Feet stay `Support.mesh_feet_world`. `YsortCameraGroup` was not edited.
- No respawn. Heal is the debug key only. `update_derived_attributes` refills health while the attack-selection menu is open; that is not a heal of limbs.

Debug, only when `PRCH_WOUND_DEBUG=1` and `mesh_skin` is set, on key-down (`input_manager.is_key_just_pressed`):

- F9 `arm_r`, F10 `arm_l`, F11 `leg_r`, F12 `leg_l` (`hit(limb, LIMB_HP, now)`)
- F13 `heal_all`

F6, F7, F8 are benchmark toggles in `Level4_tmxdev.run` when that runtime is on. F5 is a full reload.

Rig, cached by `pack.name`. Pivot = rest capsule `a` of the chain root. A piece pack that has no capsule for that bone uses the barb pack's (same model space). Parent = bone in 0..27 outside every chain whose posed pivot stays nearest, mean over all frames. `P = T(pivot) @ R @ T(-pivot)`. Arms: R turns `tip - pivot` onto `(0, 0, -1)`, tip = capsule `b` of `chain[2]` (the hand). Legs: R is identity. Broken bones are replaced by `mats[parent] @ P`.

Parents logged for `barb` (and the plate pieces that share those mats): arm_r 6, arm_l 13, leg_r 0, leg_l 0. Exception: `barb_fullplate/shoulder_l` picks arm_r parent 3. That pack's mats differ. Not retuned.

Draw: empty `broken` uses the old path. Otherwise body and each piece get `bone_override=patched_mats(...)`. GPU: one scratch `GL_RGBA32F` texture per bone count, height 1, `u_frame` 0, layout `transpose(0, 2, 1)` then reshape `(1, bones*4, 4)`. The shared atlas is not bound. Scissor depth clear still uses the real frame. CPU `draw_mesh_boss` ignores the kwarg.

Tests: `pytest tests/test_wounds.py tests/test_wound_pose.py tests/test_mesh_player.py -q` → 29 passed, 1.51 s. Hang asserts attack frames 0 and 23 only (see Known errors). Piece assert is `barb_fullplate/gauntlet_l` (bones 8, 9, the `arm_r` chain). `gauntlet_r` is bones 15, 16.

Check, 2026-11-21, GPU, NVIDIA GeForce GTX 1050. Not a Level4 session: a pygame window on the game's `create_backend` and `PlayerMesh.draw`, full plate (chest, both gauntlets, both shoulders, both boots, both pants, belt), then the real `BasePlayer._wound_debug_keys` and `HeldWeaponAbility.try_start` / `HeldMagicAbility.try_start`.

Pressed, via those methods, and saw:

- F9: `arm_r` broken, `can_swing` False, speed 1.0. Front view: the viewer's-right arm hangs, gauntlet with it, other arm stays in the idle pose. Side view of `arm_l`: that arm hangs, gauntlet at the bottom of the arm. Pauldrons stay on the shoulders. No piece left the body.
- F11: speed 0.6. F12: speed 0.35.
- F13: no broken limbs, speed 1.0, `can_swing` True.
- Weapon `try_start` with `arm_r` broken: False, `attacking` stayed False, `create_attack` was not called.
- Magic `try_start` with `arm_r` broken: True, the spell was created.
- Walk clip, both legs broken: legs stay straight, boots stay on. A locked leg rides the hip bone, so the foot can leave the ground line. Expected. Not fixed.
- Shots: `%TEMP%\mesh_wounds_shots\` (`healthy.png`, `broken.png`, `front_arm_r.png`, `front_arm_l.png`, `side_arm_r.png`, `side_arm_l.png`, `front_leg_r.png`, `front_legs.png`, `side_legs.png`, `front_all.png`). Not in the repo.

Perf, same scene, height 280, walking (`distance_moved` 5), 20 warmup frames dropped, then 30.00 s:

- healthy: 11844 frames, 2.533 ms/frame
- all four broken: 8123 frames, 3.693 ms/frame
- broken costs 1.160 ms/frame more. Over 1 ms. Not optimised.

Bleed vs the bar: mesh barb `vitality` is 20 (`Graphics/PlayerSelectionDict.json`). `health_recovery` adds `0.05 * vitality` = 1.0 hp every update. A leg bleeds 2 hp/s. The bar will not fall. Bleed still subtracts. Not changed (`health_recovery` is outside this plan).

## Known errors

`main` did not match four plan facts. Continued with the adaptations above, not the plan's `get_damage` / feet-move / missing-contact story.

- No `Player.get_damage`. Damage is `Entity.take_damage` from `Entity.receive_interaction`.
- Move is `speed_of(self)`, not `stats["speed"]`.
- `mesh_feet_world` already in `Code/Support.py`. Moving it would edit `Support.py`, which this plan does not allow.
- `InteractionContext.contact` already exists.
- Attack frame 46 (end of the chop): hung hand is 0.079 from the pivot in xy (shoulder leans). Frames 0 and 23 are 0.028 and 0.021. Test covers those two. Lean not fixed.
- Broken draw is 1.160 ms/frame slower than healthy on the GTX 1050 scene above. Not optimised.
- Health regen hides the bleed on the mesh barb (1.0 hp/frame vs 1-2 hp/s). Not changed.
- `shoulder_l` parent for `arm_r` is bone 3, not 6. Not retuned.
- No enemy-hit log from a live fight. `wound_hit` is wired; the check did not spawn an enemy.

## Log

- 2026-11-21: worktree from `main` `745fbda1`. Facts checked. Adaptations chosen: override `receive_interaction`, multiply `speed_of`, keep `Support.mesh_feet_world`, `ctx.contact` else rect centre. Debug keys F9-F13.
- 2026-11-21: `pytest` 29 passed (wounds, wound pose, mesh player).
- 2026-11-21: GPU check and 30 s timings. Numbers in Method.
- 2026-11-21: suite scene `mesh_wounds`. Headless `--scenario mesh_wounds`: PASS. arm (False, 1.0), one leg 0.6, two legs 0.35, pose (`arm_r`, `leg_r`, `leg_l`), health lost 11.4.

## Tried and dropped

- Putting `mesh_feet_world` in `player_mesh.py`. It already lives in `Support.py`, and `YsortCameraGroup` already calls it.
- F6-F8 as the debug keys. Taken by the benchmark runtime. F9-F13 instead.
- `gauntlet_r` as the `arm_r` piece test. Its capsules are bones 15 and 16 (`arm_l`). Test loads `gauntlet_l`.
- Asserting the hang on attack frame 46. Shoulder lean, dxy 0.079. Frames 0 and 23 only.
- Swapping the `_r` / `_l` labels after the front-view shot. The hanging arm is his left per `regions.json`, but the plan's test expects capsule 8 to be `arm_r`, and no mesh weapon showed a hand. Labels left as written.
