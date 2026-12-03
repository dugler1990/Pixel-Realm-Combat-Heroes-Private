"""Human through Kinematic Refinement (sources/kinref; bake/kinref.py runs the model and hands its result to bake/one.py
--from): the pose is kinref's, keyed as it made it. Kinref keeps knee and foot as the source's (the `human` template
bends kicks, 2026-12-03, PROCESS_move_library.md). align only sets the start later steps measure from.

PATCH, "kick tweak": kinref takes a little off a kick's thigh lift and back lean (2026-12-03: lift 13-16 deg vs the
stick's 15-18, lean 40-48 vs 44-52). It turns the hips, trunk and thighs part of the way toward the source's, each
carrying the parts below it, so knee and foot stay as kinref made them. Switch it off with "kick tweak" in the
character's (or bake/one.py's) off; remove it here alone when kinref no longer needs it."""
from __future__ import annotations

from ...body.types import HUMAN as KIND
from ..template import Ask, Template, Use, take

SETTINGS = (
    take("align", "reference_pose"),
    take("align", "bind_default"),
    take("align", "bind"),
    take("align", "bind_axis", default="joint"),
    take("copy", "share", "kick_tweak_share", default=0.5, doc="kick tweak (patch): share of the way the hips, trunk and "
         "thighs turn from kinref's toward the source's; 0 = kinref's"),
)
TWEAKED = ("pelvis", "spine", "spine2", "chest", "thigh.L", "thigh.R")

HUMAN_KINREF = Template("human_kinref", KIND, SETTINGS, (
    Use("align", "align", values={k: Ask(k) for k in ("reference_pose", "bind_default", "bind", "bind_axis")}),
    Use("adopt", "adopt kinref"),
    Use("copy", "kick tweak", {"way": "toward", "parts": TWEAKED}, {"share": Ask("kick_tweak_share")}),     # PATCH
))
