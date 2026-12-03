"""Paint calculated penetration on a mapped clip: posed hit triangles -> <clip>.cross.json beside the clip it measured.

Any mapping: the live bake (view/v<rig>/clips/<id>.glb) or a snapshot (snapshots/<name>/<id>/<id>.glb), posed on the
character's base.glb. Does not re-run mapping. On demand: paint(character_id, clip_id, snapshot=None) -> sidecar path.
Frames painted: every frame where his own skin crosses itself (blender/skin.crossings over the whole clip, counted by
map/checks/crossing.skin, the bake's rule), plus the frames the source check marked (source_check.json).
The sidecar carries a stamp of the files it measured (size, time, rig version); is_current() says whether it still
matches them, so a rebake or another snapshot never shows an old result.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ..blocks import paths
from ..body.types import TYPES
from ..map.character import Character
from ..rig import version as V
from ..sources.soma_body import _closed, _winding


def mark_to_label(what: str, skin_tests: list) -> str | None:
    """'hand.L in head' -> 'hand.L / head' if that skin_tests label exists."""
    a, _, b = what.partition(" in ")
    a, b = a.strip(), b.strip()
    want = {f"{a} / {b}", f"{b} / {a}"}
    for label, _, _ in skin_tests:
        if label in want:
            return label
    return None


def z_up_to_y_up(p: np.ndarray) -> np.ndarray:
    """Blender Z-up (x,y,z) -> glTF Y-up (x,z,-y)."""
    p = np.asarray(p, float)
    return np.stack([p[..., 0], p[..., 2], -p[..., 1]], axis=-1)


def _near_vert_indices(co: np.ndarray, faces_a: np.ndarray, faces_b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Verts of A and B whose triangles sit in the pair AABB overlap."""
    if not len(faces_a) or not len(faces_b):
        return np.zeros(0, np.int32), np.zeros(0, np.int32)
    ta, tb = co[faces_a], co[faces_b]
    lo = np.maximum(ta.min(axis=(0, 1)), tb.min(axis=(0, 1)))
    hi = np.minimum(ta.max(axis=(0, 1)), tb.max(axis=(0, 1)))
    if (lo > hi).any():
        return np.zeros(0, np.int32), np.zeros(0, np.int32)

    def near_verts(faces):
        idx = np.unique(faces.reshape(-1))
        p = co[idx]
        keep = ((p >= lo) & (p <= hi)).all(axis=1)
        return idx[keep]

    return near_verts(faces_a), near_verts(faces_b)


def _inside_tris(co: np.ndarray, faces_a: np.ndarray, faces_b: np.ndarray) -> np.ndarray:
    """Triangles of A with any near vert inside closed B, and of B with any near vert inside closed A.
    Every near vert tested (no sampling). Returns (m, 3) vertex-index triples."""
    if not len(faces_a) or not len(faces_b):
        return np.zeros((0, 3), np.int32)
    ia, ib = _near_vert_indices(co, faces_a, faces_b)
    inside_a = np.zeros(0, np.int32)
    inside_b = np.zeros(0, np.int32)
    if len(ia):
        w = np.abs(_winding(co[ia], _closed(co, faces_b))) > 0.5
        inside_a = ia[w]
    if len(ib):
        w = np.abs(_winding(co[ib], _closed(co, faces_a))) > 0.5
        inside_b = ib[w]
    hit = []
    if len(inside_a):
        sa = set(int(x) for x in inside_a)
        hit.append(faces_a[np.array([any(int(v) in sa for v in f) for f in faces_a])])
    if len(inside_b):
        sb = set(int(x) for x in inside_b)
        hit.append(faces_b[np.array([any(int(v) in sb for v in f) for f in faces_b])])
    if not hit:
        return np.zeros((0, 3), np.int32)
    return np.unique(np.concatenate(hit), axis=0)


def _face_set(faces: np.ndarray) -> set:
    return {tuple(sorted(map(int, f))) for f in faces} if len(faces) else set()


def _tris_xyz(co: np.ndarray, faces: np.ndarray) -> list:
    if not len(faces):
        return []
    return z_up_to_y_up(co[faces]).tolist()


def _sample_baked(base_glb: str, clip_glb: str, clip_id: str) -> tuple:
    """Import base + clip action. Returns (arm, mesh, rest_world, world dict bone->(n,4,4), n, fps)."""
    import bpy
    from ..blender.read_write import _np, load_target

    tgt, mesh, _rig = load_target(base_glb)
    before = set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=clip_glb)
    new_acts = [a for a in bpy.data.actions if a not in before]
    want = next((a for a in new_acts if a.name == clip_id), new_acts[0] if new_acts else None)
    if want is None:
        raise RuntimeError(f"no action in {clip_glb}")
    if tgt.animation_data is None:
        tgt.animation_data_create()
    tgt.animation_data.action = want
    if hasattr(want, "slots") and hasattr(tgt.animation_data, "action_slot") and len(want.slots):
        tgt.animation_data.action_slot = want.slots[0]

    sc = bpy.context.scene
    f0, f1 = (int(round(x)) for x in want.frame_range)
    sc.frame_start, sc.frame_end = f0, f1
    names = [b.name for b in tgt.data.bones]
    mw = tgt.matrix_world
    rest = {n: _np(mw @ tgt.data.bones[n].matrix_local) for n in names}

    n_frames = f1 - f0 + 1
    world = {name: np.zeros((n_frames, 4, 4)) for name in names}
    for i, f in enumerate(range(f0, f1 + 1)):
        sc.frame_set(f)
        bpy.context.view_layer.update()
        for name in names:
            world[name][i] = _np(mw @ tgt.pose.bones[name].matrix)

    fps = float(sc.render.fps) if sc.render.fps else 30.0
    return tgt, mesh, rest, world, n_frames, fps


def files(character_id: str, clip_id: str, snapshot: str | None = None) -> tuple[Path, Path, Path]:
    """(base glb, clip glb, sidecar path) of one mapping: the live bake, or a snapshot's."""
    char = Character.load(character_id)
    view = paths.character_dir(character_id) / "view" / f"v{char.rig}"
    if snapshot:
        clip_glb = paths.character_dir(character_id) / "snapshots" / snapshot / clip_id / f"{clip_id}.glb"
    else:
        clip_glb = view / "clips" / f"{clip_id}.glb"
    return view / "base.glb", clip_glb, clip_glb.with_suffix(".cross.json")


def stamp(character_id: str, base_glb: Path, clip_glb: Path) -> dict:
    """What a sidecar measured: both files' size and time, and the rig version."""
    st = lambda p: [p.stat().st_size, int(p.stat().st_mtime)]
    return {"base": st(base_glb), "clip": st(clip_glb), "rig": int(Character.load(character_id).rig)}


def is_current(sidecar: dict, character_id: str, clip_id: str, snapshot: str | None = None) -> bool:
    """True when the sidecar was made from the files there now (an old one, without a stamp, is never current)."""
    base_glb, clip_glb, _ = files(character_id, clip_id, snapshot)
    try:
        return sidecar.get("stamp") == stamp(character_id, base_glb, clip_glb)
    except OSError:
        return False


def paint(character_id: str, clip_id: str, snapshot: str | None = None) -> Path:
    """Build <clip>.cross.json beside the mapping's clip glb (live bake or snapshot). Returns the sidecar path."""
    from ..blender import skin
    from ..map.checks import crossing

    char = Character.load(character_id)
    kind = TYPES[char.body]
    rec = V.load(character_id, char.rig)
    roles = rec["roles"]
    base_p, clip_p, out_path = files(character_id, clip_id, snapshot)
    if not base_p.is_file() or not clip_p.is_file():
        raise FileNotFoundError(f"missing clip for {character_id} {clip_id} ({snapshot or 'live bake'}): {clip_p}")
    base_glb, clip_glb = str(base_p), str(clip_p)
    made = stamp(character_id, base_p, clip_p)

    cache = paths.generated() / "bosses" / "anim_library" / "source_check.json"
    entry = json.loads(cache.read_text(encoding="utf-8")).get(clip_id) or {}
    problems = entry.get("problems") or []

    tgt, mesh, rest, world, n, fps = _sample_baked(base_glb, clip_glb, clip_id)
    geo = skin.thinned(tgt, mesh, roles, kind)
    tests = kind.checks["crossing"]["skin_tests"]
    labels_parts = {lab: (left, right) for lab, left, right in tests}

    # his own skin through itself, every frame, by the bake's rule
    all_counts, all_rest = skin.crossings(geo, rest, world, kind, n)
    own = crossing.skin(all_counts, all_rest, list(range(1, n + 1)))

    # collect marks -> labels, frames (1-based): his crossings, then the source's marks
    unmapped = []
    by_label: dict[str, set[int]] = {lab: set(v["frames"]) for lab, v in own.items()}
    for p in problems:
        what = p.get("what") or ""
        if what.startswith("missing"):
            continue
        lab = mark_to_label(what, tests)
        if lab is None:
            unmapped.append(what)
            print(f"UNMAPPED mark {what!r} (no skin_tests label)", flush=True)
            continue
        for fr in p.get("frames") or []:
            by_label.setdefault(lab, set()).add(int(fr))

    need_0 = sorted({f - 1 for frames in by_label.values() for f in frames if 1 <= f <= n})
    sidecar = {"clip": clip_id, "snapshot": snapshot, "stamp": made, "fps": fps, "unmapped": unmapped,
               "skin": own, "source": problems, "frames": {}, "proof": []}

    if not need_0:
        out_path.write_text(json.dumps(sidecar, indent=1), encoding="utf-8")
        print(f"PAINT_CROSSING {character_id} {clip_id} ({snapshot or 'live'}) no crossing frames -> {out_path}", flush=True)
        return out_path

    # face-order from geo for parts
    order = geo["order"]
    tri_part = geo["part"][geo["tris"]]
    own = np.where((tri_part == tri_part[:, :1]).all(axis=1), tri_part[:, 0], -1)
    part_faces = {p: geo["tris"][own == k] for k, p in enumerate(order)}

    counts, rest_c, faces_by, rest_f = skin.crossings(
        geo, rest, world, kind, n, only=need_0, return_faces=True)

    # rest cut + inside per label (for skip)
    rest_skip: dict[str, set] = {}
    inv = {b: np.linalg.inv(m) for b, m in rest.items()}
    co_rest = geo["co"]
    for lab in by_label:
        left, right = labels_parts[lab]
        fa = np.concatenate([part_faces[p] for p in left if p in part_faces]) if left else np.zeros((0, 3), np.int32)
        fb = np.concatenate([part_faces[p] for p in right if p in part_faces]) if right else np.zeros((0, 3), np.int32)
        if lab in rest_f:
            cut_a, cut_b = rest_f[lab]
            cut = np.concatenate([cut_a, cut_b]) if len(cut_a) or len(cut_b) else np.zeros((0, 3), np.int32)
        else:
            cut = np.zeros((0, 3), np.int32)
        inside = _inside_tris(co_rest, fa, fb)
        rest_skip[lab] = _face_set(cut) | _face_set(inside)

    idx_of = {f0: i for i, f0 in enumerate(need_0)}
    for lab, frames_1 in by_label.items():
        left, right = labels_parts[lab]
        fa0 = np.concatenate([part_faces[p] for p in left if p in part_faces]) if left else np.zeros((0, 3), np.int32)
        fb0 = np.concatenate([part_faces[p] for p in right if p in part_faces]) if right else np.zeros((0, 3), np.int32)
        for fr1 in sorted(frames_1):
            f0 = fr1 - 1
            if f0 not in idx_of:
                continue
            j = idx_of[f0]
            cut_count = int(counts[lab][j]) if lab in counts else 0
            cut_a, cut_b = faces_by[lab][j] if lab in faces_by else (np.zeros((0, 3), np.int32), np.zeros((0, 3), np.int32))
            cut_faces = np.concatenate([cut_a, cut_b]) if len(cut_a) or len(cut_b) else np.zeros((0, 3), np.int32)

            co = skin.posed(geo, inv, {b: m[f0] for b, m in world.items()})
            inside = _inside_tris(co, fa0, fb0)
            hit = _face_set(cut_faces) | _face_set(inside)
            hit -= rest_skip.get(lab, set())
            faces_keep = np.array([list(t) for t in sorted(hit)], np.int32) if hit else np.zeros((0, 3), np.int32)

            # proof: cut pair count before rest skip == crossings() for this pose
            only_counts, _ = skin.crossings(geo, rest, world, kind, n, only=[f0], return_faces=False)
            proof_n = int(only_counts.get(lab, [0])[0])
            sidecar["proof"].append({
                "frame": fr1, "label": lab,
                "cut_before_rest_skip": cut_count,
                "crossings": proof_n,
                "match": cut_count == proof_n,
            })
            print(f"PROOF {clip_id} f{fr1} {lab}: cut={cut_count} crossings={proof_n} match={cut_count == proof_n}",
                  flush=True)

            key = str(fr1)
            sidecar["frames"].setdefault(key, {})
            sidecar["frames"][key][lab] = {
                "hits": int(len(faces_keep)),
                "tris": _tris_xyz(co, faces_keep),
            }

    # ensure every marked frame+label present (0 hits)
    for lab, frames_1 in by_label.items():
        for fr1 in frames_1:
            key = str(fr1)
            sidecar["frames"].setdefault(key, {})
            if lab not in sidecar["frames"][key]:
                sidecar["frames"][key][lab] = {"hits": 0, "tris": []}

    out_path.write_text(json.dumps(sidecar, indent=1), encoding="utf-8")
    print(f"PAINT_CROSSING {character_id} {clip_id} ({snapshot or 'live'}) -> {out_path}", flush=True)
    return out_path


def main(argv: list[str] | None = None) -> None:
    import sys
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 2 or len(argv[2:]) > 1:
        raise SystemExit("usage: -m ...bake.paint_crossing <character_id> <clip_id> [<snapshot>]")
    paint(argv[0], argv[1], argv[2] if argv[2:] else None)


if __name__ == "__main__":
    main()
