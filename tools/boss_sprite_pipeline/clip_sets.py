"""Write a character's clip sets into his pack: which clips he plays while he holds a weapon of a style, how each
of those clips plays, each of his weapons' style (PLAN_armed_in_game.md G1, G2), and how long a switch of clip
blends (docs/PLAN_mesh_pose_step6.md). Json only, no Blender.

    python -m tools.boss_sprite_pipeline.clip_sets <character> [--dry-run]

Reads outfits/<character>/character.json: clips.sets ({style: {role: pack clip}}), clips.more (each entry's
optional play: {speed, loop, stretch}), clips.blend ({ms, to: {role: ms}}), and his weapon outfits' `style`
(outfits/<character>/<outfit>.json).
Writes in Graphics/Meshes/<clips_from>/:
  clips.json   "sets", "blend", and each clips.more clip's play fields (Code/player_mesh.py reads them)
  grips/<weapon>.json   "style", for each weapon outfit that has one and whose grip is installed
Stops, writing nothing, when: a set names a clip the pack does not hold; a set's move or run clip has no
travel_per_frame, or its jump no timing; a weapon's style has no set.
Run it again after add_clip_frames.py (that rewrites the added clips' entries in clips.json).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from tools.boss_sprite_pipeline import characters

REPO = Path(__file__).resolve().parents[2]
NEEDS = {"move": "travel_per_frame", "run": "travel_per_frame", "jump": "timing"}   # what the game reads of a role


def _write(path: Path, data: dict, was: str) -> None:
    """`data` as json at `path`, laid out as the file was (its indent, its last newline)."""
    indent = 1 if was.startswith("{\n ") and not was.startswith("{\n  ") else 2
    path.write_text(json.dumps(data, indent=indent) + ("\n" if was.endswith("\n") else ""), encoding="utf-8")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("character")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    c = characters.load(a.character)
    pack = REPO / "Graphics" / "Meshes" / characters.need(c, a.character, "clips_from")
    ranges = json.loads((pack / "pack.json").read_text(encoding="utf-8"))["ranges"]
    clips_text = (pack / "clips.json").read_text(encoding="utf-8")
    clips = json.loads(clips_text)
    sets = characters.clip_sets(a.character)
    more = characters.clip_more(a.character) if "more" in (c.get("clips") or {}) else []

    for e in more:                                           # how each added clip plays
        if e["name"] in ranges and e["name"] in clips:
            entry = {k: v for k, v in clips[e["name"]].items() if k not in characters.PLAY}
            clips[e["name"]] = {**entry, **(e.get("play") or {})}
    for style, roles in sets.items():
        for role, clip in roles.items():
            if clip not in ranges:
                raise SystemExit(f"clip_sets: set {style}: {role} is {clip}, which {pack.name}'s pack does not hold")
            need = NEEDS.get(role)
            if need and not (clips.get(clip) or {}).get(need):
                raise SystemExit(f"clip_sets: set {style}: {role} is {clip}, whose clips.json entry has no {need}")
    clips["sets"] = sets
    blend = characters.clip_blend(a.character)
    clips.pop("blend", None)
    if blend:
        clips["blend"] = blend
    print(f"BLEND {blend or 'none'}")
    for style, roles in sets.items():
        print(f"SET {style}: " + ", ".join(f"{role} -> {clip}" for role, clip in roles.items()))
        for clip in dict.fromkeys(roles.values()):
            play = {k: clips[clip][k] for k in characters.PLAY if k in clips[clip]}
            print(f"  {clip}: {ranges[clip][1] - ranges[clip][0] + 1} frames, play {play or 'as its role'}")

    grips = []                                               # (path, its text, its data with the style set)
    for path in sorted((characters.OUTFITS / a.character).glob("*.json")):
        o = json.loads(path.read_text(encoding="utf-8"))
        if path.name == characters.FILE or o.get("kind") != "weapon" or "weapon" not in o:
            continue
        style, grip = o.get("style"), pack / "grips" / f"{o['weapon']}.json"
        if style is not None and style not in sets:
            raise SystemExit(f"clip_sets: {path.name}: style {style!r} has no set in clips.sets ({sorted(sets)})")
        if not grip.is_file():
            print(f"WEAPON {o['weapon']}: style {style}, no grip installed")
            continue
        text = grip.read_text(encoding="utf-8")
        data = json.loads(text)
        data.pop("style", None)
        if style is not None:
            data["style"] = style
        grips.append((grip, text, data))
        print(f"WEAPON {o['weapon']}: style {style}")
    if a.dry_run:
        return
    _write(pack / "clips.json", clips, clips_text)
    for grip, text, data in grips:
        _write(grip, data, text)
    print(f"WROTE {pack / 'clips.json'} and {len(grips)} grip files")


if __name__ == "__main__":
    main()
