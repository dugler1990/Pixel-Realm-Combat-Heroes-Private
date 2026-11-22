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
    assert all(abs(d["worst"]) < 1e-9 for d in r["gap"].values())
    assert r["left_right"]["frames"] == N and r["left_right"]["worst"] < 1e-6
    assert all(d["worst"] == d["stick_worst"] == 0.0 for d in r["foot_slide"].values())
    assert r["pops"]["flagged"] == []


def test_a_scaled_copy_scores_zero_since_every_number_is_relative_to_its_own_body():
    r = BC.measure(body(0.6), body(), frames(), DT)
    assert all(abs(d["worst"]) < 1e-6 for d in r["gap"].values())
    assert r["left_right"]["worst"] < 1e-6
    assert all(abs(d["ratio"] - 1.0) < 1e-6 or d["acc"][1] < BC.ACC_FLOOR for d in r["pops"]["by_joint"].values())
    assert r["pops"]["flagged"] == []


def test_a_hand_in_the_face_is_a_negative_gap_at_that_frame():
    his = body()
    hp = (his["head"][20] + his["head_end"][20]) / 2
    his["hand.L"][20] = hp
    r = BC.measure(his, body(), frames(), DT)
    assert r["gap"]["hand.L"]["frame"] == 21 and r["gap"]["hand.L"]["his"] == 0.0
    assert r["gap"]["hand.L"]["worst"] < -1.0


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
           "order": meta["rig_order"], "head_top": meta.get("rig_head_top")}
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
