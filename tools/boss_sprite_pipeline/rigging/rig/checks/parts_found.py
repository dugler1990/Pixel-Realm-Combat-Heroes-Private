"""Does every required part have a bone."""
from __future__ import annotations

from ...blocks.check import Check
from ...body.body_type import BodyType

LIMITS = {"missing": Check("missing", "==", 0, True)}
BLOCKS = True


def measure(bones: dict, kind: BodyType) -> dict:
    """bones: {part: bone}."""
    missing = [p for p in kind.required if p not in bones]
    return {"missing": len(missing), "parts": sorted(bones), "missing_parts": missing}
