"""The working pose: what the map steps hand to each other. Steps read it and change it, and share nothing else.

Every array has one row per frame. A part's rotation is in the world; its place follows from its parent, except the
root's, which is set."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..blocks.vectors import frames, mat_to_quat
from ..body import measure
from ..body.body import Body
from ..body.motion import Motion


@dataclass
class Limb:
    """One limb: its parts from the trunk outward, and where it is being sent."""
    name: str
    parts: tuple
    lengths: tuple                      # of every part but the last
    scaled: dict = field(default_factory=dict)   # point -> where proportion sizes its end from that point; anchor chooses
    placed: np.ndarray | None = None    # where its end was placed; steps after placing never change it
    target: np.ndarray | None = None    # where its end is sent now
    eased: np.ndarray | None = None     # the target brought within reach; None = not eased
    pole: np.ndarray | None = None      # a point on the side it bends toward
    middle: np.ndarray | None = None    # its middle joint
    end_dir: np.ndarray | None = None   # direction its end part points
    push: np.ndarray | None = None      # how far the target was moved off the placed one
    swing: np.ndarray | None = None     # degrees the middle joint was turned about the limb's line

    @property
    def end(self) -> str:
        return self.parts[-1]

    @property
    def sent(self) -> np.ndarray:
        return self.target if self.eased is None else self.eased

    def place(self, target: np.ndarray, pole: np.ndarray) -> None:
        self.placed, self.target, self.pole = target, target.copy(), pole
        self.eased = self.middle = None
        self.push, self.swing = np.zeros_like(target), np.zeros(len(target))


@dataclass
class Pose:
    source: Motion                      # the clip on its own body (source.body.rest = its first frame)
    body: Body                          # the body it is mapped onto
    pairs: list                         # [(part, source joint, bone)], parents first
    lines: dict                         # part -> the paired part its line runs to
    source_rest: dict = field(default_factory=dict)     # source joint -> 4x4 at the file's own rest
    reference: dict = field(default_factory=dict)       # source joint -> 3x3 of an idle reference pose
    limbs: dict = field(default_factory=dict)
    start: dict = field(default_factory=dict)           # part -> 3x3 it starts from (align)
    source_start: dict = field(default_factory=dict)    # part -> inverse of its joint's start rotation (align)
    copied: dict = field(default_factory=dict)          # part -> rotations as copied, before any limb is bent
    rot: dict = field(default_factory=dict)             # part -> rotations now
    root_at: np.ndarray | None = None                   # the root's place
    held: dict = field(default_factory=dict)            # part -> quaternion it is kept at, on top of rest
    given: dict = field(default_factory=dict)           # another method's result (adopt): part -> world rotations; None -> root place

    def __post_init__(self):
        self.n = len(self.source.frames)
        self.root = self.body.kind.core[0]
        self.bone_of = {p: b for p, _, b in self.pairs}
        self.joint_of = {p: j for p, j, _ in self.pairs}
        self.part_of = {b: p for p, _, b in self.pairs}
        rest, parent = self.body.rest, self.body.parent
        self.rest_rel = {b: np.linalg.inv(rest[parent[b]]) @ rest[b] if parent.get(b) else None for b in rest}
        self.source_sizes = measure.sizes(self.source_joints(), self.body.kind)
        self.his_sizes = measure.sizes(self.his_joints(), self.body.kind)
        self._world = None
        for name, parts in self.body.kind.limbs.items():
            if all(p in self.bone_of for p in parts):
                self.limbs[name] = Limb(name, parts, self._lengths(parts))

    def _lengths(self, parts) -> tuple:
        """The first part to its neighbour's joint, every later one its bone's own length."""
        at = lambda p: self.body.rest[self.bone_of[p]][:3, 3]
        out = [float(np.linalg.norm(at(parts[0]) - at(parts[1])))]
        for p in parts[1:-1]:
            out.append(float(self.body.length[self.bone_of[p]]) * self.body.scale)
        return tuple(out)

    def source_joints(self) -> dict:
        """{part: the source's joint at its first frame}."""
        return {p: self.source.world[j][0, :3, 3] for p, j, _ in self.pairs}

    def his_joints(self) -> dict:
        """{part: his joint at rest}."""
        return {p: self.body.rest[b][:3, 3] for p, _, b in self.pairs}

    def group(self, name: str) -> list:
        """The paired limbs of a limb group."""
        return [self.limbs[x] for x in self.body.kind.limb_groups.get(name, ()) if x in self.limbs]

    def source_at(self, part: str) -> np.ndarray:
        return self.source.world[self.joint_of[part]][:, :3, 3]

    def source_rot(self, part: str) -> np.ndarray:
        return self.source.world[self.joint_of[part]][:, :3, :3]

    def source_end(self, end: str):
        """A source's own end point (beyond a part's joint) every frame, None when it has none."""
        j = self.source.body.ends.get(end)
        return self.source.world[j][:, :3, 3] if j in self.source.world else None

    def set_rot(self, part: str, rot: np.ndarray) -> None:
        self.rot[part] = rot
        self._world = None

    def set_root(self, at: np.ndarray) -> None:
        self.root_at = at
        self._world = None

    def world(self) -> dict:
        """{bone: (n, 4, 4)} of every bone, driven or not."""
        if self._world is None:
            self._world = {}
            for b in self.body.order:
                p = self.body.parent.get(b)
                m = self._world[p] @ self.rest_rel[b] if p else np.tile(self.body.rest[b], (self.n, 1, 1))
                part = self.part_of.get(b)
                if part in self.rot:
                    driven = np.tile(np.eye(4), (self.n, 1, 1))
                    driven[:, :3, :3] = self.rot[part]
                    driven[:, :3, 3] = self.root_at if part == self.root and self.root_at is not None else m[:, :3, 3]
                    m = driven
                self._world[b] = m
        return self._world

    def at(self, part: str) -> np.ndarray:
        """A part's joint on him, every frame."""
        return self.world()[self.bone_of[part]][:, :3, 3]

    def directions(self, up, across) -> tuple:
        """(the source's, his) trunk directions every frame: columns across, up, forward. up, across: (from, to) parts."""
        return tuple(frames(at(up[1]) - at(up[0]), at(across[0]) - at(across[1])) for at in (self.source_at, self.at))

    def has_tube(self, part: str) -> bool:
        return part in self.body.tubes and part in self.bone_of

    def tube(self, part: str):
        """(a, b, r) of a part's tube, carried by its bone; a, b per frame. None when it has none."""
        if not self.has_tube(part):
            return None
        t, b = self.body.tubes[part], self.bone_of[part]
        inv = np.linalg.inv(self.body.rest[b])
        m = self.world()[b]
        return tuple((m @ (inv @ np.array([*p, 1.0])))[:, :3] for p in (t.a, t.b)) + (t.r,)

    def motion(self) -> Motion:
        return Motion(self.body, self.source.frames, self.world(), self.source.dt)

    def keys(self) -> tuple:
        """(rot {bone: (n, 4) quaternions}, loc {root bone: (n, 3)}): pose values on top of rest, as Blender keys them."""
        world = self.world()
        inv = np.linalg.inv(self.body.frame)
        rot, loc = {}, {}
        for part, _, b in self.pairs:
            pose = inv @ world[b]
            p = self.body.parent.get(b)
            if p:
                basis = np.linalg.inv(self.rest_rel[b]) @ np.linalg.inv(inv @ world[p]) @ pose
            else:
                basis = np.linalg.inv(inv @ self.body.rest[b]) @ pose
            out = []
            for m in basis:
                q = mat_to_quat(m[:3, :3])
                if out and float(np.dot(out[-1], q)) < 0:
                    q = -q
                out.append(q)
            rot[b] = np.array(out)
            if part == self.root:
                loc[b] = basis[:, :3, 3].copy()
        return rot, loc
