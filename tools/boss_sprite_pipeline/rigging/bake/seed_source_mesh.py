"""Fill anim_library/source_check.json with crossing method=mesh for every index clip.

Resume-safe: skips clips whose cache key already matches (VERSION + settings + file size/mtime).
Needs bpy (~24 s/clip → ~2 h for ~300). Writes after each clip.

From Pixel-Realm-anim-suite repo root:

  set ANIM_DATA_ROOT=C:\\Users\\Douglas\\Pixel-Realm-Combat-Heroes-Boss
  set PYTHONPATH=%CD%
  \"%ANIM_DATA_ROOT%\\tools\\boss_sprite_pipeline\\.venv-bpy\\Scripts\\python.exe\" ^
    -m tools.boss_sprite_pipeline.rigging.bake.seed_source_mesh

Optional args: clip ids (only those). --force redo even if key matches.
Then restart anim_web (or touch anim_library/index.json) so the page reloads the cache.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from ..blocks import paths
from ..blocks.settings import defaults
from ..map.checks import crossing
from .all import VERSION, source_problems


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    force = "--force" in argv
    only = [a for a in argv if a != "--force"]

    root = paths.data_root()
    lib = root / "generated" / "bosses" / "anim_library"
    index = json.loads((lib / "index.json").read_text(encoding="utf-8"))
    cache_path = lib / "source_check.json"
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}

    cross_s = defaults(crossing.SETTINGS)
    # force mesh even if defaults ever change; key must match bake/all.check_all
    cross_s["method"] = "mesh"
    rows = [r for r in index if not only or r["id"] in only]
    todo = len(rows)
    done = skipped = failed = 0
    t_all = time.time()

    for i, row in enumerate(rows, 1):
        cid = row["id"]
        rel = row.get("bvh") or ""
        path = root / "generated" / rel
        if not path.is_file():
            path = root / rel
        if not path.is_file():
            print(f"[{i}/{todo}] {cid}: MISSING {rel}", flush=True)
            failed += 1
            continue
        st = path.stat()
        key = [VERSION, cross_s["method"], cross_s["margin"], cross_s["mesh_cm"], cross_s["frames"],
               st.st_size, int(st.st_mtime)]
        hit = cache.get(cid)
        if not force and hit and hit.get("key") == key:
            skipped += 1
            print(f"[{i}/{todo}] {cid}: skip (cached)", flush=True)
            continue

        t0 = time.time()
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
            # source_problems with method=mesh (bpy in this process)
            probs = source_problems(text, row.get("source") or "soma", cross_s)
        except Exception as e:
            print(f"[{i}/{todo}] {cid}: FAIL {e}", flush=True)
            failed += 1
            continue

        cache[cid] = {"key": key, "problems": probs}
        cache_path.write_text(json.dumps(cache), encoding="utf-8")
        done += 1
        dt = time.time() - t0
        if not probs:
            print(f"[{i}/{todo}] {cid}: CLEAN  {dt:.0f}s", flush=True)
        else:
            best = max((p.get("depth_cm") or 0) for p in probs)
            print(f"[{i}/{todo}] {cid}: FLAG max {best}cm  {dt:.0f}s  "
                  f"{'; '.join(p.get('what', '') for p in probs)}", flush=True)

    print(f"DONE done={done} skipped={skipped} failed={failed} "
          f"elapsed={time.time() - t_all:.0f}s -> {cache_path}", flush=True)


if __name__ == "__main__":
    main()
