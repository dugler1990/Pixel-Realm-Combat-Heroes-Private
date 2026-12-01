"""Kimodo SOMA 77 skin for source-own mesh crossing. Assets: sources/soma_skin/ (user-okayed download).

Posing: world rotation = clip rotation @ offset^T; position = clip joint (metres). Every joint lands on
the clip (0.00000 m on walk/shield/roll/combo). Needs Blender's BVHTree for overlap + depth.
"""
from __future__ import annotations

import zipfile
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import bvh, soma
from ..blocks.vectors import CM

DIR = Path(__file__).resolve().parent / "soma_skin"
SKIN_NPZ = DIR / "skin_standard.npz"
OFFSETS_P = DIR / "standard_t_pose_global_offsets_rots.p"
OFFSETS_KEY = "standard_t_pose_global_offsets_rots/data/0"


@lru_cache(maxsize=1)
def load() -> dict:
    """Bind skin + rest offsets. Keys: names, M, Minv, O, V, F, LI, LW, parts, faces, keep, pairs."""
    z = np.load(SKIN_NPZ, allow_pickle=False)
    names = [str(x) for x in z["rig_joint_names"]]
    M = z["bind_rig_transform"].astype(float)
    O = np.frombuffer(
        zipfile.ZipFile(OFFSETS_P).read(OFFSETS_KEY), np.float32
    ).reshape(len(names), 3, 3).astype(float)
    V = z["bind_vertices"].astype(float)
    F = z["faces"]
    LI = z["lbs_indices"]
    LW = z["lbs_weights"].astype(float)
    con = z["rig_joint_connections"]
    parent = {names[b]: names[a] for a, b in con}

    def part_of(j):
        while j is not None:
            p = soma.JOINTS.get(j)
            if p and p not in soma.STATIC:
                return p
            j = parent.get(j)
        return None

    joint_part = [part_of(j) for j in names]
    parts = sorted({p for p in joint_part if p})
    pid = {p: i for i, p in enumerate(parts)}
    own = LI[np.arange(len(V)), LW.argmax(1)]
    vp = np.array([pid[joint_part[o]] for o in own])
    fp = vp[F]
    fpart = np.where((fp == fp[:, :1]).all(1), fp[:, 0], -1)
    faces = {p: F[fpart == pid[p]] for p in parts}

    # triangles that sit on a part border: leave them out within the meeting radius
    border = {}
    for f, ps in zip(F, fp):
        u = sorted(set(ps))
        for i, a in enumerate(u):
            for b in u[i + 1:]:
                border.setdefault((parts[a], parts[b]), set()).update(int(x) for x in f)
    meet = {}
    for k, vs in border.items():
        v = V[list(vs)]
        c = v.mean(0)
        meet[k] = (c, float(np.linalg.norm(v - c, axis=1).max()))
    vmin = lambda p, c: np.linalg.norm(V[faces[p]] - c, axis=2).min(1)
    keep = {}
    for (a, b), (c, r) in meet.items():
        keep[(a, b)] = (faces[a][vmin(a, c) > r], faces[b][vmin(b, c) > r])

    pairs = [(a, b) for i, a in enumerate(parts) for b in parts[i + 1:]]
    return {
        "names": names, "M": M, "Minv": np.linalg.inv(M), "O": O,
        "V": V, "F": F, "LI": LI, "LW": LW,
        "parts": parts, "faces": faces, "keep": keep, "pairs": pairs,
    }


def fk(text: str) -> tuple[dict, dict, int]:
    """BVH text -> (world rotations, positions metres, n frames)."""
    clip = bvh.read(text)
    R, P = bvh.world(clip)
    Pm = {k: v / 100.0 for k, v in P.items()}  # Kimodo BVH is centimetres
    n = len(next(iter(Pm.values())))
    return R, Pm, n


def pose_frame(skin: dict, R: dict, P: dict, i: int) -> np.ndarray:
    """Vertex positions (n, 3) at frame i."""
    names, O, Minv, LI, LW, V = (skin[k] for k in ("names", "O", "Minv", "LI", "LW", "V"))
    T = np.tile(np.eye(4), (len(names), 1, 1))
    for k, j in enumerate(names):
        T[k, :3, :3] = R[j][i] @ O[k].T
        T[k, :3, 3] = P[j][i]
    A = (T @ Minv)[:, :3]
    h = np.c_[V, np.ones(len(V))]
    return np.einsum("vkij,vj,vk->vi", A[LI], h, LW)


def _tree(tris):
    import bpy  # noqa: F401  — must load before mathutils in this venv
    from mathutils.bvhtree import BVHTree
    v = tris.reshape(-1, 3)
    return BVHTree.FromPolygons(v.tolist(), np.arange(len(v)).reshape(-1, 3).tolist())


def _loops(f):
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    have = {(int(a), int(b)) for a, b in e}
    op = [(a, b) for a, b in have if (b, a) not in have]
    up = {}

    def root(x):
        while up.setdefault(x, x) != x:
            x = up[x]
        return x

    for a, b in op:
        up[root(a)] = root(b)
    g = {}
    for a, b in op:
        g.setdefault(root(a), []).append((b, a))
    return [np.array(v) for v in g.values()]


_CAP = {}


def _closed(co, f):
    key = (f.ctypes.data, len(f))
    if key not in _CAP:
        _CAP[key] = (f, _loops(f))
    tri = [co[f]]
    for loop in _CAP[key][1]:
        c = co[np.unique(loop)].mean(0)
        tri.append(np.stack([co[loop[:, 0]], co[loop[:, 1]], np.tile(c, (len(loop), 1))], 1))
    return np.concatenate(tri)


def _winding(pts, tri):
    a, b, c = (tri[None, :, k] - pts[:, None] for k in range(3))
    la, lb, lc = (np.linalg.norm(x, axis=2) for x in (a, b, c))
    num = np.einsum("ijk,ijk->ij", a, np.cross(b, c))
    den = (la * lb * lc
           + np.einsum("ijk,ijk->ij", a, b) * lc
           + np.einsum("ijk,ijk->ij", b, c) * la
           + np.einsum("ijk,ijk->ij", c, a) * lb)
    return np.arctan2(num, den).sum(1) / (2 * np.pi)


def _inside(co, ia, fb, tree):
    from mathutils import Vector
    if not len(ia):
        return 0.0
    ia = ia[::max(1, len(ia) // 400)]
    p = co[ia]
    tri = _closed(co, fb)
    d = 0.0
    for s in range(0, len(p), 400):
        q = p[s:s + 400]
        w = np.abs(_winding(q, tri)) > 0.5
        for x in q[w]:
            d = max(d, tree.find_nearest(Vector(x))[3])
    return d


def frame_hits(skin: dict, co: np.ndarray, only=None) -> dict:
    """{ 'a / b': triangle-overlap count } or, with only, depth in metres for those pair labels."""
    faces, keep, pairs = skin["faces"], skin["keep"], skin["pairs"]
    tri = {p: co[f] for p, f in faces.items()}
    box = {p: (t.min((0, 1)), t.max((0, 1))) for p, t in tri.items()}
    trees, out = {}, {}
    for a, b in pairs:
        label = f"{a} / {b}"
        if only is not None and label not in only:
            continue
        lo = np.maximum(box[a][0], box[b][0])
        hi = np.minimum(box[a][1], box[b][1])
        if (lo > hi).any():
            continue
        k = (a, b) if (a, b) in keep else (b, a) if (b, a) in keep else None
        fa, fb = faces[a], faces[b]
        if k:
            fa, fb = keep[k] if k == (a, b) else keep[k][::-1]
            if not len(fa) or not len(fb):
                continue
            ta, tb = _tree(co[fa]), _tree(co[fb])
        else:
            for p in (a, b):
                if p not in trees:
                    trees[p] = _tree(tri[p])
            ta, tb = trees[a], trees[b]
        hits = len(ta.overlap(tb))
        if not hits:
            continue
        if only is None:
            out[label] = hits
            continue
        near = lambda f: np.array(
            [i for i in np.unique(f) if ((co[i] >= lo) & (co[i] <= hi)).all()], int)
        out[label] = max(_inside(co, near(fa), fb, tb), _inside(co, near(fb), fa, ta))
    return out


def clip_cross(text: str) -> dict:
    """Per-pair depth cm + frames on a clip. Needs bpy. Returns {label: {cm, at, count, frames}}."""
    skin = load()
    R, P, n = fk(text)
    hit = {}
    for i in range(n):
        for w, c in frame_hits(skin, pose_frame(skin, R, P, i)).items():
            hit.setdefault(w, []).append((c, i))
    need = {}
    for w, v in hit.items():
        for c, i in sorted(v, reverse=True)[:3]:
            need.setdefault(i, set()).add(w)
    per = {}
    for i, ws in need.items():
        for w, metres in frame_hits(skin, pose_frame(skin, R, P, i), ws).items():
            per.setdefault(w, []).append((metres / CM, i + 1))
    out = {}
    for w, v in per.items():
        frames = sorted({i + 1 for _, i in hit[w]})
        out[w] = {"cm": round(max(v)[0], 1), "at": max(v)[1], "count": len(hit[w]), "frames": frames}
    return out

if __name__ == "__main__":
    # Clip ids -> mesh crossing problems. Needs bpy.
    # From anim-suite, with ANIM_DATA_ROOT=Boss:
    #   Boss/tools/boss_sprite_pipeline/.venv-bpy/Scripts/python.exe -m tools.boss_sprite_pipeline.rigging.sources.soma_body roll_back_00
    import json
    import os
    import sys

    from ..blocks.settings import defaults
    from ..body.types import HUMAN
    from ..map.checks import crossing

    root = Path(os.environ.get("ANIM_DATA_ROOT", r"C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss"))
    rows = json.loads((root / "generated/bosses/anim_library/index.json").read_text(encoding="utf-8"))
    idx = {r["id"]: r["bvh"] for r in rows}
    s = defaults(crossing.SETTINGS)
    s["method"] = "mesh"
    for cid in sys.argv[1:]:
        path = root / "generated" / idx[cid]
        if not path.is_file():
            path = root / idx[cid]
        text = path.read_text(encoding="utf-8")
        probs = crossing.own({}, HUMAN, s, text=text)
        if not probs:
            print(f"{cid}: CLEAN")
        else:
            print(f"{cid}: FLAG")
            for pr in probs:
                print(f"  {pr['what']}  {pr.get('depth_cm')}cm @{pr.get('frame')}  {pr['span']}")
