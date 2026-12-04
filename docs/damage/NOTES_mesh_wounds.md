# Mesh wounds

On `feat/weapons` since 2026-12-04 (mesh pose step 3, `docs/PLAN_mesh_pose_step3.md`). Rules and their tests come
from `feat/mesh-wounds` (c4a23034, 2026-11-21); its pose patch (`wound_pose.py`, `bone_override`) was not taken.

## Method

Mesh hero only. Four limbs by role (`Code/roles.py`: `arm_r` is his right arm), `ok` or `broken`.

- Rules: `Code/wounds.py` (no pygame, no numpy, no bone numbers). `LIMB_HP` 40. Bleed 1 hp/s arms, 2 hp/s legs,
  for 20,000 ms, only the overlap of the tick with the bleed window. Speed x1.0 / 0.6 / 0.35 for 0 / 1 / 2 broken
  legs. A hit on a broken limb does nothing more to it. No heal but the debug key; no respawn rule.
- Which limb: `BasePlayer.receive_interaction`, after the damage is taken. The body part the armour finds for
  the hit's pixel (`body_regions.hit_layers`) -> `wounds.limb_of_region`: upper arm, forearm, hand = that side's
  arm; thigh, shin, foot = that side's leg; head, neck, chest, back, waist wound none. No pixel on the hit: the
  middle of the source rect's overlap with his hitbox. Never from the ground, temperature, stamina or the bleed.
  Log: `wound_hit region=.. side=.. limb=.. broke=.. limb_hp=..` (combat debug log).
- Weapon arm: `BasePlayer.weapon_arm()` = the arm whose hand carries the held weapon in his grip file (`Graphics/Meshes/<body>/grips/`)
  (`PlayerMesh.weapon_arm`, `roles.hand_limb`); bare hands `wounds.BARE_ARM` (`arm_r`).
  `HeldWeaponAbility.try_start` returns False when it is broken; magic still starts.
- Move: `speed_of(self) * wounds.speed_factor()` in `BasePlayer.update`.
- Bleed: `BasePlayer._bleed`, whole health points through `interaction_resolver.apply` (`source_kind="bleed"`,
  team `environment`, like venom), so health goes down only in `Entity.take_damage`
  (`tests/damage/test_one_path_guard.py`).
- Look: `PlayerMesh.update` reads `player.wounds.broken` into `self.broken`; `PlayerMesh.pose()` passes it to
  `mesh_pose.hero_pose(..., broken=)`. Arm: rigid in its rest shape, turned about the shoulder so shoulder ->
  wrist points at the floor (model -Z). Leg: rigid in its rest shape under the hip (locked). Then the grip's
  closed fingers. Body, worn pieces, weapon, hit shapes, capsules and prints all read that pose.
- Roles: `Graphics/Meshes/barb/roles.json`, made by
  `python -m tools.boss_sprite_pipeline.export_roles Graphics/Meshes/barb --character barb` (needs
  `OUTFIT_DATA_ROOT`, the Boss folder, for the character's roles file). A limb is its first bone and every bone
  under it in `skeleton.json`.
- Debug, `PRCH_WOUND_DEBUG=1`, mesh hero, key-down: F9 `arm_r`, F10 `arm_l`, F11 `leg_r`, F12 `leg_l`, F13 heal
  all. (F6-F8 are benchmark toggles in Level4, F5 a full reload.)
- Pictures: `Code\sprite_venv\Scripts\python.exe tools\boss_sprite_pipeline\_checks\draw_equipment.py <out.png>
  --pieces weapons/sword --px 200 --clips idle,move,attack --broken arm_r,leg_l`.
- Tests: `pytest tests/test_roles.py tests/test_wounds.py tests/test_wound_pose.py tests/test_wound_hits.py`
  (28 pass, 12 s). Scene: from `Code`, `python test_suite.py --scenario mesh_wounds` (in the full run).

## Known errors

- Health regen hides the bleed: mesh barb `vitality` 20, `health_recovery` adds 1.0 hp every update; a leg
  bleeds 2 hp/s. The bar does not fall. Not changed (user 2026-12-04: a game rule for later). The scene turns
  regen off.
- A locked leg rides the hip: the foot can leave the ground and he slides without stepping. No limp yet.
- The sword sticks out level from the hanging hand (the grip holds it across the forearm), and from the front
  it crosses his thighs. The hanging arms sit close against his hips. As planned (rigid from the shoulder);
  for the user's look.
- Co-op: wounds are not sent over the network. Each machine wounds its own copy of a player from the hits it
  sees.
- No enemy-hit log from a live fight yet: checked by tests and the scene's direct `wounds.hit`.

## Log

- 2026-11-21 (`feat/mesh-wounds`): rules, hooks, draw-only pose patch, scene. GPU look by its agent.
- 2026-12-04: redone on the pose (plan above). Found on the branch: its `arm_r` / `leg_r` were his left limbs
  (bones 7-12, 20-23; +X is his left in `regions.json` and the Boss roles), so the empty arm hung while every
  weapon is in his right hand (`bone_16` in all 13 `grip.json`). Now by role.
  Numbers, 285 frames: bones outside a broken limb 0.0; hand off the line under the shoulder 1e-08 of his
  height (the branch: 0.021-0.079 on its 3 measured frames); shoulder off the collarbone 2e-08; sword
  (86,743 vertices) and gauntlet against one rigid matrix 6e-17; one pose with four limbs broken 0.29 ms, once
  per frame shown (the branch: +1.16 ms per drawn frame).
  Scene `mesh_wounds` headless PASS: arm `arm_r`, no swing, x1.0; one leg x0.6; two x0.35; pose holds
  `barb_weapons/sword` with broken (`arm_r`, `leg_r`, `leg_l`); health lost 11.

## Tried and dropped

- `wound_pose.py` (the branch): bone numbers in code, a parent guessed per pack as the bone that stays nearest
  (one plate piece guessed another), draw only (hit shapes kept the unbroken arm), "down" in the collarbone's
  rest frame (leaned with the shoulder). Replaced by the override on the pose.
- Its own hit-to-limb pick (`pick_limb`, nearest capsule axis): dropped for the armour's body part.
- Bleed subtracted straight from `health` (the branch): breaks the one-path guard. Through the resolver.
- From the branch's notes: `mesh_feet_world` moved into `player_mesh.py` (it lives in `Support.py`); F6-F8 as
  debug keys (taken); asserting the hang on attack frame 46 (its lean; now exact on every frame).
