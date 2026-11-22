"""Transfer: a clip's source matrices -> per-frame pose of the target. Pure numpy, no Blender.

Port of the loop that lived in retarget_bvh.py main() (2026-11-21), same maths:

  world_rotation(target, t) = Rsrc(t) . Rsrc(ref)^-1 . bind(target)

parent-first; clavicles slerped toward the source by clavicle_damp; upper arms capped at arm_cap
(their children ride the correction); in ik mode the arm and leg chains are re-aimed by closed-form
two-bone IK to a target blended between limb-anchored and hip-anchored by ik_body; the root follows
the clip's travel scaled by target height / source height (root_loc).

Inputs (built by blender/pose_io.py, or by a test fixture):
  src = {"frames": [f0..f1], "world": {frame: {joint: 4x4}}, "rest_world": {joint: 4x4},
         "parent": {joint: parent}, "height_f0": float,
         "frame_time": seconds (optional; body check skipped without it),
         "ends": {"head_end" | "hand_end.L" | "hand_end.R": joint} (optional, the source's ENDS)}
  rig = {"tw": 4x4, "rest_arm": {bone: 4x4}, "parent": {bone: parent}, "length": {bone: float},
         "height": float, "order": [bones parent-first],
         "head_top": [x, y, z] world rest, top of the mesh the head bone owns (optional, body check)}
  roles: the rig version's {role: bone}
  use: [(role, source joint, target bone)] parent-first
  s: resolved setting values (mode, ik_body, root_loc, reference_pose, arm_cap, clavicle_damp,
     jaw_closed) + "flags" {role: bind on/off}

Output: {"frames", "rot": {bone: [[w,x,y,z]...]}, "loc": {root: [[x,y,z]...]}, "pose_check",
         "proportions", "body_check", "info"} - pose basis values, written straight onto the pose bones.
"""
from __future__ import annotations

import math

import numpy as np

from .. import roles as R
from . import body_check, placement
from . import pose_check as PC
from . import proportions
from .bind import bind
from .linalg import (Y, Z, aim_dir, axis_angle, mat_to_quat, ncols, quat_axis_angle, quat_to_mat,
                     slerp_from_identity, translate, unit)

REQUIRED = ("mode", "ik_body", "root_loc", "reference_pose", "arm_cap", "clavicle_damp",
            "jaw_closed", "bind_axis", "flags")
BODY_REQUIRED = ("anchors", "contact_near", "contact_far", "elbow_straight", "hand_rotation", "reach_soft")
BODY_ROLES = ("root", "spine", "chest", "neck", "upper_arm.L", "upper_arm.R", "thigh.L", "thigh.R")


def cap_elevation(m3, max_deg):
    """Stop a bone pointing higher than max_deg above horizontal; return the correction too."""
    d = unit(m3 @ Y)
    elev = math.degrees(math.asin(max(-1.0, min(1.0, d[2]))))
    if elev <= max_deg:
        return m3, None
    horiz = np.array([d[0], d[1], 0.0])
    if np.linalg.norm(horiz) < 1e-6:
        horiz = np.array([1.0, 0.0, 0.0])
    axis = np.cross(unit(horiz), Z)
    if np.linalg.norm(axis) < 1e-6:
        return m3, None
    r = axis_angle(unit(axis), -math.radians(elev - max_deg))
    return r @ m3, r


def soft_reach(d, reach, soft):
    """Distance the limb is sent: d itself up to reach x (1 - soft), then easing toward the full reach
    instead of stopping dead at it (a hard stop is a kink: a pop the stick does not have)."""
    knee = reach * (1.0 - soft)
    if soft <= 0.0 or d <= knee:
        return d
    span = reach * soft
    return knee + span * (1.0 - math.exp(-(d - knee) / span))


def two_bone_ik(a, target, pole, l1, l2, soft=0.0):
    """Closed-form two-link IK; returns the middle joint. soft > 0: soft reach (body mode)."""
    to = target - a
    d = float(np.linalg.norm(to))
    if d < 1e-6:
        return a + np.array([0.0, 0.0, -l1])
    d = soft_reach(d, l1 + l2, soft)
    d = max(abs(l1 - l2) + 1e-4, min(l1 + l2 - 1e-4, d))
    n = unit(to)
    u = pole - a
    u = u - n * float(np.dot(u, n))
    if np.linalg.norm(u) < 1e-6:
        u = np.cross(n, Z)
        if np.linalg.norm(u) < 1e-6:
            u = np.cross(n, [1.0, 0.0, 0.0])
    u = unit(u)
    cos_a = max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2.0 * l1 * d)))
    ang = math.acos(cos_a)
    return a + l1 * (math.cos(ang) * n + math.sin(ang) * u)


def _body_target(chain, a, P, Q, Wf, s, L_s, L_h, leg_ratio, lift, rest_root, ref_root, s_head_end, lens):
    """Target and pole point of one limb in body mode (plan order 6 items 2-5)."""
    up_r, mid_r, end_r = chain
    side = up_r[-2:]
    if up_r.startswith("upper_arm"):
        F_s = placement.frame(Q("neck") - Q("chest"), Q("upper_arm.L") - Q("upper_arm.R"))
        F_h = placement.frame(P("neck") - P("chest"), P("upper_arm.L") - P("upper_arm.R"))
        s_mid = (Q("upper_arm.L") + Q("upper_arm.R")) * 0.5
        h_mid = (P("upper_arm.L") + P("upper_arm.R")) * 0.5
        hp = None
        if s_head_end and s_head_end in Wf:
            hp = (Q("head") + Wf[s_head_end][:3, 3]) * 0.5
        d = placement.body_distance(Q(end_r), Q("root"), Q("neck"), hp)
        target, _ = placement.hand(Q(end_r), Q(up_r), s_mid, d, a, h_mid, F_s, F_h, L_s, L_h,
                                   s["contact_near"], s["contact_far"])
        fallback, limb_s = placement.ELBOW_FALLBACK, L_s["arm"]
    else:
        F_s = placement.frame(Q("spine") - Q("root"), Q("thigh.L") - Q("thigh.R"))
        F_h = placement.frame(P("spine") - P("root"), P("thigh.L") - P("thigh.R"))
        target = rest_root + lift + (Q(end_r) - ref_root) * leg_ratio
        fallback, limb_s = placement.KNEE_FALLBACK, L_s["leg"]
    d = placement.pole(Q(up_r), Q(mid_r), Q(end_r), F_s, F_h, fallback, s["elbow_straight"], limb_s)
    return target, a + d * lens[0]


def transfer(src: dict, rig: dict, roles: dict, use: list, s: dict, idle_rots: dict | None = None) -> dict:
    missing = [k for k in REQUIRED if k not in s]
    if missing:
        raise ValueError(f"transfer: settings missing {missing}")
    if s["mode"] not in ("ik", "rot", "body"):
        raise ValueError(f"mode {s['mode']!r}")
    body = s["mode"] == "body"
    placed = s["mode"] in ("ik", "body")       # hands and feet placed by the two-bone IK
    if body:
        need = [k for k in BODY_REQUIRED if k not in s]
        if need:
            raise ValueError(f"transfer: body mode settings missing {need}")
    frames = list(src["frames"])
    f0, f1 = frames[0], frames[-1]
    W = src["world"]
    tw = np.asarray(rig["tw"], float)
    scale_x = float(np.linalg.norm(tw[:3, 0]))
    tw_inv = np.linalg.inv(tw)
    rest_world = {b: tw @ np.asarray(m, float) for b, m in rig["rest_arm"].items()}
    parent = rig["parent"]
    rest_rel = {b: (np.linalg.inv(rest_world[parent[b]]) @ rest_world[b]) if parent.get(b) else None
                for b in rest_world}
    rest_rot = {t: ncols(rest_world[t][:3, :3]) for _, _, t in use}
    rest_head = {t: rest_world[t][:3, 3].copy() for _, _, t in use}
    info = []

    segs = PC.segments(use, src["parent"], parent)
    bind_rot, ref_inv = bind(use, W[f0], src.get("rest_world", {}), rest_rot, s["flags"],
                             s["reference_pose"] if s["reference_pose"] in ("frame1", "tpose") else "idle",
                             idle_rots, axis=s["bind_axis"], segments=segs, rest_world=rest_world)

    t_of = {r: t for r, _, t in use}
    s_of = {r: sj for r, sj, _ in use}
    root_t = roles.get("root")
    root_src = s_of.get("root")
    clavicles = {roles[c] for c in R.CLAVICLES if c in roles}
    capped = {}
    for side in R.SIDES:
        up, lo, end = (roles.get(f"upper_arm{side}"), roles.get(f"forearm{side}"), roles.get(f"hand{side}"))
        if up:
            capped[up] = [b for b in (lo, end) if b]

    # chains: upper target bone -> (lower bone, source root, mid, end), lengths and scale
    chains, chain_len, chain_scale, chain_role = {}, {}, {}, {}
    for up_r, lo_r, end_r in R.CHAINS.values():
        up, lo = roles.get(up_r), roles.get(lo_r)
        sroot, smid, send = s_of.get(up_r), s_of.get(lo_r), s_of.get(end_r)
        if not (up and lo and up in rest_world and lo in rest_world and sroot and smid and send):
            continue
        if not all(j in W[f0] for j in (sroot, smid, send)):
            continue
        p = lambda j: W[f0][j][:3, 3]
        sl = float(np.linalg.norm(p(smid) - p(sroot)) + np.linalg.norm(p(send) - p(smid)))
        tl1 = float(np.linalg.norm(rest_world[up][:3, 3] - rest_world[lo][:3, 3]))
        tl2 = float(rig["length"][lo]) * scale_x
        chains[up] = (lo, sroot, smid, send)
        chain_role[up] = (up_r, lo_r, end_r)
        chain_len[up] = (tl1, tl2)
        chain_scale[up] = (tl1 + tl2) / max(sl, 1e-6)
    if placed:
        info.append(f"IK chains {sorted(chains)} lengths "
                    f"{ {k: (round(a, 3), round(b, 3)) for k, (a, b) in chain_len.items()} }")

    travel = float(rig["height"]) / max(float(src["height_f0"]), 1e-6)
    ref_root = W[f0][root_src][:3, 3].copy() if root_src else np.zeros(3)

    # body mode: lengths on both bodies, hips travel by leg length, floor offset (plan order 6 items 1, 5, 6)
    lengths = None
    if body:
        missing_roles = [r for r in BODY_ROLES if r not in t_of]
        if missing_roles:
            raise ValueError(f"body mode needs roles {missing_roles}")
        L_s = proportions.lengths({r: W[f0][sj][:3, 3] for r, sj, _ in use})
        L_h = proportions.lengths({r: rest_world[t][:3, 3] for r, _, t in use})
        leg_ratio = L_h["leg"] / L_s["leg"]
        ankles = [r for r in ("ankle.L", "ankle.R") if r in t_of]
        lift = np.zeros(3)
        if ankles:
            lift[2] = (min(rest_world[t_of[a]][2, 3] for a in ankles)
                       - (rest_head[root_t][2] + (min(W[f0][s_of[a]][2, 3] for a in ankles) - ref_root[2]) * leg_ratio))
        s_head_end = (src.get("ends") or {}).get("head_end") if "head" in s_of else None
        lengths = {"stick": {k: round(v, 4) for k, v in L_s.items()}, "his": {k: round(v, 4) for k, v in L_h.items()},
                   "leg_ratio": round(leg_ratio, 4), "floor_lift": round(float(lift[2]), 4)}
        info.append(f"body: leg ratio {leg_ratio:.4f}, floor lift {lift[2]:.4f}")
    targets = {}                                # end role -> [target per frame], placement error check

    worst = {}
    rot = {t: [] for _, _, t in use}
    loc = {root_t: []} if root_t in rot else {}
    order = rig["order"]

    # body check positions: roles on both bodies, plus end points (target: bone tail; stick: ENDS)
    src_ends = {k: j for k, j in (src.get("ends") or {}).items() if j in W[f0]}
    tgt_ends = {f"{r}_end{x}": t_of[r + x] for r, x in (("head", ""), ("hand", ".L"), ("hand", ".R"))
                if r + x in t_of}
    tgt_ends = {k: t for k, t in tgt_ends.items() if k in src_ends}
    # his head end: the top of the mesh the head bone owns (rig["head_top"], world rest), carried by
    # the head bone; the bone's tail when that is not given (a UniRig head bone stops short)
    head_top_local = None
    if rig.get("head_top") is not None and "head_end" in tgt_ends:
        hb = tgt_ends["head_end"]
        head_top_local = np.linalg.inv(rest_world[hb]) @ np.array([*rig["head_top"], 1.0])
    his_pos = {r: [] for r, _, _ in use}
    his_pos.update({k: [] for k in tgt_ends})
    stick_pos = {r: [] for r, _, _ in use}
    stick_pos.update({k: [] for k in tgt_ends})

    for frame in frames:
        Wf = W[frame]
        posed = {}

        def fk(b):
            """World matrix of b this frame: set if driven already, else rest-relative to its parent."""
            if b in posed:
                return posed[b]
            p = parent.get(b)
            m = rest_world[b] if not p else fk(p) @ rest_rel[b]
            return m

        ride, aim_at, hand_fix = {}, {}, {}
        P = lambda r: fk(t_of[r])[:3, 3]        # his joint this frame (parents already posed)
        Q = lambda r: Wf[s_of[r]][:3, 3]        # the stick's
        for role, sj, t in use:
            m = Wf[sj]
            delta = ncols(m[:3, :3]) @ ref_inv[sj]
            if t in clavicles and s["clavicle_damp"] < 1.0:
                delta = quat_to_mat(slerp_from_identity(mat_to_quat(delta), s["clavicle_damp"]))
            want = delta @ bind_rot[t]
            a = fk(t)[:3, 3]
            if placed and t in chains:
                lo, sroot, smid, send = chains[t]
                if body:
                    target, pole = _body_target(chain_role[t], a, P, Q, Wf, s, L_s, L_h, leg_ratio, lift,
                                                rest_head[root_t], ref_root, s_head_end, chain_len[t])
                else:
                    hips = fk(root_t)[:3, 3] if root_t else a
                    sh = Wf[root_src][:3, 3] if root_src else np.zeros(3)
                    target, pole = placement.ik(a, hips, Wf[sroot][:3, 3], Wf[smid][:3, 3], Wf[send][:3, 3], sh,
                                                chain_scale[t], travel, s["ik_body"])
                if t in capped:
                    to = target - a
                    elev = math.degrees(math.asin(max(-1.0, min(1.0, unit(to)[2]))))
                    if elev > s["arm_cap"]:
                        horiz = np.array([to[0], to[1], 0.0])
                        if np.linalg.norm(horiz) > 1e-6:
                            ax = np.cross(unit(horiz), Z)
                            if np.linalg.norm(ax) > 1e-6:
                                to = axis_angle(unit(ax), -math.radians(elev - s["arm_cap"])) @ to
                                target = a + to
                l1, l2 = chain_len[t]
                mid = two_bone_ik(a, target, pole, l1, l2, s["reach_soft"] if body else 0.0)
                want = aim_dir(want, mid - a)
                aim_at[lo] = (mid, target)
                targets.setdefault(chain_role[t][2], []).append(target.copy())
                if body and chain_role[t][0].startswith("upper_arm") and roles.get(chain_role[t][2]):
                    hand_fix[lo] = roles[chain_role[t][2]]
            elif placed and t in aim_at:
                mid, target = aim_at[t]
                copy = want
                want = aim_dir(want, target - mid)
                if t in hand_fix and s["hand_rotation"] > 0:
                    # the IK turned the lower limb; turn its end bone (hand / ankle) the same share
                    fix = want @ copy.T
                    ride[hand_fix[t]] = (fix if s["hand_rotation"] >= 1.0 else
                                         quat_to_mat(slerp_from_identity(mat_to_quat(fix), s["hand_rotation"])))
            elif t in capped:
                want, r = cap_elevation(want, s["arm_cap"])
                for child in capped[t]:
                    ride[child] = r
            elif ride.get(t) is not None:
                want = ride[t] @ want
            if t == root_t:
                if not s["root_loc"]:
                    here = rest_head[t]
                elif body:
                    here = rest_head[t] + (m[:3, 3] - ref_root) * leg_ratio + lift
                else:
                    here = rest_head[t] + (m[:3, 3] - ref_root) * travel
            else:
                here = a
            posed[t] = translate(want, here)

        # pose basis for the driven bones: basis = rest_local^-1 . parent_pose^-1 . pose (armature space)
        for _, _, t in use:
            pose_arm = tw_inv @ posed[t]
            p = parent.get(t)
            if p:
                par_arm = tw_inv @ fk(p)
                basis = np.linalg.inv(rest_rel[t]) @ np.linalg.inv(par_arm) @ pose_arm
                # rest_rel is world-relative; armature-relative is the same matrix since tw cancels
            else:
                basis = np.linalg.inv(tw_inv @ rest_world[t]) @ pose_arm
            q = mat_to_quat(basis[:3, :3])
            if rot[t] and float(np.dot(rot[t][-1], q)) < 0:
                q = -q
            rot[t].append(q)
            if t == root_t:
                loc[t].append(basis[:3, 3].copy())

        for r, sj, t in use:
            his_pos[r].append(posed[t][:3, 3].copy())
            stick_pos[r].append(Wf[sj][:3, 3].copy())
        for k, t in tgt_ends.items():
            if k == "head_end" and head_top_local is not None:
                his_pos[k].append((posed[t] @ head_top_local)[:3])
            else:
                his_pos[k].append(posed[t][:3, 3] + posed[t][:3, 1] * float(rig["length"][t]) * scale_x)
            stick_pos[k].append(Wf[src_ends[k]][:3, 3].copy())

        if PC.sample(frame, f0, f1):
            src_pos = {sj: Wf[sj][:3, 3] for _, sj, _ in use}
            tgt_pos = {t: posed[t][:3, 3] for _, _, t in use}
            PC.measure(segs, src_pos, tgt_pos, worst, frame)

    jaw = roles.get("jaw")
    jaw_q = None
    if jaw and jaw in rest_world and s["jaw_closed"] > 0:
        axis = unit(np.linalg.inv(rest_world[jaw][:3, :3]) @ np.array([1.0, 0.0, 0.0]))
        jaw_q = quat_axis_angle(axis, math.radians(-s["jaw_closed"]))

    src_ref = {r: W[f0][sj][:3, 3] for r, sj, _ in use}
    tgt_ref = {r: rest_world[t][:3, 3] for r, _, t in use}
    return {
        "frames": frames,
        "rot": {t: np.array(v) for t, v in rot.items()},
        "loc": {t: np.array(v) for t, v in loc.items()},
        "jaw": None if jaw_q is None else {"bone": jaw, "quat": jaw_q},
        "pose_check": PC.report(worst, use),
        "segments": len(segs),
        "proportions": proportions.measure(src_ref, tgt_ref),
        "body_check": (dict(body_check.measure(his_pos, stick_pos, frames, float(src["frame_time"]),
                                               targets={k: v for k, v in targets.items() if len(v) == len(frames)}),
                            head_end="mesh top" if head_top_local is not None else "bone tail")
                       if src.get("frame_time") else {"skipped": "clip has no frame time"}),
        "lengths": lengths,
        "info": info + [f"travel {travel:.4f}", f"driving {len(use)} bones"],
    }
