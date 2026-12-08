"""The game's level menu, read from the repo a level is published to (publish.repo): which cell holds which level,
which cells are open, the card pictures. publish.py checks with it (a level never goes on a taken cell or reuses a
slug); the panel serves it to the Result tab's Publish picker."""
import os, re, sys
from pathlib import Path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..")))
from tools.painted_map_pipeline.world_levels.register_level import (  # noqa: E402
    LAYOUTS, SELECTION, existing_levels, find_existing, taken_slots)

SLUG = re.compile(r"^[A-Za-z0-9_]+$")


def grid(repo):
    """(rows, columns) of the menu, as LevelSelection.py sets them (3 x 4 today)."""
    text = (Path(repo) / SELECTION).read_text(encoding="utf-8")
    r = re.search(r"self\.grid_rows\s*=\s*(\d+)", text); c = re.search(r"self\.grid_columns\s*=\s*(\d+)", text)
    return (int(r.group(1)) if r else 3), (int(c.group(1)) if c else 4)


def cells(repo):
    """Every cell, row by row: {row, col, number, name, slug, img} (number None = open)."""
    repo = Path(repo)
    sel = (repo / SELECTION).read_text(encoding="utf-8")
    block = re.search(r"(?:level_map|LEVEL_AT) = \{(.*?)\n\s*\}", sel, re.DOTALL)
    live = "\n".join(l for l in (block.group(1) if block else "").splitlines() if not l.lstrip().startswith("#"))
    at = {(int(r), int(c)): int(n) for r, c, n in re.findall(r"\((\d+)\s*,\s*(\d+)\)\s*:\s*(\d+)", live)}
    lay = (repo / LAYOUTS).read_text(encoding="utf-8")
    names = {int(n): s for n, s in re.findall(r'^\s*(\d+): "([^"]*)"', re.search(r"LEVEL_NAMES = \{.*?\n\}", lay, re.DOTALL).group(0), re.M)}
    paths = existing_levels(repo)
    rows, cols = grid(repo)
    out = []
    for r in range(rows):
        for c in range(cols):
            n = at.get((r, c))
            out.append({"row": r, "col": c, "number": n, "name": names.get(n, f"Level {n}") if n else None,
                        "slug": os.path.basename(paths[n]) if n in paths else None,
                        "img": (repo / "Graphics" / "Level" / f"{r + 1}_{c + 1}.png").exists() and n is not None})
    return out


def open_cells(repo):
    return [(x["row"], x["col"]) for x in cells(repo) if x["number"] is None]


def slug_used(repo, slug):
    """The slug is a level of the game already (its folder, its layout entry or its menu comment)."""
    repo = Path(repo)
    return (repo / "levels" / "Frostreach" / slug).exists() or bool(find_existing(repo, slug)) or \
        f"# {slug}" in (repo / SELECTION).read_text(encoding="utf-8")


def problem(repo, slug, title, slot):
    """Why this new level cannot be published as asked, or None: a new slug, a card name, an open cell of the menu."""
    if not slug or not SLUG.fullmatch(slug):
        return "the slug (folder name) is letters, digits and underscores"
    if slug_used(repo, slug):
        return f"{slug} is already a level of the game: give a new slug (no level is ever replaced)"
    if not title or '"' in title or "\n" in title:
        return "the card name needs text and no quotes"
    if slot is None:
        return "pick an open cell of the menu"
    if tuple(slot) not in open_cells(repo):
        rows, cols = grid(repo)
        if not (0 <= slot[0] < rows and 0 <= slot[1] < cols):
            return f"cell {slot[0] + 1},{slot[1] + 1} is not on the {rows} x {cols} menu"
        return f"cell row {slot[0] + 1}, column {slot[1] + 1} is taken: pick an open one"
    if tuple(slot) in taken_slots(repo):   # the same table, read as register_level reads it
        return f"cell row {slot[0] + 1}, column {slot[1] + 1} is taken"
    return None


def suggest(repo, slug, title):
    """A slug and card name not in the game yet: the level file's, else with _2, _3..."""
    if not slug_used(repo, slug):
        return slug, title
    k = 2
    while slug_used(repo, f"{slug}_{k}"):
        k += 1
    return f"{slug}_{k}", f"{title} {k}"
