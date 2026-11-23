"""A body's parts over every frame."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .body import Body


@dataclass
class Motion:
    body: Body
    frames: list                        # frame numbers
    world: dict                         # bone -> (frames, 4, 4), world
    dt: float | None = None             # seconds a frame; None when the clip does not say

    @classmethod
    def from_clip(cls, clip: dict, body: Body) -> "Motion":
        """clip: {"frames", "world": {frame: {bone: 4x4}}, "frame_time"} (blender/read_write, or a fixture)."""
        frames = list(clip["frames"])
        first = clip["world"][frames[0]]
        world = {b: np.stack([clip["world"][f][b] for f in frames]) for b in first}
        dt = clip.get("frame_time")
        return cls(body, frames, world, float(dt) if dt else None)

    def of(self, part: str) -> np.ndarray:
        """A part's matrix every frame."""
        return self.world[self.body.bones[part]]

    def at(self, part: str) -> np.ndarray:
        """A part's joint every frame, (frames, 3)."""
        return self.of(part)[:, :3, 3]

    def has(self, part: str) -> bool:
        return self.body.bones.get(part) in self.world

    def joints(self, parts) -> dict:
        return {p: self.at(p) for p in parts if self.has(p)}
