"""Human: two arms, two legs, a neck."""
from __future__ import annotations

from ..body_type import SIDES, BodyType, both
from ..part import Joint

CORE = ("pelvis", "spine", "spine2", "chest", "neck", "head")
LIMB_PARTS = ("clavicle", "upper_arm", "forearm", "hand", "thigh", "shin", "ankle", "foot")
FACE = ("jaw", "eye.L", "eye.R")

LIMBS = {f"arm{s}": (f"upper_arm{s}", f"forearm{s}", f"hand{s}") for s in SIDES}
LIMBS.update({f"leg{s}": (f"thigh{s}", f"shin{s}", f"ankle{s}") for s in SIDES})

NEXT = {"pelvis": ("spine",), "spine": ("spine2", "chest"), "spine2": ("chest",), "chest": ("neck", "head"), "neck": ("head",),
        "clavicle": ("upper_arm",), "upper_arm": ("forearm",), "forearm": ("hand",),
        "thigh": ("shin",), "shin": ("ankle",), "ankle": ("foot",)}

# furthest a human joint bends, degrees; flagged, not enforced
JOINTS = {"elbow": Joint("upper_arm", "forearm", "hand", 150.0),
          "wrist": Joint("forearm", "hand", "hand_end", 80.0),
          "knee": Joint("thigh", "shin", "ankle", 150.0)}

# the checks' parts (moved from body_check, mesh_check and source_check as they were)
# part: (from, to, what it is measured against)
PARTS = {
    "upper_arm": ("upper_arm", "forearm", ("head",)),
    "forearm": ("forearm", "hand", ("head", "torso")),
    "hand": ("hand", "hand_end", ("head", "torso")),
    "shin": ("shin", "ankle", ("torso",)),
    "foot": ("ankle", "foot", ("torso",)),
}
ARMS = ("forearm", "hand")
INSIDE_BODY = ("pelvis", "spine", "spine2", "chest", "neck", "head")
INSIDE_ARM = {"upper_arm": ("head",), "forearm": INSIDE_BODY, "hand": INSIDE_BODY}
INSIDE_LEG = {"shin": ("spine", "spine2", "chest")}   # a lifted knee into the belly (thigh tubes touch the trunk standing)
TORSO = ("pelvis", "spine", "spine2", "chest", "neck")
TRUNK, TOP = ("pelvis", "neck"), ("head", "head_end")
# skin: part -> (its parts, whether the bones below count)
SKIN = {"hand.L": (("hand.L",), True), "forearm.L": (("forearm.L",), False), "hand.R": (("hand.R",), True),
        "forearm.R": (("forearm.R",), False), "head": (("head",), True), "torso": (TORSO, False)}
SKIN_TESTS = [("hands", ("hand.L",), ("hand.R",)), ("arms", ("hand.L", "forearm.L"), ("hand.R", "forearm.R"))] + [
    (f"{p}{s} / {what}", (p + s,), (what,)) for s in SIDES for p in ("hand", "forearm") for what in ("head", "torso")]
# source-own crossing: segment (label, joint_a, joint_b, radius group); assumed radii = share of height (no mesh)
OWN_SEGMENTS = (
    ("pelvis", "pelvis", "spine", "torso"),
    ("spine", "spine", "spine2", "torso"),
    ("spine2", "spine2", "chest", "torso"),
    ("chest", "chest", "neck", "torso"),
    ("neck", "neck", "head", "neck"),
    ("head", "head", "head_end", "head"),
    *((f"upper_arm{s}", f"upper_arm{s}", f"forearm{s}", "upper_arm") for s in SIDES),
    *((f"forearm{s}", f"forearm{s}", f"hand{s}", "forearm") for s in SIDES),
    *((f"hand{s}", f"hand{s}", f"hand_end{s}", "hand") for s in SIDES),
    *((f"thigh{s}", f"thigh{s}", f"shin{s}", "thigh") for s in SIDES),
    *((f"shin{s}", f"shin{s}", f"ankle{s}", "shin") for s in SIDES),
    *((f"foot{s}", f"ankle{s}", f"foot{s}", "foot") for s in SIDES),
)
OWN_ASSUMED_R = {  # share of that segment's length; marked assumed (stick has no mesh)
    "head": 0.45, "neck": 0.35, "torso": 0.35,
    "upper_arm": 0.18, "forearm": 0.15, "hand": 0.35,
    "thigh": 0.18, "shin": 0.15, "foot": 0.35,
}
OWN_ASIDE = (  # hands together: listed apart, not a fault
    frozenset(("hand.L", "hand.R")),
    frozenset(("hand.L", "hand_end.R")), frozenset(("hand.R", "hand_end.L")),
    frozenset(("hand_end.L", "hand_end.R")),
)
# mesh method: bent limb / chest press not a fault (trial 2026-11-24); joined already skipped
OWN_MESH_ASIDE = (
    frozenset(("upper_arm.L", "chest")), frozenset(("upper_arm.R", "chest")),
    frozenset(("clavicle.L", "chest")), frozenset(("clavicle.R", "chest")),
)

CHECKS = {
    "gap": {"lines": PARTS, "top": TOP, "trunk": TRUNK, "point": "head", "line": "torso", "each_other": ARMS,
            "each_other_name": "arms"},
    "mirror": {"trunk": TRUNK, "across": both("upper_arm"), "ends": both("hand")},
    "slide": {"limbs": "leg"},
    "crossing": {"tubes": {**INSIDE_ARM, **INSIDE_LEG}, "each_other": ARMS, "each_other_name": "arms", "skin": SKIN, "skin_tests": SKIN_TESTS,
                 "own": {"segments": OWN_SEGMENTS, "assumed_r": OWN_ASSUMED_R, "aside": OWN_ASIDE, "mesh_aside": OWN_MESH_ASIDE}},
}

OLD_ARM = {"shoulder": "clavicle", "elbow": "upper_arm", "wrist": "forearm", "hand": "hand", "fingers": "fingers*"}
OLD_LEG = {"hip": "thigh", "knee": "shin", "ankle": "ankle", "foot": "foot", "toe": "toe"}
OLD_WING = {"arm": "wing", "fan": "wing|.tip"}
OLD_LIMBS = {"arm": OLD_ARM, "leg": OLD_LEG, "wing": OLD_WING}

HUMAN = BodyType(
    name="human",
    core=CORE,
    parts=CORE + both(*LIMB_PARTS) + FACE,
    limbs=LIMBS,
    limb_groups={g: tuple(g + s for s in SIDES) for g in ("arm", "leg")},
    collars=both("clavicle"),
    face=FACE,
    face_on="head",
    optional=("neck2", "toe.", "fingers.", "wing.", "tail.", "snout"),
    next=NEXT,
    joints=JOINTS,
    tops=("head",),
    tips=both("hand"),
    ends=(("head_end", "head"), ("hand_end.L", "hand.L"), ("hand_end.R", "hand.R")),
    widths={"shoulder": (both("upper_arm"), both("clavicle")), "shoulders": (both("upper_arm"),),
            "hips": (both("thigh"),)},
    torso=TRUNK,
    checks=CHECKS,
    old_names={"pelvis": "root", **{p: p for p in ("spine", "spine2", "chest", "jaw", "neck", "head")}},
    old_limb_names=OLD_LIMBS,
)
