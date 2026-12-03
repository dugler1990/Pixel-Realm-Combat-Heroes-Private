"""Props mode: CLI + status + web argv. No paid calls."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from tools.entity_pipeline import cli, props_mode as pm, props_status, web
from tools.painted_map_pipeline.interiors import kit as kit_mod
from tools.sprite_assets import props as props_mod


def _place(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (200, 160), (255, 0, 255))
    d = ImageDraw.Draw(im)
    d.rectangle((20, 30, 70, 110), fill=(200, 150, 60))
    d.ellipse((110, 40, 170, 120), fill=(60, 100, 180))
    im.save(path)
    return path


def test_sheet_prompt_text_room_matches_sheet_prompt():
    class Spec:
        object_prompt = "pyramid"
        building = "great_pyramid"

    assert kit_mod.sheet_prompt(Spec(), "urns and braziers", False) == kit_mod.sheet_prompt_text(
        "pyramid", "room", "urns and braziers", False
    )
    place = kit_mod.sheet_prompt_text("jungle clearing", "place", "", False)
    assert "IMAGE 1 IS A PLACE:" in place
    assert "OBJECTS IN THIS PLACE" in place


def test_edit_image_and_step_meta(tmp_path):
    from tools.painted_map_pipeline.image_client import edit_image
    src = tmp_path / "in.png"
    out = tmp_path / "out.png"
    Image.new("RGB", (32, 32), (10, 20, 30)).save(src)
    result = edit_image({"provider": "copy"}, "prompt", out, [src])
    assert out.is_file() and result.get("provider") == "copy"
    meta = tmp_path / "meta.json"
    kit_mod.write_step_meta(meta, source_sha1="abc", provider="copy", criticism="")
    assert json.loads(meta.read_text(encoding="utf-8"))["source_sha1"] == "abc"


def test_make_ask_tags_openai_bound_categories():
    from tools.painted_map_pipeline.interiors import extract as extract_mod
    ask = extract_mod.make_ask_tags_openai(("rock", "other"))
    # Without a key, the real call fails early with the clipboard message.
    import os
    os.environ.pop("OPENAI_API_KEY", None)
    with pytest.raises(RuntimeError, match="OpenAI key not set"):
        ask(Path("nope.png"), ["s01_00"], "place")


def test_props_session_default_mode_enemies(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(pm, "WORK_ROOT", Path("generated/entity_pipeline"))
    from tools.entity_pipeline import session as sess
    monkeypatch.setattr(sess, "WORK_ROOT", Path("generated/entity_pipeline"))
    (tmp_path / "generated/entity_pipeline/old").mkdir(parents=True)
    (tmp_path / "generated/entity_pipeline/old/session.json").write_text(
        json.dumps({"session": "old", "calls": []}) + "\n", encoding="utf-8")
    assert pm.session_mode(sess.load_session("old")) == "enemies"


def test_dry_run_pipeline_and_stale(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(pm, "WORK_ROOT", Path("generated/entity_pipeline"))
    monkeypatch.setattr(pm, "PROPS_ROOT", Path("Graphics/Props"))
    monkeypatch.setattr(kit_mod, "PROPS_ROOT", Path("Graphics/Props"))
    from tools.entity_pipeline import session as sess
    monkeypatch.setattr(sess, "WORK_ROOT", Path("generated/entity_pipeline"))

    src = _place(tmp_path / "generated/entity_pipeline/src/place.png")
    monkeypatch.setattr(cli, "_ROOT", tmp_path)
    data = pm.start_session("t", Path("generated/entity_pipeline/src/place.png"), "tset")
    assert data["mode"] == "props" and data["prop_set"] == "tset"

    work = sess.session_dir("t")
    config = {"provider": "copy"}
    pm.run_decorate(work, src, config)
    pm.run_props_sheet(work, work / pm.DECOR, config, "tset")
    record = pm.run_extract(work, "tset", "t/sheet", overwrite=True)
    assert record["props"]
    steps = props_status.props_steps(work)
    assert steps["decorate"] == "done"
    assert steps["sheet"] == "done"
    assert steps["extract"] == "done"

    # Stale sheet after decor changes
    Image.new("RGB", (64, 64), (1, 2, 3)).save(work / pm.DECOR)
    steps = props_status.props_steps(work)
    assert steps["sheet"] == "stale"


def test_prop_set_refuses_bad_category(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(pm, "PROPS_ROOT", Path("Graphics/Props"))
    folder = tmp_path / "Graphics/Props/tset"
    folder.mkdir(parents=True)
    catalog = props_mod.load_catalog(folder, "tset")
    catalog["props"].append({
        "id": "s01_00", "tile_id": 1, "sheet": "s01", "name": "", "category": "other",
        "mount": "floor", "keep": True, "file": "s01_00.png",
    })
    props_mod.save_catalog(folder, catalog)
    with pytest.raises(SystemExit) as exc:
        pm.apply_prop_set("tset", "s01_00", category="spaceship", overwrite=True)
    assert "category is one of" in str(exc.value)


def test_extract_refuses_committed_set(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(pm, "PROPS_ROOT", Path("Graphics/Props"))
    monkeypatch.setattr(pm, "committed_prop_set", lambda slug: True)
    work = tmp_path / "work"
    work.mkdir()
    _place(work / "sheet.png")
    with pytest.raises(SystemExit) as exc:
        pm.run_extract(work, "locked", "t/sheet", overwrite=False)
    assert "committed" in str(exc.value).lower()


def test_build_argv_props_lock(tmp_path, monkeypatch):
    work = (tmp_path / "work").resolve()
    work.mkdir()
    monkeypatch.setattr(web, "WORK", work)
    monkeypatch.setattr(web, "MONSTERS", (tmp_path / "m").resolve())
    monkeypatch.setattr(web, "PROPS", (tmp_path / "p").resolve())
    monkeypatch.setattr(web, "MEDIA_ROOTS", [work])
    monkeypatch.setattr(web, "MAP_ROOTS", [work, (tmp_path / "maps").resolve()])
    (tmp_path / "maps").mkdir()
    folder = work / "ps"
    folder.mkdir()
    (folder / "session.json").write_text(json.dumps({
        "session": "ps", "mode": "props", "prop_set": "myset", "source_image": "x.png",
        "calls": [],
    }) + "\n", encoding="utf-8")
    key, args, locks = web.build_argv({"step": "extract", "session": "ps"})
    assert args[0] == "extract"
    assert "props:myset" in locks


def test_tag_without_openai_key_fails_early(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(pm, "WORK_ROOT", Path("generated/entity_pipeline"))
    from tools.entity_pipeline import session as sess
    monkeypatch.setattr(sess, "WORK_ROOT", Path("generated/entity_pipeline"))
    folder = sess.session_dir("t")
    (folder / "session.json").write_text(json.dumps({
        "session": "t", "mode": "props", "prop_set": "tset", "source_image": "a.png", "calls": [],
    }) + "\n", encoding="utf-8")
    (folder / "extracted.json").write_text(json.dumps({"sheet": "s01", "props": []}) + "\n")
    monkeypatch.setattr(cli, "_ROOT", tmp_path)
    rc = cli.main(["tag", "--session", "t", "--yes"])
    assert rc == 1


def test_tag_with_fake_ask(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(pm, "PROPS_ROOT", Path("Graphics/Props"))
    folder = tmp_path / "Graphics/Props/tset"
    folder.mkdir(parents=True)
    catalog = props_mod.load_catalog(folder, "tset")
    catalog["props"].append({
        "id": "s01_00", "tile_id": 1, "sheet": "s01", "name": "", "category": "",
        "mount": "floor", "keep": True, "file": "s01_00.png", "size": [10, 10],
    })
    # Need a tiny png for contact sheet
    Image.new("RGBA", (10, 10), (255, 0, 0, 255)).save(folder / "s01_00.png")
    props_mod.save_catalog(folder, catalog)
    work = tmp_path / "w"
    work.mkdir()
    (work / "extracted.json").write_text(json.dumps({
        "sheet": "s01", "sheet_sha1": "x", "props": [{"id": "s01_00"}],
    }) + "\n")

    def ask(sheet, ids, subject):
        return {ids[0]: {"name": "stone marker", "category": "rock", "mount": "floor"}}

    n = pm.run_tag(work, "tset", "place", ask=ask)
    assert n == 1
    catalog = props_mod.load_catalog(folder, "tset")
    assert catalog["props"][0]["name"] == "stone marker"
    assert catalog["props"][0]["category"] == "rock"


def test_web_props_chips(tmp_path, monkeypatch):
    work = (tmp_path / "work").resolve()
    work.mkdir()
    monkeypatch.setattr(web, "WORK", work)
    monkeypatch.setattr(web, "MONSTERS", (tmp_path / "m").resolve())
    monkeypatch.setattr(web, "PROPS", (tmp_path / "p").resolve())
    monkeypatch.setattr(web, "MEDIA_ROOTS", [work])
    monkeypatch.setattr(web, "MAP_ROOTS", [work])
    enemies = work / "e"
    enemies.mkdir()
    (enemies / "session.json").write_text(json.dumps({"session": "e", "calls": []}) + "\n")
    props = work / "p1"
    props.mkdir()
    (props / "session.json").write_text(json.dumps({
        "session": "p1", "mode": "props", "prop_set": "s", "source_image": "a.png", "calls": [],
    }) + "\n")
    rows = web.sessions()
    by = {r["name"]: r for r in rows}
    assert "scene" in by["e"]["steps"]
    assert "decorate" in by["p1"]["steps"]
    assert "scene" not in by["p1"]["steps"]
