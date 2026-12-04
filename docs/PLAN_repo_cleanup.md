# Repo cleanup: big files out of git, fewer folders on disk (plan, 2026-12-04, for the user's check)

For an agent starting with no context. Read `AGENTS.md` and `docs/WORKTREES.md` first. Every step that changes
`main`, removes a folder or pushes needs the user's go for that step: this plan being approved is not that go.

Goal: git tracks code, text and the small files the game ships; big generated art is not tracked; the disk holds
only the folders in use. Fast and safe: nothing is deleted that exists in only one place, and git history is not
rewritten.

## How to work: slowly, and ask

Other agents are working in other folders while this runs. Nothing here is urgent: 514 GB is free.

Ask the user and wait, every time, before:
- the backup folder is created (D1), and before anything is copied into the main folder;
- the first worktree folder is removed: show the folder, the checks' results and the exact commands. After it,
  show the result. Then the other rows the user marked "remove" may follow one at a time without asking again,
  as long as every check passes;
- any commit on `main`, any push, any edit of `AGENTS.md` or `docs/WORKTREES.md`;
- anything this plan does not name.

Stop and tell the user, changing nothing more, when:
- a check fails or gives a number that is not the plan's (measure first: the numbers are from 2026-12-04);
- a file is found in one place only;
- a folder has uncommitted or untracked work, a file changed in the last 24 hours, a running process started
  from it (`Get-CimInstance Win32_Process | Where-Object CommandLine -like '*<folder name>*'`), or a server
  listed in `docs/DEV_SERVERS.md`: treat it as in use, whatever its row says;
- git refuses a command, or a file is locked.

Never: `--force`, `rm -rf` or `Remove-Item -Recurse` on a worktree folder, deleting a branch, `git gc`,
`git prune`, stash, reset, switching the main folder's branch, touching `Pixel-Realm-Combat-Heroes-Boss`,
editing a file inside another agent's folder.

One action at a time, its check right after it, its line in the process doc before the next.

## Facts (measured 2026-12-04, main = 0652e821)

Disk `C:`: 931 GB, 514 GB free.

| What | Size |
|---|---|
| One checkout of `main` (tracked files) | 3.1 GB, 12,844 files; 2.6 GB of it PNG |
| `.git` (one copy, shared by all worktrees) | 5.5 GB |
| Worktrees | 32 folders; 30 of them about 3.1 GB each = about 95 GB |
| Main folder `Pixel-Realm-Combat-Heroes-Private` | 24 GB (`generated` 13, `.git` 5.5, `levels` 3.4) |
| `Pixel-Realm-Combat-Heroes-Boss` (branch `dev_3d_boss`) | 93 GB: `generated\bosses` 77.5, `generated\pod_sync` 8.6. The data root (`OUTFIT_DATA_ROOT`) of the mesh pipeline: not a folder to remove |

Why the repo is big although `.gitignore` says art lives outside git: an ignore rule only keeps new files out. The
files committed before the rules (June to August 2026: bc6399d7, ec7a282f, f553fb74 and others) were never
untracked. `git rm --cached` was never run.

**Tracked although ignored: 1,240 files, 1,395 MB (44 % of a checkout).** List: `git ls-files -i -c --exclude-standard`.

| Folder | MB | Files | Rule | Who reads it |
|---|---|---|---|---|
| `generated/world_levels/frostreach_agent_04_07` | 415 | 438 | `.gitignore:36` | pipeline working state; named in 2 docs/configs |
| `generated/world_levels/frostreach_frame` | 389 | 496 | `.gitignore:36` | pipeline working state; named in plans |
| `levels/Frostreach/expanse` (`export/painted_4k_leonardo` 309, `export/sam3_obstacle` 192, `generated_bootstrap` 42, `background.png` 19, `export/collision_leonardo` 8) | 570 | 249 | `:49-52`, `:89` | **the game: level 10** (`Code/level_layouts.py:12`) |
| `generated/painted/frostreach_ice_wall_gate_clean` | 20 | 9 | `:17` | `levels/Frostreach/ice_wall_gate/level_art_manifest.json` |
| `__pycache__/*.pyc` under `tools/painted_map_pipeline`, `tests/painted_map_pipeline` | 0.3 | 46 | `:8` | nothing |
| `tile_image.png` (repo root) | 0.3 | 1 | `:55` | `tiled/tmx_import_test.py`: **stays tracked** |
| `Code/logs/.gitkeep` | 0 | 1 | `:11` | keeps the log folder in a new checkout: **stays tracked** |

The opposite case, already true today: art that is ignored and untracked (the other painted levels, 70 files,
1.5 GB, and `generated/` in the main folder) exists **only in the main folder**. Worktrees get it by hard link
(`docs/WORKTREES.md` step 2). There is no second copy.

Tracked, not ignored, and probably not needed in git (step 4 decides, nothing here is checked yet):
`Graphics/barb (copy)` 122 MB (no code names it), `repo_assets` 114 MB (README gifs, 6 links), `tiled` 124 MB,
`image_assets` 120 MB, `generated/painted` 156 MB (painted.png is allowed by `:19`), `levels/Frostreach/*.png`
previews about 40 MB, `Graphics/barb_color_range_all_test` + `barb_connected_disk_work` 9 MB / 1,816 files,
`.~lock.notes.txt#`. Game data that stays: `Graphics/Monsters` 409, `Graphics/Props` 181, `Graphics/Meshes` 75,
`levels/Map8` 99 (level 8; one PNG is 82 MB, GitHub refuses files over 100 MB).

The worktree folders: table below.

Other: `git count-objects -v` reports 2 pack `.idx` files without a `.pack` and one `tmp_obj` file in `.git`.
Not looked into.

## The worktree folders, one by one (checked 2026-12-04, read only)

Each folder gets one of five actions. The Proposed column is a first sort, not a decision: git cannot tell a
finished task from a paused one, so **the user marks every row** and only rows he marks "remove" are touched.

- **Remove**: merged, clean, nothing only there, quiet for 12 days or more. `docs/WORKTREES.md` step 6; the
  branch stays.
- **Ask**: merged, clean, nothing only there, but a file changed this week: finished, or paused?
- **Rescue, then remove**: merged and clean, but holds files that exist nowhere else. Those go to the main
  folder (same path) and the backup first.
- **Decide**: unmerged and old, or with uncommitted work. The user picks: merge, leave, or drop.
- **Keep**: unmerged and active, or in use.

Columns: "Ahead" = commits main lacks. "Last file" = how long ago any file in the folder changed (`.git`, venv,
`__pycache__`, logs left out; a merge of main also counts). "Only there" = ignored files that are not in the main
folder at the same path and size.

| Folder (`Pixel-Realm-...`) | Branch | Ahead | Last commit | Last file | Only there | Proposed |
|---|---|---|---|---|---|---|
| carry-throw | feat/carry-throw | 0 | 11-22 | 12 d | 0 | Remove |
| characters | docs/characters | 0 | 11-14 | 20 d | 0 | Remove |
| damage-path | feat/stuck-arrows | 0 | 11-22 | 12 d | a log | Remove |
| dev-servers | docs/dev-servers | 0 | 11-22 | 12 d | 0 | Remove |
| entity-web-plan | docs/entity-web-plan | 0 | 11-14 | 20 d | 0 | Remove |
| ice-fog-combat | feat/ice-fog-combat | 0 | 12-03 | 12 d | a log | Remove |
| new-character | feat/new-character | 0 | 11-15 | 19 d | 0 | Remove |
| outfit-config | feat/outfit-config | 0 | 11-14 | 20 d | 0 | Remove |
| test-suite | feat/test-suite | 0 | 12-03 | 13 d | 0 | Remove |
| water-shaft | feat/water-shaft | 0 | 12-03 | 12 d | 0 | Remove |
| armour-batch | feat/armour-batch | 0 | 12-03 | 4 d | 0 | Ask |
| armour-hide | feat/armour-hide | 0 | 12-03 | 32 h | 0 | Ask |
| barb-clips | feat/barb-clips | 0 | 12-02 | 39 h | 0 | Ask |
| leo-cells | feat/leo-cells | 0 | 12-01 | 3 d | 0 | Ask |
| level-studio-source | feat/level-studio-source | 0 | 11-30 | 4 d | 0 | Ask |
| entity-web | feat/entity-web | 0 | 11-21 | 12 d | 12 files, 2 MB (`generated/entity_pipeline`) | Rescue, then remove |
| leo-level | feat/leo-level | 0 | 12-03 | 33 h | 28 files, 1,381 MB: **levels 14 and 15, whole folders** (`levels/Frostreach/frostreach_07_02_leo` 410, `frostreach_07_02_refined` 972). Not in the main folder. `weapons` hard-links level 15 from here; nothing else holds level 14 | Rescue, then ask |
| entity-starts | feat/entity-starts | 0 | 12-03 | 12 d | 340 files, 87 MB (`generated/entity_pipeline`); its merge was reverted on main (d47834b5) | Decide |
| ideas | docs/ideas | 0 | 11-09 | 19 d | 0; 1 uncommitted file | Decide |
| targeting | perf/targeting | 8 | 11-07 | 27 d | 19 files, 3 MB | Decide |
| elemental | refactor/elemental | 1 | 11-21 | 13 d | a log | Decide |
| footprints | feat/footprints | 0 | 12-04 | 4 h | 204 files, 5 MB | Keep (in use) |
| anim-suite | feat/anim-suite | 2 | 12-04 | 5 h | 0 | Keep |
| chinampa | feat/chinampa | 1 | 12-03 | 2 d | 0 | Keep |
| level-upscale | feat/level-upscale | 9 | 12-04 | 5 h | 137 files, 1,128 MB (`tools/painted_map_pipeline/level_upscale`) | Keep |
| mesh-wounds | feat/mesh-wounds | 3 | 12-03 | 23 h | 0 | Keep (read again at mesh pose step 3) |
| move-library | docs/move-library | 12 | 12-04 | 5 h | 0 | Keep |
| props-mode | feat/props-mode | 1 | 12-03 | 3 d | 0 | Keep |
| review-area-overlay | fix/review-area-overlay | 1 | 12-04 | 4 h | 0 | Keep |
| weapons | feat/weapons | 17 | 12-04 | now | level 15 art, hard-linked from leo-level | Keep (in use) |
| Combat-Heroes-Boss | dev_3d_boss | 0 | 12-03 | | the mesh pipeline's data, 87 GB | Keep (data root, never touched here) |
| Combat-Heroes-Private | main | | | | | Keep (main folder) |

As proposed: 10 removed = about 31 GB; 5 to ask = about 16 GB more; 2 after rescue; 4 for the user to decide.
How the last two columns were measured: `docs/PROCESS_repo_cleanup.md` gets the commands when the agent
measures again (walk the folder for the newest file time; `git ls-files --others --ignored --exclude-standard`
against the main folder for "only there").

## Decisions for the user

| # | Question | Proposed |
|---|---|---|
| D1 | Backup folder for the art, outside every repo folder | `C:\Users\Douglas\Pixel-Realm-asset-backup` (same disk: guards against a git or agent mistake, not a dead disk) |
| D2 | The action per worktree folder | the Proposed column of the table above as a first sort; the user marks every row |
| D3 | Rewrite history to shrink `.git` and GitHub (5.5 GB) | not now (step 5) |
| D4 | Git LFS | no: the rule in `.gitignore` is already "art outside git" |

## Steps

Order: 1 and 2 free the space and are quick. 3 is the repo fix. 4 and 5 are decisions, later.

**1. Back up the art that has one copy (D1).** No repo change.
- The 1,240 files, from git, so the backup is exactly what is tracked:
  `git -C C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Private archive --format=zip -0 -o <backup>\tracked_ignored_0652e821.zip HEAD generated/world_levels levels/Frostreach/expanse generated/painted tile_image.png`
- The ignored, untracked art of the main folder (`levels`, and what the user names under `generated`):
  `robocopy <main>\levels <backup>\levels /E /XJ /R:1 /W:1 /NFL /NDL` (3.4 GB).
- Check: the zip lists at least 1,193 files under the three folders (`tar -tf`); robocopy's summary shows 0 failed.

**2. The worktree folders (D2).** No commit. About 3.1 GB per folder removed.
- Measure the table again and show it to the user. The user marks every row. Only rows he marks "remove" are
  touched; "ask", "decide" and unmarked rows stay as they are.
- Rescue, where the row says so, on the user's go: for each "only there" file, a hard link in the main folder at
  the same path (`New-Item -ItemType HardLink`: no extra space, the same file in both folders) and a copy in the
  backup (`robocopy`, 0 failed). Check: file count and bytes equal in the three places. For leo-level that is
  levels 14 and 15: afterwards the main folder runs both (ask the user to look at one). leo-level is removed
  only after that look and his go.
- Per folder, just before removal, stopping at the first "no":
  - not in use (the signs under "How to work");
  - `git -C <folder> status --porcelain` is empty;
  - `git rev-list --count main..<branch>` is 0;
  - no ignored file is only there (measured again now, not from the table).
- Removal: `cmd /c rmdir <folder>\Code\sprite_venv` (the junction, not the venv), then
  `git worktree remove <folder>` (no `--force`; if it refuses, stop and say why). The branch stays.
- The first removal is a pilot: afterwards check the main folder's `Code\sprite_venv` is still there and still
  runs (`Code\sprite_venv\Scripts\python.exe -c "import pygame"`), the branch still exists, and show the user.
- `docs/DEV_SERVERS.md`: update if a removed branch had a server.
- Check: `git worktree list`; free space before and after (`Get-PSDrive C`).
- `AGENTS.md`, under "Leave the repo as you found it", so this does not build up again (on the user's go):
  "When your branch is merged to main and pushed and the user says the task is finished: ask to remove your
  worktree folder (docs/WORKTREES.md step 6). A folder is removed only on the user's go: merged does not mean
  finished."

**3. Untrack the ignored files.** One commit on `main`, in the main folder, with the user's go; then push.
- Before: main folder clean, on `main`, equal to `origin/main` after a fetch. No other agent mid-merge (ask).
- Before, tell the user who this reaches, and wait for his go: the commit changes nothing in another folder
  until that folder merges `main`; then git deletes these files there. Folders that use them: any that runs
  level 10, and the level pipeline's (`generated/world_levels`, `generated/painted`): today level-upscale,
  review-area-overlay, leo-cells, level-studio-source, leo-level. If one of those agents is mid-run, wait.
- In Git Bash (a PowerShell redirect writes a BOM or UTF-16 and breaks the list):
  ```
  cd /c/Users/Douglas/Pixel-Realm-Combat-Heroes-Private
  git ls-files -i -c --exclude-standard -z | grep -zv -e '^Code/logs/\.gitkeep$' -e '^tile_image\.png$' > "$TEMP/untrack.z"
  tr '\0' '\n' < "$TEMP/untrack.z" | wc -l          # 1,238
  git rm --cached -q --pathspec-from-file="$TEMP/untrack.z" --pathspec-file-nul
  git status --short | grep -v '^D ' | head           # nothing: only deletions are staged
  ```
- The two files that stay tracked are off the list (`Code/logs/.gitkeep`, `tile_image.png`). `.gitignore`: add
  `!Code/logs/.gitkeep` under `logs/` and `!/tile_image.png` under `/*.png`, so they are not listed again.
- Commit: "Untrack the files .gitignore already covers (1,238 files, 1.4 GB): art lives outside git."
- Check, in the main folder: every file of the list is still on disk (count = 1,238); `git ls-files -i -c
  --exclude-standard` prints nothing; `git status --short` is empty; tracked size
  (`git ls-tree -r -l HEAD`, sum of column 4) is about 1.74 GB; level 10 loads (ask the user to look, or start it
  and read the log); `pytest tests/painted_map_pipeline -q` gives the same result as before the commit (run it
  before, too).
- After the push, tell the user this, because it reaches every other folder: when a worktree merges `main`, git
  deletes these files from that folder. A folder that runs level 10 or the level pipeline links them back with
  `docs/WORKTREES.md` step 2 (they are now ignored files of the main folder, so that command covers them). A
  branch that changed one of these files gets a modify/delete conflict: keep the deletion.
- `docs/WORKTREES.md` step 2: change "70 files, 1.5 GB" to the new numbers.
- The text for the user to give the other agents after the push:
  "main no longer tracks the files .gitignore already covered (level 10's art under levels/Frostreach/expanse,
  generated/world_levels, generated/painted/frostreach_ice_wall_gate_clean). When you next merge main, git
  removes them from your folder. If your task reads them, link them back from the main folder with
  docs/WORKTREES.md step 2 (paths: levels, generated\world_levels, generated\painted). A modify/delete conflict
  on one of these files: keep the deletion and tell the user. Do not commit them again."
- From here the main folder holds the only working copy of these files (plus the step 1 backup, plus git history
  at 0652e821). Git treats ignored files as replaceable: never switch the main folder to an older commit and
  back (the files would be removed on the way back). `AGENTS.md` already forbids switching there.

**4. The tracked folders that are not ignored (later, the user decides per folder).** For each folder in the
list under Facts: who reads it (`git grep -l -F "<folder>"`), then one of: stays; moved to the backup folder
and untracked with a new ignore rule; deleted. Nothing is done before the user has the table with a proposal
per folder. Expected gain: up to about 0.7 GB more per checkout.

**5. History (D3): not now.** Steps 2 and 3 fix the disk: about 95 GB of worktrees becomes about 13 folders x
1.7 GB = 22 GB (if all 17 merged folders go). A history rewrite (`git filter-repo`) would only shrink the one shared `.git` (5.5 GB) and the
GitHub repo. It changes every commit id, needs every branch rewritten in the same run, every worktree made
again and a force push while other agents work. Look at it again when few branches are open. Until then old
versions of the art stay recoverable from history, which is what makes step 3 safe.

## Risks

- Step 3 run from a worktree other than the main folder: `git rm --cached` leaves the files only in the folder
  it runs in. Run it in the main folder, where the art is.
- A removed worktree held generated data nowhere else: the check in step 2, per folder, before removal.
- The backup is on the same disk (D1). A second disk or cloud copy is the user's call.
- `Pixel-Realm-Combat-Heroes-Boss\generated\bosses` (77.5 GB) is the biggest thing on the disk and is not in
  this plan: it is the mesh pipeline's data, ignored by git, with no copy checked. A separate look if wanted.

## Process doc

`docs/PROCESS_repo_cleanup.md`, kept as the steps run: Method, Known errors, Log (commands, counts, GB before
and after), Tried and dropped.
