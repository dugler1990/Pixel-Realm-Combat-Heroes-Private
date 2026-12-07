"""The comparison file tests/fixtures/transition_fixture.json (docs/RULE_transitions.md) is what the game computes
now, and shows the rule's numbers: the weights, the tick counts, the held pose."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.boss_sprite_pipeline import transition_fixture  # noqa: E402


@pytest.fixture(scope="module")
def stored():
    return json.loads(transition_fixture.OUT.read_text(encoding="utf-8"))


def test_the_file_is_what_the_game_computes_now(stored):
    assert transition_fixture.differences(stored, transition_fixture.build()) == []


def test_the_files_numbers_follow_the_rule(stored):
    smooth = lambda x: x * x * (3 - 2 * x)                                       # noqa: E731
    cases = {c["name"].split(":")[0].split(" (")[0]: c for c in stored["cases"]}
    assert len(stored["cases"]) == 5
    for name, n in (("attack > idle", 8), ("idle > attack", 2), ("walk > run", 4)):
        case = cases[name]
        assert case["switches"][0]["ticks"] == n and case["switches"][0]["at_tick"] == 1
        weights = [t["weight"] for t in case["ticks"]]
        # tick k of n shows weight smoothstep(k / n) for k = 1 .. n - 1; from tick n on, the clip's own frame
        assert weights[:n - 1] == pytest.approx([smooth(k / n) for k in range(1, n)], abs=1e-6)
        assert all(w is None for w in weights[n - 1:])
    scaled = cases["attack > idle at attack speed 1.6"]
    assert scaled["switches"][0]["speed"] == pytest.approx(1.6) and scaled["switches"][0]["ticks"] == 5
    assert [t["weight"] for t in scaled["ticks"]][:4] == pytest.approx([smooth(k / 5) for k in range(1, 5)], abs=1e-6)
    twice = cases["a switch during a transition"]
    assert [(s["at_tick"], s["from"], s["to"], s["ticks"]) for s in twice["switches"]] == [
        (1, "idle", "walk", 4), (3, "walk", "attack", 2)]
    stride = cases["walk > run"]
    assert stride["ticks"][0]["clip"] == "sword_1h_run" and stride["ticks"][0]["frame_shown"] != 0   # the matched start
