# The transition rule (2026-12-07): what the game does at a switch of animation

For anyone who plays the same animations elsewhere (the animation reviewer's chain editor) and must show what
the game shows. The game's code: `Code/player_mesh.py` (`PlayerMesh.update`, `transition_ticks`, `blend_now`,
`_stride_start`), `Code/skeleton.py` (`blend_local`), `Code/mesh_pose.py` (`hero_pose`), `Code/transitions.py`,
`Code/attack_speed.py`. Plan: `docs/PLAN_transitions.md`.
The comparison file: `tests/fixtures/transition_fixture.json`, made by
`python -m tools.boss_sprite_pipeline.transition_fixture` (`--check` compares it with the game); kept true by
`tests/test_transition_fixture.py`.

## The rule

1. **Time.** The game steps in ticks of 1/30 s. An animation's frames are 1/30 s too. Everything below is per
   tick, never per screen frame.
2. **When.** A transition starts on the tick the animation shown changes: another clip starts, or the same
   clip starts again (a new swing). A loop wrapping round is not a switch.
3. **How long.** Look the pair up in the table (`Code/config/animation.json`): the row "from>to", else a
   category row, else "*>to", else "from>*", else `crossfade_frames`. A side is a family: the game's roles,
   with `move` called `walk` and `jump` called `leap`; never a clip's file name, a weapon style or a sample.
4. **Speed.** Attacks and casts are timed actions: they play once over the weapon's normal time / attack
   speed. A transition into a timed action is divided by that action's speed; one out of a timed action into
   anything else by the speed of the action left; timed into timed by the new one's. Nothing else is scaled.
5. **Whole ticks.** n = frames / speed, rounded half up. n = 0: no transition.
6. **The source is held still.** On the tick of the switch the pose shown on the tick before is kept, each
   bone relative to its parent, before the closed hand and wounds. It does not move during the transition.
   The new animation plays from its start (rule 9 for strides) at its own pace underneath.
7. **The weight.** On tick k after the switch (the tick of the switch is k = 1) the new animation's frame has
   weight w = s(k / n), s(x) = x x (3 - 2x), for k = 1 .. n - 1. From tick n on there is no blend: the new
   animation's own frame. So n ticks show n - 1 blended poses; n = 1 shows none.
8. **The blend, per bone, relative to its parent.** Rotation: both as unit quaternions, the second negated
   when their dot product is under 0, then (1 - w) q_held + w q_new, normalised (not slerp). Position:
   (1 - w) p_held + w p_new; only the root bone's differs, every other bone keeps its rest place under its
   parent. Then the pose is built parents first.
9. **Walk <-> run.** When a stride (walk, run) starts while a stride is shown and n > 0, the new stride does
   not start at its first frame: it starts on its frame whose leg bones lie nearest the legs shown (the sum
   over both legs' bones of the distance between their places from the root bone). Then it advances as any
   stride: frames a tick = ground covered that tick / the clip's `travel_per_frame` (in the same units).
10. **A switch during a transition** starts a new one from the blended pose shown on the tick before (rule 6);
    its "from" family is the animation that was playing under the blend.
11. **After the blend:** the closed hand on a weapon and broken limbs are applied to the blended pose, as to
    any pose. Hits read that pose.

## The comparison file

Five transitions on the barb with the sword's clips, every tick: attack > idle (8 ticks), idle > attack (2),
walk > run (4, with the stride match), a switch during a transition, attack > idle at attack speed 1.6 (5
ticks). Per tick: the clip, its frame (a float from the clip's first frame; the pose uses the whole frame
below it), the weight (null: no blend), and every bone's place from the root bone in shares of his height.
The file carries the table and the speeds it was made with, the bones and their parents, and each clip's
source take and frames.

To match it, play the same takes at 30 ticks a second with the rule above and compare the bone places tick
by tick. The game against itself: 1e-06 of his height. The bound for another player is measured when it
first runs the file (its clips may be baked at another frame rate); it is not assumed here.
