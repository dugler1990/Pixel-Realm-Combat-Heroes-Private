# Repo cleanup: big files out of git, fewer folders on disk (plan, 2026-12-04, for the user's check)

For an agent starting with no context. Read `AGENTS.md` and `docs/WORKTREES.md` first. Every step that changes
`main`, removes a folder or pushes needs the user's go for that step: this plan being approved is not that go.

Goal: git tracks code, text and the small files the game ships; big generated art is not tracked; the disk holds
only the folders in use. Fast and safe: nothing is deleted that exists in only one place, and git history is not
rewritten.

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

Worktrees whose branch has nothing main lacks and whose folder is clean (`git rev-list --count main..<branch>` = 0,
`git status --porcelain` empty), 2026-12-04: armour-batch, armour-hide, barb-clips, carry-throw, characters,
damage-path (`feat/stuck-arrows`), dev-servers, entity-starts (its merge was reverted on main, d47834b5: ask),
entity-web, entity-web-plan, footprints (an agent is working there: ask), ice-fog-combat, leo-cells, leo-level,
level-studio-source, new-character, outfit-config, test-suite, water-shaft. 19 folders. `ideas` has 1
uncommitted file. Not merged: anim-suite 2, chinampa 1, elemental 1, level-upscale 9, mesh-wounds 3, move-library
12, props-mode 1, review-area-overlay 1, targeting 8, weapons 15 commits ahead.

Other: `git count-objects -v` reports 2 pack `.idx` files without a `.pack` and one `tmp_obj` file in `.git`.
Not looked into.

## Decisions for the user

| # | Question | Proposed |
|---|---|---|
| D1 | Backup folder for the art, outside every repo folder | `C:\Users\Douglas\Pixel-Realm-asset-backup` (same disk: guards against a git or agent mistake, not a dead disk) |
| D2 | Which of the 19 merged folders go | all except footprints and any he names as in use |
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

**2. Remove the finished worktree folders (D2).** No commit. About 3.1 GB each; 17 folders is about 53 GB.
For each folder the user agreed to, in this order, stopping at the first "no":
- `git -C <folder> status --porcelain` is empty; `git rev-list --count main..<branch>` is 0.
- Its ignored files exist elsewhere: `git -C <folder> ls-files --others --ignored --exclude-standard` (leave out
  `__pycache__`, the `sprite_venv` junction, logs); every other file is present in the main folder at the same
  path with the same size, or is a hard link (`fsutil hardlink list <file>` shows more than one path). A file
  that is nowhere else: stop and tell the user (leo-level 6.9 GB, footprints 5.6, armour-hide 5.5, barb-clips
  5.5 hold more than a checkout).
- `git worktree remove <folder>` (no `--force`; if it refuses, stop and say why). The branch stays.
- A junction (`Code\sprite_venv`) is removed as a link: check the main folder's `Code\sprite_venv` is still
  there after the first removal before doing the rest.
- `docs/DEV_SERVERS.md`: update if a removed branch had a server.
- Check: `git worktree list`; free space before and after (`Get-PSDrive C`).

**3. Untrack the ignored files.** One commit on `main`, in the main folder, with the user's go; then push.
- Before: main folder clean, on `main`, equal to `origin/main` after a fetch. No other agent mid-merge (ask).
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
- From here the main folder holds the only working copy of these files (plus the step 1 backup, plus git history
  at 0652e821). Git treats ignored files as replaceable: never switch the main folder to an older commit and
  back (the files would be removed on the way back). `AGENTS.md` already forbids switching there.

**4. The tracked folders that are not ignored (later, the user decides per folder).** For each folder in the
list under Facts: who reads it (`git grep -l -F "<folder>"`), then one of: stays; moved to the backup folder
and untracked with a new ignore rule; deleted. Nothing is done before the user has the table with a proposal
per folder. Expected gain: up to about 0.7 GB more per checkout.

**5. History (D3): not now.** Steps 2 and 3 fix the disk: about 95 GB of worktrees becomes about 13 folders x
1.7 GB = 22 GB. A history rewrite (`git filter-repo`) would only shrink the one shared `.git` (5.5 GB) and the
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
