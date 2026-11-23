"""Human: two arms, two legs, a neck."""
from __future__ import annotations

from ..body_type import SIDES, BodyType, both
from ..part import Joint

CORE = ("root", "spine", "spine2", "chest", "neck", "head")
LIMB_PARTS = ("clavicle", "upper_arm", "forearm", "hand", "thigh", "shin", "ankle", "foot")
FACE = ("jaw", "eye.L", "eye.R")

LIMBS = {f"arm{s}": (f"upper_arm{s}", f"forearm{s}", f"hand{s}") for s in SIDES}
LIMBS.update({f"leg{s}": (f"thigh{s}", f"shin{s}", f"ankle{s}") for s in SIDES})

NEXT = {"root": ("spine",), "spine": ("spine2", "chest"), "spine2": ("chest",), "chest": ("neck", "head"), "neck": ("head",),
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
INSIDE_BODY = ("root", "spine", "spine2", "chest", "neck", "head")
INSIDE_ARM = {"upper_arm": ("head",), "forearm": INSIDE_BODY, "hand": INSIDE_BODY}
TORSO = ("root", "spine", "spine2", "chest", "neck")
TRUNK, TOP = ("root", "neck"), ("head", "head_end")
# skin: part -> (its parts, whether the bones below count)
SKIN = {"hand.L": (("hand.L",), True), "forearm.L": (("forearm.L",), False), "hand.R": (("hand.R",), True),
        "forearm.R": (("forearm.R",), False), "head": (("head",), True), "torso": (TORSO, False)}
SKIN_TESTS = [("hands", ("hand.L",), ("hand.R",)), ("arms", ("hand.L", "forearm.L"), ("hand.R", "forearm.R"))] + [
    (f"{p}{s} / {what}", (p + s,), (what,)) for s in SIDES for p in ("hand", "forearm") for what in ("head", "torso")]
CHECKS = {
    "gap": {"lines": PARTS, "top": TOP, "trunk": TRUNK, "point": "head", "line": "torso", "each_other": ARMS,
            "each_other_name": "arms"},
    "mirror": {"trunk": TRUNK, "across": both("upper_arm"), "ends": both("hand")},
    "slide": {"limbs": "leg"},
    "crossing": {"tubes": INSIDE_ARM, "each_other": ARMS, "each_other_name": "arms", "skin": SKIN, "skin_tests": SKIN_TESTS,
                 "own": {"lines": {k: PARTS[k] for k in ("upper_arm", "forearm", "hand")}, "size": TOP,
                         "against": {"head": (TOP, "own_top"), "torso": (TRUNK, "own_trunk")}}},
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
    widths={"shoulder": (both("upper_arm"), both("clavicle")), "arms": (both("upper_arm"),)},
    torso=TRUNK,
    checks=CHECKS,
    old_names={p: p for p in ("root", "spine", "spine2", "chest", "jaw", "neck", "head")},
    old_limb_names=OLD_LIMBS,
)
