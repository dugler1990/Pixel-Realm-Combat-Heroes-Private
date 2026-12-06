"""Session F pins (his redo notes, 2026-12-06): one cell's "pins" spec -> one constraint file.

    build_move_pins.py <poses_dir> <ref.npz> <frames> <out.json> '<pins json>'

The pins spec (all optional but "ends"):
  ends      pose name (poses_dir/<name>.json), whole-body on the first and last frame. The first is placed on the
            reference's frame-0 spot and heading (as build_guard_pins.py); the last where travel / orbit says,
            else where he started, facing the same way (an in-place move ends where it began).
  travel    [forward, left] m, in his frame-0 facing: the end guard is pinned that far away. Session D's pinned
            back-out / backstep / circles ended where the unpinned take ended, so a take that barely moved could not move.
  orbit     {"radius": r, "deg": a, "side": "left"|"right"}: circling an opponent r m in front of him; the end guard
            is turned a deg about that opponent, still facing him.
  mid       true: the same pose also on the middle frame, halfway along (steps: stance width held mid-step).
  joint     {"name": J, "pick": "high"|"forward"|<frame>, "height": h}: J pinned (EndEffector) on the reference
            frame where J is highest / furthest forward (or that frame: no take lifts the lead knee for a check), that frame moved so J is at h m (a saved pin keeps rotations + root only,
            so the whole frame moves, R1) and along the travel line by the share of the clip gone by.
  lean      {"deg": a}: on the reference frame where his head is furthest back, the body above Spine1 turned a
            further a deg back about Spine1 (FullBody on that frame).
Facing: forward = up x (right hip - left hip) = (lr.z, -lr.x) in (x, z) (build_path_pins.py).
"""
import json
import sys

import numpy as np
import torch
import kimodo.constraints as kc
from kimodo.skeleton import SOMASkeleton77

poses, ref_path, T, out, spec = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4], json.loads(sys.argv[5])
r = np.load(ref_path)
if len(r["smooth_root_pos"]) != T:
    raise SystemExit("reference has %d frames, pins asked for %d" % (len(r["smooth_root_pos"]), T))
skel = SOMASkeleton77()
N = list(skel.bone_order_names)
pose = json.load(open("%s/%s.json" % (poses, spec["ends"])))
pj, pr = np.array(pose["posed_joints"], np.float32), np.array(pose["global_rot_mats"], np.float32)
psr, ph = np.array(pose["smooth_root_pos"], np.float32), np.array(pose["global_root_heading"], np.float32)
ang = lambda v: np.arctan2(v[1], v[0])                  # heading vector -> angle, Kimodo's convention


def place(spot, head):
    """The pose turned to heading angle `head` and moved to `spot` (x, z)."""
    d = head - ang(ph)
    c, s = np.cos(d), np.sin(d)
    ry = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], np.float32)
    return ((pj - np.array([psr[0], 0, psr[2]], np.float32)) @ ry.T + np.array([spot[0], 0, spot[1]], np.float32),
            ry @ pr, np.asarray(spot, np.float32), np.array([np.cos(head), np.sin(head)], np.float32))


def facing(f):
    lr = r["posed_joints"][f, N.index("RightLeg"), [0, 2]] - r["posed_joints"][f, N.index("LeftLeg"), [0, 2]]
    fw = np.array([lr[1], -lr[0]]); return fw / np.linalg.norm(fw)


sr = r["smooth_root_pos"][:, [0, 2]]
s0, h0, fw = sr[0], ang(r["global_root_heading"][0]), facing(0)
left = np.array([fw[1], -fw[0]])                        # forward turned +90 about up, checked below against the hips
if (r["posed_joints"][0, N.index("LeftLeg"), [0, 2]] - r["posed_joints"][0, N.index("RightLeg"), [0, 2]]) @ left < 0:
    left = -left
end_spot, end_head, msg = s0, h0, []
if "travel" in spec:
    end_spot, end_head = s0 + spec["travel"][0] * fw + spec["travel"][1] * left, h0
    msg.append("travel %+.2f fwd %+.2f left" % tuple(spec["travel"]))
if "orbit" in spec:
    o = spec["orbit"]; c = s0 + o["radius"] * fw; v = s0 - c; a = np.radians(o["deg"])
    rot = lambda x, t: np.array([np.cos(t) * x[0] - np.sin(t) * x[1], np.sin(t) * x[0] + np.cos(t) * x[1]])
    want = left if o["side"] == "left" else -left
    t = max((a, -a), key=lambda t: (c + rot(v, t) - s0) @ want)      # the way round that takes him to that side
    end_spot = c + rot(v, t)
    turn = t                                                # still facing the opponent: turned as the line to him
    end_head = h0 - turn            # place() turns the body by -d in atan2(z, x) for heading +d (ry above)
    msg.append("orbit %s %.0f deg r %.2f: end %.2f m away, turned %+.1f deg" % (o["side"], o["deg"], o["radius"], np.linalg.norm(end_spot - s0), np.degrees(turn)))
travel = end_spot - s0
frames = [0, T - 1]
P = [place(s0, h0), place(end_spot, end_head)]
if spec.get("mid"):
    frames.insert(1, T // 2); P.insert(1, place(s0 + travel / 2, (h0 + end_head) / 2)); msg.append("mid guard f%d" % (T // 2))
cons = [kc.FullBodyConstraintSet(skel, torch.tensor(frames), torch.tensor(np.stack([p[0] for p in P])),
                                 torch.tensor(np.stack([p[1] for p in P])))]

if "joint" in spec:
    J = spec["joint"]; j = N.index(J["name"])
    jp = r["posed_joints"][:, j]
    if isinstance(J["pick"], int):
        g = J["pick"]
    elif J["pick"] == "high":
        g = int(np.argmax(jp[:, 1]))
    else:
        g = int(np.argmax((jp[:, [0, 2]] - sr) @ fw))
    if g in frames:
        raise SystemExit("%s picked on a pinned frame (%d)" % (J["name"], g))
    at = r["posed_joints"][g:g + 1].astype(np.float32).copy()
    was = float(at[0, j, 1])
    if J.get("height") is not None:
        at[..., 1] += J["height"] - was
    shift = s0 + travel * g / (T - 1) - sr[g]               # his spot at g on the travel line
    at[..., 0] += shift[0]; at[..., 2] += shift[1]
    cons.append(kc.EndEffectorConstraintSet(skel, torch.tensor([g]), torch.tensor(at),
                                            torch.tensor(r["global_rot_mats"][g:g + 1].astype(np.float32)),
                                            torch.tensor((sr[g] + shift)[None].astype(np.float32)), joint_names=[J["name"]]))
    msg.append("%s f%d at %.2f m (ref %.2f)" % (J["name"], g, at[0, j, 1], was))

if "lean" in spec:
    hd = r["posed_joints"][:, N.index("Head"), [0, 2]] - r["posed_joints"][:, N.index("Hips"), [0, 2]]
    g = int(np.argmin(hd @ fw))
    if g in frames:
        raise SystemExit("lean picked on a pinned frame (%d)" % g)
    p = r["posed_joints"][g].astype(np.float32).copy(); R = r["global_rot_mats"][g].astype(np.float32).copy()
    legs = {N.index(n) for n in N if n.startswith(("LeftLeg", "LeftShin", "LeftFoot", "LeftToe", "RightLeg", "RightShin", "RightFoot", "RightToe"))}
    upper = [i for i in range(len(N)) if i != N.index("Hips") and i not in legs]
    piv = p[N.index("Spine1")].copy()
    ax = np.array([left[0], 0, left[1]], np.float32)
    best = None
    for sgn in (1, -1):                                     # the turn that takes his head back, not forward
        t = sgn * np.radians(spec["lean"]["deg"]); K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]], np.float32)
        Q = np.eye(3, dtype=np.float32) + np.sin(t) * K + (1 - np.cos(t)) * K @ K
        head = (p[N.index("Head")] - piv) @ Q.T + piv
        if best is None or head[[0, 2]] @ fw < best[0]:
            best = (head[[0, 2]] @ fw, Q)
    Q = best[1]
    p2, R2 = p.copy(), R.copy()
    p2[upper] = (p[upper] - piv) @ Q.T + piv
    R2[upper] = Q @ R[upper]
    cons.append(kc.FullBodyConstraintSet(skel, torch.tensor([g]), torch.tensor(p2[None]), torch.tensor(R2[None])))
    msg.append("lean +%.0f deg f%d, head back %.2f -> %.2f m" % (spec["lean"]["deg"], g, -(p[N.index("Head"), [0, 2]] - p[0, [0, 2]]) @ fw,
                                                               -(p2[N.index("Head"), [0, 2]] - p2[0, [0, 2]]) @ fw))
kc.save_constraints_lst(out, cons)
print("MOVE_PINS", spec["ends"], "frames", frames, "; ".join(msg), "->", out, flush=True)
