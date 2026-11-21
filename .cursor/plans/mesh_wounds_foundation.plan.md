---
name: Mesh wounds foundation
overview: "Player-only foundation for wounds: a hit picks a limb on the mesh player, the limb can break, a broken leg slows him, a broken weapon arm stops the swing, he bleeds for a while, and the mesh shows it (arm hangs, leg locked) on body and worn pieces. No new art, no new clips, no gear coming off."
todos:
  - id: setup
    content: Branch feat/mesh-wounds + worktree, NOTES_mesh_wounds.md
    status: in_progress
  - id: rules
    content: Code/wounds.py (pure rules) + tests/test_wounds.py
    status: pending
  - id: hit-to-limb
    content: Contact point, limb pick from posed capsules, hooks in Player (damage, speed, bleed, heal) and HeldWeaponAbility, debug keys
    status: pending
  - id: pose
    content: Code/wound_pose.py (patched skin matrices), bone_override in render_backend, PlayerMesh wiring + tests/test_wound_pose.py
    status: pending
  - id: check
    content: In-game check, perf numbers, NOTES updated
    status: pending
isProject: false
---

# Mesh wounds foundation

## Scope

IN (this plan, nothing else):
- Player only, and only when he has a mesh (`player.mesh_skin` is not None). Sprite player, enemies, friendlies, RTS units: untouched.
- Four limbs: `arm_r`, `arm_l`, `leg_r`, `leg_l`. Each is `ok` or `broken`. Torso and head hits make no wound.
- Effects: broken leg slows; broken `arm_r` (weapon arm) refuses weapon attacks; a break bleeds for a fixed time.
- Picture: broken arm hangs straight down, broken leg is locked straight and carried by the hips. Body and every worn piece use the same patched matrices, so gauntlets and boots follow.
- Heal: all limbs back to `ok` on respawn and on a debug key.

OUT (do not start any of these): plate coming off, cloth tearing, dropped weapon, severed limbs, lumps, blood spots, new clips or library search, sprite fighters, doctor or smith NPCs, network sync of wounds, save/load of wounds, armour stopping or reducing limb damage, changes to the export pipeline or to any file under `Graphics/`.

This is a stub of chunks 3 (contact point) and 4 (bone map) of [docs/damage/NOTES_damage_and_armour.md](docs/damage/NOTES_damage_and_armour.md). Add one line under chunk 3 and one under chunk 4 there: "stub: mesh wounds foundation (contact = rect overlap centre, barb limb map)". Do not build anything else from that doc.

## Facts this plan relies on (checked 2026-11-21)

- `Graphics/Meshes/barb/skin.npz`: `skin_mats` shape `(305, 30, 4, 4)`, applied as `M @ [x, y, z, 1]` (column vector; see `_pose_capsule_ends` in [Code/mesh_boss.py](Code/mesh_boss.py)). Model space is Z up.
- `bone_names` are `bone_0` .. `bone_27`, `neutral_bone`, `__identity__`. **They mean nothing. Do not map limbs from names.** No parent indices are stored.
- `barb/body.json` has one capsule per bone 0..27: `bone`, `a`, `b` (rest model space), `radius`. Loaded as `pack.capsules`.
- Piece packs (`barb_fullplate/*`, `barb_loincloth/loincloth`) have their own `skin.npz`, same 30 bones, same `(305, 30, 4, 4)` shape.
- Weapon attacks start in `HeldWeaponAbility.try_start` ([Code/abilities/held.py](Code/abilities/held.py)), which sets `entity.attacking = True`.
- Player movement: [Code/Player.py](Code/Player.py) line ~622 `self.move(self.stats["speed"], QuadTree, entity_quad_tree)`. `speed_multiplier` exists but is unused. Do not use it.
- Damage reaches the player in `Player.receive_interaction(ctx)`, which calls `self.get_damage(amount, ctx.attack_type)`. `InteractionContext` ([Code/Interaction.py](Code/Interaction.py)) has `source` but no contact point.
- Bone matrices are uploaded once per pack name as a texture (`_skin_pack_state` in [Code/render_backend.py](Code/render_backend.py)), and the shader reads row `u_frame`.

## Limb map (barb rig)

Read from the rest capsules. The sign of x gives the side. `_r` = +x is a guess: check it in step 3 with the debug keys, and if the wrong arm hangs, swap the labels (only the labels).

```python
LIMB_CHAINS = {               # in Code/wounds.py, keyed by limb; order = root to tip
    "arm_r": (7, 8, 9, 10, 11, 12),    # upper arm, forearm, hand, fingers
    "arm_l": (14, 15, 16, 17, 18, 19),
    "leg_r": (20, 21, 22, 23),          # thigh, shin, foot, toe
    "leg_l": (24, 25, 26, 27),
}
WEAPON_ARM = "arm_r"
```

Bones 0-6 and 13 are torso, head and shoulders (no wound). 28 and 29 are never touched.

## Step 1: setup

- Branch `feat/mesh-wounds` from `main`, in its own worktree ([docs/WORKTREES.md](docs/WORKTREES.md)).
- Create `docs/damage/NOTES_mesh_wounds.md` with sections Method, Known errors, Log, Tried and dropped. Keep it up to date as you go.
- Copy this plan to `.cursor/plans/mesh_wounds_foundation.plan.md` on that branch.

## Step 2: rules, `Code/wounds.py` (pure Python, no pygame, no numpy)

```python
LIMBS = ("arm_r", "arm_l", "leg_r", "leg_l")
LIMB_HP = 40.0              # limb damage taken before it breaks (player max health is 300)
BLEED_HP_PER_S = {"arm_r": 1.0, "arm_l": 1.0, "leg_r": 2.0, "leg_l": 2.0}
BLEED_MS = 20000            # a break bleeds this long, then stops by itself
SPEED_ONE_LEG = 0.6
SPEED_TWO_LEGS = 0.35

class WoundState:
    def __init__(self): ...           # limb_hp = {limb: LIMB_HP}, broken = set(), bleeds = {limb: end_ms}
    def hit(self, limb, amount, now_ms) -> bool:   # subtract; at <= 0 break it: add to broken, bleeds[limb] = now_ms + BLEED_MS; True if it broke on this hit
    def is_broken(self, limb) -> bool
    def speed_factor(self) -> float:  # 1.0 / SPEED_ONE_LEG / SPEED_TWO_LEGS by broken leg count
    def can_swing(self) -> bool:      # WEAPON_ARM not broken
    def bleed(self, now_ms, last_ms) -> float:     # hp lost between last_ms and now_ms, summed over limbs; drop bleeds whose end_ms has passed
    def heal_all(self)                # back to __init__ state
```

- A hit on a limb that is already broken does nothing to that limb (health damage still happens elsewhere).
- `bleed` counts only the overlap of `[last_ms, now_ms]` with each `[break_ms, end_ms]`, so a long frame can't over-bleed.

`tests/test_wounds.py` must cover:
- 39 damage doesn't break; 1 more breaks; `hit` returns True only on the breaking hit.
- `speed_factor` for 0, 1 and 2 broken legs; arms don't change it.
- `can_swing` is False only when `arm_r` is broken.
- Bleed: leg broken at t=0, `bleed(10000, 0)` = 20.0, `bleed(30000, 10000)` = 20.0 (stops at 20 s), `bleed(40000, 30000)` = 0.
- `heal_all` resets everything.

Done when: `pytest tests/test_wounds.py` passes.

## Step 3: hit to limb, gameplay hooks

### 3a. Feet position, shared

In [Code/YsortCameraGroup.py](Code/YsortCameraGroup.py), `_mesh_feet_screen(sprite)` works out the feet in world space and then subtracts the camera offset. Move the world part into a module-level `mesh_feet_world(sprite) -> (x, y)` in [Code/player_mesh.py](Code/player_mesh.py), and have `_mesh_feet_screen` call it and subtract the offset. The draw must not change.

### 3b. Limb pick, in `Code/wound_pose.py`

```python
def pick_limb(pack, frame_index, yaw_deg, scale, feet_xy, contact_xy, tol_px=6.0):
    """The limb whose posed, projected capsule is nearest the contact point, or None."""
```
- `_, xy, radii, *_ = mesh_boss._capsule_projection(pack, frame_index, yaw_deg, scale)`. Rows `2i` and `2i+1` are the ends of `pack.capsules[i]`. `xy` is relative to the feet; the first test below proves it, and if it fails, fix the offset here, not in the test.
- Point `p = contact - feet`. For each capsule: `axis = dist(p, segment)`. Candidates are the capsules with `axis <= radius + tol_px`. If there are none, return None. Otherwise pick the candidate with the smallest `axis` (not `axis - radius`: that would let the fat torso capsule win every arm hit drawn over it). Return the limb whose chain holds that capsule's `bone`, or None for a torso or head bone.
- The caller passes `frame_index = mesh.skin.frame_index`, `yaw_deg = mesh.yaw_deg()`, `scale = mesh.height_px / pack.height_units` (the same values `PlayerMesh.draw` uses).

### 3c. Contact point (stub of chunk 3)

In `Player.receive_interaction`, in the damage branch, before `self.get_damage`:
```python
contact = None
src_rect = getattr(ctx.source, "rect", None)
if src_rect is not None:
    clip = src_rect.clip(self.hitbox)
    contact = clip.center if clip.w and clip.h else src_rect.center
```
After `get_damage`: if `self.health < health_before` and `contact` is set and `getattr(self, "mesh_skin", None)` is not None and `self.wounds` exists, call `pick_limb`. If it returns a limb, call `self.wounds.hit(limb, health_before - self.health, now_ms)`. Log through `_combat_log.debug("wound_hit limb=%s broke=%s limb_hp=%.1f", ...)`. Environmental damage never wounds.

### 3d. Hooks

- `Player.__init__`: `self.wounds = WoundState()` and `self._bleed_ms = pygame.time.get_ticks()`.
- `Player.update`, once per frame: `now = pygame.time.get_ticks()`; `self.health -= self.wounds.bleed(now, self._bleed_ms)`; `self._bleed_ms = now`. Bleed goes straight to health, not through `get_damage` (it must ignore `vulnerable`). Leave death to the existing health check.
- Movement line ~622: `self.move(self.stats["speed"] * self.wounds.speed_factor(), ...)`.
- `HeldWeaponAbility.try_start`, first line: `w = getattr(entity, "wounds", None)`; `if w is not None and not w.can_swing(): return False`. First read the caller in the action controller and confirm that `False` means "did not start" with no side effects. If it doesn't, write it in Known errors and stop.
- Heal: grep `Player.py` and `Level4_tmxdev.py` for the respawn or revive path (`respawn`, `revive`, `health = self.stats` / `max_stats`). Call `self.wounds.heal_all()` there. If there is none, note it in NOTES and rely on F10.
- Debug keys, only when `os.environ.get("PRCH_WOUND_DEBUG") == "1"`, in `Player.input` on key-down edges (keep last-frame state): F6 `arm_r`, F7 `arm_l`, F8 `leg_r`, F9 `leg_l` break (`hit(limb, LIMB_HP, now)`), F10 `heal_all`. Grep that F6-F10 are free first; if one is taken, pick other keys and write them in NOTES.

Unchecked: what `ctx.source` is for an enemy melee hit (an attack sprite, or the enemy itself). Log `type(ctx.source).__name__` and `contact` alongside the hit. If most hits land on the torso (limb None), write the counts in NOTES and report it; don't tune the pick in this plan.

Done when, in game with `PRCH_WOUND_DEBUG=1`:
- an enemy hit logs `wound_hit` with a limb, or the logged counts show why not
- F8 makes him visibly slower and F9 slower again
- F6 makes the weapon key do nothing (magic still works)
- the bleed visibly drains health, then stops after 20 s
- F10 restores everything

Write in NOTES what you pressed and saw.

## Step 4: the picture

### 4a. Rig per pack, in `Code/wound_pose.py`, built once and cached by `pack.name`

For each limb in `LIMB_CHAINS`:
- `pivot` = `capsules[chain[0]]["a"]` (the shoulder or hip end), as a 4-vector with w=1.
- `parent` = picked automatically: among bones 0..27 **not in any limb chain**, the bone `b` with the smallest mean over all frames of `|(M_b[f] @ pivot) - (M_chain0[f] @ pivot)|`. Log the choice per limb.
- `R` (3x3):
  - Arms: the rotation that turns `tip - pivot` onto `(0, 0, -1)`, where `tip = capsules[chain[2]]["b"]` (the hand end), by the axis-angle of the two unit vectors. If they are almost parallel, use identity.
  - Legs: identity (the rest leg is already straight).
- `P` = `T(pivot) @ R4 @ T(-pivot)` (4x4).

### 4b. Patched matrices

```python
def patched_mats(pack, frame_index, broken_limbs) -> np.ndarray:   # (30, 4, 4) float32, a copy
    mats = pack.skin_mats[frame_index].astype(np.float32).copy()
    for limb in broken_limbs:
        rig = limb_rig(pack)[limb]
        m = mats[rig.parent] @ rig.P
        for b in LIMB_CHAINS[limb]:
            mats[b] = m
    return mats
```
`pack.skin_mats` is never written to.

### 4c. Render override, [Code/render_backend.py](Code/render_backend.py)

- `draw_mesh_boss(..., bone_override=None)` (GL backend): pass it through to `_draw_skinned_boss`. The CPU backend stub accepts and ignores it.
- In `_draw_skinned_boss`, when `bone_override` is not None:
  - Use one scratch texture per bone count, kept on the backend: `GL_RGBA32F`, width `bones * 4`, height 1, created on first use. Fill it with `glTexSubImage2D`, laid out exactly as `_skin_pack_state` lays out one frame (`transpose(0, 2, 1)` per matrix, then reshape `(1, bones * 4, 4)`).
  - Bind it on unit 1 instead of `st["bones"]`, and set `u_frame` to 0.
  - The scissor depth clear still uses `frame_index` (healthy capsules). That's fine for this pass.
- Healthy draws must run the exact code path they run today.

### 4d. PlayerMesh wiring, [Code/player_mesh.py](Code/player_mesh.py)

- In `update(player)`: `self.broken = tuple(l for l in LIMBS if player.wounds.is_broken(l))` (empty if there is no `wounds`).
- In `draw`: if `self.broken` is empty, change nothing. Otherwise always take the explicit path, even with no pieces (don't call `self.skin.draw`):
  - body: `draw(body, frame, ..., clear_pad=..., bone_override=patched_mats(body, frame, self.broken))`
  - each piece: `f = min(lo + step, hi)`, then `draw(piece.pack, f, ..., bone_override=patched_mats(piece.pack, f, self.broken))`

`tests/test_wound_pose.py` (loads the real `barb` pack, skip if it's missing):
- pick: for capsule 8 (an arm bone) at frame 0, yaw `player_mesh.yaw_for_heading(90.0)` (facing the camera, so the arm is beside the torso, not over it), scale 100: project the midpoint of its ends and pass it as the contact with feet `(0, 0)`. Expect `"arm_r"`. The capsule-0 midpoint gives None (torso).
- Parents: no limb's chosen parent is inside any chain.
- Hang: for `arm_r` at a few `attack` frames, the posed hand point (`capsules[9]["b"]` through the patched matrix) is lower in z than the posed pivot. In xy it is within 0.05 of the pivot.
- Untouched: with `("arm_r",)` broken, every bone outside `arm_r`'s chain equals the original matrix exactly.
- Leg lock: with `("leg_r",)` broken, the toe point in hip space (`inv(M_parent) @ patched toe`) is the same in every `move` frame, within 1e-5.
- Pieces: `patched_mats` on `barb_fullplate/gauntlet_r` (or whichever gauntlet sits on `arm_r`'s side) runs and returns `(30, 4, 4)`.

Done when: those tests and `tests/test_mesh_player.py` pass. In game with `PRCH_WOUND_DEBUG=1` and full plate on:
- F6: that arm hangs, its gauntlet and shoulder go with it, and the other arm still swings.
- F8: that leg stays straight while walking and its boot stays on.
- No piece separates from the body.

Save screenshots in the scratch folder (not in the repo) and describe them in NOTES.

Expected, not a bug (note it in NOTES; don't fix it in this plan): the locked leg rides the hips' bob, so its foot can float or dip a little against the ground while walking.

## Step 5: check and close

- Perf: same scene, frame time healthy vs all four limbs broken (F6-F9), 30 s each. Put both numbers in NOTES. If broken costs more than 1 ms per frame, write it in Known errors; don't optimise in this plan.
- Update NOTES: Method (debug keys, env var, limb map, rig math), Log (dated), Tried and dropped (anything tried and dropped).
- `git status` clean in the worktree; report branch, commits, what is pushed.

## Rules for the implementer

- Touch only: `Code/wounds.py`, `Code/wound_pose.py`, `Code/Player.py`, `Code/abilities/held.py`, `Code/player_mesh.py`, `Code/YsortCameraGroup.py`, `Code/render_backend.py`, `tests/test_wounds.py`, `tests/test_wound_pose.py`, `docs/damage/NOTES_mesh_wounds.md`, the one-line additions to `docs/damage/NOTES_damage_and_armour.md`, and the plan copy. Anything else: stop and ask.
- If a fact under "Facts" turns out wrong, stop, write it in Known errors, and ask. Don't work around it.
- No new dependencies. No changes to `Graphics/` or the export tools.
