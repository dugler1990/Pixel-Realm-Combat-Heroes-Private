"""The geometry of a held weapon, numpy only (no Blender): weapon_grip.py's shape and hand steps, testable alone.

Points are world-space arrays (N, 3), Blender Z up. PLAN_weapons.md D13 (handle end), D15 (closed hand).
"""
import numpy as np

END_SHARE = 0.15        # the end slices whose mean radius is recorded (handle / tip): for the record only (D9)
GRIP_WINDOW = 0.03      # verts within this share of the length of the grip point give its place and radius (D9)


def unit(v):
    v = np.asarray(v, np.float64)
    return v / np.linalg.norm(v)


def weapon_axis(W, handle="bottom", offset=0.12):
    """The weapon's long axis, handle -> tip, and its grip point.

    The axis is the first principal direction; the handle is the end at the bottom (or top) of the drawing (the glTF
    import keeps the drawing's up as +Z). The grip point is `offset` of the length from the handle end: the mean of the
    verts within GRIP_WINDOW of it. Returns a dict: axis, side (the second principal direction: the flat), length,
    grip, radius (the median distance of those verts from the axis, model units), end_radius (handle, tip)."""
    if handle not in ("bottom", "top"):
        raise ValueError(f"handle bottom | top, not {handle}")
    W = np.asarray(W, np.float64)
    centre = W.mean(0)
    _, _, vt = np.linalg.svd(W - centre, full_matrices=False)
    axis = vt[0]
    if (axis[2] < 0) == (handle == "bottom"):            # make the axis run handle -> tip
        axis = -axis
    t = (W - centre) @ axis
    lo, hi = float(t.min()), float(t.max())
    L = hi - lo
    radial = np.linalg.norm((W - centre) - np.outer(t, axis), axis=1)
    grip_t = lo + offset * L
    near = np.abs(t - grip_t) < GRIP_WINDOW * L
    grip = W[near].mean(0) if near.any() else centre + axis * grip_t
    return {"axis": axis, "side": vt[1], "length": L, "grip": grip,
            "radius": float(np.median(radial[near])) if near.any() else 0.0,
            "end_radius": (float(radial[t < lo + END_SHARE * L].mean()), float(radial[t > hi - END_SHARE * L].mean()))}


def hand_frame(H, hand_dir, body_mid, forward):
    """The hand's frame from its verts H (hand bone + finger bones): along (wrist -> fingers, the way `hand_dir`
    points), the knuckle line (turned towards `forward`: where the blade goes) and the palm normal (turned towards
    `body_mid`: the palm faces his body's middle). Returns (along, knuckles, palm) unit vectors."""
    H = np.asarray(H, np.float64)
    hc = H.mean(0)
    _, _, hv = np.linalg.svd(H - hc, full_matrices=False)
    a, x, n = hv[0], hv[1], hv[2]
    if a @ np.asarray(hand_dir) < 0:
        a = -a
    mid = np.asarray(body_mid, np.float64) - hc
    mid[2] = 0
    if n @ mid < 0:
        n = -n
    if x @ np.asarray(forward) < 0:
        x = -x
    return a, x, n


def pocket(K, along, knuckles, palm, palm_skin, finger_skin, finger_len, r):
    """The grip point where a closed hand holds a handle of radius r (D15): touching the palm surface (the hand bone's
    skin over the first finger bone's length before the finger base K, mid-hand) and just behind the first finger
    (its skin towards the palm). Returns (C, palm_s, finger_s); palm_s / finger_s are distances from K along `palm`."""
    rel = np.asarray(palm_skin, np.float64) - K
    band = (rel @ along > -finger_len) & (rel @ along < 0) & (np.abs(rel @ knuckles) < finger_len / 2)
    if not band.any():
        raise ValueError("no palm skin before the finger base: no closed hand")
    palm_s = float((rel[band] @ palm).max())
    finger_s = float(((np.asarray(finger_skin, np.float64) - K) @ palm).max())
    return K + palm * (palm_s + r) - along * (finger_s + r), palm_s, finger_s


def handle_gap(P, C, direction, r):
    """Each point's distance to the handle's surface (a cylinder through C along `direction`, radius r); negative
    inside it."""
    q = np.asarray(P, np.float64) - C
    d = unit(direction)
    return np.linalg.norm(q - np.outer(q @ d, d), axis=1) - r


def inside_palm(P, K, along, palm, palm_s):
    """Which points are in the palm: wrist side of the finger base K and under the palm surface."""
    rel = np.asarray(P, np.float64) - K
    return (rel @ along < 0) & (rel @ palm < palm_s)
