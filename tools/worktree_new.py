"""Make a small worktree folder: text files checked out, pictures and video hard-linked from the main folder.

Run from anywhere inside the repo:
    python tools/worktree_new.py <task> [--branch fix/<task>] [--link generated/building_interiors]
    python tools/worktree_new.py --relink ..\\Pixel-Realm-<task> [--link ...]
    python tools/worktree_new.py --main

The folder is ..\\Pixel-Realm-<task> beside the main folder, on a new branch from main (default feat/<task>).
--main makes the merge folder ..\\Pixel-Realm-main on branch main itself, small and linked like the others.
What the links mean and when to use a full folder instead: docs/WORKTREES.md.
"""
import argparse
import os
import subprocess
import sys

LEFT_OUT = ("png", "gif", "jpg", "jpeg", "mp4")
PATTERNS = ["/*"] + [f"!*.{ext}" for ext in LEFT_OUT]
FLAG = "sparse.expectFilesOutsideOfPatterns"


def git(folder, *args, stdin=None):
    r = subprocess.run(["git", "-C", folder, *args], capture_output=True, input=stdin)
    if r.returncode != 0:
        sys.exit(f"STOP: git {' '.join(args)} in {folder}: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout.decode("utf-8", "replace")


def left_out_paths(folder):
    """(blob id, path) of every tracked file the sparse checkout left out of this folder."""
    rows = []
    for line in git(folder, "ls-files", "-s", "-t", "-z").split("\0"):
        if line.startswith("S "):
            meta, path = line.split("\t", 1)
            rows.append((meta.split()[2], path))
    return rows


def link_files(main, folder, extra):
    """One hard link per file from the main folder. Never replaces a file that is already there."""
    tracked = [path for _, path in left_out_paths(folder)]
    ignored = [p for p in git(main, "ls-files", "--others", "--ignored", "--exclude-standard", "-z", "--", *extra).split("\0") if p]
    made = size = 0
    absent = []
    for rel in tracked + ignored:
        src, dst = os.path.join(main, rel), os.path.join(folder, rel)
        if os.path.lexists(dst):
            continue
        if not os.path.isfile(src):
            absent.append(rel)
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.link(src, dst)
        made += 1
        size += os.path.getsize(dst)
    print(f"linked {made} files ({size / 2**20:.0f} MB, no extra space); "
          f"left out of the checkout {len(tracked)}, ignored files under {', '.join(extra)}: {len(ignored)}")
    if absent:
        print(f"not in the main folder, so not linked: {len(absent)}, e.g. {absent[:3]}")


def report(folder):
    rows = [(blob, path) for blob, path in left_out_paths(folder) if os.path.isfile(os.path.join(folder, path))]
    hashes = git(folder, "hash-object", "--no-filters", "--stdin-paths",
                 stdin="\n".join(path for _, path in rows).encode("utf-8")).split()
    other = sum(1 for (blob, _), got in zip(rows, hashes) if blob != got)
    own = 0
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not os.path.isjunction(os.path.join(root, d))]
        for name in files:
            st = os.stat(os.path.join(root, name))
            if st.st_nlink == 1:
                own += st.st_size
    print(f"folder's own size: {own / 2**20:.0f} MB")
    print(f"linked pictures that are not this branch's version (the main folder has another): {other} of {len(rows)}")
    print("git status:", git(folder, "status", "--porcelain").strip() or "clean")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("task", nargs="?", help="short name; the folder is ..\\Pixel-Realm-<task>")
    ap.add_argument("--branch", help="new branch, default feat/<task>")
    ap.add_argument("--relink", metavar="FOLDER", help="only add the links missing in an existing small folder")
    ap.add_argument("--link", action="append", default=[], metavar="PATH",
                    help="also link the main folder's ignored files under PATH (levels is always linked)")
    ap.add_argument("--main", action="store_true", help="the merge folder ..\\Pixel-Realm-main, on branch main")
    args = ap.parse_args()
    if sum(map(bool, (args.task, args.relink, args.main))) != 1:
        ap.error("give a task name, or --relink FOLDER, or --main")
    here = os.path.dirname(os.path.abspath(__file__))
    main_folder = os.path.dirname(os.path.normpath(git(here, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()))
    extra = ["levels"] + [p.replace("\\", "/") for p in args.link]

    if args.relink:
        folder = os.path.abspath(args.relink)
        config = git(folder, "config", "--worktree", "--list").lower()
        if "core.sparsecheckout=true" not in config or f"{FLAG.lower()}=true" not in config:
            sys.exit("STOP: not a small folder made by this script (sparse checkout or the setting is off)")
        link_files(main_folder, folder, extra)
        report(folder)
        return

    branch = "main" if args.main else args.branch or f"feat/{args.task}"
    folder = os.path.join(os.path.dirname(main_folder), f"Pixel-Realm-{'main' if args.main else args.task}")
    if os.path.exists(folder):
        sys.exit(f"STOP: {folder} exists")
    if not args.main and git(main_folder, "branch", "--list", branch).strip():
        sys.exit(f"STOP: branch {branch} exists")
    if "extensions.worktreeconfig=true" not in git(main_folder, "config", "--local", "--list").lower():
        sys.exit("STOP: extensions.worktreeConfig is not set in the shared config. Setting it changes every folder: ask the user.")
    # --main: branch main as it is (git refuses if another folder has it checked out); else a new branch from main
    git(main_folder, "worktree", "add", "--no-checkout", *([folder, "main"] if args.main else ["-b", branch, folder, "main"]))
    git(folder, "sparse-checkout", "set", "--no-cone", *PATTERNS)
    git(folder, "config", "--worktree", FLAG, "true")   # before any link: without it git unlinks them at the next merge
    git(folder, "read-tree", "-mu", "HEAD")
    link_files(main_folder, folder, extra)
    venv = os.path.join(main_folder, "Code", "sprite_venv")
    if os.path.isdir(venv):
        import _winapi
        _winapi.CreateJunction(venv, os.path.join(folder, "Code", "sprite_venv"))
        print("Code\\sprite_venv: junction to the main folder's venv")
    print(f"{folder} on {branch}")
    report(folder)


main()
