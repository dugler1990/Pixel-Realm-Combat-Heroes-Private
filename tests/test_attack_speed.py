"""Attack speed (Code/attack_speed.py, docs/PLAN_transitions.md T2): the weapon gives an attack its normal time,
agility divides it; the attack's end and the hero's attack and cast clips follow the same number."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = REPO_ROOT / "Code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))
os.chdir(CODE_DIR)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((64, 64))

import Settings  # noqa: E402
from attack_speed import attack_speed_of, attack_time_ms, normal_attack_ms  # noqa: E402
from Player import BasePlayer  # noqa: E402
from player_mesh import PlayerMesh  # noqa: E402

TICK = 1 / 30


def _hero(weapon="sword", agility=4, **kw):
    hero = SimpleNamespace(attack_cooldown=400, weapon=weapon, stats={"agility": agility})
    hero.__dict__.update(kw)
    return hero


@pytest.fixture
def per_agility(monkeypatch):
    """Sets how much one point of agility adds to attack speed, for one test."""
    return lambda value: monkeypatch.setattr(Settings, "ATTACK_SPEED_PER_AGILITY", value)


def test_as_shipped_one_percent_a_point():
    assert Settings.ATTACK_SPEED_PER_AGILITY == 0.01                 # user 2026-12-07: "plus 1% per point for now"
    assert attack_speed_of(_hero(agility=4)) == pytest.approx(1.04)
    assert attack_time_ms(_hero("sword", 4)) == pytest.approx(500 / 1.04)       # 480.8 ms
    assert attack_time_ms(_hero("sword", 0)) == 500


def test_with_no_agility_effect_every_weapon_keeps_its_time(per_agility):
    per_agility(0.0)
    assert len(Settings.weapon_data) >= 9
    for weapon, data in Settings.weapon_data.items():
        for agility in (0, 4, 30):
            hero = _hero(weapon, agility)
            assert attack_speed_of(hero) == 1.0
            assert attack_time_ms(hero) == normal_attack_ms(hero) == 400 + data["cooldown"]
    assert attack_time_ms(_hero("sword")) == 500 and attack_time_ms(_hero("lance")) == 800


def test_agility_raises_attack_speed_and_the_weapon_sets_the_time(per_agility):
    per_agility(0.25)
    assert attack_speed_of(_hero(agility=0)) == 1.0
    assert attack_speed_of(_hero(agility=4)) == 2.0
    assert attack_time_ms(_hero("sword", 4)) == 250                  # 500 / 2
    assert attack_time_ms(_hero("lance", 4)) == 400                  # 800 / 2: the weapon still sets it
    assert attack_speed_of(SimpleNamespace()) == 1.0                 # a body without stats


def test_a_buff_or_a_venom_on_agility_counts(per_agility, monkeypatch):
    import attack_speed
    per_agility(0.25)
    monkeypatch.setattr(attack_speed, "bonus", lambda entity, stat: {"agility": 2}.get(stat, 0))
    assert attack_speed_of(_hero(agility=4)) == 2.5
    monkeypatch.setattr(attack_speed, "bonus", lambda entity, stat: -10)
    assert attack_speed_of(_hero(agility=4)) == 1.0                  # a debuff cannot slow below the normal time


def _attacker(now, **kw):
    """What Player.cooldowns reads, mid-attack since `now`."""
    ended = []
    hero = _hero(attacking=True, attack_time=now, can_switch_evasion=True, can_switch_weapon=True,
                 can_switch_magic=True, destroy_attack=lambda: ended.append(True), **kw)
    return hero, ended


@pytest.mark.parametrize("per_point,ends_ms", [(0.0, 500), (0.25, 250)])
def test_the_attack_ends_after_the_weapons_time_over_attack_speed(per_agility, monkeypatch, per_point, ends_ms):
    per_agility(per_point)
    clock = {"now": 10_000}
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: clock["now"])
    hero, ended = _attacker(10_000)
    clock["now"] = 10_000 + ends_ms - 1
    BasePlayer.cooldowns(hero)
    assert hero.attacking and not ended
    clock["now"] = 10_000 + ends_ms
    BasePlayer.cooldowns(hero)
    assert not hero.attacking and ended == [True]


@pytest.mark.parametrize("kind,clip", [("attack", "attack"), ("cast", "sword_1h_cast")])
@pytest.mark.parametrize("per_point,seconds", [(0.0, 0.5), (0.25, 0.25)])
def test_the_clip_is_played_once_over_the_attacks_time(per_agility, kind, clip, per_point, seconds):
    per_agility(per_point)
    mesh = PlayerMesh("barb", figure_px=56)
    mesh.set_pieces(["weapons/sword"])
    mesh.blend = {}                                                  # the clip's own frames
    hero = _hero(attacking=True, attack_time=1000, attack_kind=kind, distance_moved=0.0,
                 direction=pygame.math.Vector2(), status="down_attack")
    lo, hi = mesh.skin.pack.ranges[clip]
    mesh.update(hero, seconds / 2)
    assert mesh.skin.action == clip and mesh.skin.frame == pytest.approx((hi - lo + 1) / 2)
    mesh.update(hero, seconds / 2)
    assert mesh.skin.frame_index == hi                               # its last frame, when the attack ends
