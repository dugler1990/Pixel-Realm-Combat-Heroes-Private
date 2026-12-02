# Move library: process

Plan: PLAN_move_library.md. Facts, commands, numbers.

## Method that works
From FINDINGS_kimodo_generation.md (2026-09-27); not yet re-proven for this plan.
- Prompt: one sentence, "A person ...", one behaviour, the return stated ("..., then returns to his guard").
  A style word is fine ("An angry person"). Body mechanics over character words. No creature words.
  The 112 barb `potential` clips used "A fighter / A kickboxer / A big man ..." instead; R2 keeps their prompts so
  only the pin changes.
- `Kimodo-SOMA-RP-v1` (pass it: `driver.py` defaults to SEED-v1.1), `--diffusion_steps 100`, cfg
  `separated 3.0 2.0`, fixed `--seed`, 3 samples per prompt.
- Cells: `kimodo/cells_*.json` (name, prompt, duration, samples, seed). `driver.py <cells.json> <model>` loads the
  model once (9-12 s a cell against ~80 s through the CLI, kimodo/README.md).
- Judge by eye on the anim web. Peak deg/frame and hip range only rank what to look at first.

## Known errors
| Symptom | Cause | Fix |
|---|---|---|
| results overwrite each other | `--output` is a stem: text after a dot is dropped | no dots in output names (NOTES_kimodo_api.md) |
| export dies: einsum size 77 vs 30 | `model.skeleton` is somaskel30; export needs somaskel77 | `skeleton.somaskel77` (NOTES_kimodo_api.md) |
| pins land on the wrong frames | `frame_indices` are absolute | build constraints for the clip's own frame count |
| hand pins change nothing (16 Nov) | noted: "stored as rotations, not positions"; suspect: pin files built on the 77-joint skeleton while `driver.py` loads them with the 30-joint one | R0, R1 |
| anchored clips go limp | FullBody pins all joints | R2 |

## Log
- 2026-12-02: plan written. Inventory: `index.json` 312 clips; barb tagged 214 (112 `potential`, 102
  `garbage`), 62 families among the 112. `index.json` prompt / model / duration null for all 312; prompts in
  `kimodo/cells_*.json`.
- 2026-12-02: reviewed by three agents (Sonnet; Opus medium; Opus extra high). Folded in with his answers:
  samples picked, not mixed; pose snap on every joint by rotation, position and heading kept; one current pose
  per character in the game; storage rules instead of a budget; game damage names; player hits with the mesh;
  input window and start frame; interrupt and loop kinds; R0 and R4 added; R1 measures pins from the npz.
  Out of scope by his call: two-handed grip, two-person moves, anim web naming.

## Tried and dropped
| Tried | Result | Why dropped |
|---|---|---|
| Kimodo prompt chaining (stance. action. stance) for returns and combos | best chain 46 above unchained, inside noise; 4 of 7 forms below it (FINDINGS §3) | chains go in the game (pose graph, §4) |
| FullBody anchor on start / end | hip travel cut 34-77 % at 2-8 s (FINDINGS §2) | R2 tests looser pins plus the pose snap |
| Model, guidance, steps sweeps | no effect above noise; 50 steps worse (FINDINGS §4) | fixed: RP-v1, separated 3.0 / 2.0, 100 steps |
| Creature / "drunk" wording | lowest scores of the run (FINDINGS §1) | dropped |
