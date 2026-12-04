"""roles.py and the barb's roles.json (docs/ARCHITECTURE_mesh_pose.md R3): limbs and hands by role, checked against
the skeleton, the body regions file and the weapons' grips. No GL."""
from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = REPO_ROOT / "Code"
for p in (CODE_DIR, REPO_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
os.chdir(CODE_DIR)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((64, 64))

from mesh_boss import MeshBossPack  # noqa: E402
from roles import LIMBS, Roles  # noqa: E402

MESHES = REPO_ROOT / "Graphics" / "Meshes"


@pytest.fixture(scope="module")
def barb():
    pack = MeshBossPack.get("barb")
    if pack.roles is None:
        pytest.skip("barb has no roles.json (tools/boss_sprite_pipeline/export_roles.py)")
    return pack


def raw():
    return json.loads((MESHES / "barb" / "roles.json").read_text(encoding="utf-8"))


def test_the_four_limbs_hold_their_bones_and_share_none(barb):
    roles, sk = barb.roles, barb.skeleton
    assert set(roles.first) == set(LIMBS)
    assert [len(roles.limb_bones(limb)) for limb in ("arm_l", "arm_r", "leg_l", "leg_r")] == [6, 6, 4, 4]
    every = [b for limb in LIMBS for b in roles.limb_bones(limb)]
    assert len(every) == len(set(every)) == 20
    for limb in LIMBS:
        bones = roles.limb_bones(limb)
        assert bones[0] == roles.first[limb]
        assert all(int(sk.parent[b]) in bones for b in bones[1:])            # one tree under the first bone
        assert int(sk.parent[bones[0]]) not in every                         # hung on the torso, not on a limb
        assert all(roles.limb_of(b) == limb for b in bones)
    assert roles.limb_of(roles.root) is None
    assert all(roles.hands[arm] in roles.limb_bones(arm) for arm in ("arm_l", "arm_r"))


def test_sides_agree_with_the_body_regions_file(barb):
    """regions.json (armour: which body part a hit lands on) and the roles name the same side for every limb bone."""
    regions = json.loads((MESHES / "barb" / "regions.json").read_text(encoding="utf-8"))["bones"]
    kind = {"upper_arm": "arm", "forearm": "arm", "hand": "arm", "thigh": "leg", "shin": "leg", "foot": "leg"}
    checked = 0
    for bone, (region, side) in regions.items():
        want = f"{kind[region]}_{side}" if region in kind else None
        assert barb.roles.limb_of(int(bone)) == want, (bone, region, side)
        checked += 1
    assert checked == 28


def test_every_weapon_is_held_in_the_right_hand(barb):
    grips = sorted((MESHES / "barb" / "grips").glob("*.json"))
    assert len(grips) >= 13
    for path in grips:
        for hand in json.loads(path.read_text(encoding="utf-8"))["hands"]:
            assert hand["role"] == "arm_r" and hand["role"] in barb.roles.hands, path.name
    assert barb.roles.hand_limb(barb.skeleton.names[barb.roles.hands["arm_r"]]) == "arm_r"
    assert barb.roles.hand_limb("bone_0") is None


def test_roles_for_another_skeleton_or_an_unknown_bone_are_refused(barb):
    data = raw()
    with pytest.raises(ValueError, match="made for skeleton"):
        Roles(dict(data, stamp="0" * 12), barb.skeleton)
    other = copy.deepcopy(data)
    other["limbs"]["arm_l"] = "no_such_bone"
    with pytest.raises(ValueError, match="not a bone"):
        Roles(other, barb.skeleton)
    inside = copy.deepcopy(data)
    inside["limbs"]["arm_l"] = "bone_15"                                    # the right forearm: inside arm_r
    with pytest.raises(ValueError, match="is in arm_"):
        Roles(inside, barb.skeleton)


def test_the_exporter_stops_on_a_limb_that_is_not_where_the_roles_say(barb):
    from tools.boss_sprite_pipeline.export_roles import game_roles
    skeleton = json.loads((MESHES / "barb" / "skeleton.json").read_text(encoding="utf-8"))
    source = {"root": "bone_0",
              "arm_l": {"shoulder": "bone_6", "elbow": "bone_7", "wrist": "bone_8", "hand": "bone_9"},
              "arm_r": {"shoulder": "bone_13", "elbow": "bone_14", "wrist": "bone_15", "hand": "bone_16"},
              "leg_l": {"hip": "bone_20", "knee": "bone_21", "ankle": "bone_22", "foot": "bone_23"},
              "leg_r": {"hip": "bone_24", "knee": "bone_25", "ankle": "bone_26", "foot": "bone_27"}}
    made = game_roles(source, skeleton)
    assert {k: made[k] for k in ("stamp", "root", "limbs", "hands")} == {k: raw()[k] for k in ("stamp", "root", "limbs", "hands")}
    for change, why in (({"arm_l": dict(source["arm_l"], elbow="bone_8")}, "not the child of the collarbone"),
                        ({"arm_r": dict(source["arm_r"], hand="bone_9")}, "is not under"),
                        ({"leg_l": dict(source["leg_l"], hip="bone_99")}, "not a bone"),
                        ({"root": "bone_1"}, "not the skeleton's root")):
        with pytest.raises(SystemExit, match=why):
            game_roles({**source, **change}, skeleton)
