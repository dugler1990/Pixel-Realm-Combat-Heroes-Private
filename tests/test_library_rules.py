"""The rigging library's rules (STRUCTURE_rigging.md), checked on its source. A folder is added to ON when it is done.

  1 imports   a folder uses only the ones above it; Blender (bpy, bmesh, mathutils) only in blender/
  2 names     steps and checks name no body part (find_parts and parts_found may)
  3 numbers   no plain number but 0, 1, 2, -1 outside blocks/, declarations, indexes, shapes and rounding digits
  4 steps     a step imports no other step
  5 checks    a check declares LIMITS and BLOCKS
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "tools" / "boss_sprite_pipeline" / "rigging"
ORDER = ["blocks", "body", "sources", "rig", "map", "blender", "bake"]
BLENDER = {"bpy", "bmesh", "mathutils"}

ON = {1: ["blocks", "body", "sources", "rig", "map"], 2: ["rig/steps", "rig/checks", "map/steps", "map/checks"],
      3: ["body", "sources", "rig", "map"], 4: ["rig/steps", "map/steps"], 5: ["rig/checks", "map/checks"]}         # rule -> folders it is on for

NAMES = {"root", "spine", "spine2", "chest", "neck", "neck2", "head", "head_end", "jaw", "eye", "snout", "clavicle", "upper_arm",
         "forearm", "hand", "hand_end", "fingers", "thigh", "shin", "ankle", "foot", "toe", "wing", "tail", "torso"}
MAY_NAME = {"find_parts.py", "parts_found.py"}
STEP_FOLDERS = ("map/steps", "rig/steps")
CHECK_FOLDERS = ("map/checks", "rig/checks")
PLAIN = {0, 1, 2, -1}
SHAPES = {"zeros", "ones", "eye", "empty", "full", "tile", "reshape", "identity"}
DECLARING = {"map/templates", "body/types"}      # every number there is a declaration


def files(folder):
    return sorted(p for p in (LIB / folder).rglob("*.py") if "__pycache__" not in p.parts)


def folder_of(path):
    return path.relative_to(LIB).parts[0]


def imports(tree, path):
    """Library folders and outside modules a file imports."""
    pkg = list(path.relative_to(LIB).parts[:-1])
    inside, outside = set(), set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            outside |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            mod = (n.module or "").split(".") if n.module else []
            if n.level:
                base = pkg[:len(pkg) - n.level + 1]
                full = base + mod
            elif "rigging" in mod:
                full = mod[mod.index("rigging") + 1:]
            else:
                outside |= {mod[0]} if mod else set()
                continue
            inside |= {tuple(full)} if full else {(a.name,) for a in n.names}
    return inside, outside


def rule1(tree, path):
    me = folder_of(path)
    inside, outside = imports(tree, path)
    bad = []
    if outside & BLENDER and me != "blender":
        bad.append(f"imports {sorted(outside & BLENDER)}")
    for parts in inside:
        to = parts[0]
        if to not in ORDER:
            bad.append(f"imports {'.'.join(parts)} (not in a library folder)")
        elif ORDER.index(to) > ORDER.index(me) and not (to == "blender" and me in ("rig", "bake")):
            bad.append(f"{me} imports {'.'.join(parts)}")
    return bad


def _docstrings(tree):
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef)) and n.body and isinstance(n.body[0], ast.Expr):
            out.add(id(n.body[0].value))
    return out


def rule2(tree, path):
    if path.name in MAY_NAME:
        return []
    docs = _docstrings(tree)
    bad = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
            s = n.value[:-2] if n.value[-2:] in (".L", ".R") else n.value
            if s.rstrip(".") in NAMES:
                bad.append(f"line {n.lineno}: {n.value!r}")
    return bad


def _called(n):
    f = n.func
    return f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")


def rule3(tree, path):
    rel = path.relative_to(LIB).as_posix()
    if any(rel.startswith(d) for d in DECLARING):
        return []
    free = set()
    for n in ast.walk(tree):
        skip = []
        if isinstance(n, ast.Subscript):
            skip = [n.slice]
        elif isinstance(n, ast.Call):
            name = _called(n)
            if name in ("Setting", "Check", "Joint"):
                skip = [n]
            elif name in SHAPES:
                skip = n.args
            elif name == "round":
                skip = n.args[1:]
            skip = list(skip) + [k.value for k in n.keywords if k.arg in ("axis", "indent")]
        for s in skip:
            free |= {id(c) for c in ast.walk(s)}
    bad = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float) and id(n) not in free and n.value not in PLAIN:
            bad.append(f"line {n.lineno}: {n.value}")
    return bad


def rule4(tree, path):
    rel = path.relative_to(LIB).as_posix()
    if path.name == "__init__.py" or not any(rel.startswith(s + "/") for s in STEP_FOLDERS):
        return []
    return [f"imports step {'.'.join(p)}" for p in imports(tree, path)[0] if len(p) >= 2 and p[1] == "steps"]


def rule5(tree, path):
    if path.name == "__init__.py":
        return []
    have = {t.id for n in tree.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
    return [f"no {k}" for k in ("LIMITS", "BLOCKS") if k not in have]


RULES = {1: rule1, 2: rule2, 3: rule3, 4: rule4, 5: rule5}


@pytest.mark.parametrize("rule,folder", [(r, f) for r, fs in ON.items() for f in fs])
def test_rule(rule, folder):
    found = files(folder)
    assert found, folder
    bad = [f"{p.relative_to(LIB).as_posix()}: {b}" for p in found
           for b in RULES[rule](ast.parse(p.read_text(encoding="utf-8-sig")), p)]
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize("rule,where,code", [
    (1, "body/x.py", "from ..map import pose"), (1, "map/x.py", "import bpy"), (1, "map/x.py", "from ..blender import skin"),
    (2, "map/steps/x.py", "A = 'hand.L'"), (2, "map/checks/x.py", "f'forearm{1}'"),
    (3, "map/steps/x.py", "a = 45.0"), (3, "map/steps/x.py", "f(3)"),
    (4, "map/steps/x.py", "from .solve import run"), (4, "map/steps/x.py", "from . import solve"),
    (5, "map/checks/x.py", "LIMITS = {}"),
])
def test_the_rules_catch_a_break(rule, where, code):
    assert RULES[rule](ast.parse(code), LIB / where)


@pytest.mark.parametrize("rule,where,code", [
    (1, "rig/x.py", "from ..blender import runner"), (1, "map/x.py", "from ..body import part"),
    (2, "map/steps/x.py", "'''the hand'''\nA = 'limbs'"), (2, "rig/steps/skeleton/find_parts.py", "A = 'hand.L'"),
    (3, "map/steps/x.py", "m[:3, 3]\nround(x, 4)\nnp.zeros((4, 4))\nSetting('a', default=45.0)\n-1 + 2"),
    (3, "map/templates/x.py", "A = 45"),
    (4, "map/steps/x.py", "from ...blocks import shapes"), (5, "map/checks/x.py", "LIMITS = {}\nBLOCKS = False"),
])
def test_the_rules_let_good_code_pass(rule, where, code):
    assert not RULES[rule](ast.parse(code), LIB / where)
