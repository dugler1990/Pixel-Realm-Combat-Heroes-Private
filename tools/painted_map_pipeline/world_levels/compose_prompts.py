"""Compose prompt layers (studio tab 2): one base for any level, standard add-ons per kind of ground, and the
level's own lines. ``build`` joins them in one fixed order, so the prompt shown is the prompt sent.
The texts live in ``compose_prompts.json`` beside this file."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

LIBRARY = Path(__file__).with_name("compose_prompts.json")


def library(path: Path = LIBRARY) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {"base": data["base"], "addons": data["addons"]}


def build(addons: list[str], level_text: str = "", lib: dict[str, Any] | None = None) -> str:
    """Base head, the add-ons in the library's order, the level's lines, base tail; one blank line between."""
    lib = lib or library()
    known = [item["key"] for item in lib["addons"]]
    unknown = [key for key in addons if key not in known]
    if unknown:
        raise ValueError(f"no such add-on: {', '.join(unknown)} (known: {', '.join(known)})")
    parts = [lib["base"]["head"]]
    parts += [item["text"] for item in lib["addons"] if item["key"] in addons]
    if str(level_text or "").strip():
        parts.append(str(level_text).strip())
    parts.append(lib["base"]["tail"])
    return "\n\n".join(part.strip() for part in parts)
