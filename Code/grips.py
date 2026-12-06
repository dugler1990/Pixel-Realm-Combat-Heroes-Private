"""A character's grip for a weapon (docs/ARCHITECTURE_mesh_pose.md R7).

Graphics/Meshes/<body>/grips/<weapon>.json, written by tools/boss_sprite_pipeline/weapon_attach.py: for each
hand on the weapon, the arm it belongs to (by role), its closed fingers, and for the hand that carries the
weapon the socket: where the weapon's grip space sits in the body's rest space. The pose places the weapon
with the hand's matrix x the socket (mesh_pose.hero_pose). The weapon's shape itself belongs to no character.
"style" (optional): the clip set he plays while he holds it (player_mesh.py; written from the weapon outfit's
`style` by tools/boss_sprite_pipeline/clip_sets.py).
"""
import json
import os

import numpy as np

FOLDER = "grips"
VERSION = 1

_FOUND = {}


def path_of(body_pack, weapon):
    """Where `body_pack`'s grip for the weapon pack named `weapon` ("weapons/sword") is kept."""
    return os.path.join(body_pack.root, FOLDER, weapon.rsplit("/", 1)[-1] + ".json")


def read(data, body_pack, weapon, source="grip"):
    """The grip in `data` (a grip file's content) as the pose takes it:
    {"id": the weapon's pack name, "size": the weapon's size on this body,
     "style": how he holds and moves with it ("sword_1h": his clip set of that name, player_mesh.py) or None,
     "hands": [{"role": arm, "hand": its hand bone's name, "fingers": {bone name: closed matrix},
                "socket": 4x4 or None}]}. Refused when it is for another skeleton or another weapon."""
    skeleton, roles = body_pack.skeleton, body_pack.roles
    if skeleton is None or roles is None:
        raise ValueError(f"{source}: {body_pack.name} has no skeleton or roles file")
    if int(data.get("version", -1)) != VERSION:
        raise ValueError(f"{source}: version {data.get('version')!r}, expected {VERSION}")
    if str(data.get("stamp")) != skeleton.stamp:
        raise ValueError(f"{source}: made for skeleton {data.get('stamp')!r}, {body_pack.name}'s is "
                         f"{skeleton.stamp!r}; re-run tools/boss_sprite_pipeline/weapon_attach.py")
    if data.get("weapon") != weapon:
        raise ValueError(f"{source}: it is the grip for {data.get('weapon')!r}, not {weapon!r}")
    hands = []
    for h in data["hands"]:
        if h["role"] not in roles.hands:
            raise ValueError(f"{source}: {body_pack.name} has no hand for {h['role']!r}")
        missing = sorted(set(h["fingers"]) - set(skeleton.names))
        if missing:
            raise ValueError(f"{source}: finger bones {missing} are not in the skeleton")
        socket = h.get("socket")
        hands.append({"role": h["role"], "hand": skeleton.names[roles.hands[h["role"]]],
                      "fingers": {bone: np.asarray(m, dtype=np.float32) for bone, m in h["fingers"].items()},
                      "socket": None if socket is None else np.asarray(socket, dtype=np.float64)})
    if sum(h["socket"] is not None for h in hands) != 1:
        raise ValueError(f"{source}: exactly one hand carries the weapon (has a socket)")
    return {"id": weapon, "size": float(data.get("size", 1.0)), "style": data.get("style"), "hands": hands}


def grip_for(body_pack, weapon):
    """`body_pack`'s grip for the weapon pack `weapon`, read once; None when the body has no grip file for it.
    Raises ValueError for a file that is not this body's or this weapon's."""
    key = (body_pack.name, weapon)
    if key not in _FOUND:
        path = path_of(body_pack, weapon)
        if not os.path.isfile(path):
            _FOUND[key] = None
        else:
            with open(path, encoding="utf-8") as fh:
                _FOUND[key] = read(json.load(fh), body_pack, weapon, source=path)
    return _FOUND[key]


def clear_cache():
    _FOUND.clear()
