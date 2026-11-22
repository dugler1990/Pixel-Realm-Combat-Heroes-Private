"""Hand and foot targets for the two-bone IK (PLAN_rig_library.md order 6). Pure numpy.

  ik    the target blended between limb-anchored (the stick's limb offset scaled by limb length,
        from his limb root) and hip-anchored (the stick's offset from its hips scaled by height,
        from his hips) by ik_body. Moved from transfer.py unchanged (2026-11-22); the locks hold.
  body  hands placed on his body (anchors: chest), poles from the current frame only; feet are
        placed by transfer.py (the stick's ankle scaled about the reference root by leg length).

Body directions ("the chest's own directions") are built from joint positions the same way on both
bodies, so a direction on the stick means the same direction on him whatever the bone axes:
  chest  origin mid shoulders (upper-arm heads); up chest -> neck; across right -> left shoulder
  hips   origin root; up root -> spine; across right -> left thigh
  columns (across, up, forward), forward = across x up.
"""
from __future__ import annotations

import numpy as np


def _unit(v):
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-12 else v * 0.0


def frame(up, across):
    """3x3, columns across, up, forward: up kept, across made square to it."""
    u = _unit(np.asarray(up, float))
    a = np.asarray(across, float)
    a = _unit(a - u * float(a @ u))
    return np.column_stack([a, u, np.cross(a, u)])


def _smooth(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3.0 - 2.0 * x)


def _point_seg(p, a, b):
    ab = b - a
    t = min(1.0, max(0.0, float((p - a) @ ab) / max(float(ab @ ab), 1e-12)))
    return float(np.linalg.norm(p - (a + ab * t)))


def hand(s_hand, s_shoulder, s_mid, s_body, h_shoulder, h_mid, F_s, F_h, L_s, L_h, near, far, head=None):
    """One hand's target in `body` mode, anchors chest.

    Near the body the hand keeps its offset from the chest, in the chest's directions, scaled across /
    up / forward by half shoulder width / torso / arm (keeps contact). Away from it the hand keeps its
    offset from its own shoulder scaled by arm length (keeps the reach direction, = ik at ik_body 0).
    Blend by the stick hand's distance from its body (s_body: distance already measured, metres), in
    arm lengths: 1 at `near` or closer, 0 at `far` or beyond, smooth between.

    s_mid / h_mid: mid shoulders (the chest frame's origin) on the stick / on him.

    head (anchors: nearest): {"s_hp", "h_hp": head points, "ratio": his head size / the stick's,
    "d_chest", "d_head": the stick hand's distance to its torso line / head point, "falloff": arm
    lengths}. Near the body the hand is then a blend of the chest placement and a head placement (its
    offset from the head point, in chest directions, scaled by head size), the closer anchor counting
    most: weight exp(-d / falloff) each."""
    c = F_s.T @ (s_hand - s_mid)
    c = c * np.array([L_h["half_shoulder"] / L_s["half_shoulder"], L_h["torso"] / L_s["torso"],
                      L_h["arm"] / L_s["arm"]])
    near_t = h_mid + F_h @ c
    if head is not None:
        head_t = head["h_hp"] + F_h @ (F_s.T @ (s_hand - head["s_hp"])) * head["ratio"]
        f = max(head["falloff"] * L_s["arm"], 1e-9)
        wc, wh = np.exp(-head["d_chest"] / f), np.exp(-head["d_head"] / f)
        near_t = (near_t * wc + head_t * wh) / max(wc + wh, 1e-12)
    far_t = h_shoulder + F_h @ (F_s.T @ (s_hand - s_shoulder)) * (L_h["arm"] / L_s["arm"])
    d = s_body / L_s["arm"]
    w = 1.0 if far <= near else _smooth((far - d) / (far - near))
    return far_t + (near_t - far_t) * w, w


def body_distance(p, root, neck, head_point=None):
    """Distance from a stick point to its body: the torso line, or the head point when given."""
    d = _point_seg(p, root, neck)
    if head_point is not None:
        d = min(d, float(np.linalg.norm(p - head_point)))
    return d


def pole(s_root, s_mid, s_end, F_s, F_h, fallback, straight, limb_s):
    """Bend direction (unit, world) of his elbow / knee, from this frame only.

    The stick's middle joint offset square to its root -> end line, in the stick's body directions,
    rebuilt in his. Blended toward `fallback` (a direction in body directions) by how straight the
    stick's limb is: w = min(1, |offset| / (straight x limb length)). No memory, no flip."""
    u = _unit(s_end - s_root)
    off = (s_mid - s_root) - u * float((s_mid - s_root) @ u)
    n = float(np.linalg.norm(off))
    w = min(1.0, n / max(straight * limb_s, 1e-9))
    d_stick = F_h @ (F_s.T @ (off / n)) if n > 1e-9 else np.zeros(3)
    return _unit(w * d_stick + (1.0 - w) * (F_h @ np.asarray(fallback, float)))


def _soft_floor(d, m, k):
    """d, but never below m: eased over m - k .. m + k (slope continuous), so a push has no kink."""
    x = d - m
    if k <= 0.0:
        return max(d, m)
    if x >= k:
        return d
    if x <= -k:
        return m
    return m + (x + k) ** 2 / (4.0 * k)


def keep_out(p, r_p, caps, margin, fallback):
    """Push point p (a hand, radius r_p) out of body capsules [(a, b, r)] to at least r + r_p from each
    axis; `margin` (share of that clearance) eases the push in. fallback: direction when p sits on an
    axis. One pass, each part once: the eased floor is not idempotent (a second pass would push a hand
    already on the surface out again)."""
    p = np.asarray(p, float).copy()
    for a, b, r in caps:
        ab = b - a
        t = min(1.0, max(0.0, float((p - a) @ ab) / max(float(ab @ ab), 1e-12)))
        q = a + ab * t
        v = p - q
        d = float(np.linalg.norm(v))
        m = r + r_p
        if d >= m * (1.0 + margin):
            continue
        n = v / d if d > 1e-9 else _unit(np.asarray(fallback, float))
        p = q + n * _soft_floor(d, m, m * margin)
    return p


ELBOW_FALLBACK = (0.0, 0.0, -1.0)    # backward, chest directions
KNEE_FALLBACK = (0.0, 0.0, 1.0)      # forward, hips directions


def ik(a, hips, s_root, s_mid, s_end, s_hips, k, travel, ik_body):
    """Target and pole point for one limb in `ik` mode.

    a: his limb root (shoulder / hip joint) this frame; hips: his hips; s_*: the stick's limb root,
    middle, end and hips; k: his limb length / the stick's; travel: his height / the stick's."""
    lim_t = a + (s_end - s_root) * k
    lim_p = a + (s_mid - s_root) * k
    bod_t = hips + (s_end - s_hips) * travel
    bod_p = hips + (s_mid - s_hips) * travel
    return lim_t + (bod_t - lim_t) * ik_body, lim_p + (bod_p - lim_p) * ik_body
