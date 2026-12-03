"""Sha1-based step status for props sessions (done / stale / missing)."""
from __future__ import annotations

import json
from pathlib import Path

from tools.entity_pipeline import props_mode as pm


def _read_json(path: Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _sha_status(output: Path, meta: Path, key: str, input_path: Path) -> str:
    """done if output+meta exist and meta[key] matches input sha1; else stale/missing."""
    if not output.is_file() or not meta.is_file():
        return "missing"
    if not input_path.is_file():
        return "stale"
    recorded = _read_json(meta).get(key)
    if not recorded or recorded != pm.file_sha1(input_path):
        return "stale"
    return "done"


def props_steps(w: Path) -> dict:
    """Status for start, decorate, sheet, extract, tag."""
    w = Path(w)
    data = _read_json(w / "session.json")
    source_raw = data.get("source_image")
    source = Path(str(source_raw)) if source_raw else Path("__missing__")
    if source_raw and not source.is_absolute():
        # Resolve relative to repo root (cwd when the page runs).
        source = Path(source_raw)

    start = "done" if data.get("mode") == "props" and data.get("prop_set") and source_raw else "missing"

    decorate = _sha_status(w / pm.DECOR, w / pm.DECOR_META, "source_sha1", source)

    sheet_input = w / pm.DECOR if (w / pm.DECOR).is_file() else source
    sheet = _sha_status(w / pm.SHEET, w / pm.SHEET_META, "input_sha1", sheet_input)

    extracted = w / pm.EXTRACTED
    sheet_path = w / pm.SHEET
    if not extracted.is_file():
        extract = "missing"
    elif not sheet_path.is_file():
        extract = "stale"
    elif _read_json(extracted).get("sheet_sha1") != pm.file_sha1(sheet_path):
        extract = "stale"
    else:
        extract = "done"

    # Tag is done when extract is done and every prop from this sheet has a name.
    tag = "missing"
    if extract == "done":
        set_slug = data.get("prop_set") or ""
        key = _read_json(extracted).get("sheet")
        folder = pm.prop_set_dir(set_slug) if set_slug else None
        if folder and folder.is_dir() and key:
            from tools.sprite_assets import props as props_mod
            catalog = props_mod.load_catalog(folder, set_slug)
            todo = [p for p in catalog.get("props") or []
                    if p.get("sheet") == key and p.get("keep", True) and not p.get("name")]
            tag = "done" if not todo else "missing"
        else:
            tag = "missing"
    elif extract == "stale":
        tag = "stale"

    return {
        "start": start,
        "decorate": decorate,
        "sheet": sheet,
        "extract": extract,
        "tag": tag,
    }
