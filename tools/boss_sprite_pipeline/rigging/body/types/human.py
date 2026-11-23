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
    torso=("root", "neck"),
    old_names={p: p for p in ("root", "spine", "spine2", "chest", "jaw", "neck", "head")},
    old_limb_names=OLD_LIMBS,
)
