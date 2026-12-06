"""Wound rules. No pygame."""
from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = REPO_ROOT / "Code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from wounds import BLEED_HP_PER_S, LIMB_HP, SPEED_ONE_LEG, SPEED_TWO_LEGS, WoundState, limb_of_region  # noqa: E402


def test_breaks_only_on_the_hit_that_crosses_zero():
    w = WoundState()
    assert w.hit("arm_r", 39.0, 0) is False
    assert w.is_broken("arm_r") is False
    assert w.limb_hp["arm_r"] == LIMB_HP - 39.0
    assert w.hit("arm_r", 1.0, 0) is True
    assert w.is_broken("arm_r") is True
    assert w.hit("arm_r", 10.0, 5) is False
    assert w.limb_hp["arm_r"] == 0.0


def test_speed_factor_counts_legs_only():
    w = WoundState()
    assert w.speed_factor() == 1.0
    w.hit("arm_r", LIMB_HP, 0)
    w.hit("arm_l", LIMB_HP, 0)
    assert w.speed_factor() == 1.0
    w.hit("leg_r", LIMB_HP, 0)
    assert w.speed_factor() == SPEED_ONE_LEG
    w.hit("leg_l", LIMB_HP, 0)
    assert w.speed_factor() == SPEED_TWO_LEGS


def test_can_swing_is_false_only_for_the_weapon_arm():
    w = WoundState()
    assert w.can_swing() is True
    w.hit("arm_l", LIMB_HP, 0)
    w.hit("leg_r", LIMB_HP, 0)
    assert w.can_swing() is True
    w.hit("arm_r", LIMB_HP, 0)
    assert w.can_swing() is False
    assert w.can_swing("arm_r") is False


def test_the_arm_that_holds_the_weapon_is_the_one_that_stops_the_swing():
    w = WoundState()
    w.hit("arm_l", LIMB_HP, 0)
    assert w.can_swing("arm_r") is True and w.can_swing("arm_l") is False


def test_a_hit_on_a_body_part_wounds_its_limb_and_the_trunk_wounds_none():
    assert [limb_of_region(r, "r") for r in ("upper_arm", "forearm", "hand")] == ["arm_r"] * 3
    assert [limb_of_region(r, "l") for r in ("thigh", "shin", "foot")] == ["leg_l"] * 3
    assert [limb_of_region(r, None) for r in ("head", "neck", "chest", "back", "waist")] == [None] * 5
    import item_properties
    assert {r for r in item_properties.REGIONS if limb_of_region(r, "l")} == set(
        ("upper_arm", "forearm", "hand", "thigh", "shin", "foot"))


def test_bleed_stops_at_twenty_seconds_and_a_long_frame_does_not_overshoot():
    w = WoundState()
    assert w.hit("leg_r", LIMB_HP, 0) is True
    assert w.bleed(10000, 0) == 20.0
    assert w.bleed(30000, 10000) == 20.0
    assert "leg_r" not in w.bleeds
    assert w.bleed(40000, 30000) == 0.0
    # 2 hp/s. A frame that starts during the bleed and ends long after pays only until 20 s.
    w = WoundState()
    w.hit("leg_l", LIMB_HP, 0)
    assert w.bleed(50000, 15000) == BLEED_HP_PER_S["leg_l"] * 5.0


def test_heal_all_resets_everything():
    w = WoundState()
    w.hit("arm_r", 10.0, 0)
    w.hit("leg_r", LIMB_HP, 0)
    w.bleed(1000, 0)
    w.heal_all()
    fresh = WoundState()
    assert w.limb_hp == fresh.limb_hp
    assert w.broken == set()
    assert w.bleeds == {}
    assert w.speed_factor() == 1.0
    assert w.can_swing() is True
