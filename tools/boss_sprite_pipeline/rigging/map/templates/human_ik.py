"""Human, the old ik mode: hands and feet sent to a blend of limb-anchored and hip-anchored places.

Its values are the barb bake graded good on 2026-11-15 (barb/anim_test/retarget_ik2/run.json). Bind on the hips folds him with
bone_y (149.3 deg on barb_hit_heavy_01); the neck was always skipped in the old code."""
from __future__ import annotations

from ...body.types import HUMAN as KIND
from ..template import Ask, Template, Use, take

SETTINGS = (
    take("align", "reference_pose"),
    take("align", "bind_default"),
    take("align", "bind", default={"pelvis": False, "neck": False}),
    take("align", "bind_axis"),
    take("place", "follow", "root_loc"),
    take("place", "ik_body"),
    take("copy", "share", "clavicle_damp", doc="share of the source's collarbone rotation copied; 1 = all"),
    take("limit", "cap", "arm_cap", doc="highest the arm may point above horizontal; 90 = open"),
    take("hold", "angle", "jaw_closed", doc="degrees the jaw is held shut when the rig has one; 0 = rest"),
)

HUMAN_IK = Template("human_ik", KIND, SETTINGS, (
    Use("align", "align", values={k: Ask(k) for k in ("reference_pose", "bind_default", "bind", "bind_axis")}),
    Use("copy", "copy all", {"parts": "all"}, {"share": 1.0}),
    Use("copy", "copy collarbones", {"parts": "collars"}, {"share": Ask("clavicle_damp")}),
    Use("place", "place root", {"way": "root_height"}, {"follow": Ask("root_loc")}),
    Use("place", "place limb ends", {"way": "blend", "limbs": ("arm", "leg")}, {"ik_body": Ask("ik_body")}),
    Use("limit", "arm raise", {"way": "target", "limbs": ("arm",)}, {"cap": Ask("arm_cap")}),
    Use("limit", "arm raise, not placed", {"way": "bone", "limbs": ("arm",)}, {"cap": Ask("arm_cap")}),
    Use("solve", "solve", {"limbs": ("arm", "leg")}),
    Use("hold", "hold jaw", {"part": "jaw"}, {"angle": Ask("jaw_closed")}),
))
