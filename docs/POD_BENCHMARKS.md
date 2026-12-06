# Pod benchmarks

What a pod step should take, and what each run took. Rules: [POD_RULES.md](POD_RULES.md). Two tables: **Benchmarks**
(one reference per step) and **Runs** (one row per step run, appended, never rewritten; only `note` may be completed).

## How to read and write it
- **cost** is time per unit, always "lower is better": GPU steps in **GPU-s per unit** (wall s x GPUs / units, so one
  GPU or four compare directly), transfers in **s per MB**, one-off steps (setup) in **s per run**.
- **ratio** = the run's cost / its benchmark's cost. 1.00 = as expected; over 1.25 = report it (POD_RULES.md).
- **route** (transfers): `direct` (scp on the exposed TCP port) or `proxy` (ssh.runpod.io, base64). A transfer is
  always compared with the direct benchmark: a proxy transfer shows as slow, on purpose.
- **basis**: `measured` (from a logged run) or `estimate` (a planned number, never run). An estimate is replaced by the
  first clean measured run of that step; the old row is kept, marked `replaced by <id>`.
- A benchmark is the best clean measured run on that hardware, not an average: a faster clean run replaces it. A method
  change (other model, settings, tile size) is a new step name, not a new benchmark of the old one.
- **wall**: from the step's start command to its done line, failures included; time the pod spends waiting on the
  user is not in it: it is its own row, step `idle`.
- **outcome**: `ok`, `failed` (wall = time lost), `stopped` (stopped on purpose). Failed rows count in the report, not
  in the benchmark.
- **usd**: money for the step when known: an API's charge, or pod $/h x wall. Blank when unknown.

## Benchmarks
| id | pipeline | step | hardware | unit | cost | basis | source |
|---|---|---|---|---|---|---|---|
| LU-P1 | level_upscale | pass1 (Flux + jasperai 0.6, 1408 tiles) | A40 | tile | 61 GPU-s | measured | 07/02 full level, 220 tiles, 3.7 h on 1 x A40 (level_upscale/NOTES.md) |
| LU-RD | level_upscale | redraw (recipe b2, refine tiles) | A40 | tile | 72 GPU-s | estimate | RUNBOOK: ~15 min for ~25 tiles on 2 GPUs |
| LU-DET | level_upscale | detect (Qwen2.5-VL-7B, all keywords) | A40 | run | 300 s | estimate | RUNBOOK: ~5 min |
| LU-SET | level_upscale | setup (pod_setup.sh, models on a fresh volume) | A40 | run | 900 s | estimate | RUNBOOK: ~15 min |
| XFER | any | transfer | any | MB | 0.067 s | measured | 2026-12-04: Sunspine pass 1, 373 MB in 25 s, direct scp |
| LEO-WL | world_levels | Leonardo whole level, one call (x4, <= 105 MP) | API | call | not timed | measured (cost only) | 2026-12-06: 07/01, $2.79 |

## Runs
| date | pipeline | step | subject | hardware | route | units | wall | cost | bench | ratio | outcome | usd | note |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ≤2026-12-02 | level_upscale | pass1 | 07/02 full level | 1 x A40 | | 220 tile | 3.7 h | 61 GPU-s | LU-P1 | 1.00 | ok | | all tiles, no land skip |
| 2026-12-04 | level_upscale | transfer get | Sunspine pass1.png | | direct | 373 MB | 25 s | 0.067 s | XFER | 1.00 | ok | | |
| 2026-12-06 | world_levels | Leonardo whole level | 07/01 | API | | 1 call | | | LEO-WL | | ok | 2.79 | studio button; time not logged |
| 2026-12-06 | level_upscale | transfer put | 07/01 Leonardo input | | proxy | 40.5 MB | | | XFER | | failed | | x2; pod was off ("container not found", hidden by pod.py's "FAILED piece 0"); proxy used without asking for the direct line |
