"""The map checks (rigging/map/checks): synthetic bodies, then the icewiz fixtures."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

import rig_bakes as RB
from tools.boss_sprite_pipeline.rigging.body.types import HUMAN as HUMAN_TYPE
from tools.boss_sprite_pipeline.rigging.blocks.settings import defaults
from tools.boss_sprite_pipeline.rigging.map.checks import bend, gap, jolt, loop, mirror, slide
from tools.boss_sprite_pipeline.rigging.sources.bvh import frame_time

FIX = Path(__file__).parent / "fixtures"
DT = 1.0 / 30.0
N = 40

REST = {
    "pelvis": (0, 0, 1.0), "neck": (0, 0, 1.5), "head": (0, 0, 1.55), "head_end": (0, 0, 1.75),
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


def measured(his, stick):
    fr = frames()
    return {"gap": gap.measure(his, fr, HUMAN_TYPE, stick), "mirror": mirror.measure(his, fr, HUMAN_TYPE, stick),
            "slide": slide.measure(his, fr, DT, HUMAN_TYPE, stick), "jolt": jolt.measure(his, fr, DT, stick),
            "loop": loop.measure(his, HUMAN_TYPE, stick), "bend": bend.measure(his, fr, HUMAN_TYPE, stick)}


def test_the_checks_that_make_sense_on_one_motion_run_on_one():
    his, fr = body(), frames()
    both = measured(his, his)
    alone = bend.measure(his, fr, HUMAN_TYPE)["elbow.L"]
    assert alone == {k: v for k, v in both["bend"]["elbow.L"].items() if k != "stick"}
    assert slide.measure(his, fr, DT, HUMAN_TYPE)["ankle.L"]["worst"] == 0.0
    assert jolt.measure(his, fr, DT)["by_joint"]["hand.L"]["acc"] == both["jolt"]["by_joint"]["hand.L"]["acc"][:1]
    assert loop.measure(his, HUMAN_TYPE) == both["loop"]


def test_the_same_body_scores_zero():
    r = measured(body(), body())
    assert all(abs(d["diff"]) < 1e-9 for d in r["gap"].values())
    assert r["mirror"]["frames"] == N and r["mirror"]["worst"] < 1e-6
    assert all(d["worst"] == d["stick_worst"] == 0.0 for d in r["slide"].values())
    assert r["jolt"]["flagged"] == []


def test_a_scaled_copy_scores_zero_since_every_number_is_relative_to_its_own_body():
    r = measured(body(0.6), body())
    assert all(abs(d["diff"]) < 1e-6 for d in r["gap"].values())
    assert r["mirror"]["worst"] < 1e-6
    assert all(abs(d["ratio"] - 1.0) < 1e-6 or d["acc"][1] < defaults(jolt.SETTINGS)["floor"] for d in r["jolt"]["by_joint"].values())
    assert r["jolt"]["flagged"] == []


def test_a_hand_in_the_face_is_a_negative_gap_at_that_frame():
    his = body()
    hp = (his["head"][20] + his["head_end"][20]) / 2
    his["hand.L"][20] = hp
    r = measured(his, body())
    assert r["gap"]["hand.L"]["frame"] == 21 and r["gap"]["hand.L"]["closest"] == 0.0
    assert r["gap"]["hand.L"]["diff"] < -10.0        # % of height


def test_hands_out_of_mirror_are_measured_only_on_frames_where_the_stick_mirrors():
    his = body()
    his["hand.R"][:, 2] += 0.1
    r = measured(his, body())
    assert r["mirror"]["worst"] > 5.0
    stick = body()
    stick["hand.R"][:, 2] += 0.5
    assert measured(his, stick)["mirror"] == {"frames": 0}


def test_his_foot_sliding_under_a_planted_stick_foot_is_measured_and_the_stick_skate_beside_it():
    his = body()
    his["ankle.L"][:, 0] += np.arange(N) * 0.002
    r = measured(his, body())["slide"]
    leg = 0.45 + 0.45
    assert abs(r["ankle.L"]["worst"] - (N - 1) * 0.002 / leg * 100) < 0.05
    assert r["ankle.L"]["stick_worst"] == 0.0 and r["ankle.R"]["worst"] == 0.0


def test_a_one_frame_jump_is_a_pop_the_stick_does_not_have():
    his = body()
    his["hand.L"][15] += (0.0, 0.0, 0.08)
    r = measured(his, body())
    assert "hand.L" in r["jolt"]["flagged"] and "hand.R" not in r["jolt"]["flagged"]


def _bake(name, mp, cid="icewiz"):
    return RB.bake(dict(fixture=name, cid=cid, map=mp))


ICEWIZ_ROT = dict(RB.BOUND, mode="rot")


def test_icewiz_fixtures_carry_frame_time_and_ends_and_every_check_reports():
    for name in ("icewiz_shield", "icewiz_walk"):
        bc = _bake(name, ICEWIZ_ROT)["checks"]
        assert abs(bc["frame_time"] - 1 / 30) < 1e-6
        assert bc["head_end"] == "mesh top"
        assert {"hand.L", "hand.R", "forearm.L", "arms"} <= set(bc["gap"])
        assert "skipped" not in bc["mirror"] and "skipped" not in bc["slide"]
        assert {"hand.L", "hand_end.L", "head_end", "ankle.R"} <= set(bc["jolt"]["by_joint"])


def test_a_fixture_without_frame_time_skips_the_body_check():
    assert "frame_time" not in json.loads(str(np.load(FIX / "rig_barb_hit.npz")["meta"]))
    assert _bake("barb_hit", RB.HUMAN, "barb")["checks"]["gap"] == {"skipped": "clip has no frame time"}


# ---- body mode (plan 6.2) -------------------------------------------------------------------------

from tools.boss_sprite_pipeline.rigging.blocks.vectors import frame
from types import SimpleNamespace

from tools.boss_sprite_pipeline.rigging.map.steps import anchor as AN
from tools.boss_sprite_pipeline.rigging.map.steps import proportion as PR
from tools.boss_sprite_pipeline.rigging.map.templates.human import ARM, BACK, LEG
from tools.boss_sprite_pipeline.rigging.body.measure import sizes
from tools.boss_sprite_pipeline.rigging.blocks.smoothing import soft_reach

ICEWIZ_BODY = dict(ICEWIZ_ROT, mode="body")


def test_a_scaled_copy_of_the_body_places_the_hand_at_the_scaled_place_near_and_far():
    """Every size 0.6 of the source's: base and corrections give 0.6 in every direction, and the hand sized from between
    the shoulders and from its own shoulder both land at 0.6 of the source's, so anchor's blend can not move it."""
    w = {k: np.array(v, float) for k, v in REST.items()}
    small = {k: v * 0.6 for k, v in w.items()}
    pose = SimpleNamespace(his_sizes=sizes(small, HUMAN_TYPE), source_sizes=sizes(w, HUMAN_TYPE))
    k = PR.times(pose, ARM)
    assert np.allclose(k, 0.6) and np.allclose(PR.times(pose, LEG), 0.6)
    F = frame(w["neck"] - w["pelvis"], w["upper_arm.L"] - w["upper_arm.R"])[None]
    mid_s = (w["upper_arm.L"] + w["upper_arm.R"]) / 2
    for hand in (np.array([0.1, -0.15, 1.4]), np.array([0.7, -0.4, 1.6])):        # near the chest, reaching out
        near = mid_s * 0.6 + PR.sized([hand - mid_s], F, F, k)[0]
        far = small["upper_arm.L"] + PR.sized([hand - w["upper_arm.L"]], F, F, k)[0]
        assert np.allclose(near, hand * 0.6, atol=1e-9) and np.allclose(far, hand * 0.6, atol=1e-9)


def test_a_correction_changes_only_its_own_direction():
    pose = SimpleNamespace(his_sizes={"leg": 0.5, "hips": 0.3}, source_sizes={"leg": 1.0, "hips": 0.2})
    assert np.allclose(PR.times(pose, LEG), [1.5, 0.5, 0.5])        # across by the hips, up and forward by the leg


def test_a_missing_size_is_refused_not_replaced():
    pose = SimpleNamespace(his_sizes={"leg": 0.5, "hips": None}, source_sizes={"leg": 1.0, "hips": 0.2})
    with pytest.raises(PR.MissingParts, match="hips"):
        PR.times(pose, LEG)


def test_elbow_direction_follows_a_bent_stick_and_falls_back_when_straight():
    F = np.eye(3)
    s, e, h = np.zeros(3), np.array([0.25, 0.0, -0.1]), np.array([0.5, 0.0, 0.0])
    assert np.allclose(AN.bend_side(s, e, h, F, F, BACK, 0.1, 0.5), [0, 0, -1])
    e_up = np.array([0.25, 0.0, 0.1])
    assert np.allclose(AN.bend_side(s, e_up, h, F, F, BACK, 0.1, 0.5), [0, 0, 1])     # bent the other way
    straight = AN.bend_side(s, np.array([0.25, 0.0, 0.0]), h, F, F, BACK, 0.1, 0.5)
    assert np.allclose(straight, F @ np.array(BACK))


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
        bc = r["checks"]
        assert bc["jolt"]["flagged"] == [], (name, bc["jolt"]["flagged"])
        for side in (".L", ".R"):
            jb = bc["bend"]["wrist" + side]
            assert abs(jb["his"] - jb["stick"]) < 7.0, (name, side, jb)
        assert r["checks"]["lengths"]["leg_ratio"] > 0


def test_hand_rotation_zero_in_body_mode_is_the_world_kept_palm_and_bends_the_wrist_more():
    one = _bake("icewiz_shield", ICEWIZ_BODY)["checks"]["bend"]
    zero = _bake("icewiz_shield", dict(ICEWIZ_BODY, hand_rotation=0.0))["checks"]["bend"]
    assert zero["wrist.L"]["his"] != one["wrist.L"]["his"]


def test_body_placement_without_the_trunk_parts_says_so(monkeypatch):
    import pytest
    src, rig, parts, source = RB.load("icewiz_walk")
    monkeypatch.setattr(RB, "load", lambda name: (src, rig, {k: v for k, v in parts.items() if k != "spine"}, source))
    with pytest.raises(ValueError, match="proportion needs parts"):
        _bake("icewiz_walk", ICEWIZ_BODY)


# ---- order 7 keep-out ------------------------------------------------------------------------------

from tools.boss_sprite_pipeline.rigging.blocks import shapes as SH
from tools.boss_sprite_pipeline.rigging.map.steps import push, swivel
from tools.boss_sprite_pipeline.rigging.body.label import from_skin
from tools.boss_sprite_pipeline.rigging.body.measure import thickness

ICEWIZ_KEEP = dict(ICEWIZ_BODY, body_parts="weights")
Z = np.array([0.0, 0.0, 1.0])
SW = defaults(swivel.SETTINGS)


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
    ml, mr = SH.push_apart(l, r, 0.06, np.array([1.0, 0.0, 0.0]), 1.0, 0.05, 0.0, 0.0, defaults(push.SETTINGS)["even"])
    assert abs((0.02 + mr[0] - ml[0]) - 0.06) < 1e-9
    assert np.linalg.norm(mr) > 3 * np.linalg.norm(ml)
    ml, mr = SH.push_apart(l, r, 0.06, np.array([1.0, 0.0, 0.0]), 0.02, 0.0, 0.0, 0.0, defaults(push.SETTINGS)["even"])          # the stick: a grip
    assert np.allclose(ml, 0) and np.allclose(mr, 0)


def test_swivel_turns_the_elbow_out_of_a_part_and_is_zero_when_clear():
    a, target, mid = np.zeros(3), np.array([0.4, 0.0, 0.0]), np.array([0.2, 0.0, 0.1])
    cap = [(np.array([0.3, -0.2, 0.08]), np.array([0.3, 0.0, 0.08]), 0.03)]
    deg = swivel.swing(a, target, mid, cap, [], 0.03, 0.03, SW)
    assert abs(deg) > 5
    turned = SH.around(a, target, mid, deg)
    assert abs(np.linalg.norm(turned - a) - np.linalg.norm(mid - a)) < 1e-9
    assert swivel.swing(a, target, mid, [(np.array([0, 0, 9.0]), np.array([0, 0, 9.5]), 0.1)], [], 0.03, 0.03, SW) == 0.0


def test_the_hand_part_reaches_past_the_hand_bone_to_the_fingertips():
    co = np.array([[x, 0.0, 0.0] for x in np.linspace(0, 0.2, 101)])
    owner = ["h"] * 50 + ["f"] * 51
    pts = from_skin.points(co, owner, {"h": ["f"]}, {"hand.L": "h"}, HUMAN_TYPE)
    p = thickness.tubes(pts, {"hand.L": (np.zeros(3), np.array([0.1, 0, 0]))}, HUMAN_TYPE)["hand.L"]
    assert abs(p.b[0] - 0.196) < 0.005


def test_keep_out_on_icewiz_takes_his_hands_out_of_his_head_and_each_other_and_pops_nothing():
    for name in ("icewiz_shield", "icewiz_walk", "icewiz_overhead", "icewiz_roll"):
        off, on = _bake(name, ICEWIZ_BODY)["checks"], _bake(name, ICEWIZ_KEEP)["checks"]
        assert on["jolt"]["flagged"] == [], (name, on["jolt"]["flagged"])
        for h in ("hand.L", "hand.R"):
            assert on["crossing"]["tubes"][h]["cm"] <= max(off["crossing"]["tubes"][h]["cm"], 1.5), (name, h, on["crossing"]["tubes"][h])
    off, on = (_bake("icewiz_shield", m)["checks"]["crossing"]["tubes"] for m in (ICEWIZ_BODY, ICEWIZ_KEEP))
    assert off["hand.L"]["into"] == "head" and off["hand.L"]["cm"] > 2.0
    assert on["hand.L"]["cm"] < 0.5


def test_body_mode_without_keep_out_is_not_moved_by_part_sizes():
    with_parts = _bake("icewiz_shield", ICEWIZ_BODY)
    assert with_parts["checks"]["crossing"]["tubes"]["hand.L"]["cm"] > 0
    assert set(with_parts["pose"].world()) == set(with_parts["pose"].body.rest)
