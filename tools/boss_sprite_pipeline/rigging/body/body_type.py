"""A body type: its parts, limbs, groups, and what is joined. Everything that names parts is data in body/types/."""
from __future__ import annotations

from dataclasses import dataclass, field

from .part import Joint

SIDES = (".L", ".R")
RENAMED = {"root": "pelvis"}        # parts renamed since files were written (2026-11-28); those files keep the old names


def current_names(by_part: dict | None) -> dict:
    """A {part: ...} read from a file, in today's part names."""
    return {RENAMED.get(p, p): v for p, v in (by_part or {}).items()}


def both(*names) -> tuple:
    """Each name on the left and on the right."""
    return tuple(n + s for n in names for s in SIDES)


def side_of(part: str) -> str:
    return part[-2:] if part[-2:] in SIDES else ""


def base(part: str) -> str:
    """The part without its side."""
    return part[:-2] if side_of(part) else part


@dataclass(frozen=True)
class BodyType:
    name: str
    core: tuple                         # the trunk, root outward
    parts: tuple                        # every part a rig should have
    limbs: dict                         # limb -> its parts, from the trunk outward
    limb_groups: dict                   # "arm" -> its limbs
    collars: tuple = ()                 # parts between the trunk and a limb, posed with the trunk
    face: tuple = ()                    # parts a rig may lack
    face_on: str = ""                   # the part they hang from
    optional: tuple = ()                # name starts of parts recorded when present, never required
    next: dict = field(default_factory=dict)     # part -> the children its line may run to, first match wins
    joints: dict = field(default_factory=dict)   # joint name -> Joint (names without side)
    tops: tuple = ()                    # tube runs to the top of the part's own skin
    tips: tuple = ()                    # tube runs to the far end of the part's own skin (fingers)
    ends: tuple = ()                    # (end point, part) beyond a part's joint: head_end...
    widths: dict = field(default_factory=dict)   # width -> pairs of parts, first found wins
    torso: tuple = ()                   # the trunk's line: from, to
    checks: dict = field(default_factory=dict)   # check -> the parts it looks at
    old_names: dict = field(default_factory=dict)      # part -> key in the old roles files
    old_limb_names: dict = field(default_factory=dict)  # "arm" -> {old key: part}

    @property
    def required(self) -> list:
        return [p for p in self.parts if p not in self.face]

    @property
    def own_below(self) -> tuple:
        """Parts that own the bones hanging below them (fingers, jaw)."""
        return self.tips + self.tops

    def is_optional(self, part: str) -> bool:
        return part.startswith(self.optional)

    def joint_of(self, part: str):
        return next((j for j in self.joints.values() if j.at == base(part)), None)

    def next_parts(self, part: str) -> list:
        """The children a part's line may run to (the chest has a neck and two collarbones)."""
        s = side_of(part)
        return [n if n in self.core else n + s for n in self.next.get(base(part), ())]

    def joined(self) -> frozenset:
        """Unordered pairs of parts that meet at a joint (what is joined). Built from next, limbs, ends."""
        pairs: set = set()

        def link(a: str, b: str):
            if a and b and a != b:
                pairs.add(frozenset((a, b)))

        def expand(name: str) -> list:
            if name in self.core or side_of(name) or name in self.face:
                return [name]
            return [name + s for s in SIDES]

        for p, kids in self.next.items():
            for k in kids:
                for a in expand(p):
                    for b in expand(k):
                        link(a, b)
        for parts in self.limbs.values():
            for a, b in zip(parts, parts[1:]):
                link(a, b)
        for end, part in self.ends:
            link(part, end)
        return frozenset(pairs)

    def from_old(self, old: dict) -> dict[str, str]:
        """An old roles file (anun_roles.py style) -> {part: bone}. Its arm and leg keys are off by one; that is
        translated here and nowhere else."""
        out: dict[str, str] = {}

        def put(part, bone):
            if isinstance(bone, str) and bone:
                out[part] = bone

        for part, key in self.old_names.items():
            put(part, old.get(key))
        for side, suffix in (("_l", ".L"), ("_r", ".R")):
            for limb, keys in self.old_limb_names.items():
                got = old.get(limb + side)
                if not isinstance(got, dict):
                    continue
                for key, part in keys.items():
                    a, dot, b = part.partition("*")
                    if dot:                                  # a list: part.L.1, part.L.2...
                        for i, bone in enumerate(got.get(key) or [], 1):
                            put(f"{a}{suffix}.{i}", bone)
                    else:
                        a, dot, b = part.partition("|")      # part.L or part.L.tip
                        put(a + suffix + b, got.get(key))
        for i, bone in enumerate(old.get("tail") or [], 1):
            put(f"tail.{i}", bone)
        return out

    def to_old(self, parts: dict) -> dict:
        """{part: bone} -> the old roles file's shape (arm_l, leg_l...), which the outfit tools read."""
        out = {key: parts[part] for part, key in self.old_names.items() if part in parts}
        for side, suffix in (("_l", ".L"), ("_r", ".R")):
            for limb in self.limb_groups:
                got = {key: parts[part + suffix] for key, part in self.old_limb_names[limb].items() if part + suffix in parts}
                if got:
                    out[limb + side] = got
        return out
