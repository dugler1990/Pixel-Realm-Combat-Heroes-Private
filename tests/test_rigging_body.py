"""Body and Motion built from a fixture equal the numbers the bake uses."""
from __future__ import annotations

import numpy as np
import pytest

import rig_bakes as RB
from tools.boss_sprite_pipeline.rigging import sources
from tools.boss_sprite_pipeline.rigging.body.body import Body
from tools.boss_sprite_pipeline.rigging.body.motion import Motion
from tools.boss_sprite_pipeline.rigging.body.types import HUMAN


@pytest.mark.parametrize("name,mode", [("icewiz_walk", "body"), ("barb_walk", "tubes")])
def test_body_and_motion_hold_todays_numbers(name, mode):
    clip, rig, roles, source = RB.load(name)
    case = f"{name}_{mode}"
    res = RB.bake(RB.CASES[case])
    his = Body.from_rig(rig, roles, HUMAN, {"tubes": rig["parts"], "tops": {"head": rig["head_top"]}})
    stick = Body.from_source(clip, sources.label(list(clip["world"][clip["frames"][0]]), source), HUMAN, clip["ends"])
    for got, want in ((his.sizes(), res["checks"]["lengths"]["his"]), (stick.sizes(), res["checks"]["lengths"]["stick"])):
        assert {k: round(v, 4) for k, v in got.items()} == want
    assert all(np.array_equal(his.rest[b], res["pose"].body.rest[b]) for b in res["pose"].body.rest)
    assert his.tubes["head"].r == rig["parts"]["head"]["r"] and his.tops["head"] == rig["head_top"]
    p = his.parts["forearm.L"]
    assert p.joint.limit == 150.0 and abs(p.length - rig["length"][roles["forearm.L"]] * his.scale) < 1e-12
    m = Motion.from_clip(clip, stick)
    f = clip["frames"][7]
    assert np.array_equal(m.at("hand.L")[7], clip["world"][f]["LeftHand"][:3, 3]) and m.dt == clip["frame_time"]
