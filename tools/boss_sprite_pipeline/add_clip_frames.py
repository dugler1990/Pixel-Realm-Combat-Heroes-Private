"""Add clips to a body pack by writing their frames only: the mesh, its weights and the pack's first clips stay as
they are, at the frame numbers they have (PLAN_armed_in_game.md G3). Numpy and json only.

    python -m tools.boss_sprite_pipeline.add_clip_frames <pack dir> <frames.npz> <clips.json> --prove <frames.npz>
        [--dry-run]

<frames.npz>, <clips.json>: bake_clip_frames.py's bake of a `player_clips.py --more` blend, and that blend's json.
--prove: bake_clip_frames.py's bake of the blend the pack itself was exported from (player_clips.py's clips.blend).
         Every clip of it that the pack holds must equal the pack's stored frames within PROVE (the bake is the
         exporter's own matrix: this shows it on this rig before anything is written).
Stops, writing nothing, when: the bones are not the pack's (names, order, skeleton.json present); the proof fails;
the clips the pack keeps are not its first frames in one block.
A clip named in <frames.npz> that the pack already holds is replaced (run again after a change of picks).
Writes skin.npz (skin_mats, ranges; every other array as it was), pack.json (ranges, frames), clips.json (the new
clips' entries). body.json holds skin.npz's sha1: run bake_body_capsules after this, or he loads as a sprite.
Then clip_sets.py: it writes how the added clips play back into their clips.json entries (this replaces them).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

PROVE = 2e-7            # the proof's bound: float32 matrices built the same way (PLAN_armed_in_game.md step 2)
MESH = ("rest_pos", "rest_nrm", "uv", "indices", "joints", "weights")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pack", type=Path)
    ap.add_argument("frames", type=Path)
    ap.add_argument("clips", type=Path)
    ap.add_argument("--prove", type=Path, required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    if not (a.pack / "skeleton.json").is_file():
        raise SystemExit(f"add_clip_frames: {a.pack} has no skeleton.json")
    old = dict(np.load(a.pack / "skin.npz"))
    names = [str(n) for n in old["bone_names"]]
    stored = np.asarray(old["skin_mats"])
    ranges = json.loads(str(old["ranges"]))
    new, proof = np.load(a.frames), np.load(a.prove)
    for label, z in (("the new clips", new), ("the proof", proof)):
        if [str(n) for n in z["bone_names"]] != names:
            raise SystemExit(f"add_clip_frames: {label} are on other bones than {a.pack}")

    # the proof: this bake of the pack's own blend gives the pack's stored frames
    p_ranges, p_mats = json.loads(str(proof["ranges"])), np.asarray(proof["skin_mats"])
    shared = sorted(c for c in p_ranges if c in ranges)
    if not shared:
        raise SystemExit("add_clip_frames: the proof holds none of the pack's clips")
    worst = 0.0
    for c in shared:
        (lo, hi), (plo, phi) = ranges[c], p_ranges[c]
        if hi - lo != phi - plo:
            raise SystemExit(f"add_clip_frames: proof clip {c} has {phi - plo + 1} frames, the pack's {hi - lo + 1}")
        worst = max(worst, float(np.abs(stored[lo:hi + 1].astype(np.float64) - p_mats[plo:phi + 1]).max()))
    print(f"PROOF {len(shared)} clips ({', '.join(shared)}): worst difference {worst:.2e} (bound {PROVE:.0e})")
    if worst > PROVE:
        raise SystemExit("add_clip_frames: the bake does not reproduce the pack's stored frames; nothing written")

    n_ranges, n_mats = json.loads(str(new["ranges"])), np.asarray(new["skin_mats"], dtype=stored.dtype)
    info = json.loads(a.clips.read_text(encoding="utf-8"))
    kept = sorted((c for c in ranges if c not in n_ranges), key=lambda c: ranges[c][0])
    at = 0
    for c in kept:                                   # the kept clips: one block from frame 0, untouched
        if ranges[c][0] != at:
            raise SystemExit(f"add_clip_frames: kept clip {c} starts at {ranges[c][0]}, not {at}: the pack's kept "
                             "clips are not its first frames in one block")
        at = ranges[c][1] + 1
    out_ranges = {c: ranges[c] for c in kept}
    blocks = [stored[:at]]
    for c in sorted(n_ranges):
        lo, hi = n_ranges[c]
        if c not in info or info[c]["frames"][1] - info[c]["frames"][0] != hi - lo:
            raise SystemExit(f"add_clip_frames: {a.clips} does not describe clip {c} ({hi - lo + 1} frames)")
        out_ranges[c] = [at, at + hi - lo]
        blocks.append(n_mats[lo:hi + 1])
        at += hi - lo + 1
    mats = np.concatenate(blocks)
    print(f"KEPT {len(kept)} clips, frames 0..{out_ranges[kept[-1]][1] if kept else -1} unchanged; "
          f"ADDED {len(n_ranges)} clips, {at - len(blocks[0])} frames; the pack: {at} frames")
    for c in sorted(n_ranges):
        print(f"  {c}: {out_ranges[c]}")
    if a.dry_run:
        return

    old["skin_mats"], old["ranges"] = mats, np.array(json.dumps(out_ranges))
    np.savez_compressed(a.pack / "skin.npz", **old)
    again = np.load(a.pack / "skin.npz")
    for k in MESH:                                   # the mesh arrays read back as they were
        if not np.array_equal(again[k], old[k]) or again[k].dtype != old[k].dtype:
            raise SystemExit(f"add_clip_frames: {k} changed on write")
    for path, change in ((a.pack / "pack.json", {"ranges": out_ranges, "frames": int(at)}),
                         (a.pack / "clips.json", {c: info[c] for c in sorted(n_ranges)})):
        text = path.read_text(encoding="utf-8")
        data = json.loads(text)
        data.update(change)
        indent = 1 if text.startswith("{\n ") and not text.startswith("{\n  ") else 2
        path.write_text(json.dumps(data, indent=indent) + ("\n" if text.endswith("\n") else ""), encoding="utf-8")
    print(f"WROTE {a.pack / 'skin.npz'}: {at} frames, {len(out_ranges)} clips. Now: bake_body_capsules, then clip_sets")


if __name__ == "__main__":
    main()
