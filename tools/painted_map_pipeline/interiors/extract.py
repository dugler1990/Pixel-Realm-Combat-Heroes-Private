"""Furnishing, step 3: each variant's sheet cut into the shared prop set, and tagged.

By hand this was `extract-props` run on the Leonardo downloads, then props.json filled in
by hand -- name, category, mount -- before any of it could be placed. The cutting is the same
`props.extract_sheet`, now reading the sheet's own background (magenta, not black). What is
new is what it remembers:

  - `vNN/extracted.json`: which props this variant's sheet produced -- the ones step 4
    looks for in this variant's room;
  - the sheet's entry in props.json says `from: <building>/vNN`.

The tags are asked of a model that can see them (the numbered contact sheet, through
`claude -p` like the wall thickness), and only for props nobody has named: a name typed at the
gate or in props.json is never overwritten. A failed question leaves the props untagged and
says so -- a missing tag is filled in at the gate, it does not stop the walk.
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image

from tools.painted_map_pipeline.api_common import api_key
from tools.sprite_assets import props as props_mod

from . import kit as kit_mod
from .ask_model import WallThicknessError, claude_cli

# Same chat/vision config shape as entity stats (model, url, api_key_env).
DEFAULT_TAG_OPENAI_CONFIG = Path("tools/entity_pipeline/stats.openai.json")
DEFAULT_TAG_URL = "https://api.openai.com/v1/chat/completions"

EXTRACTED = "extracted.json"
# What the tags may say. Free text would scatter one thing over five spellings, and the
# category is what Tiled filters on.
CATEGORIES = ("statue", "brazier", "torch", "urn", "chest", "treasure", "table", "altar",
              "sarcophagus", "throne", "pillar", "banner", "relief", "furniture", "other")
MOUNTS = ("floor", "wall")


def set_dir(spec) -> Path:
    return kit_mod.prop_set_dir(spec)


def load_catalog(spec) -> dict:
    folder = set_dir(spec)
    folder.mkdir(parents=True, exist_ok=True)
    return props_mod.load_catalog(folder, folder.name)


def save_catalog(spec, catalog: dict) -> Path:
    return props_mod.save_catalog(set_dir(spec), catalog)


def _read_json(path: Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def extracted(variant) -> dict:
    """What step 3 recorded for this variant, or {} before it has run."""
    return _read_json(variant.folder / EXTRACTED)


def is_current(state) -> bool:
    """Has this variant's current sheet been cut? (A redrawn sheet has to be cut again.)"""
    record = extracted(state.variant)
    return bool(record) and state.drawn and record.get("sheet_sha1") == kit_mod.file_sha1(state.sheet)


def extract_into(set_folder: Path, sheet: Path, source: str, catalog: dict,
                 previous_record: dict | None = None) -> dict:
    """Cut `sheet` into `set_folder`, update catalog, return the extract record.

    When `previous_record` names a different sheet key, those props are struck (`keep: false`).
    """
    folder = Path(set_folder)
    folder.mkdir(parents=True, exist_ok=True)
    previous = previous_record or {}
    props = props_mod.extract_sheet(catalog, sheet, folder, source=source)
    sheet_sha1 = kit_mod.file_sha1(sheet)
    key = next(e["key"] for e in catalog["sheets"] if e["sha1"] == sheet_sha1)
    if previous.get("sheet") and previous["sheet"] != key:
        struck = [p["id"] for p in catalog["props"]
                  if p["sheet"] == previous["sheet"] and p.get("keep", True)]
        for prop in catalog["props"]:
            if prop["id"] in struck:
                prop["keep"] = False
        if struck:
            print(f"  struck {len(struck)} prop(s) of earlier sheet "
                  f"{previous['sheet']} -- [u <ids>] brings one back")
    return {"sheet": key, "sheet_sha1": sheet_sha1, "props": [
        {"id": prop["id"], "tile_id": prop["tile_id"], "sheet_box": prop["source_box"]}
        for prop in props]}


def extract_variant(spec, state, catalog: dict) -> dict:
    """Cut `state`'s sheet into the set, record which props it produced. Returns the record.

    When the variant was cut before from a different sheet -- its sheet was redrawn -- the
    props of that earlier sheet are struck (`keep: false`): it was redrawn because it was
    wrong. Striking is not deleting; `[u <ids>]` at the gate brings one back.
    """
    previous = extracted(state.variant)
    record = extract_into(
        set_dir(spec), state.sheet, f"{spec.building}/{state.tag}", catalog, previous)
    (state.variant.folder / EXTRACTED).write_text(json.dumps(record, indent=2) + "\n",
                                                  encoding="utf-8")
    return record

def contact_sheet(spec, key: str) -> Path:
    return set_dir(spec) / f"_contact_{key}.png"


def props_of(catalog: dict, key: str) -> list:
    return [p for p in catalog["props"] if p["sheet"] == key]


def refresh_contact(spec, catalog: dict, key: str) -> Path:
    return props_mod.write_contact_sheet(props_of(catalog, key), set_dir(spec),
                                         contact_sheet(spec, key))


# ---------------------------------------------------------------- tags

def _tag_question(sheet: Path, ids: list, subject: str, categories=CATEGORIES) -> str:
    allowed = tuple(categories) if categories else CATEGORIES
    return (
        f"Read the image at {Path(sheet).resolve()}\n\n"
        f"It is a contact sheet of game props cut from a sprite sheet: things that stand in "
        f"a {subject}, seen from above at a three-quarter angle. The id under each picture "
        f"names it. Tag these ids: {', '.join(ids)}.\n\n"
        f"For each give a name of two to four words, a category -- one of "
        f"{', '.join(allowed)} -- and a mount: wall if it hangs on a wall or is fixed flat "
        f"against one (a banner, a relief, a sconce, a wall panel), floor if it stands on the "
        f"floor.\n\n"
        f'Answer with JSON only, a list like [{{"id": "s10_00", "name": "anubis statue", '
        f'"category": "statue", "mount": "floor"}}]. No other text.'
    )


def parse_tags(text: str, categories=CATEGORIES) -> dict:
    """id -> {name, category, mount}, from the model's reply. Unknown values are dropped."""
    allowed = set(categories) if categories else set(CATEGORIES)
    found = re.search(r"\[.*\]", text or "", re.S)
    if not found:
        raise ValueError(f"no JSON list in the reply: {(text or '')[:200]!r}")
    out = {}
    for item in json.loads(found.group()):
        if not isinstance(item, dict) or not item.get("id"):
            continue
        tag = {"name": str(item.get("name", "")).strip().lower()[:40]}
        category = str(item.get("category", "")).strip().lower()
        tag["category"] = category if category in allowed else "other"
        mount = str(item.get("mount", "")).strip().lower()
        tag["mount"] = mount if mount in MOUNTS else "floor"
        out[str(item["id"]).strip()] = tag
    return out


def ask_tags(sheet: Path, ids: list, subject: str, timeout: int = 300,
             categories=CATEGORIES) -> dict:
    """The model's tags for `ids` on the contact sheet `sheet`. Raises RuntimeError on failure."""
    command = [str(claude_cli()), "-p", _tag_question(sheet, ids, subject, categories),
               "--allowed-tools", "Read", "--output-format", "text"]
    print(f"  asking for tags of {len(ids)} prop(s) on {Path(sheet).name} ...", flush=True)
    try:
        finished = subprocess.run(command, timeout=timeout, capture_output=True, text=True)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"the tag question timed out after {timeout}s") from exc
    if finished.returncode != 0:
        raise RuntimeError(f"claude -p failed ({finished.returncode}): {finished.stderr[:500]}")
    return parse_tags(finished.stdout, categories)


def ask_tags_openai(sheet: Path, ids: list, subject: str, categories=CATEGORIES,
                    config: dict | None = None, config_path: Path | None = None) -> dict:
    """Same tag question as ask_tags, via OpenAI vision (entity Stats key/config).

    Interiors keep ask_tags (claude -p). Props mode uses make_ask_tags_openai(...).
    """
    if not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("OpenAI key not set: press OpenAI from clipboard")
    if config is None:
        path = Path(config_path) if config_path else DEFAULT_TAG_OPENAI_CONFIG
        config = json.loads(path.read_text(encoding="utf-8"))
    model = config.get("model") or "gpt-4o"
    url = config.get("url") or DEFAULT_TAG_URL
    key = api_key(config, default_env="OPENAI_API_KEY", error_cls=RuntimeError)
    prompt = (
        _tag_question(sheet, ids, subject, categories)
        + '\nWrap the list in an object: {"props": [ ... ]}.'
    )
    print(f"  asking OpenAI for tags of {len(ids)} prop(s) on {Path(sheet).name} ...",
          flush=True)
    encoded = base64.b64encode(Path(sheet).read_bytes()).decode("ascii")
    body = {
        "model": model,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded}"}},
            ],
        }],
        "response_format": {"type": "json_object"},
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(
                request, timeout=float(config.get("timeout_seconds", 120))) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:2000]
        raise RuntimeError(f"HTTP {exc.code} from {url}: {detail}") from None
    except urllib.error.URLError as exc:
        raise RuntimeError(f"could not reach {url}: {exc.reason}") from None
    try:
        text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(f"unexpected reply: {json.dumps(data)[:2000]}") from exc
    if not isinstance(text, str):
        raise RuntimeError(f"reply has no text: {json.dumps(data)[:2000]}")
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict) and isinstance(parsed.get("props"), list):
            text = json.dumps(parsed["props"])
    except json.JSONDecodeError:
        pass
    return parse_tags(text, categories)


def make_ask_tags_openai(categories=CATEGORIES, config_path: Path | None = None):
    """ask(sheet, ids, subject) bound to `categories` for tag_props."""

    def ask(sheet: Path, ids: list, subject: str) -> dict:
        return ask_tags_openai(sheet, ids, subject, categories=categories,
                               config_path=config_path)

    return ask


def untagged(props: list) -> list:
    return [p for p in props if not p.get("name")]


def tag_props(set_folder: Path, catalog: dict, key: str, subject: str, ask,
              categories=CATEGORIES) -> int:
    """Fill tags of this sheet's unnamed props in `set_folder`. Returns how many were tagged."""
    todo = untagged(props_of(catalog, key))
    if not todo:
        return 0
    folder = Path(set_folder)
    contact = props_mod.write_contact_sheet(
        props_of(catalog, key), folder, folder / f"_contact_{key}.png")
    try:
        tags = ask(contact, [p["id"] for p in todo], subject)
    except (RuntimeError, ValueError, OSError, WallThicknessError, TypeError) as exc:
        print(f"  could not tag {key}: {exc} -- tag them by hand")
        return 0
    count = 0
    for prop in todo:
        tag = tags.get(prop["id"])
        if tag:
            # Restrict category to the allowed list when the asker did not.
            category = str(tag.get("category", "")).strip().lower()
            if category not in set(categories or CATEGORIES):
                tag = dict(tag)
                tag["category"] = "other"
            prop.update(tag, tagged="model")
            count += 1
    props_mod.write_contact_sheet(props_of(catalog, key), folder, folder / f"_contact_{key}.png")
    return count


def tag_variant(spec, catalog: dict, key: str, ask=ask_tags) -> int:
    """Fill in the tags of this sheet's unnamed props. Returns how many were tagged.

    `ask` is the question, swappable so the walk can be tested without a model. A failure
    is reported and leaves the props as they were.
    """
    return tag_props(
        set_dir(spec), catalog, key, spec.object_prompt or "building", ask,
        categories=CATEGORIES)


def set_tag(prop: dict, category: str, mount: str, name: str = "",
            categories=CATEGORIES) -> str:
    """`[t <id> <category> <mount> [name]]` at the gate. Returns what is wrong, or ""."""
    allowed = tuple(categories) if categories else CATEGORIES
    category, mount = category.lower(), mount.lower()
    if category not in allowed:
        return f"category is one of: {', '.join(allowed)}"
    if mount not in MOUNTS:
        return "mount is floor or wall"
    prop.update(category=category, mount=mount, tagged="hand")
    if name:
        prop["name"] = name.strip().lower()
    return ""

def extract_strip(spec, rows: list, out_path: Path) -> Path:
    """Every variant's contact sheet stacked, each under a label: the one picture to review."""
    from PIL import ImageDraw

    from .decorate import _font
    from .trace import save_image

    font = _font(18)
    pictures = []
    for label, path in rows:
        picture = Image.open(path).convert("RGB") if path and Path(path).exists() else None
        pictures.append((label, picture))
    width = max([p.width for _l, p in pictures if p is not None] + [600])
    height = sum(30 + (p.height if p is not None else 0) + 10 for _l, p in pictures)
    sheet = Image.new("RGB", (width, max(1, height)), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    y = 0
    for label, picture in pictures:
        draw.text((6, y + 5), label, fill=(255, 220, 90), font=font)
        y += 30
        if picture is not None:
            sheet.paste(picture, (0, y))
            y += picture.height
        y += 10
    return save_image(sheet, out_path)
