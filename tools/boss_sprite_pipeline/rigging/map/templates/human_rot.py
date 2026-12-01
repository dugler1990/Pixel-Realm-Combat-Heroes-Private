"""Human, the old rot mode: rotation copy only."""
from __future__ import annotations

from ...body.types import HUMAN as KIND
from ..template import Ask, Template, Use, take

SETTINGS = (
    take("align", "reference_pose"),
    take("align", "bind_default"),
    take("align", "bind", default={"pelvis": False, "neck": False}),
    take("align", "bind_axis"),
    take("place", "follow", "root_loc"),
    take("copy", "share", "clavicle_damp", doc="share of the source's collarbone rotation copied; 1 = all"),
    take("limit", "cap", "arm_cap", doc="highest the arm may point above horizontal; 90 = open"),
    take("hold", "angle", "jaw_closed", doc="degrees the jaw is held shut when the rig has one; 0 = rest"),
)

USES = (
    Use("align", "align", values={k: Ask(k) for k in ("reference_pose", "bind_default", "bind", "bind_axis")}),
    Use("copy", "copy all", {"parts": "all"}, {"share": 1.0}),
    Use("copy", "copy collarbones", {"parts": "collars"}, {"share": Ask("clavicle_damp")}),
    Use("place", "place root", {"way": "root_height"}, {"follow": Ask("root_loc")}),
    Use("limit", "arm raise", {"way": "bone", "limbs": ("arm",)}, {"cap": Ask("arm_cap")}),
    Use("hold", "hold jaw", {"part": "jaw"}, {"angle": Ask("jaw_closed")}),
)

HUMAN_ROT = Template("human_rot", KIND, SETTINGS, USES)
