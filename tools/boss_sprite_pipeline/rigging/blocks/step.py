"""The shape every step has: one change to a motion or a rig."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable


@dataclass(frozen=True)
class Step:
    """A module holds one as STEP. settings: [Setting], the page builds the form from them.

    Rig steps: run(ctx) -> {"glb": Path | None (None = the input's), "roles": {role: bone}}; kind "weights" | "bone_set"
    | "auto" (decided by comparing bone sets); lane "local" | "pod"; checks {check: [Rule...]} on the numbers it returns.
    Map steps: run(pose, settings) changes the working pose."""
    name: str
    doc: str
    run: Callable
    settings: tuple = ()
    kind: str = ""
    lane: str = "local"
    checks: dict = field(default_factory=dict)


def registry(modules) -> dict[str, Step]:
    return {m.STEP.name: m.STEP for m in modules}
