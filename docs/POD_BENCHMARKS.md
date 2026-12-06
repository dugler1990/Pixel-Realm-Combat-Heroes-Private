# Pod benchmarks

Every pod step is a **process** (one run, id `R####`) of a **process type** (what is done, id `<PIPELINE>.<STEP>`).
Rules: [POD_RULES.md](POD_RULES.md). Process types: one row each, with the text that says what they are and their
benchmark. Processes: one row per run, appended, never rewritten (only `note` may be completed).

## Fields
- **type id**: `<PIPELINE>.<STEP>`, e.g. `LU.PASS1`. A new kind of work (another model, settings, tile size) gets a new
  type id and its description before its first run; a type is never redefined.
- **unit / cost**: cost is time per unit, lower is better. GPU types: **GPU-s per unit** (wall s x GPUs / units, so 1
  GPU and 4 GPUs compare directly). Transfers: **s per MB**. One-off types: **s per run**.
- **bench**: the type's reference cost = the best clean measured process of that type (its run id), else an estimate
  (`est.`, with where it comes from). A faster clean process becomes the new bench; the type row's bench is updated.
- **ratio** = the process's cost / its type's bench. 1.00 = as expected; reporting thresholds in POD_RULES.md.
- **route** (transfers): `direct` (scp on the exposed TCP port) or `proxy` (ssh.runpod.io, base64). Every transfer is
  compared with the direct bench: a proxy transfer shows as slow, on purpose.
- **wall**: start command to done line, failures included. The pod waiting on the user is its own process, `POD.IDLE`.
- **outcome**: `ok`, `failed` (wall = time lost), `stopped` (on purpose). Failed processes are reported, never a bench.
- **usd**: the API's charge, or pod $/h x wall; blank when unknown.
- **pod**: the RunPod pod id (from its Connect line), to find its logs; **log**: where the process's log is.

## Process types
| type id | description | unit | bench | bench from |
|---|---|---|---|---|
| POD.IDLE | A running pod with no GPU work (waiting on a transfer, on the user, on a fix). | min | 0 | - |
| XFER | One file to or from a pod. Subject says which file and which way. | MB | 0.062 s | R0010 |
| LEO.WHOLE | Leonardo Pro Upscaler Creative, one call on a whole level picture, largest factor <= 105 MP (x4 for 3648 x 2000), creativity low. API, not a pod. | call | not timed | R0003 (cost $2.79) |
| LU.SETUP | level_upscale `pod_setup.sh` on a fresh volume: ComfyUI, Flux.1-dev, jasperai ControlNet, Qwen2.5-VL-7B, one ComfyUI per GPU. | run | 900 s est. | RUNBOOK ~15 min |
| LU.SETUP.P1 | level_upscale `pod_setup.sh pass1_only` on a fresh volume: as LU.SETUP without Qwen (pass 1 only). | run | 126 s | R0008 |
| LU.PASS1 | level_upscale pass 1: Leonardo picture stretched to map size, Flux.1-dev + jasperai 0.6, 28 steps, 1408 tiles overlap 256, land tiles only. | tile | 61 GPU-s | R0001 |
| LU.DET | level_upscale detection: Qwen2.5-VL-7B yes/no gate then boxes, every keyword, every land view. | run | 300 s est. | RUNBOOK ~5 min |
| LU.REDRAW | level_upscale redraw of one run's refine tiles, recipe b2 (img2img 0.7 + jasperai 0.5, 28 steps), draw scale 1. | tile | 72 GPU-s est. | RUNBOOK ~15 min / 25 tiles / 2 GPUs |

## Processes
| id | date | type | subject | hardware | route | units | wall | cost | ratio | outcome | usd | pod | log | note |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| R0001 | Ã¢â€°Â¤2026-12-02 | LU.SETUP.P1 | level_upscale `pod_setup.sh pass1_only` on a fresh volume: as LU.SETUP without Qwen (pass 1 only). | run | 126 s | R0008 |
| LU.PASS1 | 07/02 full level | 1 x A40 | | 220 tile | 3.7 h | 61 GPU-s | 1.00 | ok | | | | all tiles, no land skip (level_upscale/NOTES.md) |
| R0002 | 2026-12-04 | XFER | get Sunspine pass1.png | | direct | 373 MB | 25 s | 0.067 s | 1.00 | ok | | | | |
| R0003 | 2026-12-06 | LEO.WHOLE | 07/01 | API | | 1 call | | | | ok | 2.79 | | frostreach_frame_07_01_leo/leonardo_whole/leonardo.json | studio button; time not logged |
| R0004 | 2026-12-06 | XFER | put 07/01 Leonardo input | | proxy | 40.5 MB | | | | failed | | h1vpa3cvjlga7i | | x2; pod was off ("container not found", hidden by pod.py's "FAILED piece 0"); proxy used without asking for the direct line |
| R0005 | 2026-12-06 | POD.IDLE | pod up until setup started | 1 x A40 | | 10 min | 10 min | | | ok | | bt6zexaanh5urh | | pod created 10:55 UTC, setup started 11:05: waiting on the HF token in the clipboard, then the direct-line failure (R0006) |
| R0006 | 2026-12-06 | XFER | put scripts (first contact, direct) | | direct | <1 MB | | | | failed | | bt6zexaanh5urh | | pod.py's direct mkdir / md5sum ssh calls had no StrictHostKeyChecking=accept-new: a new pod's host key refused them (exit 255). Fixed in pod.py |
| R0007 | 2026-12-06 | XFER | put 07/01 Leonardo input | | direct | 40.5 MB | 4.7 s | 0.116 s | 1.73 | ok | | bt6zexaanh5urh | | over 1.25: ~2 s fixed per file (mkdir + md5sum ssh round trips) on a small file; not the line's speed |
| R0008 | 2026-12-06 | LU.SETUP.P1 | 07/01 | 1 x A40 | | 1 run | 2.1 min | 126 s | 1.00 | ok | | bt6zexaanh5urh | /workspace/lu/setup.log | 36 GB of models in ~2 min; first bench of this type |
| R0009 | 2026-12-06 | LU.PASS1 | 07/01, Leonardo x4 input | 1 x A40 | | 68 tile | 70 min | 61.7 GPU-s | 1.01 | ok | | bt6zexaanh5urh | /workspace/lu/pass1_part0.log | draw 4194 s + blend 65 s; land tiles only (68 of 220) |
| R0010 | 2026-12-06 | XFER | get 07/01 pass1.png | | direct | 130.5 MB | 8.1 s | 0.062 s | 0.93 | ok | | bt6zexaanh5urh | | new bench (was R0002) |
