"""Sources: the text reader's positions equal Blender's on every fixture clip."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

import rig_bakes as RB
from tools.boss_sprite_pipeline.rigging.sources import bvh

BOSSES = Path(r"C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Boss\generated\bosses")
KIMODO = BOSSES / "kimodo_new_blender"
CLIPS = {"icewiz_shield": KIMODO / "wz_cast_shield_01.bvh", "icewiz_walk": KIMODO / "walk_v1_00.bvh",
         "icewiz_roll": KIMODO / "roll_back_00.bvh", "icewiz_overhead": KIMODO / "cast_overhead_v1_00.bvh",
         "demon_g1": BOSSES / "anunaki" / "viewer" / "robot_anun0" / "bvh" / "g1_bugstomp1.bvh",
         "demon_gargoyle": BOSSES / "demon" / "gargoyle_bvh" / "gar_Attack.bvh"}


@pytest.mark.parametrize("name", list(CLIPS))
def test_text_positions_equal_blenders(name):
    if not CLIPS[name].is_file():
        pytest.skip("Boss tree not beside this one")
    clip, _rig, _roles, _src = RB.load(name)
    got = bvh.positions(bvh.read(CLIPS[name].read_text(encoding="utf-8", errors="replace")))
    for j in clip["world"][clip["frames"][0]]:
        want = np.stack([clip["world"][f][j][:3, 3] for f in clip["frames"]])
        x, y, z = (got[j] * 0.01).T                  # cm, y up -> m, z up
        assert np.abs(np.stack([x, -z, y], axis=1) - want).max() < 1e-5, j
