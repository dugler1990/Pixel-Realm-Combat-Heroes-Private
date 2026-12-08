# Working in this repo

Several agents (Claude Code and Cursor) work here at once. These rules keep the repo clean
and leave the user in charge of it.

## Leave the repo as you found it
- Before you finish, run `git status` in every folder you touched. It must show only what you
  mean to leave there: nothing uncommitted that is yours.
- No leftovers: no uncommitted copies of work you committed elsewhere, no stashes, no scratch
  files in the repo, no half-done merges.
- If you can't leave it clean, stop and tell the user what is left and why.

## Your work, your branch, your folder
- Work on your own branch in your own worktree ([docs/WORKTREES.md](docs/WORKTREES.md)). Never
  edit files in a folder that has another branch checked out.
- Read the folder, asset and merge rules from main, never your folder's copy (it may be an old branch):
  `git show main:docs/WORKTREES.md`. Make folders only with `tools/worktree_new.py`, never by hand.
- Changes you didn't make belong to someone else. Never stage, commit, stash, reset, discard
  or delete them.

## Ask before changing shared state
- Get the user's go-ahead before: switching a branch in a shared folder, stash, reset, clean,
  discarding changes, deleting files you didn't create, merging, pushing, rewriting history.
- A question is not an instruction. When the user asks how to do something, answer it; don't
  do it.
- If the normal way is blocked (a folder is busy, a merge conflicts), stop and say so. Don't
  get around git with low-level commands (`commit-tree`, `update-ref`, temporary index files).
- Facing a decision about how the repo is handled (a workaround, leaving something behind):
  stop and tell the user first.

## The test suite
When the user says "test suite" or "test it in game", it means `Code/test_suite.py`: the
empty black benchmark arena (magenta walls, mesh hero) with scripted pass/fail scenes. Run
from `Code`: `python test_suite.py` (window) or `--headless`. Scenes, flags, how to add one:
`Code/PROCESS_test_suite.md`.
Not `rts_validation.py`: that runs in a real level (tmx map) for RTS and terrain, only when
asked. Not `interaction_validation.py`: no game window, resolver checks only.
Formerly named `combat_validation` (renamed 2026-11-22).

## Process docs
Every initiative keeps one: `PROCESS_*.md` or `NOTES_*.md` in its folder. Read it before
starting. Terse lines, no narrative: facts, commands, numbers.
- **Method that works**: exact steps, commands, settings to repeat.
- **Known errors**: symptom, cause, fix.
- **Log**: dated steps, commands, numbers.
- **Tried and dropped**, the doc's last section: every tool, model or approach tried for this
  task (e.g. multi-image TRELLIS), with result and why. One not tied to a task goes in
  `docs/TRIED.md`. Before proposing an option, search these for it; if it was tried, say so
  and what is different this time.

Maintain it as you go, don't just append: a retry with small changes merges into its existing
line; a wrong claim is replaced; what proved out moves into Method.

## Pods
Any RunPod / GPU-box work: [docs/POD_RULES.md](docs/POD_RULES.md) first. Every pod step's timing goes in
[docs/POD_BENCHMARKS.md](docs/POD_BENCHMARKS.md), compared with its benchmark; inefficiencies are reported unasked.

## Dev servers
New local web app, port change, or its branch merged/removed → update
[docs/DEV_SERVERS.md](docs/DEV_SERVERS.md).

## Say exactly where things stand
- End every task with: the branch, its commits, what is pushed, and anything left uncommitted
  and whose it is.
- Report checks as they were done: what you compared and how, not just "verified".
