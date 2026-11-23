"""The bakes the rigging refactor must not change (PLAN_rigging_refactor.md, step 0), on saved fixtures, no Blender.

    python tests/rig_bakes.py record [case ...]     write the locks of cases that have none (never overwrites)

One lock per case: tests/fixtures/rig_locks/motion/<case>.npz (every driven bone's pose rotation and the root's
position, every frame) and <case>.json (the numbers of every check). Cases: the modes on each character, and every map
setting on a clip where it changes the result (setting_*; `base` names the case it must differ from).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from tools.boss_sprite_pipeline.rigging.map import character as C  # noqa: E402
from tools.boss_sprite_pipeline.rigging.body.body import Body  # noqa: E402
from tools.boss_sprite_pipeline.rigging.bake.compare import new_names  # noqa: E402
from tools.boss_sprite_pipeline.rigging.map import checks  # noqa: E402
from tools.boss_sprite_pipeline.rigging.map.match import pose_for  # noqa: E402

FIX = HERE / "fixtures"
LOCKS = FIX / "rig_locks" / "motion"

# the map blocks as they were on 2026-11-23, written out so a template edit can not move a lock
HUMAN = {"mode": "ik", "ik_body": 0.35, "root_loc": True, "reference_pose": "frame1", "bind_default": True,
         "bind": {"root": False, "neck": False}, "bind_axis": "bone_y", "arm_cap": 90.0, "clavicle_damp": 1.0,
         "jaw_closed": 0.0}
DEMON = dict(HUMAN, mode="rot", bind_default=False, bind={"head": False}, arm_cap=35.0, jaw_closed=14.0)
BOUND = dict(HUMAN, bind={"root": True, "neck": True}, bind_axis="joint")
ICEWIZ = dict(BOUND, ik_body=0.7)
TUBES = {"mode": "body", "body_parts": "weights"}
MODES = {"rot": {"mode": "rot"}, "ik": {"mode": "ik"}, "body": {"mode": "body"}, "tubes": TUBES}

CASES = {}
for _clip in ("shield", "walk", "roll", "overhead"):
    for _m, _v in MODES.items():
        CASES[f"icewiz_{_clip}_{_m}"] = dict(fixture=f"icewiz_{_clip}", cid="icewiz", map=dict(ICEWIZ, **_v))
CASES["barb_hit_ik"] = dict(fixture="barb_hit", cid="barb", map=HUMAN)
for _clip in ("walk", "shield"):
    CASES[f"barb_{_clip}_ik"] = dict(fixture=f"barb_{_clip}", cid="barb", map=HUMAN)
    CASES[f"barb_{_clip}_tubes"] = dict(fixture=f"barb_{_clip}", cid="barb", map=dict(BOUND, **TUBES))
CASES["demon_walk_rot"] = dict(fixture="demon_walk", cid="demon", map=DEMON)
CASES["anun2_walk_ik"] = dict(fixture="anun2_walk", cid="anun2", map=HUMAN)
CASES["demon_g1_rot"] = dict(fixture="demon_g1", cid="demon", map=DEMON)
CASES["demon_gargoyle_rot"] = dict(fixture="demon_gargoyle", cid="demon", map=dict(DEMON, root_loc=False))


def _setting(name, base, idle=False, **change):
    b = CASES[base]
    CASES[f"setting_{name}"] = dict(b, map=dict(b["map"], **change), base=base, idle=idle)


_setting("arm_cap_rot", "icewiz_roll_rot", arm_cap=35.0)
_setting("arm_cap_ik", "icewiz_roll_ik", arm_cap=35.0)
_setting("arm_cap_body", "icewiz_roll_body", arm_cap=35.0)
_setting("arm_cap_tubes", "icewiz_roll_tubes", arm_cap=35.0)
_setting("clavicle_damp", "icewiz_shield_tubes", clavicle_damp=0.5)
_setting("hand_rotation", "icewiz_shield_tubes", hand_rotation=0.5)
_setting("tpose", "icewiz_shield_tubes", reference_pose="tpose")
_setting("idle", "icewiz_shield_body", idle=True, reference_pose="idle.json")
_setting("bone_y", "icewiz_shield_tubes", bind_axis="bone_y")
_setting("root_loc", "icewiz_roll_ik", root_loc=False)
_setting("root_loc_body", "icewiz_roll_body", root_loc=False)
_setting("ik_body", "icewiz_roll_ik", ik_body=0.0)
_setting("reach_soft", "icewiz_roll_body", reach_soft=0.0)
_setting("elbow_straight", "icewiz_roll_body", elbow_straight=0.5)
_setting("contact_near", "icewiz_roll_body", contact_near=0.0)
_setting("contact_far", "icewiz_roll_body", contact_far=0.3)
_setting("keep_out_smooth", "icewiz_roll_tubes", keep_out_smooth=0.0)
_setting("keep_out_margin", "icewiz_shield_tubes", keep_out_margin=0.0)
_setting("jaw_closed", "demon_walk_rot", jaw_closed=0.0)


def _ankle_missing(src, rig, parts):
    return src, rig, {k: v for k, v in parts.items() if k != "ankle.R"}


def _arm_straight_up(src, rig, parts):
    """The stick's left arm exactly up on one frame, a hair off on the next."""
    for i, off in ((10, 0.0), (11, 1e-3)):
        w = dict(src["world"][src["frames"][i]])
        a = w["LeftArm"][:3, 3]
        for j, h in (("LeftForeArm", 0.25), ("LeftHand", 0.45)):
            m = w[j].copy()
            m[:3, 3] = a + np.array([off * (h / 0.45), 0.0, h])
            w[j] = m
        src["world"][src["frames"][i]] = w
    return src, rig, parts


# recorded on the code before the steps (commit 5772d567), like the rest
CASES["edge_ankle_missing_body"] = dict(fixture="icewiz_walk", cid="icewiz", map=dict(ICEWIZ, mode="body"), edit=_ankle_missing)
CASES["edge_ankle_missing_ik"] = dict(fixture="icewiz_walk", cid="icewiz", map=dict(ICEWIZ, mode="ik"), edit=_ankle_missing)
CASES["edge_arm_straight_up_ik"] = dict(fixture="icewiz_shield", cid="icewiz", edit=_arm_straight_up,
                                        map=dict(ICEWIZ, mode="ik", ik_body=0.0, arm_cap=35.0))


def load(name):
    """(source clip, rig, roles, source name) of one fixture."""
    z = np.load(FIX / f"rig_{name}.npz")
    meta = json.loads(str(z["meta"]))
    joints, frames = meta["joints"], meta["frames"]
    world = {f: {j: z["world"][i, k] for k, j in enumerate(joints)} for i, f in enumerate(frames)}
    src = {"frames": frames, "world": world, "rest_world": {j: z["rest"][k] for k, j in enumerate(joints)},
           "parent": meta["src_parent"], "height_f0": meta["height_f0"],
           "frame_time": meta.get("frame_time"), "ends": meta.get("ends")}
    rig = {"tw": z["tw"], "rest_arm": {b: z["rest_arm"][i] for i, b in enumerate(meta["rig_order"])},
           "parent": meta["rig_parent"], "length": meta["rig_length"], "height": meta["rig_height"],
           "order": meta["rig_order"], "head_top": meta.get("rig_head_top"), "parts": meta.get("rig_parts")}
    return src, rig, meta["roles"], meta.get("source", "soma")


def idle_rots(src):
    """A made-up idle reference: the clip's middle frame."""
    f = src["frames"][len(src["frames"]) // 2]
    return {j: m[:3, :3] for j, m in src["world"][f].items()}


def character(cid, old):
    """A character file of today that maps as an old map block did (mode, body_parts and all). Its own frozen values."""
    old = dict(old)
    mode, tubes = old.pop("mode"), old.pop("body_parts", "off")
    template = "demon" if cid == "demon" else {"rot": "human_rot", "ik": "human_ik", "body": "human"}[mode]
    off = ["keep_out"] if template == "human" and tubes == "off" else []
    char = C.Character(cid, "demon" if cid == "demon" else "human", 1, template, off=off).frozen()
    char.map.update({k: v for k, v in old.items() if k in char.map})
    return char


def bake(case):
    """One case through the library, as the bake does it."""
    src, rig, parts, source = load(case["fixture"])
    if case.get("edit"):
        src, rig, parts = case["edit"](src, rig, parts)
    char = character(case["cid"], case["map"])
    template = char.steps()
    measured = {"tubes": rig["parts"], "tops": {"head": rig["head_top"]} if rig["head_top"] else {}}
    body = Body.from_rig(rig, parts, template.kind, measured)
    pose, _ = pose_for(src, source, body, idle_rots(src) if case.get("idle") else None)
    template.run(pose, char.values(source), char.off)
    rot, loc = pose.keys()
    held = next(iter(pose.held.items()), None)
    return {"rot": rot, "loc": loc, "jaw": held and {"bone": body.bones[held[0]], "quat": held[1]}, "pose": pose,
            "checks": checks.measure(pose, template)}


def motion(res):
    """{key: array} of a result: rot/<bone>, loc/<bone>, jaw."""
    out = {f"rot/{b}": np.asarray(v) for b, v in res["rot"].items()}
    out.update({f"loc/{b}": np.asarray(v) for b, v in res["loc"].items()})
    if res["jaw"]:
        out[f"jaw/{res['jaw']['bone']}"] = np.asarray(res["jaw"]["quat"])
    return out


def numbers(res):
    return json.loads(json.dumps(res["checks"]))


def locked_numbers(name):
    """A lock's numbers, under today's check names (the locks were recorded with the old ones)."""
    return new_names(json.loads((LOCKS / f"{name}.json").read_text(encoding="utf-8")))


def record(names):
    LOCKS.mkdir(parents=True, exist_ok=True)
    for name in names:
        f = LOCKS / f"{name}.npz"
        if f.exists():
            print("kept", name)
            continue
        res = bake(CASES[name])
        np.savez_compressed(f, **motion(res))
        (LOCKS / f"{name}.json").write_text(json.dumps(numbers(res), indent=1), encoding="utf-8")
        print("recorded", name, flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] != ["record"]:
        raise SystemExit(__doc__)
    record(sys.argv[2:] or list(CASES))
