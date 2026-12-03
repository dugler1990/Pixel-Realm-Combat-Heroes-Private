"""Props session mode: decorate a place image, sheet its objects, cut and tag into Graphics/Props."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

from tools.painted_map_pipeline.image_client import edit_image
from tools.painted_map_pipeline.interiors import extract as extract_mod
from tools.painted_map_pipeline.interiors import kit as kit_mod
from tools.painted_map_pipeline.interiors.prompt import with_criticism
from tools.sprite_assets import props as props_mod

from tools.entity_pipeline.session import WORK_ROOT, load_session, save_session

PROPS_ROOT = Path("Graphics/Props")
DEFAULT_DECOR_CONFIG = Path("tools/painted_map_pipeline/openai.gpt-image-2.json")

# Room categories plus outdoor extras (Part 0).
PLACE_CATEGORIES = extract_mod.CATEGORIES + (
    "tree", "bush", "rock", "fence", "cart", "crate", "barrel", "sign", "tent", "well",
)
MOUNTS = extract_mod.MOUNTS

DECOR = "decor.png"
DECOR_PROMPT = "decor_prompt.txt"
DECOR_META = "decor.json"
SHEET = "sheet.png"
SHEET_PROMPT = "sheet_prompt.txt"
SHEET_META = "sheet.json"
EXTRACTED = "extracted.json"

DECOR_PROMPT_TEXT = (
    "Edit this place image. Keep the place, layout, camera angle and painted style. "
    "Add only objects that fit this place and belong in it: props, furniture, markers, "
    "or fittings that would naturally stand here. Do not change the terrain or architecture. "
    "No text, labels, watermarks or borders."
)


def slug_set(name: str) -> str:
    return "_".join("".join(c if c.isalnum() else " " for c in name.lower()).split())


def file_sha1(path: Path) -> str:
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()


def _read_json(path: Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def session_mode(data: dict) -> str:
    mode = data.get("mode")
    return mode if mode == "props" else "enemies"


def is_props_session(name: str) -> bool:
    return session_mode(load_session(name)) == "props"


def prop_set_dir(set_slug: str) -> Path:
    return PROPS_ROOT / set_slug


def committed_prop_set(set_slug: str) -> bool:
    """True when Graphics/Props/<set>/ holds files committed to git."""
    try:
        out = subprocess.run(
            ["git", "ls-files", "--", f"Graphics/Props/{set_slug}/"],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return out.returncode == 0 and bool(out.stdout.strip())


def resolve_source(raw: str | Path, root: Path) -> Path:
    path = Path(raw)
    if not path.is_absolute():
        path = (root / path).resolve()
    else:
        path = path.resolve()
    return path


def source_allowed(path: Path, root: Path) -> bool:
    """Source must live under levels/ or generated/entity_pipeline/."""
    allowed = [(root / "levels").resolve(), (root / WORK_ROOT).resolve()]
    try:
        resolved = path.resolve()
    except OSError:
        return False
    return any(resolved == folder or folder in resolved.parents for folder in allowed)


def start_session(session: str, image: Path, set_slug: str, overwrite: bool = False) -> dict:
    set_slug = slug_set(set_slug)
    if not set_slug:
        raise ValueError("prop set name is empty after slug")
    if committed_prop_set(set_slug) and not overwrite:
        raise SystemExit(
            f"{set_slug}: Graphics/Props already has committed files; "
            "pass --overwrite if that set is this session's"
        )
    data = load_session(session)
    data["session"] = session
    data["mode"] = "props"
    data["source_image"] = str(image)
    data["prop_set"] = set_slug
    data.setdefault("calls", [])
    save_session(session, data)
    return data


def load_image_config(config_path: Path | None, dry_run: bool) -> dict:
    path = Path(config_path) if config_path else DEFAULT_DECOR_CONFIG
    config = json.loads(path.read_text(encoding="utf-8"))
    config.setdefault("config_source", path.name)
    if dry_run:
        config = dict(config)
        config["provider"] = "copy"
    return config


def decorate_prompt(criticism: str = "", attach=()) -> str:
    return with_criticism(DECOR_PROMPT_TEXT, criticism, attach, first_index=2)


def run_decorate(work: Path, source: Path, config: dict, criticism: str = "",
                 attach=()) -> dict:
    """Whole-image edit, no mask. Writes decor.png / decor_prompt.txt / decor.json."""
    prompt = decorate_prompt(criticism, attach)
    out = work / DECOR
    (work / DECOR_PROMPT).write_text(prompt, encoding="utf-8")
    images = [source] + [Path(p) for p in attach]
    result = edit_image(config, prompt, out, images, mask=None)
    kit_mod.write_step_meta(
        work / DECOR_META,
        source_sha1=file_sha1(source),
        provider=str(config.get("provider") or ""),
        criticism=criticism,
    )
    return result


def run_props_sheet(work: Path, input_image: Path, config: dict, subject: str,
                    criticism: str = "", attach=()) -> dict:
    prompt = with_criticism(
        kit_mod.sheet_prompt_text(subject, "place", "", False),
        criticism, attach, first_index=2)
    (work / SHEET_PROMPT).write_text(prompt, encoding="utf-8")
    result = kit_mod.draw_sheet_image(
        config, input_image, work, prompt, style=None, attach=attach)
    kit_mod.write_step_meta(
        work / SHEET_META,
        input_sha1=file_sha1(input_image),
        provider=str(config.get("provider") or ""),
        criticism=criticism,
    )
    return result


def run_extract(work: Path, set_slug: str, source_label: str, overwrite: bool = False) -> dict:
    if committed_prop_set(set_slug) and not overwrite:
        raise SystemExit(
            f"{set_slug}: Graphics/Props already has committed files; "
            "pass --overwrite if that set is this session's"
        )
    sheet = work / SHEET
    if not sheet.is_file():
        raise SystemExit(f"no sheet at {sheet}; run props-sheet first")
    folder = prop_set_dir(set_slug)
    folder.mkdir(parents=True, exist_ok=True)
    catalog = props_mod.load_catalog(folder, set_slug)
    previous = _read_json(work / EXTRACTED)
    record = extract_mod.extract_into(
        folder, sheet, source_label, catalog, previous)
    props_mod.save_catalog(folder, catalog)
    contact = folder / f"_contact_{record['sheet']}.png"
    props_mod.write_contact_sheet(
        extract_mod.props_of(catalog, record["sheet"]), folder, contact)
    (work / EXTRACTED).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return record


def run_tag(work: Path, set_slug: str, subject: str, ask=None) -> int:
    if not os.environ.get("OPENAI_API_KEY") and ask is None:
        raise SystemExit("OpenAI key not set: press OpenAI from clipboard")
    record = _read_json(work / EXTRACTED)
    key = record.get("sheet")
    if not key:
        raise SystemExit(f"no {EXTRACTED}; run extract first")
    folder = prop_set_dir(set_slug)
    catalog = props_mod.load_catalog(folder, set_slug)
    count = extract_mod.tag_props(
        folder, catalog, key, subject,
        ask or extract_mod.make_ask_tags_openai(PLACE_CATEGORIES),
        categories=PLACE_CATEGORIES)
    props_mod.save_catalog(folder, catalog)
    return count


def find_prop(catalog: dict, prop_id: str) -> dict | None:
    for prop in catalog.get("props") or []:
        if prop.get("id") == prop_id:
            return prop
    return None


def apply_prop_set(set_slug: str, prop_id: str, *, category=None, mount=None,
                   name=None, keep=None, overwrite: bool = False) -> str:
    if committed_prop_set(set_slug) and not overwrite:
        raise SystemExit(
            f"{set_slug}: Graphics/Props already has committed files; "
            "pass --overwrite if that set is this session's"
        )
    folder = prop_set_dir(set_slug)
    catalog = props_mod.load_catalog(folder, set_slug)
    prop = find_prop(catalog, prop_id)
    if prop is None:
        raise SystemExit(f"no prop id {prop_id!r} in {folder}")
    if category is not None or mount is not None or name:
        err = extract_mod.set_tag(
            prop,
            category if category is not None else prop.get("category") or "other",
            mount if mount is not None else prop.get("mount") or "floor",
            name if name is not None else "",
            categories=PLACE_CATEGORIES,
        )
        if err:
            raise SystemExit(err)
    if keep is not None:
        prop["keep"] = bool(keep)
    props_mod.save_catalog(folder, catalog)
    key = prop.get("sheet")
    if key:
        props_mod.write_contact_sheet(
            extract_mod.props_of(catalog, key), folder, folder / f"_contact_{key}.png")
    return ""
