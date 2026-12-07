# Transition times: one table, tuned in the animation reviewer (plan, 2026-12-07; for the user's check)

Nothing here is built. Direction from the user 2026-12-07: transition times need a structure (general
default, families, single cases), must follow attack speed, and are tuned on chains of animations in the
animation reviewer, not in the test suite.

Goal: every switch of animation has one transition time, found in one table. The game and the animation
reviewer read the same table. He tunes it in the reviewer by chaining animations and playing them at
different speeds.

Who builds what: this chat, the game side (the table's format, the game reading it, the defaults, the
fixture). The move library's chat, the chain editor on the review page (`http://127.0.0.1:8768/review`).

Not in this plan: the old animation still playing while it fades (today the pose shown is held still), input
windows and chains as game rules (`PLAN_move_library.md` section 4 and 8), feet locked to the ground during a
transition, bosses.

## Terms

- Transition: the blend from the pose on screen into an animation that starts.
- Transition time: how long it lasts, in frames of 1/30 s at normal speed (8 frames = 267 ms). The move
  library's plan already calls this `crossfade_frames`; same thing, same unit.
- Family: a kind of animation (idle, walk, run, swing, cast, leap today; the move library's families later).

## Facts

- Built on `feat/crossfade` (4 commits, not merged, `PLAN_mesh_pose_step6.md`): the blend itself. The pose
  shown is held still and eases into the new animation; walk <-> run keeps the same foot forward. Its times
  come from `clips.json` `blend` {"ms": every switch, "to": {into what: ms}}, fixed milliseconds.
- His look 2026-12-07 (`blend_look`): blending is better than the jump; swing -> idle looks best at 267 ms;
  "basically we want them long in general". Two keys for two times that looked the same on screen was a
  mistake of the scene: one value per animation, and the screen must say which one is in use.
- The game ticks 30 times a second. A sword swing lasts 500 ms (`Player.attack_cooldown` 400 + the weapon's
  100, `Player.py:89, 665`). No stat changes that time today.
- `PLAN_move_library.md` (the other chat): each family has `input_window`, `start_frame` and
  `crossfade_frames`; its test R5 is "3 chains through the graph; his eye; sets `crossfade_frames`".
- The review page plays takes live on the character from a snapshot, several side by side
  (`PROCESS_anim_web.md:29`). Its code was not read for this plan.
- In the `Pixel-Realm-weapons` folder there is an uncommitted, half-done change from 2026-12-07 (one time of
  267 ms for everything). Step 1 replaces it.

## Decisions (proposed; the user's where marked)

| # | Question | Proposed |
|---|---|---|
| T1 | Where the times live | one file per character, `tools/boss_sprite_pipeline/outfits/<character>/transitions.json`; `clip_sets.py` copies it into the pack's `clips.json` for the game. The reviewer edits the same file |
| T2 | The structure | three levels, the most specific wins: `default`; `into` a family (into idle, into swing); `pairs`, one animation into one other (this swing into that swing) |
| T3 | The unit (user) | frames at normal speed. When an action plays faster (attack speed, agility), its transitions shrink by the same factor: the one into it, and the one out of it back to idle or movement. A swing at twice the speed has transitions half as long |
| T4 | Values until he has tuned them (user) | default 4 frames (133 ms); into idle 8 (267 ms); into swing and cast 2 (67 ms). The table he called "not bad" |
| T5 | The test suite's part | a look only. `blend_look` and `armed_play` show on the top line which transition is running and its time ("swing > idle: 8 frames, from: into idle"). Comma and full stop change the time of the animation on screen. No other blend keys. Not the tuning tool |
| T6 | Same result in both tools | one written rule (held pose; each bone's rotation the short way, relative to its parent; smooth start and end; walk <-> run starts on the frame with the nearest legs) and a fixture: the game's joint places for 3 transitions at 3 moments. The reviewer's blend must give those within 1e-04 of his height |

## Steps

Steps 1-4 are this chat's, each one commit with tests and a line in `docs/PROCESS_mesh_pose.md`. Step 5 is the
move library chat's. Nothing starts without his word.

1. **The table in the game.** `transitions.json` for the barb (T4's values); `clip_sets.py` copies it;
   `PlayerMesh` looks a time up by pair, then into-family, then default, and scales it with the action's
   speed (T3). Replaces `blend` {ms, to} and the half-done change.
   Tests: each level wins over the one above it; a swing played in half the time halves its two transitions;
   a pack with no table switches at once, as before.
2. **The look.** T5 in `blend_look` and `armed_play`: the top line names the transition, its time and the
   level it came from; comma and full stop; the B, K and L keys go.
   His look: the line changes at every switch and matches what he sees.
3. **Into main, on his word.** `feat/crossfade` merged: the game stops jumping between animations, with
   T4's values.
4. **For the reviewer.** The rule written out and the fixture file (T6); a handover text for the move
   library's chat.
5. **The chain editor (move library chat).** On the review page: put 2 to 5 animations in a row; each link
   shows its time and the level it comes from; change it there (saved as a pair, or for the whole family);
   play the chain at 0.5x, 1x, 1.5x and 2x with the times scaled; save writes `transitions.json`. Its blend
   passes the fixture.
6. **Tuning.** He tunes in the reviewer; `clip_sets.py` puts the file into the game. No game code changes.

## Risks

- A fast action can shrink a transition under one frame: it then switches at once. Stated on the look's line.
- Two tools, one rule: without the fixture (T6) the reviewer can look right and the game differ.
- The reviewer draws a snapshot of the character, the game its pack: a time tuned there is checked once in
  the game before it is trusted.
- Pairs can grow without end. The editor shows which level a time comes from, so a pair is only made when
  the family's time is wrong for that one case.

## Open, for the move library's chat

- Whether `transitions.json` beside the character file fits its family data, or its own file should hold
  the times and `clip_sets.py` read them from there.
- How the review page plays a take (to place the blend in it).
