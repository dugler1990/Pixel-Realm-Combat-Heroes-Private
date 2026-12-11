"""Mark the packs made on a body's skeleton: "skeleton": "<stamp>" in each pack.json
(docs/ARCHITECTURE_mesh_pose.md R2; the stamp is the body's skeleton.json "stamp", export_skeleton.py).

    python -m tools.boss_sprite_pipeline.stamp_packs <body pack> [--mesh-root Graphics/Meshes] [--dry-run]

A worn piece or weapon is drawn and hit with its wearer's pose, so it must be skinned to the wearer's bones. A pack
gets the stamp only when that is proven: its bone names are the body's, in order, and every clip it stores is a
clip of the body's with the same frames (pieces are exported from the body's armature and clips, so the copies are
identical). The body may hold clips a piece does not: a piece is drawn with its wearer's pose, never its own frames.
Every other skinned pack under the mesh root is listed and left alone. Numpy only; no skin.npz is changed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
KEY = "skeleton"


def stamp_of(body_root: Path) -> str | None:
    """The stamp in a body pack's skeleton.json; None without the file."""
    path = Path(body_root) / "skeleton.json"
    return json.loads(path.read_text(encoding="utf-8"))["stamp"] if path.is_file() else None


def same_skeleton(body: dict, pack: dict) -> tuple[bool, str]:
    """(True, "") when `pack` (its skin.npz arrays) moves on `body`'s bones exactly; else (False, why)."""
    if "bone_names" not in pack or [str(n) for n in pack["bone_names"]] != [str(n) for n in body["bone_names"]]:
        return False, "other bones"
    a, b = np.asarray(body["skin_mats"]), np.asarray(pack["skin_mats"])
    if a.shape[1:] != b.shape[1:]:
        return False, f"motion on {b.shape[1]} bones, the body's {a.shape[1]}"
    mine, his = json.loads(str(pack["ranges"])), json.loads(str(body["ranges"]))
    if not mine:
        return False, "no clips"
    worst = 0.0
    for clip, (lo, hi) in sorted(mine.items()):
        if clip not in his:
            return False, f"clip {clip} is not the body's"
        blo, bhi = his[clip]
        if hi - lo != bhi - blo or hi >= len(b) or bhi >= len(a):
            return False, f"clip {clip}: {hi - lo + 1} frames at {lo} (of {len(b)}), the body's {bhi - blo + 1}"
        worst = max(worst, float(np.abs(a[blo:bhi + 1] - b[lo:hi + 1]).max()))
    return (True, "") if worst == 0.0 else (False, f"motion differs from the body's (max {worst:.2e})")


def write(pack_root: Path, stamp: str) -> bool:
    """Put the stamp in pack.json (the file's other text kept as it is). False when it was already there."""
    path = Path(pack_root) / "pack.json"
    text = path.read_text(encoding="utf-8")
    meta = json.loads(text)
    if meta.get(KEY) == stamp:
        return False
    meta[KEY] = stamp
    indent = 1 if text.startswith("{\n ") and not text.startswith("{\n  ") else 2
    path.write_text(json.dumps(meta, indent=indent) + ("\n" if text.endswith("\n") else ""), encoding="utf-8")
    return True


def stamp_new(pack_root: Path, body_root: Path) -> str | None:
    """For an exporter: stamp a pack just made on `body_root`'s skeleton. None when the body has no skeleton
    file. Stops when the new pack is not on the body's bones."""
    stamp = stamp_of(body_root)
    if stamp is None:
        return None
    ok, why = same_skeleton(np.load(Path(body_root) / "skin.npz"), np.load(Path(pack_root) / "skin.npz"))
    if not ok:
        raise SystemExit(f"stamp_packs: {pack_root} is not on the skeleton of {body_root}: {why}")
    write(pack_root, stamp)
    return stamp


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("body", help="the body pack, under the mesh root (barb)")
    ap.add_argument("--mesh-root", default=str(REPO / "Graphics" / "Meshes"))
    ap.add_argument("--dry-run", action="store_true", help="report only")
    args = ap.parse_args(argv)
    root = Path(args.mesh_root)
    stamp = stamp_of(root / args.body)
    if stamp is None:
        raise SystemExit(f"stamp_packs: {root / args.body} has no skeleton.json (export_skeleton.py)")
    body = np.load(root / args.body / "skin.npz")
    done, already, left = [], [], []
    for skin in sorted(root.rglob("skin.npz")):
        name = skin.parent.relative_to(root).as_posix()
        ok, why = same_skeleton(body, np.load(skin))
        if not ok:
            left.append(f"{name}: {why}")
        elif args.dry_run:
            done.append(name)
        else:
            (done if write(skin.parent, stamp) else already).append(name)
    print(f"stamp {stamp} ({args.body}){' [dry run]' if args.dry_run else ''}: {len(done)} stamped, "
          f"{len(already)} already, {len(left)} left alone")
    for line in left:
        print("  left:", line)


if __name__ == "__main__":
    main()
