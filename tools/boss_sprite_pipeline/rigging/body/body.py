"""A body: a body type with its own sizes. A character is one; the source of a clip is one too."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .body_type import BodyType, current_names
from .label import from_skin
from .measure import sizes, thickness
from .part import Part, Tube


@dataclass
class Body:
    kind: BodyType
    bones: dict                         # part -> bone
    rest: dict                          # bone -> 4x4, world, at rest
    parent: dict                        # bone -> bone | None
    order: list                         # bones, parents first
    length: dict = field(default_factory=dict)   # bone -> its length, in the rig's own units
    frame: np.ndarray = field(default_factory=lambda: np.eye(4))     # the rig's own space -> world
    height: float = 0.0                 # of its mesh
    tubes: dict = field(default_factory=dict)    # part -> Tube
    tops: dict = field(default_factory=dict)     # part -> top of its own skin, world, at rest
    ends: dict = field(default_factory=dict)     # end point -> bone (a source's own end joints)

    @property
    def scale(self) -> float:
        return float(np.linalg.norm(self.frame[:3, 0]))

    @property
    def parts(self) -> dict:
        return {p: Part(p, b, self.length.get(b, 0.0) * self.scale, self.tubes.get(p), self.kind.joint_of(p))
                for p, b in self.bones.items() if b in self.rest}

    def joints(self, parts=None) -> dict:
        """{part: its joint at rest}."""
        return {p: self.rest[self.bones[p]][:3, 3] for p in (parts or self.bones) if self.bones[p] in self.rest}

    def sizes(self) -> dict:
        return sizes(self.joints(), self.kind)

    @classmethod
    def from_rig(cls, rig: dict, bones: dict, kind: BodyType, measured: dict | None = None) -> "Body":
        """rig: blender/read_write's rig. measured: a rig version's body.json. Part names written before a rename are read
        as today's."""
        frame = np.asarray(rig["tw"], float)
        m = measured or {}
        return cls(kind, current_names(bones), {b: frame @ np.asarray(x, float) for b, x in rig["rest_arm"].items()},
                   dict(rig["parent"]), list(rig["order"]), dict(rig["length"]), frame, float(rig["height"]),
                   tubes_from_json(current_names(m.get("tubes"))), current_names(m.get("tops")))

    @classmethod
    def from_source(cls, clip: dict, joints: dict, kind: BodyType, ends: dict | None = None) -> "Body":
        """clip: blender/read_write's clip; joints: {joint: part}. Rest = the clip's first frame, where it is measured."""
        first = clip["world"][clip["frames"][0]]
        bones = {}
        for j, p in joints.items():
            if j in first:
                bones.setdefault(p, j)
        return cls(kind, bones, dict(first), dict(clip["parent"]), list(first), height=float(clip["height_f0"]),
                   ends={k: j for k, j in (ends or {}).items() if j in first})


def tubes_from_json(d: dict | None) -> dict:
    return {p: Tube(tuple(t["a"]), tuple(t["b"]), float(t["r"]), int(t.get("n", 0))) for p, t in (d or {}).items()}


def measure_skin(co, owner, lines: dict, parent: dict, order: list, bones: dict, kind: BodyType) -> dict:
    """A rig version's body.json: its tubes, and the tops of the parts that have one. co, owner: the skin at rest and
    the bone each bit follows most (blender/skin); lines: {bone: (head, tail)} world, at rest."""
    tops = {p: from_skin.top(co, owner, bones[p]) for p in kind.tops if p in bones}
    tops = {p: t for p, t in tops.items() if t is not None}
    here = {p: b for p, b in bones.items() if b in lines}
    pts = from_skin.points(co, owner, from_skin.kids_of(parent, order), here, kind)
    found = thickness.tubes(pts, {p: lines[b] for p, b in here.items()}, kind, tops)
    return {"label": from_skin.LABEL, "kind": kind.name, "tops": tops,
            "tubes": {p: {"a": list(t.a), "b": list(t.b), "r": t.r, "n": t.n} for p, t in found.items()}}
