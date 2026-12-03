"""Kinematic Refinement in the library: sources/kinref (its files both ways), the adopt step, copy's "toward" way, the
human_kinref template, bake/one.py's --template. No Blender, no data files."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from tools.boss_sprite_pipeline.rigging.bake import one
from tools.boss_sprite_pipeline.rigging.blocks.vectors import euler_zxy, rotation_about, turn_toward
from tools.boss_sprite_pipeline.rigging.map import character as C
from tools.boss_sprite_pipeline.rigging.map import templates
from tools.boss_sprite_pipeline.rigging.map.steps import STEPS
from tools.boss_sprite_pipeline.rigging.sources import kinref as K

RNG = np.random.default_rng(7)


def rotations(n):
    q = RNG.normal(size=(n, 4))
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    w, x, y, z = q.T
    return np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], -1),
                     np.stack([2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], -1),
                     np.stack([2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], -1)], 1)


def test_euler_zxy_rebuilds_the_rotation():
    m = rotations(200)
    z, x, y = np.radians(euler_zxy(m)).T
    back = rotation_about(2, z) @ rotation_about(0, x) @ rotation_about(1, y)
    assert np.abs(back - m).max() < 1e-9


def test_turn_toward_goes_the_share_of_the_way():
    a, b = rotations(20), rotations(20)
    assert np.abs(turn_toward(a, b, 0.0) - np.eye(3)).max() < 1e-9
    assert np.abs(turn_toward(a, b, 1.0) @ a - b).max() < 1e-9
    half = turn_toward(a, b, 0.5)
    assert np.abs(half @ half @ a - b).max() < 1e-6


def test_tables():
    assert len(K.NAMES) == len(K.PARENTS) == 65 and K.PARENTS[0] == -1
    assert all(p < i for i, p in enumerate(K.PARENTS))
    assert set(K.ROLE_JOINT.values()) <= set(K.NAMES)


def skeleton():
    """A target's npz fields: joints spread along their parents with some sideways offset, cm."""
    c = np.zeros((len(K.NAMES), 3))
    c[0] = [0, 90, 0]
    for i, p in enumerate(K.PARENTS):
        if p >= 0:
            c[i] = c[p] + RNG.uniform(-5, 5, 3) + [0, 8, 0]
    return {"vgrp_cors": c.astype(np.float32)}


def test_a_result_reads_back_as_written():
    z, n = skeleton(), 6
    turns = rotations(n * len(K.NAMES)).reshape(n, len(K.NAMES), 3, 3)
    z["motion_poses__c"] = turns.astype(np.float32)
    z["motion_translations__c"] = RNG.uniform(-20, 20, (n, 1, 3)).astype(np.float32)
    z["frame_time__c"] = np.array(1 / 30)
    text = K.write_bvh(z, "c")
    G, hips, s = K.read_result(text, K.write_bvh(z, frame_time=1 / 30), z["vgrp_cors"].astype(float))
    assert s == pytest.approx(1.0)
    assert np.abs(hips[1:] - z["motion_translations__c"][:, 0]).max() < 1e-3
    world = turns[:, 0].astype(float)                  # the root's world turn is its local one
    assert np.abs(G[0][1:] - world).max() < 1e-5
    with pytest.raises(ValueError):
        K.write_bvh(z)                                 # a skeleton needs the clips' frame time


def test_a_result_sized_alike_passes_and_scales_its_path():
    z, big = skeleton(), skeleton()
    big = {"vgrp_cors": z["vgrp_cors"] * 2}
    z["motion_poses__c"] = np.tile(np.eye(3, dtype=np.float32), (2, len(K.NAMES), 1, 1))
    big["motion_poses__c"] = z["motion_poses__c"]
    big["motion_translations__c"] = np.ones((2, 1, 3), np.float32) * 10
    big["frame_time__c"] = np.array(1 / 30)
    _, hips, s = K.read_result(K.write_bvh(big, "c"), K.write_bvh(z, frame_time=1 / 30), z["vgrp_cors"].astype(float))
    assert s == pytest.approx(0.5)
    assert np.abs(hips[1:] - 5).max() < 1e-4


def test_given_is_the_identity_at_the_t_pose():
    z, n = skeleton(), 3
    G = [np.tile(np.eye(3), (n - 1, 1, 1)) for _ in K.NAMES]
    hips = np.tile(z["vgrp_cors"][0].astype(float), (n - 1, 1))
    tpose = {"b_pelvis": np.eye(4), "b_thigh": np.eye(4)}
    tpose["b_pelvis"][:3, 3] = [0, 0, 0.9]
    out = K.given(G, hips, z["vgrp_cors"].astype(float), tpose, {"pelvis": "b_pelvis", "thigh.L": "b_thigh"}, np.eye(4), n)
    assert np.abs(out["thigh.L"] - np.eye(3)).max() < 1e-12 and len(out["pelvis"]) == n
    assert np.abs(out[None] - [0, 0, 0.9]).max() < 1e-9          # the hips where the T-pose had them


class FakePose:
    """What adopt and copy read: parts in a chain a -> b -> c, the source turned by `src` from the start."""

    def __init__(self, src, now):
        self.pairs = [(p, p, "B" + p) for p in "abc"]
        self.bone_of = {p: "B" + p for p in "abc"}
        self.body = SimpleNamespace(parent={"Ba": None, "Bb": "Ba", "Bc": "Bb"}, kind=None)
        self.rot, self.copied, self.given, self.root_at = dict(now), {}, {}, None
        self.start = {p: np.eye(3) for p in "abc"}
        self.source_start = {p: np.eye(3) for p in "abc"}
        self.src = src

    def source_rot(self, p):
        return self.src[p]

    def set_rot(self, p, r):
        self.rot[p] = r

    def set_root(self, at):
        self.root_at = at


def test_adopt_takes_the_result_and_refuses_none():
    adopt = STEPS["adopt"].run
    pose = FakePose({}, {})
    with pytest.raises(ValueError):
        adopt(pose, {}, {})
    r = rotations(4)
    pose.given = {"a": r, None: np.ones((4, 3))}
    adopt(pose, {}, {})
    assert pose.rot["a"] is r and pose.copied["a"] is r and "b" not in pose.rot and pose.root_at.shape == (4, 3)


def test_copy_toward_turns_a_part_and_carries_those_below():
    n = 5
    now = {p: rotations(n) for p in "abc"}
    src = {p: rotations(n) for p in "abc"}
    pose = FakePose(src, now)
    STEPS["copy"].run(pose, {"share": 1.0}, {"way": "toward", "parts": ("b",)})
    turn = src["b"] @ np.transpose(now["b"], (0, 2, 1))
    assert np.abs(pose.rot["b"] - src["b"]).max() < 1e-9                 # all the way: the source's
    assert np.abs(pose.rot["c"] - turn @ now["c"]).max() < 1e-9          # below it: carried, its own bend kept
    assert np.abs(pose.rot["a"] - now["a"]).max() == 0                   # above it: untouched
    pose = FakePose(src, now)
    STEPS["copy"].run(pose, {"share": 0.0}, {"way": "toward", "parts": ("a", "b", "c")})
    assert all(np.abs(pose.rot[p] - now[p]).max() < 1e-9 for p in "abc")


def test_the_template_and_its_patch():
    t = templates.get("human_kinref")
    assert [u.step for u in t.uses] == ["align", "adopt", "copy"]
    assert "kick tweak" in t.names() and "kick_tweak_share" in {s.name for s in t.declared()}


def test_another_template_keeps_what_it_has():
    char = C.Character("x", "human", 1, "human", map={"place feet proportion.spread": 0.6, "bind": {"neck": False}},
                       off=["hold jaw"])
    other = one.other_template(char, "human_kinref")
    assert other.template == "human_kinref" and other.map == {"bind": {"neck": False}} and other.off == []
    assert char.template == "human"
