"""Which bone is which part, by walking a UniRig skeleton's own shape. Never hand-map UniRig bones: counts and
numbering differ per model (28/40/28/46 on the anunaki). A per-part override patches the result.

  root        the parentless bone
  legs        root's two children that descend
  torso       root's other child, followed up until a bone with three children: that fork is the chest, because the
              neck and both collarbones hang off it
  neck, head  the fork's child nearest the midline, then its child
  arms        the fork's other two children, outward; +X is the character's left (he faces -Y)
"""
from __future__ import annotations

from ....blocks.settings import Setting, defaults
from ....blocks.step import Step
from ....body.types import HUMAN
from ...checks import parts_found

SETTINGS = [
    Setting("overrides", "roles_map", "part -> bone name, applied after the walk", default={}, required=False),
    Setting("leg_below", "float", "a child of the root this far above it, or lower, is a leg", default=0.02, min=0.0, max=1.0, unit="m"),
    Setting("least_weight", "float", "least skin weight that counts toward a bone's mass", default=0.01, min=0.0, max=1.0),
    Setting("limb_bones", "int", "most bones followed down a limb", default=5, min=1, max=20),
    Setting("neck_bones", "int", "most bones followed up the neck", default=3, min=1, max=20),
]
FORK = len(("neck",) + HUMAN.collars)        # the chest's children


class UnexpectedSkeleton(ValueError):
    pass


def find(shape: dict, settings: dict | None = None) -> dict:
    """shape: {"bones": [{"name", "parent", "head"}] in the rig's order, "mass": {bone: skin weight}} (blender). {part: bone}."""
    s = settings or defaults(SETTINGS)
    bones = {b["name"]: b for b in shape["bones"]}
    kids = {n: [b["name"] for b in shape["bones"] if b["parent"] == n] for n in bones}
    mass = shape["mass"]
    head = lambda n: bones[n]["head"]

    def chain(n, limit):
        """Single-file descendants, always the heaviest child."""
        out = [n]
        while kids[n] and len(out) < limit:
            n = max(kids[n], key=lambda c: mass.get(c, 0.0))
            out.append(n)
        return out

    root = next(n for n, b in bones.items() if b["parent"] is None)
    legs = sorted([c for c in kids[root] if head(c)[2] < head(root)[2] + s["leg_below"]], key=lambda c: -head(c)[0])
    torso = [c for c in kids[root] if c not in legs]
    if len(legs) != 2 or len(torso) != 1:
        raise UnexpectedSkeleton(f"root fan: {len(legs)} legs, {len(torso)} torso, children {kids[root]}")
    spine = [torso[0]]
    while kids[spine[-1]] and len(kids[spine[-1]]) < FORK:
        spine.append(max(kids[spine[-1]], key=lambda c: head(c)[2]))
    fork = kids[spine[-1]]
    if not fork:
        raise UnexpectedSkeleton("no chest fork")
    neck = min(fork, key=lambda c: abs(head(c)[0]))
    clavs = sorted([c for c in fork if c != neck], key=lambda c: -head(c)[0])
    if len(clavs) != 2:
        raise UnexpectedSkeleton(f"chest fork: {fork}")
    up = chain(neck, s["neck_bones"])
    parts = {"root": root, "spine": spine[0], "chest": spine[-1], "neck": up[0], "head": up[1] if len(up) > 1 else up[0]}
    if len(spine) > 2:
        parts["spine2"] = spine[1]
    for rows, names in ((clavs, ("clavicle", "upper_arm", "forearm", "hand")), (legs, ("thigh", "shin", "ankle", "foot"))):
        for side, first in zip((".L", ".R"), rows):
            c = chain(first, s["limb_bones"])
            for i, name in enumerate(names):         # a chain one short: its last bone serves twice
                parts[name + side] = c[i] if i < len(c) or i < len(names) - 1 else c[i - 1]
    return parts


def run(ctx) -> dict:
    parts = find(ctx.shape(ctx.input_glb, ctx.settings["least_weight"]), ctx.settings)
    parts.update(ctx.settings.get("overrides") or {})
    ctx.check("parts_found", parts_found.measure(parts, HUMAN))
    return {"glb": None, "roles": parts}


# parts change what a bake drives, so every bake on older parts turns stale: kind "bone_set"
STEP = Step(name="find_parts", doc="label bones by walking the skeleton; overrides patch single parts", run=run,
            settings=tuple(SETTINGS), kind="bone_set", checks={"parts_found": [parts_found.LIMITS["missing"]]})
