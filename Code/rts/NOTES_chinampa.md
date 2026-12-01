# Chinampa

## Coexistence with gather (distilled)

One RTS world. One faction wallet. One worker shell. Two resource machines.

- Shared: `ResourceWallet`, resource bar, worker body, exclusive assign, walk/haul/dropoff, `village_hearth` lookup, `RtsWorldSim.tick`.
- Separate: gather = depleting `ResourceNode` + `GatherTask`. Farm = growing plots in `rts/farm` (spoil / sink / blight). Not a node.
- Assign: gather cancels tend; tend cancels gather. One tender per block; a second Tend replaces.
- Balance: mouths vs all food sources on one sheet. Chinampa aims ~3.8 food/min (band 3.2–4.6). Do not widen the band to hide a generous clock.
- Unify next: farm walk/haul through the same JobDriver/reach gather uses. Keep the two controllers. Do not fold farm into gather.
- Plan: `~/.cursor/plans/rts_gather_farm_unify.plan.md`. First-slice plan: `chinampa_first_farm_48a8a177.plan.md`.

## Method

Jungle building `chinampa` in `levels/tmx/rts_buildings.json`. One block, six plots, one tender. Plots tick with no worker. The tender dredges, sows, cuts, clears blight, and hauls food to `village_hearth`.

Durations (seconds): sown 300, standing 360, ripe window 45, mud sink 90, failed standing 60, spoil 30. Actions: dredge 8, sow 3, cut 4, clear 1.5. Yields: full 9, thin 4, failed 0. Weights 0.60 / 0.25 / 0.15. Bundle of 2 sheaves. `clock_scale` 1 in the economy test.

The watch scene (`chinampa_walk`) does not use those durations. It keeps the same states and yields, and sets dredge 0.4, sow 0.25, cut 0.35, clear 0.2, sown 2.5, standing 3.0, ripe window 6. Intended first cut ~15–20s. Shipped JSON unchanged. Watch not proven on screen.

Derivation aimed at ~3.8 food/min. Expected food per attempt = 0.6*9 + 0.25*4 = 6.4. Expected seconds = 0.15*304.5 + 0.85*667 ≈ 613. Six plots: 6 * 6.4 / 613 * 60 ≈ 3.8. Four jungle mouths drain 3.2/min (0.8 each).

The block is an obstacle. Bank points sit `bankMargin` pixels south of `rect.bottom`. No hearth: the worker holds the bundle and does not cut. A later hearth is picked up on the next haul look-up.

```text
cd C:\Users\Douglas\Pixel-Realm-chinampa
Code\sprite_venv\Scripts\python.exe -m pytest tests\rts\test_chinampa.py -q
```

Watch (broken until shared shell is proven):

```text
sprite_venv\Scripts\python.exe rts_validation.py --scenario chinampa_walk --layout-dir ../levels/benchmark --hold-seconds 0
```

Same window, via pytest (skipped unless named):

```text
sprite_venv\Scripts\python.exe -m pytest ..\tests\test_chinampa_play.py
```

`chinampa_walk` is not in the default validation list.

## Known errors

- Watch scene: worker moves, strips stay `sunk`, hearth food stays 0 for minutes. Causes found so far: JobDriver ignored tend; reach 16px too tight; grid path walked off the bank. Partial fixes in tree; harvest still not proven. Next: shared gather walk/haul shell, then re-prove watch.
- No `lake_mud` on current maps: chinampa only appears via `chinampa_walk` or a spawned build site. Intentional for this slice.

## Log

- 2026-11-21: `pytest tests/rts/test_chinampa.py` — 12 passed. Seed 1, instant arrival, hearth on the bank, plots spread through one grow cycle, 60 simulated minutes: 4.07 food/min (band 3.2–4.6).
- 2026-11-21: Watch scene moved into the benchmark arena (magenta walls) and given short durations. First launches stood still / walked off bank.
- 2026-12-01: Watch re-run ~4 min, still all sunk, food 0. First-slice plan todos marked complete; watch proof and shell unify remain. Distilled coexistence + unify plan written.
- 2026-12-01 s0 unify baseline: `pytest tests\rts -q` → 101 passed, 1 failed (`test_gather_paths_around_wall`).

## Tried and dropped

- 20s stages and yields of full 12 / thin 5. Six plots on that cycle pay on the order of 50 food/min against a 3.2 drain. Dropped before this slice was built. The shipped clock is the minute-scale one above.
- Folding chinampa into `ResourceNode` / gather. Wrong model for growth and spoil. Keep separate machines, shared shell.
