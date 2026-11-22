"""Body checks: where his limbs land against the stick's (PLAN_rig_library.md order 6, step 6.1).

Info only: numbers in run.json beside each bake, no pass / fail until the user's grades in 6.2 set
the limits. Pure numpy, no Blender.

Input per body: {name: (n_frames, 3) world positions, z up}. Names are roles plus three end points:
"head_end", "hand_end.L", "hand_end.R" (target: the bone's tail; stick: the source's ENDS joints).
Every number is relative to its own body (head lengths, heights, leg lengths), so the two compare.

  height       skeleton height at the first frame: highest tracked point minus lowest (not the mesh:
               a hat would count)
  head point   middle of the head: halfway from the head joint to the head's end
  torso line   root joint to neck joint
  gap          per limb part, closest distance to the head point or the torso line, in % of height:
               his closest approach over the clip ("closest", 0 = touching the line / point), the
               stick's gap on that frame, and his minus the stick's ("diff"). Ranked by his closest:
               his minus the stick's alone mostly measures proportions (his hanging hands are nearer
               his body for his height than the stick's: shoulders 0.83, arms 0.77). Not head lengths (the plan's first unit): a UniRig head bone stops short,
               and his head size differs from the stick's (icewiz 1.09 vs 0.60 of the forearm). Parts attached to the torso (upper arm, thigh) are measured against
               the head only, or not at all. "arms": left forearm + hand against right forearm +
               hand (wrists through each other).
  left / right on frames where the stick's hands mirror each other across its body midline (within
               MIRROR_NEAR of its height), how far his do not; % of his height
  foot slide   while the stick's ankle is planted (slower than PLANT_SPEED leg lengths / s, within
               PLANT_HEIGHT leg lengths of the clip's lowest ankle), how far his ankle moves across
               the floor from where the plant began; % of his leg length. The stick's own slide
               beside it (Kimodo foot skate).
  pops         per joint, peak speed and acceleration over height, his against the stick's; flagged
               when his acceleration peak is over POP_RATIO times the stick's
  placement    (ik / body) where each hand / ankle landed against where it was sent; limb lengths
  joint bend   elbow, wrist, knee: bend angle (map/limits.py), his worst against the stick's; degrees
               past the limit
  inside       (his mesh measured: parts = capsules from skin weights, order 7) how deep each arm
               part goes into his head or torso, and his two forearms / hands into each other;
               cm and % of height, 0 = not inside. The upper arm only against the head (it is
               attached to the chest).
  loop seam    when the stick's first and last frames match (within LOOP_NEAR of height, root travel
               taken out: a walk loop moves forward), how far his do not; % of his height
"""
from __future__ import annotations

import numpy as np

from . import limits

MIRROR_NEAR = 0.05      # of height: the stick's hands count as mirrored within this
PLANT_SPEED = 0.3       # leg lengths per second
PLANT_HEIGHT = 0.1      # leg lengths above the clip's lowest ankle
POP_RATIO = 2.0         # his acceleration peak over the stick's
ACC_FLOOR = 2.0         # heights / s^2: a stick peak below this counts as this (no divide by ~0)
LOOP_NEAR = 0.03        # of height: the stick's first and last frames count as matching within this

SIDES = (".L", ".R")
# part: (from, to, what it is measured against)
PARTS = {
    "upper_arm": ("upper_arm", "forearm", ("head",)),
    "forearm": ("forearm", "hand", ("head", "torso")),
    "hand": ("hand", "hand_end", ("head", "torso")),
    "shin": ("shin", "ankle", ("torso",)),
    "foot": ("ankle", "foot", ("torso",)),
}
ARMS = ("forearm", "hand")


def _point_seg(p, a, b):
    """Distance from points p to segments a-b, per frame. (n,3) each -> (n,)."""
    ab = b - a
    t = np.einsum("ij,ij->i", p - a, ab) / np.maximum(np.einsum("ij,ij->i", ab, ab), 1e-12)
    t = np.clip(t, 0.0, 1.0)
    return np.linalg.norm(p - (a + ab * t[:, None]), axis=1)


def _seg_seg(a0, a1, b0, b1):
    """Closest distance between segments a0-a1 and b0-b1, per frame."""
    out = np.empty(len(a0))
    for i in range(len(a0)):
        p, q, r, s = a0[i], a1[i], b0[i], b1[i]
        d1, d2, w = q - p, s - r, p - r
        a, e, f = d1 @ d1, d2 @ d2, d2 @ w
        if a < 1e-12 and e < 1e-12:
            out[i] = np.linalg.norm(w)
            continue
        if a < 1e-12:
            sc, tc = 0.0, np.clip(f / e, 0.0, 1.0)
        else:
            c = d1 @ w
            if e < 1e-12:
                sc, tc = np.clip(-c / a, 0.0, 1.0), 0.0
            else:
                b = d1 @ d2
                den = a * e - b * b
                sc = np.clip((b * f - c * e) / den, 0.0, 1.0) if den > 1e-12 else 0.0
                tc = (b * sc + f) / e
                if tc < 0.0:
                    tc, sc = 0.0, np.clip(-c / a, 0.0, 1.0)
                elif tc > 1.0:
                    tc, sc = 1.0, np.clip((b - c) / a, 0.0, 1.0)
        out[i] = np.linalg.norm(p + d1 * sc - (r + d2 * tc))
    return out


def _height(pos):
    z = np.array([v[0, 2] for v in pos.values()])
    return float(z.max() - z.min())


def _leg(pos):
    vals = []
    for s in SIDES:
        names = [f"thigh{s}", f"shin{s}", f"ankle{s}"]
        if all(n in pos for n in names):
            vals.append(sum(float(np.linalg.norm(pos[names[i + 1]][0] - pos[names[i]][0])) for i in range(2)))
    return sum(vals) / len(vals) if vals else None


def _gaps(pos):
    """Per part name -> (n,) gap in % of height; None when the head is not tracked."""
    if not all(k in pos for k in ("head", "head_end", "root", "neck")):
        return None
    unit = _height(pos) / 100.0
    hp = (pos["head"] + pos["head_end"]) * 0.5
    out = {}
    for part, (a, b, against) in PARTS.items():
        for s in SIDES:
            na, nb = a + s, b + s
            if na not in pos or nb not in pos:
                continue
            d = []
            if "head" in against:
                d.append(_point_seg(hp, pos[na], pos[nb]))
            if "torso" in against:
                d.append(_seg_seg(pos[na], pos[nb], pos["root"], pos["neck"]))
            out[part + s] = np.min(d, axis=0) / unit
    segs = {s: [(pos[p + s], pos[q + s]) for p, q, _ in (PARTS[k] for k in ARMS)
                if p + s in pos and q + s in pos] for s in SIDES}
    if segs[".L"] and segs[".R"]:
        out["arms"] = np.min([_seg_seg(a0, a1, b0, b1) for a0, a1 in segs[".L"] for b0, b1 in segs[".R"]],
                             axis=0) / unit
    return out


def gap(his, stick, frames):
    g_h, g_s = _gaps(his), _gaps(stick)
    if g_h is None or g_s is None:
        return {"skipped": "head or head end not tracked"}
    out = {}
    for k in g_h:
        if k not in g_s:
            continue
        i = int(np.argmin(g_h[k]))
        out[k] = {"closest": round(float(g_h[k][i]), 2), "frame": frames[i],
                  "stick": round(float(g_s[k][i]), 2), "diff": round(float(g_h[k][i] - g_s[k][i]), 2)}
    return out


def _mirror_err(pos):
    need = ("root", "neck", "upper_arm.L", "upper_arm.R", "hand.L", "hand.R")
    if not all(k in pos for k in need):
        return None
    c = (pos["root"] + pos["neck"]) * 0.5
    up = pos["neck"] - pos["root"]
    up /= np.maximum(np.linalg.norm(up, axis=1, keepdims=True), 1e-12)
    n = pos["upper_arm.L"] - pos["upper_arm.R"]
    n -= up * np.einsum("ij,ij->i", n, up)[:, None]
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    p = pos["hand.L"]
    m = p - 2.0 * np.einsum("ij,ij->i", p - c, n)[:, None] * n
    return np.linalg.norm(m - pos["hand.R"], axis=1)


def left_right(his, stick, frames):
    e_h, e_s = _mirror_err(his), _mirror_err(stick)
    if e_h is None or e_s is None:
        return {"skipped": "hands, shoulders or torso not tracked"}
    on = e_s / _height(stick) < MIRROR_NEAR
    if not on.any():
        return {"frames": 0}
    pct = e_h / _height(his) * 100.0
    idx = np.flatnonzero(on)
    i = int(idx[np.argmax(pct[idx])])
    return {"frames": int(on.sum()), "worst": round(float(pct[i]), 2), "frame": frames[i],
            "mean": round(float(pct[idx].mean()), 2)}


def _runs(mask):
    runs, start = [], None
    for i, v in enumerate(mask):
        if v and start is None:
            start = i
        elif not v and start is not None:
            runs.append((start, i))
            start = None
    if start is not None:
        runs.append((start, len(mask)))
    return [(a, b) for a, b in runs if b - a >= 2]


def _speed(p, dt):
    v = np.zeros(len(p))
    if len(p) > 1:
        d = np.linalg.norm(np.diff(p, axis=0), axis=1) / dt
        v[0], v[-1] = d[0], d[-1]
        v[1:-1] = (d[:-1] + d[1:]) * 0.5
    return v


def foot_slide(his, stick, frames, dt):
    leg_h, leg_s = _leg(his), _leg(stick)
    if not leg_h or not leg_s:
        return {"skipped": "legs not tracked"}
    ankles = [f"ankle{s}" for s in SIDES if f"ankle{s}" in his and f"ankle{s}" in stick]
    if not ankles:
        return {"skipped": "ankles not tracked"}
    floor = min(float(stick[a][:, 2].min()) for a in ankles)
    out = {}
    for a in ankles:
        ps, ph = stick[a], his[a]
        planted = (_speed(ps, dt) / leg_s < PLANT_SPEED) & (ps[:, 2] - floor < PLANT_HEIGHT * leg_s)
        worst, worst_f, stick_worst, n = 0.0, None, 0.0, 0
        for b, e in _runs(planted):
            n += 1
            sh = np.linalg.norm((ph[b:e] - ph[b])[:, :2], axis=1) / leg_h * 100.0
            ss = np.linalg.norm((ps[b:e] - ps[b])[:, :2], axis=1) / leg_s * 100.0
            if sh.max() > worst:
                worst, worst_f = float(sh.max()), frames[b + int(np.argmax(sh))]
            stick_worst = max(stick_worst, float(ss.max()))
        out[a] = {"plants": n, "worst": round(worst, 2), "frame": worst_f, "stick_worst": round(stick_worst, 2)}
    return out


def _acc(p, dt):
    a = np.zeros(len(p))
    if len(p) > 2:
        a[1:-1] = np.linalg.norm(p[2:] - 2.0 * p[1:-1] + p[:-2], axis=1) / (dt * dt)
    return a


def pops(his, stick, frames, dt):
    hh, hs = _height(his), _height(stick)
    by, flagged = {}, []
    for k in sorted(set(his) & set(stick)):
        sp_h, sp_s = _speed(his[k], dt) / hh, _speed(stick[k], dt) / hs
        ac_h, ac_s = _acc(his[k], dt) / hh, _acc(stick[k], dt) / hs
        i = int(np.argmax(ac_h))
        ratio = float(ac_h[i]) / max(float(ac_s.max()), ACC_FLOOR)
        by[k] = {"speed": [round(float(sp_h.max()), 2), round(float(sp_s.max()), 2)],
                 "acc": [round(float(ac_h[i]), 1), round(float(ac_s.max()), 1)],
                 "ratio": round(ratio, 2), "frame": frames[i]}
        if ratio > POP_RATIO:
            flagged.append(k)
    return {"flagged": flagged, "by_joint": by}


LIMB = {"hand": ("upper_arm", "forearm", "hand"), "ankle": ("thigh", "shin", "ankle")}


def placement(his, targets, frames):
    out = {}
    for end, tg in sorted(targets.items()):
        kind, side = end[:-2], end[-2:]
        chain = [n + side for n in LIMB.get(kind, ())]
        if end not in his or not chain or not all(n in his for n in chain):
            continue
        length = sum(float(np.linalg.norm(his[chain[i + 1]][0] - his[chain[i]][0])) for i in range(2))
        err = np.linalg.norm(his[end] - np.asarray(tg, float), axis=1) / max(length, 1e-9)
        i = int(np.argmax(err))
        out[end] = {"worst": round(float(err[i]), 3), "frame": frames[i], "mean": round(float(err.mean()), 3)}
    return out


def _bend(pos, a, b, c):
    u, v = pos[b] - pos[a], pos[c] - pos[b]
    cos = np.einsum("ij,ij->i", u, v) / np.maximum(np.linalg.norm(u, axis=1) * np.linalg.norm(v, axis=1), 1e-12)
    return np.degrees(np.arccos(np.clip(cos, -1.0, 1.0)))


def joint_bend(his, stick, frames):
    out = {}
    for joint, (a, b, c) in limits.JOINTS.items():
        for side in SIDES:
            names = (a + side, b + side, c + side)
            if not all(n in his and n in stick for n in names):
                continue
            bh, bs = _bend(his, *names), _bend(stick, *names)
            i = int(np.argmax(bh))
            out[joint + side] = {"his": round(float(bh[i]), 1), "frame": frames[i], "stick": round(float(bs.max()), 1),
                                 "limit": limits.BEND[joint],
                                 "past": round(max(0.0, float(bh[i]) - limits.BEND[joint]), 1)}
    return out


def loop_seam(his, stick):
    names = sorted(set(his) & set(stick))
    if not names or "root" not in names:
        return {"skipped": "nothing tracked"}
    rel = lambda pos, k, i: pos[k][i] - pos["root"][i] if k != "root" else np.array([0.0, 0.0, pos["root"][i][2]])
    seam = lambda pos, k: float(np.linalg.norm(rel(pos, k, -1) - rel(pos, k, 0)))
    gap_s = max(seam(stick, k) for k in names) / _height(stick)
    if gap_s > LOOP_NEAR:
        return {"loop": False, "stick": round(gap_s * 100.0, 2)}
    gaps = {k: seam(his, k) / _height(his) * 100.0 for k in names}
    k = max(gaps, key=gaps.get)
    return {"loop": True, "stick": round(gap_s * 100.0, 2), "worst": round(gaps[k], 2), "joint": k}


INSIDE_BODY = ("root", "spine", "spine2", "chest", "neck", "head")
INSIDE_ARM = {"upper_arm": ("head",), "forearm": INSIDE_BODY, "hand": INSIDE_BODY}


def inside(parts, his, frames):
    """parts: {role: {"seg": [(a, b) per frame], "r": radius}}."""
    if not parts:
        return {"skipped": "no part sizes"}
    unit = _height(his) / 100.0
    seg = {r: (np.array([a for a, _ in p["seg"]]), np.array([b for _, b in p["seg"]]), p["r"]) for r, p in parts.items()}
    out = {}

    def depth(x, y):
        a0, a1, ra = seg[x]
        b0, b1, rb = seg[y]
        return (ra + rb) - _seg_seg(a0, a1, b0, b1)

    for part, against in INSIDE_ARM.items():
        for side in SIDES:
            x = part + side
            if x not in seg:
                continue
            best, frame, what = 0.0, None, None
            for y in against:
                if y not in seg:
                    continue
                dd = depth(x, y)
                i = int(np.argmax(dd))
                if dd[i] > best:
                    best, frame, what = float(dd[i]), frames[i], y
            out[x] = {"cm": round(best * 100.0, 1), "pct": round(best / unit, 2), "frame": frame, "into": what}
    best, frame, what = 0.0, None, None
    for p1 in ("forearm.L", "hand.L"):
        for p2 in ("forearm.R", "hand.R"):
            if p1 in seg and p2 in seg:
                dd = depth(p1, p2)
                i = int(np.argmax(dd))
                if dd[i] > best:
                    best, frame, what = float(dd[i]), frames[i], f"{p1} / {p2}"
    out["arms"] = {"cm": round(best * 100.0, 1), "pct": round(best / unit, 2), "frame": frame, "into": what}
    return out


def measure(his: dict, stick: dict, frames: list, frame_time: float, targets: dict | None = None,
            parts: dict | None = None) -> dict:
    his = {k: np.asarray(v, float) for k, v in his.items()}
    stick = {k: np.asarray(v, float) for k, v in stick.items()}
    return {
        "placement": placement(his, targets or {}, frames) if targets else {"skipped": "no targets (rot)"},
        "joint_bend": joint_bend(his, stick, frames),
        "loop_seam": loop_seam(his, stick),
        "inside": inside(parts or {}, his, frames),
        "frame_time": frame_time,
        "height": {"his": round(_height(his), 4), "stick": round(_height(stick), 4)},
        "gap": gap(his, stick, frames),
        "left_right": left_right(his, stick, frames),
        "foot_slide": foot_slide(his, stick, frames, frame_time),
        "pops": pops(his, stick, frames, frame_time),
    }
