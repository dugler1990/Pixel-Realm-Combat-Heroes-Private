"""Human: the root, hands and feet sized to his body and hung where they go, arms kept out of his own body and each other.

Graded better than human_ik on icewiz (2026-11-23), good on barb; sized by proportion and anchor since 2026-11-28
(PLAN_place_proportions.md), not graded yet. Switch the keep_out block off to map without tubes; switch "place root" off to
pin the root (rotation only). Root and feet share one sizing (LEG), so a planted foot neither slides nor falls behind."""
from __future__ import annotations

from ...body.body_type import both
from ...body.types import HUMAN as KIND
from ..template import Ask, Block, Template, Use, take

CHEST = {"up": ("chest", "neck"), "across": both("upper_arm")}
HIPS = {"up": ("pelvis", "spine"), "across": both("thigh")}
HANDS = {"hand.L": "hand_end.L", "hand.R": "hand_end.R"}
BACK, FORWARD = (0.0, 0.0, -1.0), (0.0, 0.0, 1.0)          # trunk directions: across, up, forward
LEG = {"base": "leg", "corrections": ({"axis": "across", "size": "hips", "per": "leg"},), "lift": "leg"}
ARM = {"base": "arm", "corrections": ({"axis": "across", "size": "shoulders", "per": "arm"},)}
NEAR_FAR = ("between", "limb")                              # proportion's points, as anchor reads them: near, far
REACH = {"soft": Ask("reach_soft")}
HAND = {"share": Ask("hand_rotation")}

SETTINGS = (
    take("align", "reference_pose"),
    take("align", "bind_default"),
    take("align", "bind"),
    take("align", "bind_axis", default="joint"),
    take("copy", "share", "clavicle_damp", doc="share of the source's collarbone rotation copied; 1 = all"),
    take("limit", "cap", "arm_cap", doc="highest the arm may point above horizontal; 90 = open"),
    take("hold", "angle", "jaw_closed", doc="degrees the jaw is held shut when the rig has one; 0 = rest"),
    take("anchor", "near", "anchor_near"),
    take("anchor", "far", "anchor_far"),
    take("anchor", "straight", "elbow_straight"),
    take("limit", "soft", "reach_soft"),
    take("orient", "share", "hand_rotation"),
    take("push", "margin", "keep_out_margin"),
    take("smooth", "seconds", "keep_out_smooth"),
)

HUMAN = Template("human", KIND, SETTINGS, (
    Use("align", "align", values={k: Ask(k) for k in ("reference_pose", "bind_default", "bind", "bind_axis")}),
    Use("copy", "copy all", {"parts": "all"}, {"share": 1.0}),
    Use("copy", "copy collarbones", {"parts": "collars"}, {"share": Ask("clavicle_damp")}),
    Use("proportion", "place root", {**HIPS, **LEG}),
    Use("proportion", "place hands proportion", {"limbs": "arm", **CHEST, **ARM, "from": NEAR_FAR}),
    Use("anchor", "place hands anchor", {"limbs": "arm", **CHEST, "from": NEAR_FAR, "trunk": ("pelvis", "neck"),
                                         "top": ("head", "head_end"), "ends": HANDS, "bend": BACK},
        {"near": Ask("anchor_near"), "far": Ask("anchor_far"), "straight": Ask("elbow_straight")}),
    Use("proportion", "place feet proportion", {"limbs": "leg", **HIPS, **LEG, "from": ("start",)}),
    Use("anchor", "place feet anchor", {"limbs": "leg", **HIPS, "from": ("start",), "bend": FORWARD},
        {"straight": Ask("elbow_straight")}),
    Block("keep_out", (
        Block("repeat", (
            Use("push", "push", {"limbs": "arm", "trunk": "core", **CHEST, "ends": HANDS}, {"margin": Ask("keep_out_margin")}),
            Use("limit", "reach in repeat", {"way": "reach", "limbs": ("arm",)}, REACH),
            Use("solve", "solve in repeat", {"limbs": ("arm",)}),
            Use("swivel", "swivel", {"way": "clear", "limbs": "arm", "trunk": "core", "first_clear": ("head",)}),
            Use("orient", "orient in repeat", {"limbs": ("arm",)}, HAND),
        ), times=3),
        Use("smooth", "smooth", {"limbs": ("arm",)}, {"seconds": Ask("keep_out_smooth")}),
        Use("limit", "reach after smooth", {"way": "reach", "limbs": ("arm",)}, REACH),
        Use("solve", "solve after smooth", {"limbs": ("arm",)}),
        Use("swivel", "swivel again", {"way": "again", "limbs": "arm"}),
    ), tubes_of=both("hand"), trunk="core", limbs="arm"),
    Use("limit", "arm raise", {"way": "target", "limbs": ("arm",)}, {"cap": Ask("arm_cap")}),
    Use("limit", "arm raise, not placed", {"way": "bone", "limbs": ("arm",)}, {"cap": Ask("arm_cap")}),
    Use("limit", "reach", {"way": "reach", "limbs": ("arm", "leg")}, REACH),
    Use("solve", "solve", {"limbs": ("arm", "leg")}),
    Use("orient", "orient hands", {"limbs": ("arm",)}, HAND),
    Use("hold", "hold jaw", {"part": "jaw"}, {"angle": Ask("jaw_closed")}),
))
