"""Body checks (rigging/map/body_check.py, plan order 6 step 6.1): synthetic bodies, then the icewiz fixtures."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from tools.boss_sprite_pipeline.rigging import sources
from tools.boss_sprite_pipeline.rigging.map import body_check as BC
from tools.boss_sprite_pipeline.rigging.map import character as C
from tools.boss_sprite_pipeline.rigging.map import templates
from tools.boss_sprite_pipeline.rigging.map.match import match
from tools.boss_sprite_pipeline.rigging.map.skeleton import frame_time
from tools.boss_sprite_pipeline.rigging.map.transfer import transfer

FIX = Path(__file__).parent / "fixtures"
DT = 1.0 / 30.0
N = 40

REST = {
    "root": (0, 0, 1.0), "neck": (0, 0, 1.5), "head": (0, 0, 1.55), "head_end": (0, 0, 1.75),
    "upper_arm.L": (0.2, 0, 1.45), "forearm.L": (0.45, 0, 1.45), "hand.L": (0.7, 0, 1.45), "hand_end.L": (0.85, 0, 1.45),
    "thigh.L": (0.1, 0, 1.0), "shin.L": (0.1, 0, 0.55), "ankle.L": (0.1, 0, 0.1), "foot.L": (0.1, 0.15, 0.02),
}
REST.update({k.replace(".L", ".R"): (-x, y, z) for k, (x, y, z) in list(REST.items()) if k.endswith(".L")})


def body(scale=1.0):
    """A standing body swinging its arms forward and back, mirrored, feet planted."""
    t = np.arange(N) * DT
    out = {}
    for k, p in REST.items():
        v = np.tile(np.array(p, float), (N, 1))
        if k.startswith(("forearm", "hand")):
            v[:, 1] += 0.2 * np.sin(2.0 * t)
        out[k] = v * scale
    return out


def frames():
    return list(range(1, N + 1))


def test_frame_time_is_read_from_the_motion_block():
    assert frame_time("HIERARCHY\nROOT Hips\n{\n}\nMOTION\nFrames: 3\nFrame Time: 0.0333333\n0 0 0\n") == 0.0333333
    assert frame_time("HIERARCHY\n") is None


def test_the_same_body_scores_zero():
    r = BC.measure(body(), body(), frames(), DT)
    assert all(abs(d["diff"]) < 1e-9 for d in r["gap"].values())
    assert r["left_right"]["frames"] == N and r["left_right"]["worst"] < 1e-6
    assert all(d["worst"] == d["stick_worst"] == 0.0 for d in r["foot_slide"].values())
    assert r["pops"]["flagged"] == []


def test_a_scaled_copy_scores_zero_since_every_number_is_relative_to_its_own_body():
    r = BC.measure(body(0.6), body(), frames(), DT)
    assert all(abs(d["diff"]) < 1e-6 for d in r["gap"].values())
    assert r["left_right"]["worst"] < 1e-6
    assert all(abs(d["ratio"] - 1.0) < 1e-6 or d["acc"][1] < BC.ACC_FLOOR for d in r["pops"]["by_joint"].values())
    assert r["pops"]["flagged"] == []


def test_a_hand_in_the_face_is_a_negative_gap_at_that_frame():
    his = body()
    hp = (his["head"][20] + his["head_end"][20]) / 2
    his["hand.L"][20] = hp
    r = BC.measure(his, body(), frames(), DT)
    assert r["gap"]["hand.L"]["frame"] == 21 and r["gap"]["hand.L"]["closest"] == 0.0
    assert r["gap"]["hand.L"]["diff"] < -10.0        # % of height


def test_hands_out_of_mirror_are_measured_only_on_frames_where_the_stick_mirrors():
    his = body()
    his["hand.R"][:, 2] += 0.1
    r = BC.measure(his, body(), frames(), DT)
    assert r["left_right"]["worst"] > 5.0
    stick = body()
    stick["hand.R"][:, 2] += 0.5
    assert BC.measure(his, stick, frames(), DT)["left_right"] == {"frames": 0}


def test_his_foot_sliding_under_a_planted_stick_foot_is_measured_and_the_stick_skate_beside_it():
    his = body()
    his["ankle.L"][:, 0] += np.arange(N) * 0.002
    r = BC.measure(his, body(), frames(), DT)["foot_slide"]
    leg = 0.45 + 0.45
    assert abs(r["ankle.L"]["worst"] - (N - 1) * 0.002 / leg * 100) < 0.05
    assert r["ankle.L"]["stick_worst"] == 0.0 and r["ankle.R"]["worst"] == 0.0


def test_a_one_frame_jump_is_a_pop_the_stick_does_not_have():
    his = body()
    his["hand.L"][15] += (0.0, 0.0, 0.08)
    r = BC.measure(his, body(), frames(), DT)
    assert "hand.L" in r["pops"]["flagged"] and "hand.R" not in r["pops"]["flagged"]


def _load(name):
    z = np.load(FIX / f"rig_{name}.npz")
    meta = json.loads(str(z["meta"]))
    joints, fr = meta["joints"], meta["frames"]
    world = {f: {j: z["world"][i, k] for k, j in enumerate(joints)} for i, f in enumerate(fr)}
    src = {"frames": fr, "world": world, "rest_world": {j: z["rest"][k] for k, j in enumerate(joints)},
           "parent": meta["src_parent"], "height_f0": meta["height_f0"],
           "frame_time": meta.get("frame_time"), "ends": meta.get("ends")}
    rig = {"tw": z["tw"], "rest_arm": {b: z["rest_arm"][i] for i, b in enumerate(meta["rig_order"])},
           "parent": meta["rig_parent"], "length": meta["rig_length"], "height": meta["rig_height"],
           "order": meta["rig_order"], "head_top": meta.get("rig_head_top"), "parts": meta.get("rig_parts")}
    return src, rig, meta["roles"]


def _bake(name, mp):
    src, rig, roles = _load(name)
    m = match(sources.label(list(src["world"][src["frames"][0]]), "soma"), roles, rig["order"],
              static=sources.soma.STATIC)
    depth = lambda b: 0 if not rig["parent"].get(b) else 1 + depth(rig["parent"][b])
    use = sorted([(p["role"], p["source"], p["target"]) for p in m["paired"]], key=lambda u: depth(u[2]))
    s = C.resolve({"id": "icewiz", "map": mp}, "soma")
    vals = {k: v["value"] for k, v in s.items()}
    vals["flags"] = C.bind_flags(s, [u[0] for u in use])
    return transfer(src, rig, roles, use, vals)


ICEWIZ_ROT = dict(templates.get("human")["map"], mode="rot", bind_axis="joint", bind={"root": True, "neck": True})


def test_icewiz_fixtures_carry_frame_time_and_ends_and_every_check_reports():
    for name in ("icewiz_shield", "icewiz_walk"):
        bc = _bake(name, ICEWIZ_ROT)["body_check"]
        assert abs(bc["frame_time"] - 1 / 30) < 1e-6
        assert bc["head_end"] == "mesh top"
        assert {"hand.L", "hand.R", "forearm.L", "arms"} <= set(bc["gap"])
        assert "skipped" not in bc["left_right"] and "skipped" not in bc["foot_slide"]
        assert {"hand.L", "hand_end.L", "head_end", "ankle.R"} <= set(bc["pops"]["by_joint"])


def test_a_fixture_without_frame_time_skips_the_body_check():
    src, rig, roles = _load("barb_hit")
    assert "frame_time" not in json.loads(str(np.load(FIX / "rig_barb_hit.npz")["meta"]))
    m = match(sources.label(list(src["world"][src["frames"][0]]), "soma"), roles, rig["order"],
              static=sources.soma.STATIC)
    depth = lambda b: 0 if not rig["parent"].get(b) else 1 + depth(rig["parent"][b])
    use = sorted([(p["role"], p["source"], p["target"]) for p in m["paired"]], key=lambda u: depth(u[2]))
    s = C.resolve({"id": "barb", "map": templates.get("human")["map"]}, "soma")
    vals = {k: v["value"] for k, v in s.items()}
    vals["flags"] = C.bind_flags(s, [u[0] for u in use])
    assert transfer(src, rig, roles, use, vals)["body_check"] == {"skipped": "clip has no frame time"}


# ---- body mode (plan 6.2) -------------------------------------------------------------------------

from tools.boss_sprite_pipeline.rigging.map import placement as PL
from tools.boss_sprite_pipeline.rigging.body.measure import sizes
from tools.boss_sprite_pipeline.rigging.body.types import HUMAN as HUMAN_TYPE
from tools.boss_sprite_pipeline.rigging.blocks.smoothing import soft_reach

ICEWIZ_BODY = dict(ICEWIZ_ROT, mode="body")


def test_a_scaled_copy_of_the_body_places_the_hand_at_the_scaled_place_near_and_far():
    w = {k: np.array(v, float) for k, v in REST.items()}
    small = {k: v * 0.6 for k, v in w.items()}
    L_s, L_h = sizes(w, HUMAN_TYPE), sizes(small, HUMAN_TYPE)
    F = PL.frame(w["neck"] - w["root"], w["upper_arm.L"] - w["upper_arm.R"])
    mid_s = (w["upper_arm.L"] + w["upper_arm.R"]) / 2
    for hand in (np.array([0.1, -0.15, 1.4]), np.array([0.7, -0.4, 1.6])):        # near the chest, reaching out
        for d in (0.0, 1.0):
            t, _ = PL.hand(hand, w["upper_arm.L"], mid_s, d * L_s["arm"], small["upper_arm.L"], mid_s * 0.6,
                           F, F, L_s, L_h, 0.25, 0.6)
            assert np.allclose(t, hand * 0.6, atol=1e-9)


def test_elbow_direction_follows_a_bent_stick_and_falls_back_when_straight():
    F = np.eye(3)
    s, e, h = np.zeros(3), np.array([0.25, 0.0, -0.1]), np.array([0.5, 0.0, 0.0])
    assert np.allclose(PL.pole(s, e, h, F, F, PL.ELBOW_FALLBACK, 0.1, 0.5), [0, 0, -1])
    e_up = np.array([0.25, 0.0, 0.1])
    assert np.allclose(PL.pole(s, e_up, h, F, F, PL.ELBOW_FALLBACK, 0.1, 0.5), [0, 0, 1])     # bent the other way
    straight = PL.pole(s, np.array([0.25, 0.0, 0.0]), h, F, F, PL.ELBOW_FALLBACK, 0.1, 0.5)
    assert np.allclose(straight, F @ np.array(PL.ELBOW_FALLBACK))


def test_soft_reach_is_smooth_and_never_past_full_reach():
    ds = np.linspace(0.5, 2.0, 400)
    out = np.array([soft_reach(d, 1.0, 0.05) for d in ds])
    assert np.all(np.diff(out) >= 0) and out.max() < 1.0
    assert np.allclose(out[ds <= 0.95], ds[ds <= 0.95])
    slope = np.diff(out) / np.diff(ds)
    step = ds[1] - ds[0]
    assert np.max(np.abs(np.diff(slope))) <= step / 0.05 * 1.01       # slope continuous: curvature only, no kink
    assert soft_reach(1.5, 1.0, 0.0) == 1.5                          # 0 = hard stop, as ik


def test_body_mode_on_icewiz_keeps_the_stick_wrist_bend_and_pops_nothing():
    for name in ("icewiz_shield", "icewiz_walk"):
        r = _bake(name, ICEWIZ_BODY)
        bc = r["body_check"]
        assert bc["pops"]["flagged"] == [], (name, bc["pops"]["flagged"])
        for side in (".L", ".R"):
            jb = bc["joint_bend"]["wrist" + side]
            assert abs(jb["his"] - jb["stick"]) < 7.0, (name, side, jb)
        assert r["lengths"]["leg_ratio"] > 0


def test_hand_rotation_zero_in_body_mode_is_the_world_kept_palm_and_bends_the_wrist_more():
    one = _bake("icewiz_shield", ICEWIZ_BODY)["body_check"]["joint_bend"]
    zero = _bake("icewiz_shield", dict(ICEWIZ_BODY, hand_rotation=0.0))["body_check"]["joint_bend"]
    assert zero["wrist.L"]["his"] != one["wrist.L"]["his"]


def test_body_mode_without_the_torso_roles_says_so():
    import pytest
    src, rig, roles = _load("icewiz_walk")
    roles = {k: v for k, v in roles.items() if k != "spine"}
    with pytest.raises(ValueError, match="body mode needs roles"):
        from tools.boss_sprite_pipeline.rigging.map.match import match as _m
        m = _m(sources.label(list(src["world"][src["frames"][0]]), "soma"), roles, rig["order"],
               static=sources.soma.STATIC)
        use = [(p["role"], p["source"], p["target"]) for p in m["paired"]]
        s = C.resolve({"id": "icewiz", "map": ICEWIZ_BODY}, "soma")
        vals = {k: v["value"] for k, v in s.items()}
        vals["flags"] = C.bind_flags(s, [u[0] for u in use])
        transfer(src, rig, roles, use, vals)


# ---- order 7 keep-out ------------------------------------------------------------------------------

from tools.boss_sprite_pipeline.rigging.blocks import shapes as SH
from tools.boss_sprite_pipeline.rigging.map import keep_out as KO
from tools.boss_sprite_pipeline.rigging.body.label import from_skin
from tools.boss_sprite_pipeline.rigging.body.measure import thickness

ICEWIZ_KEEP = dict(ICEWIZ_BODY, body_parts="weights")
Z = np.array([0.0, 0.0, 1.0])


def test_push_takes_a_hand_onto_the_surface_smoothly_and_leaves_far_hands_alone():
    cap = [(np.zeros(3), Z, 0.1)]
    at = lambda x: np.array([x, 0.0, 0.5]) + SH.push_out(np.array([x, 0.0, 0.5]), np.array([x, 0.001, 0.5]),
                                                            0.03, cap, 0.25, (1, 0, 0))
    assert abs(np.hypot(*at(0.05)[:2]) - 0.13) < 1e-3
    assert np.allclose(at(0.5), [0.5, 0.0, 0.5])
    xs = np.linspace(0.01, 0.3, 291)
    r = np.array([np.hypot(*at(x)[:2]) for x in xs])
    assert np.all(r >= 0.13 - 1e-3) and np.all(np.diff(r) >= -1e-9)
    slope = np.diff(r) / np.diff(xs)
    assert np.max(np.abs(np.diff(slope))) <= (xs[1] - xs[0]) / (0.13 * 0.25 * 2) * 1.2       # no kink


def test_the_fingertips_count_not_only_the_wrist():
    cap = [(np.zeros(3), Z, 0.1)]
    wrist, tip = np.array([0.3, 0.0, 0.5]), np.array([0.1, 0.0, 0.5])
    move = SH.push_out(wrist, tip, 0.03, cap, 0.0, (1, 0, 0))
    assert abs((tip + move)[0] - 0.13) < 1e-9


def test_separate_moves_the_hand_the_body_did_not_push_and_never_opens_a_grip():
    l, r = (np.zeros(3), np.array([0.0, 0.1, 0.0])), (np.array([0.02, 0.0, 0.0]), np.array([0.02, 0.1, 0.0]))
    ml, mr = SH.push_apart(l, r, 0.06, np.array([1.0, 0.0, 0.0]), 1.0, 0.05, 0.0, 0.0, KO.EVEN)
    assert abs((0.02 + mr[0] - ml[0]) - 0.06) < 1e-9
    assert np.linalg.norm(mr) > 3 * np.linalg.norm(ml)
    ml, mr = SH.push_apart(l, r, 0.06, np.array([1.0, 0.0, 0.0]), 0.02, 0.0, 0.0, 0.0, KO.EVEN)          # the stick: a grip
    assert np.allclose(ml, 0) and np.allclose(mr, 0)


def test_swivel_turns_the_elbow_out_of_a_part_and_is_zero_when_clear():
    a, target, mid = np.zeros(3), np.array([0.4, 0.0, 0.0]), np.array([0.2, 0.0, 0.1])
    cap = [(np.array([0.3, -0.2, 0.08]), np.array([0.3, 0.0, 0.08]), 0.03)]
    deg = KO.swivel(a, target, mid, cap, [], 0.03, 0.03)
    assert abs(deg) > 5
    turned = SH.around(a, target, mid, deg)
    assert abs(np.linalg.norm(turned - a) - np.linalg.norm(mid - a)) < 1e-9
    assert KO.swivel(a, target, mid, [(np.array([0, 0, 9.0]), np.array([0, 0, 9.5]), 0.1)], [], 0.03, 0.03) == 0.0


def test_the_hand_part_reaches_past_the_hand_bone_to_the_fingertips():
    co = np.array([[x, 0.0, 0.0] for x in np.linspace(0, 0.2, 101)])
    owner = ["h"] * 50 + ["f"] * 51
    pts = from_skin.points(co, owner, {"h": ["f"]}, {"hand.L": "h"}, HUMAN_TYPE)
    p = thickness.tubes(pts, {"hand.L": (np.zeros(3), np.array([0.1, 0, 0]))}, HUMAN_TYPE)["hand.L"]
    assert abs(p.b[0] - 0.196) < 0.005


def test_keep_out_on_icewiz_takes_his_hands_out_of_his_head_and_each_other_and_pops_nothing():
    for name in ("icewiz_shield", "icewiz_walk", "icewiz_overhead", "icewiz_roll"):
        off, on = _bake(name, ICEWIZ_BODY)["body_check"], _bake(name, ICEWIZ_KEEP)["body_check"]
        assert on["pops"]["flagged"] == [], (name, on["pops"]["flagged"])
        for h in ("hand.L", "hand.R"):
            assert on["inside"][h]["cm"] <= max(off["inside"][h]["cm"], 1.5), (name, h, on["inside"][h])
    off, on = (_bake("icewiz_shield", m)["body_check"]["inside"] for m in (ICEWIZ_BODY, ICEWIZ_KEEP))
    assert off["hand.L"]["into"] == "head" and off["hand.L"]["cm"] > 2.0
    assert on["hand.L"]["cm"] < 0.5


def test_body_mode_without_keep_out_is_not_moved_by_part_sizes():
    with_parts = _bake("icewiz_shield", ICEWIZ_BODY)
    assert with_parts["body_check"]["inside"]["hand.L"]["cm"] > 0
    assert with_parts["world"].keys() == set(with_parts["frames"])
