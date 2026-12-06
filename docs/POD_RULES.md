# Pod rules (every pipeline)

Rules for any RunPod / GPU-box work by any agent. A pipeline's own pod details stay in its PROCESS doc
(e.g. `tools/boss_sprite_pipeline/PROCESS.md` §7, `tools/painted_map_pipeline/level_upscale/RUNBOOK.md`);
these apply on top. Timings go in [POD_BENCHMARKS.md](POD_BENCHMARKS.md).

## Access
- Key: the repo's `ppp`. RunPod's Connect line names `~/.ssh/id_ed25519`; it does not exist here.
- Before any file over ~10 MB moves: the direct line (`root@<ip> -p <port>`, "SSH over exposed TCP"), or the pod's
  `RUNPOD_PUBLIC_IP` / `RUNPOD_TCP_PORT_22` env. No direct line: ask the user for it before sending. The proxy is for
  commands and small files only.
- Any pod failure: run one plain command (`echo ok`, `nvidia-smi`) and read the raw output before retrying anything.
  "container not found" / "Connection refused" = the pod is off: say so, do not retry.

## Secrets
- HF token and API keys: from the user's clipboard, never printed, never in chat, never in a log. HF token deleted
  from the pod when its download is done.

## Billing
- The user starts and stops pods. GPU work done: **stop the pod** on its own line.
- A pod never waits on local work or on the user without saying so.

## Timings: measure, compare, report
- A new kind of pod work gets a process type (id + description) in [POD_BENCHMARKS.md](POD_BENCHMARKS.md) before
  its first run.
- Every pod step (setup, transfer, a GPU stage, a rerun, idle time) is a process: one row there when it ends, failed
  ones too, with its pod id and log.
- Compare its cost with its type's bench. Report to the user, unasked, in one line, before going on:
  - a ratio over **1.25** (slower than the benchmark by more than a quarter), with the cause if known;
  - any idle GPU time over **10 min** on a running pod (waiting on a transfer, on the user, on a failed step);
  - any failed or repeated step (the time and money it cost).
- A type with no measured bench: its first clean process becomes the bench; say so.
- Planning: quote times from the benchmarks table (rate x units), not from memory.
