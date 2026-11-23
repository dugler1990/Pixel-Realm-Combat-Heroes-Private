"""One body part of one body: its bone, length, tube, joint limit."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Tube:
    """A rounded tube around a part at rest, in world metres: from a to b, radius r, from n points of skin."""
    a: tuple
    b: tuple
    r: float
    n: int = 0

    @property
    def length(self) -> float:
        return sum((y - x) ** 2 for x, y in zip(self.a, self.b)) ** 0.5


@dataclass(frozen=True)
class Joint:
    """Where a limb bends: the part before, at and after the joint, and the furthest it bends (degrees; 0 = straight)."""
    into: str
    at: str
    out: str
    limit: float


@dataclass(frozen=True)
class Part:
    name: str
    bone: str
    length: float
    tube: Tube | None = None
    joint: Joint | None = None
