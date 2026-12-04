"""A character's bone roles: which bones are his limbs and hands (docs/ARCHITECTURE_mesh_pose.md R3).

Graphics/Meshes/<body>/roles.json, written by tools/boss_sprite_pipeline/export_roles.py. Game code names a limb
("arm_r"), never a bone number. The file names each limb's first bone (upper arm, thigh); the limb is that bone
and every bone under it in the skeleton, so a rig with other finger bones needs no other file.
"""
import json
import os

FILE = "roles.json"
VERSION = 1
LIMBS = ("arm_r", "arm_l", "leg_r", "leg_l")


class Roles:
    def __init__(self, data, skeleton, source="roles"):
        if int(data.get("version", -1)) != VERSION:
            raise ValueError(f"{source}: version {data.get('version')!r}, expected {VERSION}")
        if str(data.get("stamp")) != skeleton.stamp:
            raise ValueError(f"{source}: made for skeleton {data.get('stamp')!r}, this one is {skeleton.stamp!r}; "
                             f"re-run tools/boss_sprite_pipeline/export_roles.py")
        index = {name: i for i, name in enumerate(skeleton.names)}

        def bone(name):
            if name not in index:
                raise ValueError(f"{source}: {name!r} is not a bone of the skeleton")
            return index[name]

        self.root = bone(data["root"])
        self.first = {limb: bone(name) for limb, name in data["limbs"].items()}      # limb -> its first bone
        self.hands = {limb: bone(name) for limb, name in data["hands"].items()}      # arm -> its hand bone
        self._bones, self._limb = {}, {}
        for limb, first in self.first.items():
            inside = [b for b in skeleton.order if self._under(skeleton, b, first)]   # parents first
            self._bones[limb] = tuple(inside)
            for b in inside:
                if b in self._limb:
                    raise ValueError(f"{source}: bone {skeleton.names[b]} is in {self._limb[b]} and {limb}")
                self._limb[b] = limb
        self._hand_limb = {skeleton.names[b]: limb for limb, b in self.hands.items()}

    @staticmethod
    def _under(skeleton, bone, top):
        while bone >= 0 and bone != top:
            bone = int(skeleton.parent[bone])
        return bone == top

    @classmethod
    def beside(cls, pack_root, skeleton):
        """The roles file in a pack's folder, or None when it has none (or the pack has no skeleton)."""
        path = os.path.join(pack_root, FILE)
        if skeleton is None or not os.path.isfile(path):
            return None
        with open(path, encoding="utf-8") as fh:
            return cls(json.load(fh), skeleton, source=path)

    def limb_bones(self, limb):
        """The limb's bones (indices into the skeleton), its first bone first, parents before children."""
        return self._bones[limb]

    def limb_of(self, bone):
        """The limb a bone (index) belongs to, or None (torso, head, collarbones)."""
        return self._limb.get(int(bone))

    def hand_limb(self, hand_bone_name):
        """The arm whose hand is the bone named (as a grip.json names it), or None."""
        return self._hand_limb.get(str(hand_bone_name))
