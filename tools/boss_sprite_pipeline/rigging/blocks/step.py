"""The shape every step has: one change to a motion or a rig."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable


@dataclass(frozen=True)
class Step:
    """A module holds one as STEP. settings: [Setting], the page builds the form from them.

    Rig steps: run(ctx) -> {"glb": Path | None (None = the input's), "roles": {role: bone}}; kind "weights" | "bone_set"
    | "auto" (decided by comparing bone sets); lane "local" | "pod"; checks {check: [Check...]} on the numbers it returns.
    Map steps: run(pose, values, on) changes the working pose; on names the parts or groups it works on (template data)."""
    name: str
    doc: str
    run: Callable
    settings: tuple = ()
    kind: str = ""
    lane: str = "local"
    checks: dict = field(default_factory=dict)
    ways: dict = field(default_factory=dict)        # way -> the settings it reads; empty = every way reads all


class MissingParts(ValueError):
    pass


def need(step: str, have, names) -> None:
    """Refuse, naming them, when names a step works from are not in `have`."""
    missing = [n for n in dict.fromkeys(names) if n not in have]
    if missing:
        raise MissingParts(f"{step} needs parts {missing}")


def registry(modules) -> dict[str, Step]:
    return {m.STEP.name: m.STEP for m in modules}
