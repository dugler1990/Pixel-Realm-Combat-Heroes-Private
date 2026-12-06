"""Write a character's bone roles for the game: <pack dir>/roles.json (docs/ARCHITECTURE_mesh_pose.md R3).

    python -m tools.boss_sprite_pipeline.export_roles <pack dir> --character <c>

Reads the character's roles file (tools/boss_sprite_pipeline/characters.py "roles"; relative to OUTFIT_DATA_ROOT,
the Boss folder, else this repo) and the pack's skeleton.json (export_skeleton.py). Numpy-free, no Blender.

roles.json (bone names, never numbers):
  stamp   the skeleton's stamp; the game refuses the file on another skeleton
  root    the root bone
  limbs   arm_l, arm_r, leg_l, leg_r -> the limb's first bone (upper arm, thigh). The limb is that bone and
          every bone under it in the skeleton (forearm, hand, fingers; shin, foot, toe): not listed here.
  hands   arm_l, arm_r -> the hand bone (the one a grip.json names)

The source file names an arm's bones shoulder (the collarbone), elbow (the upper arm), wrist (the forearm), hand;
a leg's hip (the thigh), knee, ankle, foot. Stops when a named bone is not in the skeleton, an upper arm is not
the collarbone's child, a thigh is not under the root, or a hand / foot is not under its limb's first bone.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ARMS, LEGS = ("arm_l", "arm_r"), ("leg_l", "leg_r")


def stop(msg):
    raise SystemExit(f"export_roles.py: {msg}")


def game_roles(source: dict, skeleton: dict) -> dict:
    """The game's roles from the character's roles file and its skeleton.json (both as loaded)."""
    names = [b["name"] for b in skeleton["bones"]]
    parent = {b["name"]: (names[b["parent"]] if b["parent"] >= 0 else None) for b in skeleton["bones"]}

    def under(bone, top):
        while bone is not None and bone != top:
            bone = parent[bone]
        return bone == top

    def named(limb, key):
        bone = (source.get(limb) or {}).get(key)
        if bone not in parent:
            stop(f"{limb}.{key} = {bone!r} is not a bone of the skeleton")
        return bone

    root = source.get("root")
    if root != names[skeleton["root"]]:
        stop(f"root {root!r} is not the skeleton's root {names[skeleton['root']]!r}")
    limbs, hands = {}, {}
    for arm in ARMS:
        first, hand = named(arm, "elbow"), named(arm, "hand")
        if parent[first] != named(arm, "shoulder"):
            stop(f"{arm}: {first} is not the child of the collarbone {named(arm, 'shoulder')}")
        if hand == first or not under(hand, first):
            stop(f"{arm}: the hand {hand} is not under {first}")
        limbs[arm], hands[arm] = first, hand
    for leg in LEGS:
        first = named(leg, "hip")
        if not under(first, root) or first == root:
            stop(f"{leg}: {first} is not under the root {root}")
        if not under(named(leg, "foot"), first):
            stop(f"{leg}: the foot {named(leg, 'foot')} is not under {first}")
        limbs[leg] = first
    for a in limbs:
        for b in limbs:
            if a != b and under(limbs[a], limbs[b]):
                stop(f"{a} ({limbs[a]}) is inside {b} ({limbs[b]})")
    return {"version": 1, "stamp": skeleton["stamp"], "root": root, "limbs": limbs, "hands": hands}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pack", help="the body pack's folder (Graphics/Meshes/barb)")
    ap.add_argument("--character", required=True)
    args = ap.parse_args(argv)
    sys.path.insert(0, str(TOOLS))
    import characters
    char = characters.load(args.character)
    rel = characters.need(char, args.character, "roles")
    source_path = Path(os.environ.get("OUTFIT_DATA_ROOT") or TOOLS.parents[1]) / rel
    pack = Path(args.pack)
    if not (pack / "skeleton.json").is_file():
        stop(f"{pack} has no skeleton.json (export_skeleton.py)")
    skeleton = json.loads((pack / "skeleton.json").read_text(encoding="utf-8"))
    out = game_roles(json.loads(source_path.read_text(encoding="utf-8")), skeleton)
    out["character"] = args.character
    out["made_by"] = f"tools/boss_sprite_pipeline/export_roles.py --character {args.character}: {rel}"
    with open(pack / "roles.json", "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
        fh.write("\n")
    print("ROLES_OK", pack / "roles.json", "stamp", out["stamp"], out["limbs"], out["hands"])


if __name__ == "__main__":
    main()
