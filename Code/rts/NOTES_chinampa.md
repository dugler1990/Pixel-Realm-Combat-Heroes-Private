# Chinampa

## Coexistence with gather (distilled)

One RTS world. One faction wallet. One worker shell. Two resource machines.

- Shared: `ResourceWallet`, resource bar, worker body, exclusive assign via `RtsWorldSim`, walk (`rts/jobs/walker.py`), haul (`rts/jobs/haul.py` + `Carry`), `village_hearth` lookup, `RtsWorldSim.tick`.
- Separate: gather = depleting `ResourceNode` + `GatherController`. Farm = growing plots in `rts/farm` (spoil / sink / blight). Not a node. Controllers stay three FSMs.
- Assign: `_release` then one of `assign_gather` / `assign_tend` / `assign_build`. `worker.job` names the active one. One tender per block; a second Tend replaces.
- New job later: one entry in `_job_controllers` and one `assign_x`. Only `world_sim.py` calls `*_controller.assign(`.
- Hold: no dropoff → gather `HOLDING` / tend `HOLD`, keep `worker.carry`, retry pick each tick. Tend does not cut while the bundle is full and holding.
- Balance: mouths vs all food sources on one sheet. Chinampa aims ~3.8 food/min (band 3.2–4.6). Do not widen the band to hide a generous clock.
- Plan: `~/.cursor/plans/rts_gather_farm_unify.plan.md`. First-slice plan: `chinampa_first_farm_48a8a177.plan.md`.

## Method

Jungle building `chinampa` in `levels/tmx/rts_buildings.json`. One block, six plots, one tender. Plots tick in `world_sim.tick` (not inside TendController). The tender dredges, sows, cuts, clears blight, and hauls food to `village_hearth`.

Durations (seconds): sown 300, standing 360, ripe window 45, mud sink 90, failed standing 60, spoil 30. Actions: dredge 8, sow 3, cut 4, clear 1.5. Yields: full 9, thin 4, failed 0. Weights 0.60 / 0.25 / 0.15. Bundle of 2 sheaves. `clock_scale` 1 in the economy test. Reach: gather/tend 90, build 14.

The watch scene (`chinampa_walk`) does not use those durations. It keeps the same states and yields, and sets dredge 0.4, sow 0.25, cut 0.35, clear 0.2, sown 2.5, standing 3.0, ripe window 6, mud sink 20. Intended first cut ~15–20s. Shipped action/grow JSON unchanged; `bankMargin` 64 is shared.

Derivation aimed at ~3.8 food/min. Expected food per attempt = 0.6*9 + 0.25*4 = 6.4. Expected seconds = 0.15*304.5 + 0.85*667 ≈ 613. Six plots: 6 * 6.4 / 613 * 60 ≈ 3.8. Four jungle mouths drain 3.2/min (0.8 each).

The block is an obstacle. Bank points sit `bankMargin` (64) pixels south of `rect.bottom` so jungle worker walk-grid probes clear the footprint. No hearth: the worker holds the bundle and does not cut. A later hearth is picked up on the next haul look-up. Plots advance via `ChinampaBlock.tick` from `world_sim` only — sprite `update` is a no-op (Ysort also calls it). Tend sows mud before dredging more sunk.

```text
cd C:\Users\Douglas\Pixel-Realm-chinampa
Code\sprite_venv\Scripts\python.exe -m pytest tests\rts -q
```

Watch (user judges):

```text
cd C:\Users\Douglas\Pixel-Realm-chinampa\Code
sprite_venv\Scripts\python.exe rts_validation.py --scenario chinampa_walk --layout-dir ../levels/benchmark --hold-seconds 0
```

Same window, via pytest (skipped unless named):

```text
sprite_venv\Scripts\python.exe -m pytest ..\tests\test_chinampa_play.py
```

`chinampa_walk` is not in the default validation list.

Open (not this pass): wallet food/min uses wall-clock; gather/tend/build state fields still separate on the worker; tend haul uses `move` anim not `haul_ice`; food-band retune.

## Known errors

- `test_gather_paths_around_wall` fails (food 0). Pre-existing on main relative to this branch; do not “fix” by changing reach or numbers.
- Watch scene: user must judge after unify (s7). Earlier: JobDriver ignored tend; reach 16px; straight-line bank detour. Shared walker replaces the detour.
- 2026-12-02 watch: food 0, mud re-sank while dredging. Cause: (1) `ChinampaBlock.update` double-ticked with Ysort; (2) `bankMargin` 10 put bank cells in the jungle worker blocked pad → 11-waypoint loops; (3) tend preferred dredge over sow so mud expired. Fixed: `tick` only, margin 64, sow-before-dredge, watch mud sink 20.

## Log

- 2026-11-21: first-slice chinampa tests; seed 1 economy 4.07 food/min (band 3.2–4.6).
- 2026-12-01 s0: baseline `pytest tests\rts` → 101 passed, 1 failed (`test_gather_paths_around_wall`).
- 2026-12-01: committed first slice `d9d914ee`, then Unify jobs s1–s6 on `feat/chinampa`.
- 2026-12-01 s6: `test_tend_on_a_real_grid_delivers_food` and `test_assign_is_exclusive_across_gather_tend_build` pass. Full `tests\rts` still 101 passed / 1 failed (wall).
- 2026-12-02: enabled `rts` in `debug_logging.json`; watch log `Code/logs/chinampa_watch_debug.txt` + `rts.log` showed dredge→re-sink and long bank paths.
- 2026-12-02 after fix: headless `chinampa_walk` 25s → food 18 by ~9s, 54 by ~16s (`chinampa_watch_debug.txt`). Timeout is expected (watch never self-passes).

## Tried and dropped

- 20s stages and yields of full 12 / thin 5. ~50 food/min vs 3.2 drain. Dropped.
- Folding chinampa into `ResourceNode` / gather. Wrong for growth and spoil.
- Tend straight-line move with no path (bank detour): never arrived around the block; replaced by shared walker.
