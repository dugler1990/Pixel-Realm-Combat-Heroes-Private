"""Transition times (Code/transitions.py, Code/config/animation.json, docs/PLAN_transitions.md): the table's
levels, the scaling with attack speed, and the hero's use of them (player_mesh.py)."""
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
import transitions  # noqa: E402
from player_mesh import PlayerMesh  # noqa: E402
from transitions import Transitions, family_of, scaled, speed_for  # noqa: E402

TICK = 1 / 30


# --- the table ---------------------------------------------------------------------------------------------

def test_the_most_specific_row_wins():
    rows = {"kick>idle": 1, "offense>idle": 2, "kick>rest": 3, "*>idle": 4, "kick>*": 5}
    data = {"crossfade_frames": 6, "transitions": rows, "categories": {"offense": ["kick", "punch"], "rest": ["idle"]}}
    order = ["kick>idle", "offense>idle", "kick>rest", "*>idle", "kick>*"]
    for i, row in enumerate(order):                                  # take the rows above it away, one by one
        left = {k: v for k, v in rows.items() if k in order[i:]}
        assert Transitions(dict(data, transitions=left)).frames("kick", "idle") == (float(rows[row]), row)
    assert Transitions(dict(data, transitions={})).frames("kick", "idle") == (6.0, "default")
    table = Transitions(data)
    assert table.frames("punch", "idle") == (2.0, "offense>idle")    # a family of the category, no row of its own
    assert table.frames("walk", "idle") == (4.0, "*>idle")
    assert table.frames("kick", "walk") == (5.0, "kick>*")
    assert table.frames("walk", "run") == (6.0, "default")


@pytest.mark.parametrize("bad", [{"crossfade_frames": -1}, {"crossfade_frames": 4, "transitions": {"a>b": "long"}},
                                 {"crossfade_frames": 4, "transitions": {"a to b": 3}}, {"transitions": {}},
                                 {"crossfade_frames": 4, "transitions": {">b": 3}}])
def test_a_table_that_is_not_frames_and_rows_is_refused(bad):
    with pytest.raises(ValueError):
        Transitions(bad)


def test_the_games_table_as_shipped():
    table = transitions.load()
    assert table.default == 4
    assert table.frames("attack", "idle") == (8.0, "attack>idle")
    assert table.frames("cast", "idle") == (8.0, "cast>idle")
    assert table.frames("run", "idle") == (4.0, "default")           # not the long way back from a swing
    assert table.frames("idle", "attack") == (2.0, "*>attack")
    assert table.frames("walk", "cast") == (2.0, "*>cast")
    assert table.frames("idle", "walk") == (4.0, "default")
    assert (family_of("move"), family_of("jump"), family_of("idle"), family_of("tread")) == ("walk", "leap", "idle", "tread")


def test_a_time_shrinks_with_the_actions_speed_and_rounds_to_whole_ticks():
    assert scaled(8, 1.0) == 8 and scaled(8, 2.0) == 4 and scaled(2, 2.0) == 1
    assert scaled(1.3, 1.0) == 1 and scaled(0.4, 1.0) == 0           # under half a tick: no transition
    assert scaled(1, 2.0) == 1                                       # half a tick rounds up
    assert scaled(4, 1.04) == 4 and scaled(8, 1.04) == 8             # +1% a point, agility 4: still whole
    timed, loop = (True, 2.0), (False, 1.0)
    assert speed_for(loop, timed) == 2.0                             # into a timed action: its speed
    assert speed_for(timed, loop) == 2.0                             # out of one: the speed of the one left
    assert speed_for((True, 3.0), timed) == 2.0                      # timed into timed: the new one's
    assert speed_for(loop, loop) == 1.0


# --- the hero ----------------------------------------------------------------------------------------------

def _player(**kw):
    p = SimpleNamespace(attacking=False, distance_moved=0.0, direction=pygame.math.Vector2(),
                        status="down_idle", attack_time=None, attack_cooldown=400, weapon="sword")
    p.__dict__.update(kw)
    return p


def _hero(weapon=None):
    mesh = PlayerMesh("barb", figure_px=56)
    if weapon:
        mesh.set_pieces([weapon])
    for _ in range(20):
        mesh.update(_player(), TICK)
    return mesh


def _moving(running=False, **kw):
    return _player(distance_moved=2.0, direction=pygame.math.Vector2(1, 0), status="right", running=running, **kw)


def _swinging(at=1000, kind="attack", **kw):
    return _player(attacking=True, attack_time=at, attack_kind=kind, status="down_attack", **kw)


def _blend_ticks(mesh):
    return None if mesh._blend is None else round(mesh._blend["len"] * 30)


def test_back_from_a_swing_is_long_and_stopping_from_a_run_is_not():
    mesh = _hero("weapons/sword")
    mesh.update(_swinging(), TICK)
    assert mesh.last_transition == ("idle", "attack", 2.0, "*>attack", 1.0, 2) and _blend_ticks(mesh) == 2
    for _ in range(20):
        mesh.update(_swinging(), TICK)                               # the swing to its end
    mesh.update(_player(), TICK)
    assert mesh.last_transition == ("attack", "idle", 8.0, "attack>idle", 1.0, 8) and _blend_ticks(mesh) == 8
    for _ in range(10):
        mesh.update(_player(), TICK)
    for _ in range(10):
        mesh.update(_moving(running=True), TICK)
    mesh.update(_player(), TICK)
    assert mesh.last_transition == ("run", "idle", 4.0, "default", 1.0, 4) and _blend_ticks(mesh) == 4


def test_at_attack_speed_two_the_swings_transitions_are_half(monkeypatch):
    monkeypatch.setattr(Settings, "ATTACK_SPEED_PER_AGILITY", 0.25)
    fast = {"stats": {"agility": 4}}                                 # attack speed 2
    mesh = _hero("weapons/sword")
    mesh.update(_swinging(**fast), TICK)
    assert mesh.last_transition == ("idle", "attack", 2.0, "*>attack", 2.0, 1)
    assert mesh.blend_now() is None                                  # one tick: over on the tick of the switch
    for _ in range(10):
        mesh.update(_swinging(**fast), TICK)
    mesh.update(_player(**fast), TICK)
    assert mesh.last_transition == ("attack", "idle", 8.0, "attack>idle", 2.0, 4) and _blend_ticks(mesh) == 4
    for _ in range(10):
        mesh.update(_player(**fast), TICK)
    mesh.update(_moving(**fast), TICK)                               # no timed action on either side: not scaled
    assert mesh.last_transition == ("idle", "walk", 4.0, "default", 1.0, 4)


def test_a_swing_started_again_and_a_cast():
    mesh = _hero("weapons/sword")
    for _ in range(20):
        mesh.update(_swinging(), TICK)
    mesh.update(_swinging(at=2000), TICK)                            # the same clip from its start
    assert mesh.last_transition[:4] == ("attack", "attack", 2.0, "*>attack") and _blend_ticks(mesh) == 2
    for _ in range(20):
        mesh.update(_swinging(at=2000), TICK)
    mesh.update(_swinging(at=3000, kind="cast"), TICK)
    assert mesh.last_transition[:4] == ("attack", "cast", 2.0, "*>cast")
    for _ in range(20):
        mesh.update(_swinging(at=3000, kind="cast"), TICK)
    mesh.update(_player(), TICK)
    assert mesh.last_transition[:4] == ("cast", "idle", 8.0, "cast>idle")


def test_the_landing_blends_into_the_idle_as_the_leap():
    mesh = _hero("weapons/sword")
    now = pygame.time.get_ticks()
    mesh.update(_player(_charge_runtime={"charge_ratio": 1.0}), TICK)
    assert mesh.last_transition[:2] == ("idle", "leap")
    leap = {"charge_ratio": 1.0, "start_time": now - 650, "end_time": now}
    mesh.update(_player(_leap_runtime=leap), TICK)                   # the impact: the land part starts
    for _ in range(60):
        mesh.update(_player(), TICK)                                 # standing: the landing plays out, then the idle
        if mesh.skin.action == "sword_1h_idle":
            break
    assert mesh.skin.action == "sword_1h_idle"
    assert mesh.last_transition == ("leap", "idle", 4.0, "default", 1.0, 4) and _blend_ticks(mesh) == 4


def test_a_weapon_taken_in_hand_blends_idle_into_idle():
    mesh = _hero()
    mesh.set_pieces(["weapons/sword"])
    mesh.update(_player(), TICK)
    assert mesh.skin.action == "sword_1h_idle"
    assert mesh.last_transition == ("idle", "idle", 4.0, "default", 1.0, 4) and _blend_ticks(mesh) == 4


def test_swimming_on_a_pack_without_swim_clips_switches_no_clip():
    mesh = _hero()
    mesh.update(_player(swimming=True), TICK)                        # treading: the idle clip stands in
    assert mesh.skin.action == "idle" and mesh._blend is None
    assert mesh._state[0] == "tread"


def test_no_table_switches_at_once_and_a_looks_time_goes_over_the_table():
    mesh = _hero()
    mesh.transitions = None
    mesh.update(_moving(), TICK)
    assert mesh.skin.action == "move" and mesh._blend is None and mesh.last_transition[3] == "no table"
    mesh = _hero()
    mesh.blend = {"ms": 267}                                         # the test suite's keys
    mesh.update(_swinging(), TICK)
    assert mesh.last_transition[3] == "look" and _blend_ticks(mesh) == 8
    mesh = _hero()
    mesh.blend = {}                                                  # the look's "blend off"
    mesh.update(_moving(), TICK)
    assert mesh._blend is None
