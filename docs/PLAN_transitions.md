# Transition times: one table, tuned in the animation reviewer (plan, version 2, 2026-12-07)

User 2026-12-07: "go ahead with the plan". Steps 1 and 2 built (numbers: `docs/PROCESS_mesh_pose.md` Log). Step 2
on his word "use the proposed ones": M1 and M2 as proposed here; the move library chat's answers (step 0) are
still open, and a different answer means renaming rows or moving the file. Step 3 built:
`docs/RULE_transitions.md`, `tests/fixtures/transition_fixture.json`. Next: step 4 (into main) on his word;
step 5 is the move library chat's. Version 1 (77b4b1e2) was reviewed by two Sonnet agents and one
Opus (high). The user then decided (2026-12-07): the time is keyed from one animation to another (not "into"
alone); attack speed becomes an explicit number in the game; the test suite's look stays as it is; the web
reviewer is the tuning tool; the plan must be agreed with the move library first.
"(review)" marks a fact a reviewer reported with file and line that was not checked again here.

Goal: every switch of animation has one transition time, found in one table. The game and the animation
reviewer use the same table and the same blend rule. He tunes it in the reviewer on chains of animations,
at different attack speeds.

Who builds what: this chat, the game side (attack speed, the table and its lookup, the written rule, the
comparison file). The move library's chat, the chain editor on the review page
(`http://127.0.0.1:8768/review`).

Not in this plan: the test suite's look (stays as committed on `feat/crossfade`: its keys set a time over the
table, for a look only), the old animation still playing while it fades (the pose shown is held still),
input windows and chains as game rules (`PLAN_move_library.md` sections 4 and 8), feet locked to the ground
during a transition, bosses, what raises attack speed in play (agility, haste, gear: design, later).

## Terms

- Transition: the blend from the pose on screen into an animation that starts.
- Transition time: how long it lasts, in frames of 1/30 s (8 frames = 267 ms). One game tick is one frame.
- Family: a kind of animation, as the move library names it (`PLAN_move_library.md` Terms). Today the game
  has six: idle, walk, run, attack, cast, leap.
- Timed action: an animation played once over a set time (attack, cast). Loops (idle, walk, run), the leap
  (its frames follow charge and flight) and swimming are not timed actions.
- Attack speed: one number per hero; 1 is normal, 2 is twice as fast.

## Facts

- Built on `feat/crossfade` (not merged, `PLAN_mesh_pose_step6.md`): the blend. The pose shown is held still
  and eases into the new animation; walk <-> run starts the new stride on the frame with the nearest legs.
  Its times come from `clips.json` `blend` {"ms", "to"}: fixed milliseconds, keyed by the animation it goes
  into only.
- His look 2026-12-07 (`blend_look`): blending is better than the jump; attack -> idle looks best at 267 ms;
  "basically we want them long in general".
- Attack time today = 400 ms + the weapon's own time: sword 100, rapier 50, axe 300, club 350, lance 400
  (`Player.py:89, 665`; `Settings.py:163-174`, review). So 450 to 800 ms by weapon. No stat, condition or
  wound changes it; conditions and wounds change movement speed only (review).
- The attack clip (32 frames) is stretched over that time: it already plays at 2.1 times its own pace with
  the sword; the sword cast (52 frames) at 3.5 times (review). So "normal speed" cannot mean the clip's own.
- At a switch the game knows the new animation and what it plays as, not the one it came from, and the
  attack's time only inside the attack's branch (`player_mesh.py`, review). Both must be kept for this plan.
- `PLAN_move_library.md` (the other chat), as written today:
  - one `crossfade_frames` for the whole game, in `Code/config/animation.json` (new in its phase 4), set by
    his eye in its test R5;
  - a crossfade only when a family starts before the last one's end, or an interrupt cuts in; rotation
    slerp;
  - `input_window` and `start_frame` per family, in the family file
    (`Boss/generated/bosses/anim_library/families/<style>/<family>.json`, not in git); the pack build copies
    what the game needs into the pack's `clips.json`;
  - family address `<style>/<category>/<family>[@axis=sample]`; kinds move, transition, interrupt, loop;
  - its decision D4 (his, open): "cooldown vs clip length", recommendation "playback speed only; the clip
    length comes from its phases";
  - frames are counted at 30 a second.
- The review page (review; `tools/boss_sprite_pipeline/PROCESS_anim_web.md:29`, `review.html`,
  `anim_web.py` on `feat/anim-suite`): a live skinned character in the browser (three.js), one mixer and one
  clip per tile, takes of one move side by side. It has no chain of takes, no speed control, no frame
  ranges and no blending. Its clips are baked at 24 frames a second. It saves json through its server
  (`/api/review_note`). Blending two takes bone by bone is possible with the data it has; a pose sampler,
  a held pose, the clock and the stride match would be new. A sizeable addition.
- In the `Pixel-Realm-weapons` folder: an uncommitted, half-done change from 2026-12-07 (one time of 267 ms,
  two keys removed) in four files. Not part of this plan; waits for his word (put back, or keep).

## To agree with the move library's chat before step 2

| # | Question | Proposed |
|---|---|---|
| M1 | Where the table lives | `Code/config/animation.json`, the file its plan already names: `crossfade_frames` stays as the default; a `transitions` list is added beside it. One table for the game, not one per character (families are shared by characters). The game reads this file itself; nothing is copied into packs. The reviewer reads and writes the same file |
| M2 | What a key is | family names, never a pack clip, a style, a direction sample or a mirror (those inherit). Each side of a row is a family, a category (`offense`), or `*`. Today's six game names (idle, walk, run, attack, cast, leap) are used until its families reach the game; it says which of its names they become |
| M3 | When there is a blend | at every switch (as built). Where its plan has the next move start on the exact end pose, the blend changes nothing visible; a row of 0 switches it off. Its text "only when a family starts early" is replaced by the table |
| M4 | The blend maths | the game's, as built and tested, written out in step 3: the rotations' weighted mean, normalised (not slerp), relative to the parent. Its plan's "slerp" becomes that |
| M5 | Attack speed and its D4 | attack time = the action's normal time / attack speed. Normal time today: 400 ms + the weapon's; when its phases reach the game: the clip's length from its phases (its D4 recommendation). Transitions of a timed action are divided by the same number |

## Decisions (the user's where marked)

| # | Question | Decided / proposed |
|---|---|---|
| T1 | The structure (user: yes) | a default, and rows "from > to". The most specific row wins: family > family, then category > family or family > category, then `* > family`, then `family > *`, then the default |
| T2 | Attack speed (user: explicit; "should increase with agility and be defined by weapon") | the weapon gives the attack its normal time (today's 400 ms + the weapon's own); attack speed = 1 + agility x `Settings.ATTACK_SPEED_PER_AGILITY`; the attack and the cast take the normal time / attack speed (`Code/attack_speed.py`). Built 2026-12-07. His number: "plus 1% per point for now" (0.01) |
| T3 | Which transitions follow it | a transition into a timed action is divided by that action's speed; a transition out of a timed action into anything that is not one, by the speed of the action it leaves. Timed into timed (attack into attack): the new one's. Everything else: not scaled |
| T4 | Part frames | the scaled time is rounded to whole ticks, half up; under half a tick there is no blend |
| T5 | Values until he has tuned them | default 4 frames; attack > idle 8; cast > idle 8; * > attack 2; * > cast 2 |
| T6 | A limit into an attack | once the move library's phases reach the game: a transition into an attack is at most its wind-up. Until then no limit; the editor shows the attack's length beside the time |
| T7 | Same result in both tools | one written rule (step 3) and a comparison file: the game's joint places on every tick of 5 transitions. The reviewer steps in ticks of 1/30 s and its blend must give those places within a bound set when the file is made (its clips are baked at 24 a second: the bound is measured, not assumed) |

## Steps

Steps 1-4 are this chat's, each one commit with tests and a line in `docs/PROCESS_mesh_pose.md`. Step 5 is
the move library chat's. Nothing starts without his word.

0. **Agreement.** M1-M5 put to the move library's chat (handover text); its answers and his decisions are
   written here before step 2.
1. **Attack speed in the game** (T2). `attack_speed` read from the hero's stats; `Player` ends the attack
   after its normal time / attack speed; `PlayerMesh` stretches the clip over that time.
   Tests: at 1 every attack time is today's (all six weapons, same numbers); at 2 the sword's attack ends
   after 250 ms and the clip's last frame is reached then; the cast the same.
2. **The table in the game** (T1, T3, T4, T5, M1, M2). `Code/config/animation.json`; `PlayerMesh` keeps the
   family it came from and the action's speed, looks the row up and scales it. Replaces `clips.json` `blend`
   as the source; the test suite's keys still set a time over it.
   Tests: each level of T1 wins over the next; attack > idle is 8 and run > idle is 4; at attack speed 2
   attack > idle is 4 and * > attack is 1; a scaled 1.3 ticks is 1 and 0.4 is none; a switch during a
   transition; an attack started again; the landing into idle; a weapon change; swimming; no file: switches
   at once.
3. **The rule and the comparison file** (T7, M4). Written in `docs/`: the weighted mean of rotations with
   the short-way flip; the root's position straight; before grip and wounds; the clock runs from the tick
   of the switch (tick k of n shows weight smoothstep(k / n)); a switch during a transition starts from the
   pose shown; the stride match and when it applies; the walk and run pace from `travel_per_frame` at a
   stated ground speed. The file: joint places on every tick of 5 transitions (attack > idle, idle > attack,
   walk > run, a switch during a transition, one scaled to a part frame).
4. **Into main, on his word.** `feat/crossfade` with steps 1-3.
5. **The chain editor (move library chat).** On the review page: 2 to 5 animations in a row; each link shows
   its time and the row it comes from; change it there (for this pair, or for the wider row); an attack
   speed slider that scales as T3; slow motion as a separate control that scales nothing; save writes the
   table. It steps in ticks of 1/30 s and passes step 3's file.
6. **Tuning.** He tunes in the reviewer. A time tuned there is looked at once in the game before it is
   trusted.

## Risks

- The reviewer can play differently from the game (24 against 30 frames a second, the held pose, the walk
  and run pace, the stretch of an attack over its time). He would tune there and see something else in the
  game. Step 3 exists for this and comes before step 5.
- A long transition into an attack moves the blade late: hits read the blended pose. T5 keeps it at 2
  frames; T6 limits it later.
- The held pose with a smooth start barely moves on its first tick (weight 0.04 at tick 1 of 8): a long
  transition can read as a short stall. If it does: the old animation playing on, or another curve; asked
  then.
- Rows can grow without end. The editor shows which row a time comes from, so a pair is only made when the
  wider row is wrong for that one case.
- M1-M5 change the move library's plan text. If its chat or he says no to one, steps 2-5 change with it.

## Reviews of version 1 (2026-12-07), what changed

- "into" alone slowed run -> idle with attack -> idle: now from > to rows (T1).
- "follows speed" had no reference: attack speed is its own number; only timed actions scale (T2, T3).
- The move library's plan has one global time in another file, a narrower rule and slerp: M1-M5, step 0.
- The reviewer has no chains, speed or blending and plays 24-frame clips: step 5 is called sizeable; the
  comparison file covers every tick of 5 transitions (T7).
- Keys were undefined: family names only (M2). Part frames: T4. More tests in steps 1 and 2.
- The test suite's keys: the reviewer advised dropping them; the user keeps the test suite as it is.
