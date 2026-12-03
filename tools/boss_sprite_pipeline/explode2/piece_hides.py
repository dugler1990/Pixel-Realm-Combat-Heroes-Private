"""The body skin each worn piece hides: `hides.npz` in the piece's pack, read by the game (Code/body_hides.py).

    .venv-bpy/Scripts/python.exe piece_hides.py <meshes root> <body pack> <roles.json> <rig.glb> <piece pack> ...

<meshes root>: Graphics/Meshes. <body pack>: e.g. barb. <piece pack>: e.g. barb_fullplate/chest (the slot is its last
part). <rig.glb>: the game rig (character file "rig_game"), for the bone tree.

At rest, in the packs' shared model space. A body triangle is hidden when explode_common.covered_faces says the piece
covers it (6 % / 3 % of the body's rest height) and one of its vertices' main bone is a bone the piece covers: the
skin_bones of its part, the bones its slot rides (explode_common.slot_bones, also when the plate bends), and for gauntlets and boots every bone below those (fingers).
Prints per piece: triangles tested and hidden. Ends with PIECE_HIDES_OK.
"""
import json
import os
import struct
import sys

import bpy  # noqa: F401  (loads mathutils, which covered_faces uses)
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "explode"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "Code"))
from body_hides import FILE, mesh_sha1  # noqa: E402
from explode_common import covered_faces, skin_bones, slot_bones  # noqa: E402

PART = {"chest": "torso", "shoulder": "pauldron", "pants": "leg", "gauntlet": "gauntlet", "boot": "boot",
        "belt": "belt", "loincloth": "loincloth"}       # slot -> explode part (skin_bones)
WHOLE_BELOW = ("gauntlet", "boot")                      # cover every bone below the ones they ride


def log(*a):
    print("[piece_hides]", *a, flush=True)


def load(root, pack):
    d = np.load(os.path.join(root, pack, "skin.npz"))
    return {k: d[k] for k in ("rest_pos", "rest_nrm", "indices", "joints", "weights", "bone_names")}


def parents(glb):
    """Bone name -> parent name, from the glTF node tree."""
    b = open(glb, "rb").read()
    j = json.loads(b[20:20 + struct.unpack_from("<I", b, 12)[0]])
    names = [n.get("name") for n in j["nodes"]]
    return {names[c]: names[i] for i, n in enumerate(j["nodes"]) for c in n.get("children", [])}


def below(bones, par):
    out, grow = set(bones), True
    while grow:
        grow = False
        for child, parent in par.items():
            if parent in out and child not in out:
                out.add(child)
                grow = True
    return out


def main():
    root, body_name, roles_path, rig = sys.argv[1:5]
    pieces = sys.argv[5:]
    roles = json.load(open(roles_path))
    par = parents(rig)
    body = load(root, body_name)
    names = [str(n) for n in body["bone_names"]]
    P = body["rest_pos"].astype(np.float64)
    T = body["indices"].astype(np.int64).reshape(-1, 3)
    h = float(np.ptp(P[:, 2]))
    main_bone = body["joints"][np.arange(len(P)), body["weights"].astype(np.float32).argmax(1)].astype(np.int64)
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    centres = (a + b + c) / 3
    n = np.cross(b - a, c - a)
    vn = body["rest_nrm"].astype(np.float64)
    n *= np.sign(np.einsum("ij,ij->i", n, vn[T[:, 0]] + vn[T[:, 1]] + vn[T[:, 2]]))[:, None]   # outward, by the
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)                          # vertex normals
    sha = mesh_sha1(body["rest_pos"], body["indices"])
    log(f"body {body_name}: {len(T)} triangles, rest height {h:.3f}, mesh {sha[:8]}")
    for pack in pieces:
        slot = pack.replace("\\", "/").rsplit("/", 1)[-1]
        base, side = (slot[:-2], slot[-2:]) if slot[-2:] in ("_l", "_r") else (slot, "")
        piece = load(root, pack)
        if [str(x) for x in piece["bone_names"]] != names:
            sys.exit(f"{pack}: bones differ from {body_name}'s")
        rides = slot_bones(slot, roles)                 # the slot's rigid bones, whatever its plate_bend
        bones = set(skin_bones(PART[base] + side, roles)) | (set(rides) if isinstance(rides, list) else set())
        if base in WHOLE_BELOW:
            bones = below(bones, par)
        ids = [names.index(x) for x in bones if x in names]
        test = np.nonzero(np.isin(main_bone, ids)[T].any(1))[0]
        hit = covered_faces(centres[test], n[test], piece["rest_pos"].astype(np.float64),
                            piece["indices"].astype(np.int64).reshape(-1, 3), h)
        tris = test[hit].astype(np.int32)
        np.savez(os.path.join(root, pack, FILE), body=body_name, mesh_sha1=sha, tris=tris)
        log(f"{pack}: bones {sorted(bones, key=lambda x: int(x.split('_')[-1]))}, tested {len(test)}, hidden {len(tris)}")
    log("PIECE_HIDES_OK")


if __name__ == "__main__":
    main()
