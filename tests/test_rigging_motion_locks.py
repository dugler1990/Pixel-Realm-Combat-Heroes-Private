"""Motion and number locks: the mapped motion and every check's numbers stay exactly as recorded (rig_bakes.py)."""
from __future__ import annotations

import json

import numpy as np
import pytest

import rig_bakes as RB

TOL = 1e-9


def _lock(name):
    return dict(np.load(RB.LOCKS / f"{name}.npz")), json.loads((RB.LOCKS / f"{name}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", list(RB.CASES))
def test_same_motion_and_numbers(name):
    want, nums = _lock(name)
    res = RB.bake(RB.CASES[name])
    got = RB.motion(res)
    assert sorted(got) == sorted(want)
    for k in want:
        off = float(np.abs(got[k] - want[k]).max())
        assert off <= TOL, (k, off, "frame", int(np.abs(got[k] - want[k]).max(axis=-1).argmax()) if want[k].ndim > 1 else 0)
    assert RB.numbers(res) == nums


@pytest.mark.parametrize("name", [n for n, c in RB.CASES.items() if c.get("base")])
def test_each_setting_changes_its_lock(name):
    """A setting lock that equals its base would prove nothing."""
    a, b = _lock(name)[0], _lock(RB.CASES[name]["base"])[0]
    same = sorted(a) == sorted(b) and max(float(np.abs(a[k] - b[k]).max()) for k in a) < 1e-3
    assert not same
