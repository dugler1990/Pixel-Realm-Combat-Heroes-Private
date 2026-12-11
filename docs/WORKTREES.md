# Working on a branch in its own folder

Several agents work on this repo at once. A folder has one checked-out branch, so a `git switch` in
`C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Private` moves every agent working there, and their
uncommitted edits ride along onto whatever branch is now checked out.

A **worktree** gives a branch its own folder. It is not a clone: it shares this repo's `.git`, so a
commit made in either folder is in both at once. One branch per folder, one agent per folder.

When the user says "follow docs/WORKTREES.md for <task>", do the steps below in PowerShell from the
main folder. `<task>` is a short name such as `legion-ui`; use the branch prefix the repo uses for
that kind of work (`feat/`, `fix/`, `perf/`, `refactor/`).

## 1. Make the folder

```powershell
python tools\worktree_new.py <task>                        # branch feat/<task>
python tools\worktree_new.py <task> --branch fix/<task>
```

It starts from `main` and makes `..\Pixel-Realm-<task>`: about 300 MB, not 3.1 GB.

- Text files (code, json, tmx, docs) are checked out as usual. Edit and commit them as usual.
- Pictures and video (`png`, `gif`, `jpg`, `jpeg`, `mp4`) are not copied. Each is a hard link to the
  main folder's file. The ignored level art is linked the same way.
- `Code\sprite_venv` is a junction to the main folder's venv.

`git worktree list` shows every folder and the branch it has.

## 2. What the links mean

- A linked picture is the main folder's file, as the main folder has it now, not as your branch has
  it. A tool that edits it in place changes it in every folder.
- **A task that changes pictures uses a full folder**, not this one:

  ```powershell
  git worktree add -b feat/<task> ..\Pixel-Realm-<task> main
  New-Item -ItemType Junction -Path ..\Pixel-Realm-<task>\Code\sprite_venv -Target "$PWD\Code\sprite_venv"
  ```

- A picture is missing (it reached the main folder after your folder was made, or you merged `main`):

  ```powershell
  python tools\worktree_new.py --relink ..\Pixel-Realm-<task>
  ```

- A pipeline's ignored working files: add `--link generated\building_interiors` to either command.
- Never link a whole art folder as a junction: git deletes through it (in a test repo a merge
  removed the main folder's files). Never link the keys (`ppp`, `ppp.pub`).
- Never run `git sparse-checkout` in the folder. To get a full folder, make a new one.

## 3. Start the agent there

Run `code ..\Pixel-Realm-<task>` and start the agent in that window. An agent works in the folder it
starts in. Claude Code keeps its memory per folder: if the new session doesn't show the project's
memory, tell it to read
`C:\Users\Douglas\.claude\projects\c--Users-Douglas-Pixel-Realm-Combat-Heroes-Private\memory\MEMORY.md`.

## 4. Commit and push from that folder

```powershell
git push -u origin feat/<task>
```

## 5. Merge into main

Only with the user's go-ahead, every time. In `..\Pixel-Realm-main`, the one folder that has `main` checked
out (see `git worktree list`). If it is missing, make it with the script, never by hand:

```powershell
python tools\worktree_new.py --main
```

Then:

```powershell
git merge --no-ff feat/<task> -m "Merge feat/<task> into main."
git push origin main
```

Then bring the main folder up to the new main. It sits on main's commit, not on the branch (git allows a branch
in one folder only, and `..\Pixel-Realm-main` has it); nobody commits in the main folder. If git refuses because
of uncommitted changes there, stop and tell the user: never discard them.

```powershell
git -C C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Private switch --detach main
```

One exception, no need to ask: git refuses only because of new assets you committed in this merge (made in the
main folder, as "Where assets live" says), and each is byte-identical to main's (`git hash-object <file>` equals
`git rev-parse main:<file>`). Move those files out of the repo, switch, check git put them back the same, delete
the moved copies. Anything else blocking: stop and tell the user.

## 6. Remove the folder

After the merge:

```powershell
cmd /c rmdir ..\Pixel-Realm-<task>\Code\sprite_venv   # removes the junction, not the venv
git worktree remove ..\Pixel-Realm-<task>
git branch -d feat/<task>
```

Removing the folder deletes only the hard links; the art stays in the main folder.

## Where assets live

Pictures, video and built level folders (`levels/...`), tracked or not. Agreed with Douglas 2026-12-07.

1. Assets live in the main folder (`C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Private`, on main's commit,
   see step 5). One built elsewhere is put there as soon as it is noticed.
2. Every other folder only links to them (hard links, as `tools/worktree_new.py` makes).
3. A new level is published straight into the main folder.
4. Putting an asset into the main folder and linking it back needs no go-ahead: it changes nothing
   git tracks. A hard link is the same file under a second name; neither is "the copy".

A level folder not yet in `.gitignore` on the main folder's branch shows there as untracked until
its branch is merged.

## Rules

- Before editing, run `git branch --show-current` and check you're in your own folder.
- Don't `git switch` or `git checkout` in a folder another agent may be using; ask the user first.
- git won't check out a branch that's already checked out in another folder. That's the point.
