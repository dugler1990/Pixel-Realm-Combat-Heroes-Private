# Plan: studio clean-up: one of each (repo, pod, keys, status, readers, limits), a bug first

Status: 2026-12-01, built (tests and headless Edge; not yet used on real data). Branch `feat/leo-cells`
(worktree `C:\Users\Douglas\Pixel-Realm-leo-cells`).
Read first: `PROCESS_level_studio.md`, `PLAN_studio_tabs.md` (built), `PLAN_leo_cells.md`.

## Why
Building the Leonardo cells, the Flux method and the tabs left parallel implementations: the same
thing done in two or three places (pod connection, keys, background status, JSON readers, size limits,
the Leonardo "upscale one picture" step, pod install code), and one real bug (Add to menu writes into
the wrong repo). Each item below ends with one implementation and its callers moved to it. Nothing
here changes what a level looks like or any tested setting.

## Rules that do not change
- The final size is set at Scale; Cells and Flux flows are unchanged inside.
- No tuning numbers or settings change; constants only move to one home.
- Each item is its own commit, with the tests listed under it passing before the next starts.

## Order
9 (bug) -> 10, 11, 12 (small, safe) -> 4, 5, 6 with 13 (one status, one pod, one keys area)
-> 7, 8 -> 14. Numbers are the chat list's.

## 9. Add to menu writes into the `--repo` folder (bug)
- Today: `review_web._publish_playable`, `taken_slots(REPO)`, `find_existing(REPO, slug)` and
  `menu_info["repo"]` use `review_web.REPO` = the repo the code runs from. The studio run from the
  worktree with `--repo <main>` would write the playable level into the worktree.
- Change: `ReviewPage(..., repo=...)` (default `REPO`, so `review_page` on its own is unchanged); the
  studio passes `self.repo` (its `--repo`) wherever it makes a page (`open_review`, `_page`).
  `_publish_playable(png, slug, title, slot, repo)`; `slots_fn(self.repo)`, `existing_fn(self.repo, slug)`.
  The Build tab's note names that repo (already shown from `menu_info["repo"]`).
- Tests: a studio on a tmp repo publishes into `<tmp>/levels/Frostreach/<slug>` (publish faked at the
  `_build_and_register` call), slots and existing read from that repo; `review_page` alone still uses
  `REPO`.

## 10. One Leonardo "upscale one picture exactly"
- Today, twice: `image_client.LeonardoImageClient._upscale` (cells) and
  `flux_run.FluxRuns.make_leonardo_input` (whole level) each shrink, upload, call
  `leonardo_api.upscale_image`, check the returned size and convert Leonardo's JPEG bytes to PNG.
- Change: `leonardo_api.upscale_exact(picture, sent_size, factor, creativity, dest, config, enlarge_to=None)`:
  resize with Lanczos to `sent_size`, upload as PNG, upscale, refuse a return other than
  `sent_size x factor` naming both sizes, write `dest` as PNG (enlarged to `enlarge_to` when given, the
  cells' detail < 1). Returns `upscale_image`'s record plus the sizes. Both callers use it; their own
  copies go.
- Tests: the existing client tests and `test_flux.py`'s Leonardo test pass unchanged; one test of
  `upscale_exact` (wrong size refused, JPEG in -> PNG out, enlarge).

## 11. gpt-image-2's limits in one place
- Today: `studio.MODEL_MAX_EDGE` / `MODEL_MAX_PIXELS` (3840 / 8,300,000), `openai_api.MAX_EDGE` /
  `MAX_PIXELS`, and the `make_grid_plan` command-line check (which imports `openai_api`'s).
- Change: `openai_api`'s constants are the only ones; `studio.fits_model` and its messages import
  them. If the two pairs differ today, stop and ask which is right before changing either.
- Tests: `test_auto_grid_matches_the_documented_canvases` and the Leonardo grid tests pass unchanged.

## 12. One JSON file reader
- Today: `state_store.read_json` (raises on a missing file), `studio._read_json_file` and
  `FluxRuns._json` (missing -> {}), plus `json.loads(path.read_text())` inline in `studio.py`.
- Change: `state_store.read_json(path, missing=None)`: with `missing={}` a missing file gives `{}`.
  The studio and `flux_run` use it; `FluxRuns` keeps its lock around it (a record is rewritten while
  the page reads it). `_read_json_file` goes; inline readers of optional files move to it.
- Tests: all suites pass; one test of `missing`.

## 13 with 6. One status for all background work
- Today: the studio's command slot (`Studio.start`, `self.job: RunProgress`), the review page's own
  `RunProgress` (its commands do not show in the studio header), and the Flux follower threads
  (`FluxRuns.live`, shown only in the Flux panel).
- Change: one `RunProgress` for the server, owned by the studio and handed to every `ReviewPage` it
  makes (`ReviewPage(..., progress=...)`; `review_page` alone keeps its own). One command at a time as
  now. Long runs are separate from the slot: `Studio.status()` adds `runs`: one line per run being
  followed ("Flux frostreach_frame_07_02_flux: 37/220 tiles, ~2.4 h left"), from `FluxRuns.live`.
- Header (`web/studio.html`, and `web/review.html` when served by the studio): the running command as
  today, plus the followed runs, on every tab.
- Tests: a review-page command started from the studio shows in `Studio.status()`; a followed Flux
  run (fake pod) shows in `status()["runs"]`; one command at a time still refused with 409.

## 4. One pod connection, in the top bar
- Today: one shared session (`FluxRuns.pod`, handed to the review page) behind two forms: the Flux
  panel's Connect and the review page's Upscale / Blend Connect.
- Change: the session moves to the studio (`Studio.pod`, a `_PodSession`), used by `FluxRuns` and the
  review pages. Top bar: "Pod: <host> / not connected" and Connect (one SSH line box, opens on click).
  The Flux panel's and the review page's Connect forms go; their buttons say "connect the pod first"
  (top bar) when it is not. Disconnect in the same place. `review_page` run alone keeps its form.
- Tests: connecting once serves Flux and the review page's seam blend (fake remote); the old routes
  (`/api/studio/flux/connect`, the review page's `pod/connect` under the studio) answer with the
  top-bar route or are removed, as the page no longer calls them.

## 5. All keys in the top bar
- Today: OpenAI and Leonardo in the top bar; the Hugging Face token in the Flux panel
  (`/api/studio/flux/token`).
- Change: "HF token from clipboard" and its state ("HF token set / not set") in the top bar beside
  the others, through `/api/studio/key {"which": "hf"}` (`KEYS` gets `hf`, checked as `hf_...`); the
  token still kept in memory only (`FluxRuns.token`), never returned, only in the install script's
  environment. The Flux route goes.
- Tests: the token test moves to the key route; never in a response.

## 7. Cell model settings: tested labels and saved on change
- Today: Leonardo cell factor / detail / padding / creativity have no tested marking; they are saved
  only into `grid.json` at Lay grid (the page loses them on reload before that).
- Change: marked "tested" / "untested" as for Flux. Tested = the pad test's values (2026-12-01,
  `LEO_PAD_TEST`): factor 3, detail 1, padding 256 px sent, creativity low. The defaults stay as built
  (factor from map / composed: 6 on 07/02, so it shows "untested" until a real run tests it). Saved on change into
  `<folder>/cells_settings.json`; Lay grid reads them; `grid.json` still records what the grid used.
- Tests: settings survive a reload (state route); Lay grid uses the saved ones.

## 8. One home for Leonardo's tested creativity
- Today: "low" as the cell model's default (`studio.cell_spec`) and `flux_upscale.LEONARDO_CREATIVITY`.
- Change: `leonardo_api.TESTED_CREATIVITY = "low"`, beside the other upscaler constants; both import it.
- Tests: the suites pass.

## 14. One shape for pod tools
- Today: HYPIR (`pod_upscale`), the seam pass (`seam_blend`) and Flux (`flux_upscale`) each write their
  own check script, install script, "ready" marker test and run-and-check-output code.
- Change: `pod_tool.py`: `PodTool(name, check_sh, setup_sh, ready_word="READY")` with `prepare(remote,
  label, secret=None)` (check, install once, the secret scrubbed from any error) and
  `run(remote, script, ok_word, timeout)` (raises with the output's tail). The three modules keep their
  scripts and settings and use it. Behaviour unchanged.
- Tests: `test_pod_upscale.py`, the seam blend tests and `test_flux.py` pass unchanged; one test of
  `PodTool` (install skipped when ready, secret never in an error).

## Out of this
- `PLAN_cell_scaling_ui.md` part 1 (stretch control with a live choices table): its own plan, later.
- Any change to the Cells or Flux results, settings or sizes.

## Docs
`PROCESS_level_studio.md`: top bar (keys, pod, runs), the repo Add to menu writes into, Log per item.

## Log
- 2026-12-01: plan written from the chat list (items 4-14), as agreed.
- 2026-12-01: built, one commit per item: 9 18498e5d, 10 2f6e5383, 11 e1c01e13 (same values in both
  copies: 3840 / 8,300,000), 12 a7fa57b7, 13+6 3567dad1, 4 05373232, 5 230caa9f, 8 88acb73a (before 7,
  which uses it), 7 96060137, 14 8c1b45d0. Choices made while building: `pod_upscale.connect_session`
  takes the parsed target (a proxy Connect line is asked once, not twice); the review page alone keeps
  its own Connect forms and status; under the studio its forms hide (CSS injected by the studio) and a
  note points to the top bar; `pod_tool` is imported inside `prepare_pod` (it builds on `pod_upscale`).
  Suites: studio, flux, tabs, review, pod, edge colour: 102 passed. Headless Edge on a fake repo: top
  bar shows OpenAI / Leonardo / HF keys, pod state, runs; the Flux panel has no Connect or token; the
  cells panel restores saved settings and shows "factor 6 (tested 3)"; the review page under the
  studio hides its pod forms.
