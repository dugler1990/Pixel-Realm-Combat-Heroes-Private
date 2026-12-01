# Unify gather / tend / build jobs

Source of truth (detailed): `~/.cursor/plans/rts_gather_farm_unify.plan.md`
Folder: `C:\Users\Douglas\Pixel-Realm-chinampa` · branch `feat/chinampa`
Tests after every step: `Code\sprite_venv\Scripts\python.exe -m pytest tests\rts -q`

## Rule

One walker, one haul, one assign entry. Three controllers stay separate. Farms stay not-nodes. No number changes.

## Steps

| Step | Do | Commit |
|---|---|---|
| s0 | Ask: commit chinampa slice first? Baseline `pytest tests\rts` into NOTES Log | no |
| s1 | `rts/jobs/walker.py` + empty `__init__.py` (plan/step/clear; stuck on dt) | `Unify jobs s1: shared walker` |
| s2 | Gather, build, tend use walker; delete private move; fix path-field tests | `Unify jobs s2: port walks` |
| s3 | `rts/jobs/haul.py` + `Carry`; gather HOLDING if no dropoff; drop `_tend_carry` / `_delivery_*` | `Unify jobs s3: shared haul` |
| s4 | `world_sim` `_release` / `set_registry` / `worker.job`; only world_sim calls `*.assign(` | `Unify jobs s4: one assign path` |
| s5 | Farm grow tick in `world_sim.tick`; delete dead `GatherTask` | `Unify jobs s5: tick cleanup` |
| s6 | Real-grid tend delivers food; exclusivity gather/tend/build | `Unify jobs s6: grid + exclusive tests` |
| s7 | User watches `chinampa_walk`; do not self-prove | no |
| s8 | Update `NOTES_chinampa.md` | with last commit or its own |

## Guards

- Reach stays gather 90 / tend 90 / build 14. Stuck 2.0 s / 4 px. Chinampa clock unchanged.
- Path fail to a bank point: log and stop (likely `bankMargin` on a blocked cell). No teleport to pass watch.
- `grep` before deleting helpers. `GatherTask` only if unused.
- Not this pass: wallet wall-clock rates, one job-state object, tend `haul_ice` anim, food-band retune.

## Log

- 2026-12-01 s0: `pytest tests\rts -q` → **101 passed, 1 failed** (`test_gather_paths_around_wall`). That failure is the known pre-existing gather wall case; do not “fix” it by changing numbers. Waiting on user: commit the uncommitted chinampa first-slice as one commit, or leave it and start s1 on top?
