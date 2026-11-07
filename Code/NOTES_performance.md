# Performance notes

Read this before writing anything that runs every frame. The rules are patterns measured to
be fast: use them without debate. The dangers each cost us frame time once. The log records
what each change measured.

## Rules

1. **Every image drawn more than once comes from ImageCache**: `ImageCache.load_image`,
   `load_scaled`, `keep_frames`, or `Support.import_folder` / `import_folder_flipped`. The GPU
   backend copies an ImageCache surface into its sprite atlas the first time it is drawn, and
   from then on it batches with every other sprite.
2. **Never make a surface per frame**: no `transform.rotate/scale/flip`, `.copy()` or
   `font.render` inside an update or draw. Build once, keep it, or cache it by a stable key.
   Text that changes: render it when it changes and call `backend.invalidate_texture` on the old one.
3. **`fill` and `draw_rect` are cheap**: they batch with the sprites (the atlas's white texel).
   A blend `flags=` value forces two flushes: use it only for full-screen overlays.
4. **"What does this touch" filters by rect first**: one `Rect.colliderect` per candidate in a
   list comprehension, before any other per-candidate work. Masks only for the survivors.
   See `hit_core.find_hits`. Many shapes against the same bodies: gather the bodies' rects once
   per pass, then one `Rect.collidelistall` per shape (7–8× faster than the comprehension).
   Python never loops over every body per shape. See `_strike_with_attack_sprites`.
5. **Direct GL draws flush first**: anything that draws outside the batch (grass, smoke,
   lights, mesh) calls `_flush_batch()` before it draws.
6. **A nearest-X search grows its box**: ask the grid for the best guess's reach (the old
   target's distance, or one grid cell) and double until the best hit lies within the reach.
   Check each candidate once, distance before anything else. Ask for the whole sight range up
   front only when the last search found nothing. See `CombatUnit._nearest_hostile`.

## Dangers

- **A sprite whose image is not an ImageCache surface** is one draw call per sprite per frame
  (~100 µs with the profiler on). Known today: rotated arrows (`Particles._face_direction`),
  chest copies (`InteractableChest`), per-instance scaled tribey snakes.
- **`id(surface)` as a cache key** is only safe for surfaces that never die. A freed surface's
  id is reused by the next one, which then draws the old image.
- **A Python loop over all entities, once per attack or once per entity, every frame.**
  At 200 entities that is tens of thousands of iterations per frame.
- **Loading from disk during play**: ~8 ms per PNG (profiled), a visible stall.
- **A per-unit offset re-applied on every timer refresh** shortens the timer for everyone. The
  aggro stagger made fighters search 4.7× more often than designed.
- **Per-frame work for an effect whose chance is 0**, such as a parry lookup when nobody can parry.
- **A benchmark whose fighters are all one team** measures the swarm chasing the player, not
  factions fighting each other. And in benchmark mode every death levelled the player up, whose
  attributes screen paused the fight: the player now gains no XP there.

## How to measure

Fixed scene: the ice map in benchmark mode, 200 enemies from the map's own spawn mix. Each run
spawns them, warms up 10 s, measures 30 s, writes one row to `logs/perf_ice200.csv` and quits.
Counts (draw calls per frame, calls per frame) don't drift with the machine; times do, so take
a phase's before and after runs back to back. The map's own spawners keep adding enemies during
a run, so compare draw calls per sprite drawn as well as per frame.

Set `PRCH_BENCHMARK_TEAMS=enemy_1,enemy_3,ally_4` (mutually hostile), and
`PRCH_BENCHMARK_BROADPHASE_BACKEND=grid` with `PRCH_BENCHMARK_GRID_CELL_SIZE=450`, the grid that
play uses. Rows before 2026-11-07 are one team on the quadtree and not comparable; the quadtree
ran the same fight at twice the grid's frame time. With teams, fighters die during a run, so read
counts per fighter (profiled `enemy_update` calls per frame) and treat times as rough.

## Log

| Date | Change | Scene | avg ms | p95 ms | draw calls / frame | Notes |
|---|---|---|---|---|---|---|
| 2026-11-02 | HUD fills batch with sprites (`36f7ba4`) | ice map, play, profiled | | | | `fill` + `draw_rect` 6.4 → 0.7 ms per frame |
| 2026-11-02 | baseline: draw calls counted on flush | ice map, 200 benchmark | 835.6 | 1247 | 648.5 | profiled per `custom_draw` (30, includes warmup): 613 sprites, 843 `_flush_batch`, 344 `_resident_texture`, `find_hits` 218 ms |
| 2026-11-02 | `find_hits` filters by rect first | ice map, 200 benchmark | 1020.7 | 1737 | 599.9 | unprofiled run only; the profiled run was closed before it finished |
| 2026-11-02 | ImageCache sprites pack into the atlas on first draw | not remeasured | | | | 200-sprite run was stopped. GPU test: two ImageCache sprites and a fill are one draw call |
| 2026-11-02 | RTS sprites load through ImageCache | not remeasured | | | | 200-sprite run was stopped. `tests/rts` has one failure, `test_gather_paths_around_wall`, which also fails on the previous commit |
| 2026-11-07 | baseline `tgt-base-qt`: benchmark gets 3 hostile teams (`PRCH_BENCHMARK_TEAMS`); no player XP in benchmark mode | ice map, 200 benchmark, teams, quadtree | 462.2 | 661 | 810.7 | 66 frames, 10.8% of aggro checks allowed, 22.7 hits/frame. Profiled (47 frames, ~138 fighters): targeting 199 ms (39.5 searches, 5.0 ms each), parry 46 ms, hit tests 54 ms per frame. Without the XP guard every death levelled the player up and the attributes screen paused the fight after 4 frames |
| 2026-11-07 | baseline `tgt-base`: same, on the play grid | ice map, 200 benchmark, teams, grid 450 | 232.3 | 266 | 798.4 | 130 frames, 11.6% allowed, 16.5 hits/frame. Profiled (72 frames, ~127 fighters): level run 567 ms; targeting 227 ms (33.1 searches, 0.26 per fighter, 6.8 ms each), parry 17 ms, hit tests 63 ms per frame. The grid runs the same fight at half the quadtree's frame time |
| 2026-11-07 | `tgt-parry`: parry returns first when the projectile-parry chance is 0 | ice map, 200 benchmark, teams, grid 450 | 244.3 | 290 | 854.8 | broadphase queries 163 → 89/frame. Profiled (81 frames, ~124 fighters): parry 16.9 → 0.3 ms, level run 567 → 499 ms per frame. The unprofiled avg rose with more fighters alive (draw calls 798 → 855): fight noise, not the change |
| 2026-11-07 | `tgt-timer`: the aggro cache expires on each fighter's own beat, full 60 frames | ice map, 200 benchmark, teams, grid 450 | 159.4 | 189 | 660.3 | Profiled (82 frames, ~122 fighters): searches 0.247 → 0.231 per fighter per frame, targeting 201 → 185 ms, 6.6 ms per search (unchanged). Smaller than expected: in a brawl most searches come from hits (each hit clears the cache) and deaths, not the timer. The avg drop is mostly fewer fighters alive (draw calls 855 → 660), not the change |
| 2026-11-07 | `tgt-nearest`: target search grows its box from the old target's distance or one cell, each candidate checked once, distance before faction | ice map, 200 benchmark, teams, grid 450 | 130.4 | 162 | 638.0 | aggro checks 5680 → 243/frame, broadphase queries 70 → 69/frame. Profiled (120 frames, ~110 fighters): 6.56 → 1.79 ms per search, targeting 185 → 43 ms, level run 488 → 332 ms per frame. Tests catch four broken variants (stop on any hit, accept 2× reach, never grow, box smaller than reach) |
| 2026-11-07 | `tgt-cscan` check: `Rect.collidelistall` vs the Python rect filter | 43 shots against random 64 px bodies | | | | Same bodies, same order, zero-size shots included. 80 bodies: 0.441 → 0.062 ms (7.1×). 300 bodies: 1.710 → 0.215 ms (8.0×) |
| 2026-11-07 | `tgt-cscan`: hit tests match bodies with one `collidelistall` per attack sprite, rects gathered once per call | ice map, 200 benchmark, teams, grid 450 | 106.1 | 133 | 591.2 | Profiled (152 frames, ~108 fighters): `_strike_with_attack_sprites` 61.1 → 10.8 ms, level run 332 → 262 ms per frame |
