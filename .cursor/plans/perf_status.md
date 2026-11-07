# Speed work: where we are

Updated 2026-11-07.

**Goal:** the ice map runs smoothly at 200+ entities.

**Rules:** every speed-up also simplifies the code (no dead code, no second path), is measured
before and after on a fixed scene, and is logged in `Code/NOTES_performance.md`.

## Done (on main)

- HUD fills batch with the sprites: `36f7ba4`, test fix `28b04dd`. `fill` + `draw_rect`
  went from 6.4 to 0.7 ms per frame (profiled, ice map play).
- `perf_hits_and_atlas.plan.md`, merged in `e719e2b`: draw calls counted in `_flush_batch`,
  `find_hits` filters by rect first, the atlas packs an ImageCache surface on first draw, RTS
  sprites load through `ImageCache`. Its play check (`_resident_texture` and `_flush_batch` per
  frame past 200 entities, against 133 and 336 on 2026-11-02) was never run.
- Belt text and clock stop reuploading every frame: `8169739`.
- Smoke solver stops once the cloud has faded: `e7c63bf`.

## In progress: `perf_targeting_and_projectiles.plan.md`, branch `perf/targeting` (worktree `..\Pixel-Realm-targeting`)

Ice-200 benchmark, three hostile teams, play grid, profiled, ms per frame:

| Step | Commit | Change |
|---|---|---|
| 0 | `03affe7` | Benchmark teams; no player XP in benchmark mode. Baseline: level run 567, targeting 227, parry 17, hit tests 63. The quadtree ran the same fight at 2× the grid's frame time |
| 1 | `19ae692` | Parry 16.9 → 0.3 |
| 2 | `971374a` | Aggro timer on each fighter's beat: searches 0.247 → 0.231 per fighter. Most brawl searches come from hits and deaths |
| 3 | `0b6788a` | Growing-box search: 6.56 → 1.79 ms per search, targeting 185 → 43 |
| 4 | `7469fa8` | Hit tests in C (`collidelistall`, 7–8× on the scan): 61.1 → 10.8 |
| 5 | | Notes |

End to end: level run 567 → 262 ms profiled; unprofiled avg 232 → 106 ms, though fewer fighters
were alive by the end (draw calls 798 → 591), so not all of that is the changes.

**Still open:** a play check on the ice map (player swings and shots, enemy shots, a parried ice-mage
shot all still hit), then the merge to `main` when Douglas says so.

## Later

Sprite updates (~14 ms in play). Every hit clears the target cache (`receive_interaction`), so in a
brawl most target searches come from hits, not the timer.

Small tweak to consider after the targeting timer and search fixes (2026-11-07):

- **Neighbours share one target search.** Fighters of the same team and the same monster type,
  standing close together, use one search and copy its result. Fighters that are retaliating
  neither copy nor hand on their pick (a 12 s window, so many fighters in a brawl). Build the
  share once per tick in the level loop, next to `entity_id_map`, not per world draw, since the
  server never draws. Guess: about 1 ms at ~40 fighters, more with bigger crowds. Not measured.
  Behaviour change: a nearby group goes for one target. Original write-up:
  `dumb_fighters_share_target.plan.md`. Its profile table is wrong: the 3.3 ms it calls
  rechecks is the searchers' grid lookups.

## Profile reference

Ice map play, 2026-11-02, profiler on, ms per frame: sprite drawing 18.8, sprite updates
14.2, HUD ~12 (now ~6), targeting 6, `find_hits` 5.1, `check_effects` 3.1, smoke 2.6.

Ice-200 benchmark brawl (teams, grid), 2026-11-07, profiler on, ms per frame, before → after
`perf/targeting`: level run 567 → 262, targeting 227 → 36, parry 17 → 0.2, hit tests 63 → 11.
