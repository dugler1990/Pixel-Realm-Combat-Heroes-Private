"""A weapon as a rigid attachment (docs/ARCHITECTURE_mesh_pose.md R7, docs/PLAN_mesh_pose_step4.md).

Two things come out of a weapon that was skinned to a holder's hand (export_mesh_runtime.py --skin) and the
grip run that placed it there (explode2/weapon_grip.py: grip/grip.json, grip/hand_grip.json):

- the shape, once, for every character: Graphics/Meshes/weapons/<weapon>/ (pack.json format "rigid",
  shape.npz, albedo.png, body.json). Its vertices are in grip space: origin = the grip point, axes = the
  weapon model's (+Z runs from the handle to the tip), real size. No bones, no animation.
- that character's grip for it: Graphics/Meshes/<body>/grips/<weapon>.json: the socket (grip space -> the
  body's rest space; the game places the weapon with the hand's matrix x the socket), the closed fingers and
  the skeleton's stamp.

export_outfit.py calls write_shape and write_grip for a weapon outfit. Another character holding a weapon that
already has its shape needs only his own grip run and its grip file:

    python -m tools.boss_sprite_pipeline.weapon_attach --grip <run grip folder> <body pack folder> <weapon>

Numpy and json only.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
MESHES = REPO / "Graphics" / "Meshes"
SHAPES = "weapons"                 # Graphics/Meshes/weapons/<weapon>
GRIPS = "grips"                    # Graphics/Meshes/<body>/grips/<weapon>.json
VERSION = 1


def stop(msg):
    raise SystemExit(f"weapon_attach: {msg}")


def sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def socket_of(run):
    """The socket of a grip run (its grip.json): 4x4, grip space -> the holder's rest space, a turn and a move.
    Grip space is the weapon model's own axes at the run's size, moved so the grip point is the origin."""
    placed = np.array(run["matrix_world_rest"], dtype=np.float64)
    size = np.linalg.norm(placed[:3, :3], axis=0)
    if np.ptp(size) > 1e-6 * size.mean():
        stop(f"the run scales the weapon unevenly: {size}")
    turn = placed[:3, :3] / size
    if np.abs(turn.T @ turn - np.eye(3)).max() > 1e-6:
        stop("the run's placement is not a turn, a move and one size")
    socket = np.eye(4)
    socket[:3, :3] = turn
    socket[:3, 3] = (placed @ np.array(list(run["grip_point_model"]) + [1.0]))[:3]
    return socket


def write_shape(skinned, socket, hand_bone, out, made_by, handle_radius=None):
    """The rigid pack `out` from the skinned pack folder `skinned`, whose every vertex must hang off `hand_bone`
    alone. Returns pack.json's content."""
    skinned, out = Path(skinned), Path(out)
    z = np.load(skinned / "skin.npz")
    names = [str(n) for n in z["bone_names"]]
    if hand_bone not in names:
        stop(f"{skinned}: no bone {hand_bone}")
    hand = names.index(hand_bone)
    joints, weights = np.asarray(z["joints"]), np.asarray(z["weights"], dtype=np.float64)
    top = np.argmax(weights, axis=1)
    rows = np.arange(len(top))
    if weights[rows, top].min() < 0.999 or np.any(joints[rows, top] != hand):
        stop(f"{skinned}: not every vertex hangs off {hand_bone} alone: it is not a rigid weapon")
    turn, place = socket[:3, :3], socket[:3, 3]
    pos = ((np.asarray(z["rest_pos"], dtype=np.float64) - place) @ turn).astype(np.float32)
    nrm = (np.asarray(z["rest_nrm"], dtype=np.float64) / 127.0) @ turn
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "shape.npz", pos=pos, nrm=np.round(nrm * 127.0).astype(np.int8),
                        uv=z["uv"], indices=z["indices"])
    old = json.loads((skinned / "pack.json").read_text(encoding="utf-8"))
    albedo = old.get("albedo", "albedo.png")
    if (skinned / albedo).resolve() != (out / albedo).resolve():
        shutil.copyfile(skinned / albedo, out / albedo)
    lo, hi = pos.min(axis=0), pos.max(axis=0)
    meta = {"format": "rigid", "version": VERSION, "verts": int(len(pos)), "tris": int(len(z["indices"])),
            "albedo": albedo, "bbox": [lo.tolist(), hi.tolist()], "length": float(hi[2] - lo[2]),
            "space": "grip: origin = the grip point, +Z = handle to tip, the model's own axes, real size",
            "made_by": made_by}
    if handle_radius is not None:
        meta["handle_radius"] = float(handle_radius)
    (out / "pack.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    body = skinned / "body.json"
    if body.is_file():
        capsules = []
        for cap in json.loads(body.read_text(encoding="utf-8")).get("capsules") or []:
            if int(cap["bone"]) != hand:
                stop(f"{body}: a capsule on bone {cap['bone']}, not the hand")
            capsules.append({"bone": 0, "radius": float(cap["radius"]),
                             "a": ((np.array(cap["a"], dtype=np.float64) - place) @ turn).tolist(),
                             "b": ((np.array(cap["b"], dtype=np.float64) - place) @ turn).tolist()})
        (out / "body.json").write_text(json.dumps(
            {"version": 1, "shape_sha1": sha1(out / "shape.npz"), "capsules": capsules}, indent=1), encoding="utf-8")
    return meta


def write_grip(run, hand_grip, body_pack, weapon_pack, made_by, out=None, style=None):
    """A character's grip file from a grip run's two files (grip.json, hand_grip.json). `body_pack`: his pack
    folder (skeleton.json, roles.json); `weapon_pack`: the shape's pack name ("weapons/sword"). The hands are
    named by role (his roles.json). `style`: the clip set he plays while he holds it (the weapon outfit's `style`).
    Written to `out`, or to <body pack>/grips/<weapon>.json. Returns the path."""
    body_pack = Path(body_pack)
    skeleton = json.loads((body_pack / "skeleton.json").read_text(encoding="utf-8"))
    roles = json.loads((body_pack / "roles.json").read_text(encoding="utf-8"))
    if roles.get("stamp") != skeleton["stamp"]:
        stop(f"{body_pack}: roles.json is for skeleton {roles.get('stamp')}, not {skeleton['stamp']}")
    if "hands" not in hand_grip:
        stop("hand_grip.json has no hands list (an old grip run): run the grip step again")
    arm_of = {bone: arm for arm, bone in roles["hands"].items()}
    hands = []
    for h in hand_grip["hands"]:
        if h["hand"] not in arm_of:
            stop(f"{h['hand']} is not a hand in {body_pack / 'roles.json'}")
        hand = {"role": arm_of[h["hand"]]}
        if h["hand"] == run["hand_bone"]:                  # the hand the weapon is placed in
            hand["socket"] = socket_of(run).tolist()
        hand["fingers"] = h["fingers"]
        hand["bend_deg"] = h.get("bend_deg", {})
        hands.append(hand)
    if sum("socket" in h for h in hands) != 1:
        stop(f"the run's hand {run['hand_bone']} is not one of the closed hands")
    path = Path(out) if out else body_pack / GRIPS / (weapon_pack.rsplit("/", 1)[-1] + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "version": VERSION, "stamp": skeleton["stamp"], "weapon": weapon_pack, "size": 1.0, "hands": hands,
        "handle_radius": run.get("handle_radius"), "made_by": made_by,
        **({"style": style} if style else {})}, indent=1), encoding="utf-8")
    return path


def read_run(run_dir):
    """(grip.json, hand_grip.json) of a grip run folder."""
    run_dir = Path(run_dir)
    return (json.loads((run_dir / "grip.json").read_text(encoding="utf-8")),
            json.loads((run_dir / "hand_grip.json").read_text(encoding="utf-8")))


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 4 or args[0] != "--grip":
        stop(__doc__)
    run, hand_grip = read_run(args[1])
    weapon = f"{SHAPES}/{args[3]}"
    if not (MESHES / weapon / "shape.npz").is_file():
        stop(f"no shape for {weapon} in {MESHES} (a weapon outfit's export makes it)")
    made_by = f"weapon_attach.py --grip + {hand_grip.get('made_by', 'grip run')}"
    print("GRIP_FILE_OK", write_grip(run, hand_grip, args[2], weapon, made_by), flush=True)


if __name__ == "__main__":
    main()
