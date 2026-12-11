"""A character's skeleton: parents and rest pose of the skinning bones (docs/ARCHITECTURE_mesh_pose.md R1, R2).

Graphics/Meshes/<body>/skeleton.json, written by tools/boss_sprite_pipeline/export_skeleton.py. Numpy only.

A pack's skin matrix moves a rest-shape point to its posed place: skin = posed x bind^-1, where bind is the bone
at rest and posed the bone now, both in model space. A bone relative to its parent ("local") is
parent's posed^-1 x own posed; the root's local is its posed matrix. Blending, grips and IK work on locals
(blending the finished skin matrices opens the joints: docs/PROCESS_mesh_pose.md).
"""
import json
import os

import numpy as np

FILE = "skeleton.json"
VERSION = 1
IDENTITY = "__identity__"          # a pack's last bone slot: skin matrix always the identity


def _quats(rot):
    """Unit quaternions [n, 4] (w, x, y, z) of rotation matrices [n, 3, 3]."""
    rot = np.asarray(rot, dtype=np.float64)
    m00, m11, m22 = rot[:, 0, 0], rot[:, 1, 1], rot[:, 2, 2]
    # four ways to read the quaternion off the matrix; per row the one with the largest divisor is used
    w = np.stack([1.0 + m00 + m11 + m22, rot[:, 2, 1] - rot[:, 1, 2], rot[:, 0, 2] - rot[:, 2, 0],
                  rot[:, 1, 0] - rot[:, 0, 1]], axis=1)
    x = np.stack([rot[:, 2, 1] - rot[:, 1, 2], 1.0 + m00 - m11 - m22, rot[:, 0, 1] + rot[:, 1, 0],
                  rot[:, 0, 2] + rot[:, 2, 0]], axis=1)
    y = np.stack([rot[:, 0, 2] - rot[:, 2, 0], rot[:, 0, 1] + rot[:, 1, 0], 1.0 - m00 + m11 - m22,
                  rot[:, 1, 2] + rot[:, 2, 1]], axis=1)
    z = np.stack([rot[:, 1, 0] - rot[:, 0, 1], rot[:, 0, 2] + rot[:, 2, 0], rot[:, 1, 2] + rot[:, 2, 1],
                  1.0 - m00 - m11 + m22], axis=1)
    rows = np.arange(len(rot))
    q = np.stack([w, x, y, z], axis=1)[rows, np.argmax(np.stack([w[:, 0], x[:, 1], y[:, 2], z[:, 3]], axis=1), axis=1)]
    return q / np.linalg.norm(q, axis=1, keepdims=True)


def _rotations(q):
    """Rotation matrices [n, 3, 3] of quaternions [n, 4] (w, x, y, z; any length)."""
    q = q / np.linalg.norm(q, axis=1, keepdims=True)
    w, x, y, z = q.T
    rot = np.empty((len(q), 3, 3))
    rot[:, 0, 0], rot[:, 0, 1], rot[:, 0, 2] = 1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)
    rot[:, 1, 0], rot[:, 1, 1], rot[:, 1, 2] = 2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)
    rot[:, 2, 0], rot[:, 2, 1], rot[:, 2, 2] = 2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)
    return rot


def blend_local(a, b, weight):
    """A pose between two poses given relative to the parent ([bones, 4, 4], Skeleton.to_local): `weight` 0 is
    `a`, 1 is `b`. Each bone's rotation goes the short way between the two (the quaternions' weighted mean,
    normalised); positions go straight (the root's; every other bone's is its rest place in both). Joints stay
    closed: the result is again one rotation per bone under its parent (docs/ARCHITECTURE_mesh_pose.md R4 step 2)."""
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    w = float(weight)
    qa, qb = _quats(a[:, :3, :3]), _quats(b[:, :3, :3])
    qb = np.where((qa * qb).sum(axis=1, keepdims=True) < 0.0, -qb, qb)
    out = b.copy()
    out[:, :3, :3] = _rotations((1.0 - w) * qa + w * qb)
    out[:, :3, 3] = (1.0 - w) * a[:, :3, 3] + w * b[:, :3, 3]
    return out


class Skeleton:
    def __init__(self, data, source="skeleton"):
        if int(data.get("version", -1)) != VERSION:
            raise ValueError(f"{source}: version {data.get('version')!r}, expected {VERSION}")
        bones = data["bones"]
        self.stamp = str(data["stamp"])
        self.names = [str(b["name"]) for b in bones]
        self.parent = np.array([int(b["parent"]) for b in bones], dtype=np.int64)
        self.count = len(bones)
        world = np.array(data["armature_world"], dtype=np.float64)
        rest = np.array([b["rest"] for b in bones], dtype=np.float64)
        self.bind = world @ rest @ np.linalg.inv(world)           # each bone at rest, model space
        self.bind_inv = np.linalg.inv(self.bind)
        self.root = int(data["root"])                               # the roles file's root bone
        self.origin = np.array(data["origin"], dtype=np.float64)
        self.height = float(data["height"])
        self.order = self._parents_first()
        self.rest_local = self._relative(self.bind)

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as fh:
            return cls(json.load(fh), source=path)

    @classmethod
    def beside(cls, pack_root):
        """The skeleton file in a pack's folder, or None when it has none."""
        path = os.path.join(pack_root, FILE)
        return cls.load(path) if os.path.isfile(path) else None

    def _parents_first(self):
        order, placed = [], set()
        while len(order) < self.count:
            before = len(order)
            for b in range(self.count):
                if b not in placed and (self.parent[b] < 0 or int(self.parent[b]) in placed):
                    order.append(b)
                    placed.add(b)
            if len(order) == before:
                raise ValueError("skeleton parents form a loop")
        return order

    def _relative(self, posed):
        local = np.empty_like(posed)
        for b in range(self.count):
            p = self.parent[b]
            local[..., b, :, :] = posed[..., b, :, :] if p < 0 else np.linalg.inv(posed[..., p, :, :]) @ posed[..., b, :, :]
        return local

    def matches(self, bone_names):
        """True when a pack's bone slots are this skeleton's bones in order (an identity slot may follow)."""
        names = [str(n) for n in bone_names]
        return names in (self.names, self.names + [IDENTITY])

    def to_local(self, skin_mats):
        """Each bone relative to its parent, [..., bones, 4, 4] float64, from skin matrices [..., slots, 4, 4]
        (slots past the skeleton's bones, the identity slot, are left out)."""
        skin = np.asarray(skin_mats, dtype=np.float64)[..., :self.count, :, :]
        return self._relative(skin @ self.bind)

    def from_local(self, local):
        """Skin matrices [..., bones, 4, 4] float64 from each bone relative to its parent."""
        local = np.asarray(local, dtype=np.float64)
        posed = np.empty_like(local)
        for b in self.order:
            p = self.parent[b]
            posed[..., b, :, :] = local[..., b, :, :] if p < 0 else posed[..., p, :, :] @ local[..., b, :, :]
        return posed @ self.bind_inv
