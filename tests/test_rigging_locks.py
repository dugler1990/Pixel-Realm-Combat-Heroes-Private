"""Locked reference bakes: the pure transfer on saved fixtures must give the recorded angles (±0.1 deg).

Fixtures: tests/fixtures/rig_*.npz (make_rig_fixture.py). Locks: tests/fixtures/rig_locks/*.json,
recorded 2026-11-21. The barb locks equal the pre-split bake on every bone; the chest row changed when
the pose check started measuring chest -> neck instead of whichever child came first (old_bones).
"""
from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

import rig_bakes as RB
from tools.boss_sprite_pipeline.rigging.bake.compare import renamed_parts
from tools.boss_sprite_pipeline.rigging.map import templates

FIX = Path(__file__).parent / "fixtures"
TOL = 0.1


def _bake(name, cid, mp):
    got = RB.bake(dict(fixture=name, cid=cid, map=mp))
    return got, len(got["rot"])


def _lock(name):
    return renamed_parts(json.loads((FIX / "rig_locks" / f"{name}.json").read_text(encoding="utf-8")))


def _same(got, lock):
    for role, deg in lock["by_role"].items():
        assert abs(got["checks"]["pose"]["by_role"][role] - deg) <= TOL, (role, got["checks"]["pose"]["by_role"][role], deg)


HUMAN = RB.HUMAN


@pytest.mark.parametrize("lock,mp", [
    ("barb_human", HUMAN),
    ("barb_bindhips", dict(HUMAN, mode="rot", bind={"neck": False})),
    ("barb_bindoff", dict(HUMAN, mode="rot", bind_default=False, bind={})),
    ("barb_neckbound", dict(HUMAN, bind={"pelvis": False})),
])
def test_barb_locks(lock, mp):
    got, n = _bake("barb_hit", "barb", mp)
    assert n == 22
    _same(got, _lock(lock))


def test_known_failures_stay_failures():
    hips, _ = _bake("barb_hit", "barb", dict(HUMAN, mode="rot", bind={"neck": False}))
    assert hips["checks"]["pose"]["worst"]["bone"] == "Hips>bone_0" and hips["checks"]["pose"]["worst"]["deg"] == 149.3
    off, _ = _bake("barb_hit", "barb", dict(HUMAN, mode="rot", bind_default=False, bind={}))
    assert off["checks"]["pose"]["worst"]["bone"] == "RightForeArm>bone_15"


def test_human_template_passes_and_binding_the_neck_reaches_the_bake():
    skip, _ = _bake("barb_hit", "barb", HUMAN)
    bound, _ = _bake("barb_hit", "barb", dict(HUMAN, bind={"pelvis": False}))
    assert skip["checks"]["pose"]["worst"]["deg"] == 29.4 and not skip["checks"]["pose"]["fail"]
    assert abs(skip["checks"]["pose"]["by_role"]["neck"] - bound["checks"]["pose"]["by_role"]["neck"]) > 10


def test_joint_bind_binds_the_hips_without_folding_them():
    """Experiment 1 (2026-11-21): every role bound, bind_axis joint. Not the default; twist unmeasured."""
    got, _ = _bake("barb_hit", "barb", dict(HUMAN, bind={}, bind_axis="joint"))
    br = got["checks"]["pose"]["by_role"]
    assert br["pelvis"] <= 0.1 and br["neck"] <= 0.3 and br["chest"] <= 0.1
    assert abs(got["checks"]["pose"]["worst"]["deg"] - 22.2) <= TOL and not got["checks"]["pose"]["fail"]
    folded, _ = _bake("barb_hit", "barb", dict(HUMAN, bind={}))
    assert folded["checks"]["pose"]["by_role"]["pelvis"] == 149.3


def test_demon_lock():
    got, n = _bake("demon_walk", "demon", RB.DEMON)
    assert n == 20
    _same(got, _lock("demon_walk"))


def test_a_value_the_template_does_not_know_or_a_missing_one_raises():
    char = RB.character("barb", HUMAN)
    with pytest.raises(RB.C.SettingError):
        dataclasses.replace(char, map={**char.map, "typo": 1}).values()
    with pytest.raises(RB.C.SettingError):
        dataclasses.replace(char, map={k: v for k, v in char.map.items() if k != "arm_cap"}).values()


def test_human_ik_template_holds_the_locked_values():
    got = {s.name: s.default for s in templates.get("human_ik").settings}
    assert got == {k: v for k, v in HUMAN.items() if k != "mode"}
    demon = {s.name: s.default for s in templates.get("demon").settings}
    assert demon == {k: v for k, v in RB.DEMON.items() if k not in ("mode", "ik_body")}


def test_human_template_is_the_graded_ik2_bake():
    run = Path(r"C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss\generated\bosses\barb\anim_test\retarget_ik2\run.json")
    if not run.is_file():
        pytest.skip("Boss tree not beside this one")
    r = json.loads(run.read_text(encoding="utf-8"))
    assert (r["mode"], r["IK_BODY"], r["BIND_MATCH"], r["ARM_ELEV_CAP"], r["CLAVICLE_DAMP"], r["ROOT_LOC"]) == \
        (HUMAN["mode"], HUMAN["ik_body"], HUMAN["bind_default"], HUMAN["arm_cap"], HUMAN["clavicle_damp"],
         HUMAN["root_loc"])
    assert r["BIND_SKIP"] == ["bone_0", "bone_4"] and HUMAN["bind"] == {"pelvis": False, "neck": False}
    assert r["settings_from"]["bind_ref"]["value"] == HUMAN["reference_pose"]
