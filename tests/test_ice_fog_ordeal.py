"""Fog ordeal wrap, escape stub, sequence, and pads."""

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = REPO_ROOT / "Code"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "ice_fog"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from ice_fog.config import load_ordeal_config
from ice_fog.ordeal import FogOrdeal


def _types(events):
    return [e["type"] for e in events]


def test_enter_sets_tangled_and_whispers():
    ordeal = FogOrdeal(load_ordeal_config(FIXTURES / "ordeal_wrap.json"))
    events = ordeal.update_position(200, 200, now_ms=0)
    assert ordeal.tangled
    assert "entered" in _types(events)
    assert any(e["type"] == "whisper" and e["line_id"] == "fog_enter" for e in events)


def test_outside_while_clear_does_nothing():
    ordeal = FogOrdeal(load_ordeal_config(FIXTURES / "ordeal_wrap.json"))
    events = ordeal.update_position(500, 500, now_ms=0)
    assert not ordeal.tangled
    assert events == []


def test_wrap_teleports_to_opposite_side():
    ordeal = FogOrdeal(load_ordeal_config(FIXTURES / "ordeal_wrap.json"))
    ordeal.update_position(200, 200, now_ms=0)
    events = ordeal.update_position(400, 200, now_ms=1000)
    assert "teleported" in _types(events)
    tele = next(e for e in events if e["type"] == "teleported")
    assert tele["to"][0] < 200
    assert ordeal.circle.is_inside(*tele["to"])
    assert ordeal.tangled


def test_wrap_cooldown_suppresses_second_teleport_event():
    ordeal = FogOrdeal(load_ordeal_config(FIXTURES / "ordeal_wrap.json"))
    ordeal.update_position(200, 200, now_ms=0)
    first = ordeal.update_position(400, 200, now_ms=1000)
    assert "teleported" in _types(first)
    second = ordeal.update_position(400, 200, now_ms=1100)
    assert "teleported" not in _types(second)
    # Still contained inside after cooldown snap.
    assert ordeal.circle.is_inside(*ordeal.position())


def test_complete_escape_allows_walk_out():
    ordeal = FogOrdeal(load_ordeal_config(FIXTURES / "ordeal_wrap.json"))
    ordeal.update_position(200, 200, now_ms=0)
    esc = ordeal.complete_escape()
    assert esc[0]["how"] == "task"
    assert not ordeal.tangled
    events = ordeal.update_position(500, 500, now_ms=5000)
    assert "teleported" not in _types(events)
    assert not ordeal.tangled


def test_sequence_escape_main_route():
    ordeal = FogOrdeal(load_ordeal_config(FIXTURES / "ordeal_sequence.json"))
    ordeal.update_position(200, 200, now_ms=0)
    # Exit north, west, south, west — sectors from outside points.
    steps = [
        (200, -50, 1000),   # N
        (-50, 200, 2000),   # W
        (200, 450, 3000),   # S
        (-50, 200, 4000),   # W
    ]
    escaped = False
    for x, y, t in steps:
        # After each teleport we sit inside; next outside push is a new wrap.
        events = ordeal.update_position(x, y, now_ms=t)
        if any(e["type"] == "escaped" for e in events):
            escaped = True
            route = next(e for e in events if e["type"] == "escaped")
            assert route["how"] == "sequence"
            assert route["route"] == "main"
            break
        # Apply suggested position for next step realism
        assert ordeal.circle.is_inside(*ordeal.position())
    assert escaped
    assert not ordeal.tangled


def test_wrong_sequence_resets_but_stays_tangled():
    ordeal = FogOrdeal(load_ordeal_config(FIXTURES / "ordeal_sequence.json"))
    ordeal.update_position(200, 200, now_ms=0)
    ordeal.update_position(200, -50, now_ms=1000)  # N — prefix of main and secret
    events = ordeal.update_position(400, 200, now_ms=2000)  # E — not next for main (W) or secret (N)
    assert ordeal.tangled
    assert "sequence_reset" in _types(events) or ordeal.path.steps == []


def test_secret_sequence_escape():
    ordeal = FogOrdeal(load_ordeal_config(FIXTURES / "ordeal_sequence.json"))
    ordeal.update_position(200, 200, now_ms=0)
    # N, N, E via wraps with cooldown gaps.
    for x, y, t in [
        (200, -50, 1000),
        (200, -50, 2000),
        (400, 200, 3000),
    ]:
        events = ordeal.update_position(x, y, now_ms=t)
        if any(e.get("route") == "secret" for e in events):
            assert not ordeal.tangled
            return
    pytest.fail("secret route did not complete via wraps")


def test_pad_order_escape():
    ordeal = FogOrdeal(load_ordeal_config(FIXTURES / "ordeal_pads.json"))
    ordeal.update_position(200, 200, now_ms=0)
    # Near-rim points for A (E), B (N), C (W)
    points = [
        (200 + 110, 200),       # A east
        (200, 200 - 110),       # B north
        (200 - 110, 200),       # C west
    ]
    escaped = False
    t = 0
    for x, y in points:
        t += 500
        events = ordeal.update_position(x, y, now_ms=t)
        if any(e["type"] == "escaped" and e["how"] == "pads" for e in events):
            escaped = True
            break
    assert escaped
    assert not ordeal.tangled


def test_wrong_pad_resets_progress():
    ordeal = FogOrdeal(load_ordeal_config(FIXTURES / "ordeal_pads.json"))
    ordeal.update_position(200, 200, now_ms=0)
    ordeal.update_position(200, 200 - 110, now_ms=500)  # B first — wrong
    assert ordeal.pads.progress == 0
    ordeal.update_position(200 + 110, 200, now_ms=1000)  # A — starts order
    assert ordeal.pads.progress == 1


# --- rules added 2026-12-06 (docs/PLAN_ice_fog.md step 1) ---

from ice_fog.config import ordeal_config_from_dict


def _config(name, **changes):
    import json

    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    data.update(changes)
    return ordeal_config_from_dict(data)


def _solve_main(ordeal):
    """Walk the main route N, W, S, W. Returns the events of the last step."""
    ordeal.update_position(200, 200, now_ms=0)
    events = []
    for x, y, t in [(200, -50, 1000), (-50, 200, 2000), (200, 450, 3000), (-50, 200, 4000)]:
        events = ordeal.update_position(x, y, now_ms=t)
    return events


def test_last_right_step_walks_out_without_a_wrap():
    ordeal = FogOrdeal(_config("ordeal_sequence.json"))
    events = _solve_main(ordeal)
    assert "escaped" in _types(events)
    assert "teleported" not in _types(events)
    assert ordeal.position() == (-50, 200)      # left where he walked to: outside
    assert ordeal.wraps == 3


def test_escape_sticks_while_still_inside():
    ordeal = FogOrdeal(_config("ordeal_pads.json"))
    ordeal.update_position(200, 200, now_ms=0)
    for i, (x, y) in enumerate([(310, 200), (200, 90), (90, 200)]):
        events = ordeal.update_position(x, y, now_ms=500 * (i + 1))
    assert "escaped" in _types(events)
    for i in range(5):                           # still inside the circle
        events = ordeal.update_position(200, 200 + i, now_ms=3000 + i)
        assert events == []
        assert not ordeal.tangled
    assert ordeal.update_position(500, 200, now_ms=4000) == []   # walks out, no wrap


def test_solved_fog_does_not_trap_again_by_default():
    ordeal = FogOrdeal(_config("ordeal_sequence.json"))
    _solve_main(ordeal)
    assert ordeal.update_position(200, 200, now_ms=9000) == []
    assert not ordeal.tangled


def test_retrap_rearms_once_he_is_out():
    ordeal = FogOrdeal(_config("ordeal_sequence.json", retrap=True))
    _solve_main(ordeal)                          # ends outside
    assert ordeal.update_position(-60, 200, now_ms=8000) == []   # a frame outside re-arms it
    events = ordeal.update_position(200, 200, now_ms=9000)
    assert "entered" in _types(events)
    assert ordeal.tangled


def test_step_is_the_way_he_walked_not_the_side_he_left_by():
    # After a north exit he stands at the south rim. Walking west from there leaves by the
    # south side of the circle.
    for step_by, want in (("heading", "W"), ("side", "S")):
        ordeal = FogOrdeal(_config("ordeal_sequence.json", step_by=step_by))
        ordeal.update_position(200, 200, now_ms=0)
        ordeal.update_position(200, 60, now_ms=1000)             # north, out
        sx, sy = ordeal.position()
        assert sy > 200                                          # south rim
        events = ordeal.update_position(sx - 70, sy, now_ms=2000)   # walk west, out
        step = next(e for e in events if e["type"] == "sequence_step")
        assert step["direction"] == want, step_by


def test_thrown_over_the_rim_wraps_but_is_no_step():
    ordeal = FogOrdeal(_config("ordeal_sequence.json"))
    ordeal.update_position(200, 200, now_ms=0)
    ordeal.update_position(200, -50, now_ms=1000)                # N, walked
    events = ordeal.update_position(400, 200, now_ms=2000, walked=False)   # thrown east
    assert "teleported" in _types(events)
    assert "sequence_step" not in _types(events)
    assert ordeal.path.steps == ["N"]                            # progress kept


def test_cooldown_puts_him_back_without_counting():
    ordeal = FogOrdeal(_config("ordeal_wrap.json"))
    ordeal.update_position(200, 200, now_ms=0)
    ordeal.update_position(400, 200, now_ms=1000)
    events = ordeal.update_position(400, 200, now_ms=1100)
    assert _types(events) == ["contained"]
    assert ordeal.circle.is_inside(*events[0]["to"])
    assert ordeal.wraps == 1


def test_trap_radius_leaves_the_outer_band_free():
    ordeal = FogOrdeal(_config("ordeal_wrap.json", trap_radius=50))
    assert ordeal.update_position(300, 200, now_ms=0) == []      # inside the circle, 100 out
    assert not ordeal.tangled
    assert "entered" in _types(ordeal.update_position(230, 200, now_ms=10))


def test_hints_and_release_by_wrap_count():
    ordeal = FogOrdeal(
        _config(
            "ordeal_wrap.json",
            hints=[{"wraps": 2, "line": "fog_hint"}],
            release_after_wraps=3,
        )
    )
    ordeal.update_position(200, 200, now_ms=0)
    first = ordeal.update_position(400, 200, now_ms=1000)
    second = ordeal.update_position(400, 200, now_ms=2000)
    third = ordeal.update_position(400, 200, now_ms=3000)
    assert not any(e.get("line_id") == "fog_hint" for e in first)
    assert any(e.get("line_id") == "fog_hint" for e in second)
    assert any(e["type"] == "escaped" and e["how"] == "release" for e in third)
    assert not ordeal.tangled


def test_step_reset_and_escape_whispers():
    ordeal = FogOrdeal(
        _config(
            "ordeal_sequence.json",
            whisper_on_step="s",
            whisper_on_reset="r",
            whisper_on_escape="e",
        )
    )
    ordeal.update_position(200, 200, now_ms=0)
    step = ordeal.update_position(200, -50, now_ms=1000)         # N: right
    reset = ordeal.update_position(400, 200, now_ms=2000)        # E: wrong
    assert [e["line_id"] for e in step if e["type"] == "whisper"] == ["s"]
    assert [e["line_id"] for e in reset if e["type"] == "whisper"] == ["r"]
    solved = FogOrdeal(_config("ordeal_sequence.json", whisper_on_escape="e"))
    assert [e["line_id"] for e in _solve_main(solved) if e["type"] == "whisper"] == ["e"]


def test_config_without_a_circle_is_an_error():
    with pytest.raises(ValueError):
        ordeal_config_from_dict({"inset": 8})
    from ice_fog.geometry import FogCircle

    cfg = ordeal_config_from_dict({"inset": 8}, circle=FogCircle(1, 2, 3))
    assert (cfg.circle.cx, cfg.circle.cy, cfg.circle.r) == (1, 2, 3)
