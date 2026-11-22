"""The level studio, without a paid image call and without a browser."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from tools.painted_map_pipeline.world_levels import studio as studio_mod
from tools.painted_map_pipeline.world_levels.review_web import _OwnPortServer
from tools.painted_map_pipeline.world_levels.studio import Studio, make_handler


def _wait(studio: Studio) -> dict:
    for _ in range(200):
        snapshot = studio.job.snapshot()
        if not snapshot.get("running"):
            return snapshot
        time.sleep(0.02)
    raise AssertionError("the command never finished")


def _source(tmp_path: Path) -> Path:
    root = tmp_path / "generated" / "world_levels" / "src"
    accepted = root / "levels" / "07" / "accepted"
    accepted.mkdir(parents=True)
    Image.new("RGB", (64, 48), (90, 70, 40)).save(accepted / "image.png")
    (root / "config.json").write_text(json.dumps({
        "generation": {"model": "gpt-image-2", "quality": "high", "provider": "openai"},
    }), encoding="utf-8")
    (root / "run.json").write_text(json.dumps({"levels": {"07": {"state": "accepted"}}}), encoding="utf-8")
    return root


def _grid_land(tmp_path: Path) -> Path:
    scale = tmp_path / "generated" / "world_levels" / "icegrid" / "scale"
    scale.mkdir(parents=True)
    image = Image.new("RGB", (80, 48), (0, 0, 0))
    ImageDraw.Draw(image).rectangle([1, 1, 78, 46], fill=(200, 180, 120))
    image.save(scale / "background_snapped.png")
    (scale / "landmass_polygon.json").write_text(json.dumps({
        "polygon": [[1, 1], [78, 1], [78, 46], [1, 46]],
    }), encoding="utf-8")
    (scale.parent / "studio.json").write_text("{}\n", encoding="utf-8")
    return scale.parent


def _server(studio: Studio):
    httpd = _OwnPortServer(("127.0.0.1", 0), make_handler(studio))
    thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def _request(url: str, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, response.read(), response.headers
    except urllib.error.HTTPError as error:
        return error.code, error.read(), error.headers


def test_compose_keeps_the_attempt_and_does_not_rewrite_config(tmp_path, monkeypatch):
    root = _source(tmp_path)
    seen = {}

    def fake(**kwargs):
        seen["config"] = dict(kwargs["config"])
        Image.new("RGB", (kwargs["width"], kwargs["height"]), (20, 80, 40)).save(kwargs["output_path"])
        return {}

    monkeypatch.setattr(
        "tools.painted_map_pipeline.world_levels.compose.edit_image", fake
    )
    studio = Studio(tmp_path)
    httpd, base = _server(studio)
    before = (root / "config.json").read_bytes()
    try:
        status, body, _ = _request(f"{base}/api/studio/compose", {
            "run": "src", "level": "07", "prompt": "Keep the outline. Open ice.",
            "quality": "low", "model": "gpt-image-2", "player_px": None,
        })
        assert status == 200, body
        snapshot = _wait(studio)
        assert snapshot["error"] is None, snapshot
        attempt = root / "levels" / "07" / "composed" / "attempt_001" / "composed.png"
        assert attempt.is_file()
        assert seen["config"]["quality"] == "low"
        assert seen["config"]["model"] == "gpt-image-2"
        assert seen["config"]["provider"] == "openai"
        assert (root / "config.json").read_bytes() == before

        status, body, _ = _request(f"{base}/api/studio/accept", {"run": "src", "level": "07", "attempt": 1})
        assert status == 200, body
        locked = root / "levels" / "07" / "composed" / "composed.png"
        assert locked.read_bytes() == attempt.read_bytes()
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_an_image_outside_the_roots_is_refused(tmp_path):
    studio = Studio(tmp_path)
    outside = tmp_path / "secret.png"
    Image.new("RGB", (2, 2), (1, 2, 3)).save(outside)
    allowed_run = tmp_path / "generated" / "world_levels" / "dot.png"
    allowed_run.parent.mkdir(parents=True)
    Image.new("RGB", (2, 2), (4, 5, 6)).save(allowed_run)
    world = tmp_path / "levels" / "Frostreach" / "world.png"
    world.parent.mkdir(parents=True)
    Image.new("RGB", (2, 2), (7, 8, 9)).save(world)
    nested = world.parent / "sunspine" / "background.png"
    nested.parent.mkdir()
    Image.new("RGB", (2, 2), (0, 0, 0)).save(nested)

    httpd, base = _server(studio)
    try:
        assert _request(f"{base}/api/studio/img?path={urllib.parse.quote(str(outside))}")[0] == 400
        escaped = tmp_path / "generated" / "world_levels" / ".." / "secret.png"
        assert _request(f"{base}/api/studio/img?path={urllib.parse.quote(str(escaped))}")[0] == 400
        assert _request(f"{base}/api/studio/img?path={urllib.parse.quote(str(nested))}")[0] == 400
        status, body, headers = _request(f"{base}/api/studio/img?path={urllib.parse.quote(str(allowed_run))}")
        assert status == 200 and body[:4] == b"\x89PNG" and headers["Content-Type"] == "image/png"
        assert _request(f"{base}/api/studio/img?path={urllib.parse.quote(str(world))}")[0] == 200
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_a_second_command_is_refused_while_one_runs(tmp_path):
    studio = Studio(tmp_path)
    hold = threading.Event()

    def work():
        hold.wait(5)
        return "done"

    httpd, base = _server(studio)
    studio.start("hold", work)
    try:
        status, body, _ = _request(f"{base}/api/studio/compose", {"run": "src", "level": "07", "prompt": "x"})
        assert status == 409, body
        status, _, _ = _request(f"{base}/api/studio/status")
        assert status == 200
    finally:
        hold.set()
        httpd.shutdown()
        httpd.server_close()


def test_grid_route_writes_a_plan_and_does_not_snap_or_prepare(tmp_path, monkeypatch):
    called = []
    monkeypatch.setattr(studio_mod, "snap_map", lambda *a, **k: called.append("snap"))
    monkeypatch.setattr(studio_mod, "prepare_run", lambda *a, **k: called.append("prepare"))
    job = _grid_land(tmp_path)
    before = (job / "scale" / "background_snapped.png").read_bytes()
    studio = Studio(tmp_path)
    httpd, base = _server(studio)
    try:
        status, body, _ = _request(f"{base}/api/studio/grid", {
            "name": "icegrid", "cols": 2, "rows": 2, "region": "Ice", "name_prefix": "Floe",
            "overlap_buffer": 4, "crop_margin": 1,
        })
        assert status == 200, body
        snapshot = _wait(studio)
        assert snapshot["error"] is None, snapshot
    finally:
        httpd.shutdown()
        httpd.server_close()

    assert called == []
    assert (job / "plan.csv").is_file()
    assert (job / "plan_overlay.png").is_file()
    grid = json.loads((job / "grid.json").read_text(encoding="utf-8"))
    assert grid["levels"] >= 1 and grid["cols"] == 2
    assert not (job / "run.json").exists()
    assert (job / "scale" / "background_snapped.png").read_bytes() == before


def _world(tmp_path: Path, linux_paths: bool = False) -> Path:
    """A world run with chunks 01 (accepted), 02 (accepted, split into 2 levels), 03 (no art)."""
    frost = tmp_path / "levels" / "Frostreach"
    frost.mkdir(parents=True)
    Image.new("RGB", (40, 30), (50, 60, 70)).save(frost / "world.png")
    (frost / "plan25.csv").write_text(
        "id,name\n01,Western Wallfoot\n02,Glacial Basin\n03,Pale Uplands\n", encoding="utf-8"
    )
    root = tmp_path / "generated" / "world_levels" / "frost"
    for chunk in ("01", "02"):
        accepted = root / "levels" / chunk / "accepted"
        accepted.mkdir(parents=True)
        Image.new("RGB", (32, 24), (90, 70, 40)).save(accepted / "image.png")
    (root / "levels" / "03").mkdir(parents=True)
    base = "/home/fresh/projects/Pixel-Realm-Combat-Heroes-public" if linux_paths else str(tmp_path)
    (root / "config.resolved.json").write_text(json.dumps({
        "world_map": f"{base}/levels/Frostreach/world.png",
        "level_plan": f"{base}/levels/Frostreach/plan25.csv",
        "output_root": f"{base}/generated/world_levels/frost",
        "scale": {"pixels_per_world_pixel": 5},
    }), encoding="utf-8")
    (root / "run.json").write_text(json.dumps({"levels": {}}), encoding="utf-8")
    split = root / "subs" / "02"
    for level in ("01", "02"):
        (split / "levels" / level).mkdir(parents=True)
    accepted = split / "levels" / "02" / "accepted"
    accepted.mkdir()
    Image.new("RGB", (16, 12), (10, 20, 30)).save(accepted / "image.png")
    (split / "plan.csv").write_text("id,name\n01,Region 1\n02,Region 2\n", encoding="utf-8")
    (split / "config.resolved.json").write_text(json.dumps({"scale": {"pixels_per_world_pixel": "2"}}), encoding="utf-8")
    (split / "split_manifest.json").write_text("{}", encoding="utf-8")
    (split / "run.json").write_text(json.dumps({"levels": {"01": {}, "02": {}}}), encoding="utf-8")
    return root


def test_world_lists_its_chunks_and_each_split_level(tmp_path):
    _world(tmp_path, linux_paths=True)
    cells = tmp_path / "generated" / "world_levels" / "frost_02_02"
    cells.mkdir()
    (cells / "studio.json").write_text(json.dumps({"source_run": "frost/subs/02", "source_level": "02"}), encoding="utf-8")
    (cells / "run.json").write_text("{}", encoding="utf-8")
    studio = Studio(tmp_path)

    worlds = studio.list_worlds()["worlds"]
    assert [w["name"] for w in worlds] == ["frost"]  # the cell folder is not a world
    assert worlds[0]["found"] and worlds[0]["world_map"] == "world.png"  # Linux path found here

    chunks = {c["id"]: c for c in studio.chunks("frost")["chunks"]}
    assert chunks["01"]["name"] == "Western Wallfoot" and chunks["01"]["accepted"] and not chunks["01"]["split"]
    assert not chunks["03"]["accepted"]
    levels = chunks["02"]["levels"]
    assert chunks["02"]["split_run"] == "frost/subs/02"
    assert [(l["id"], l["name"], l["accepted"]) for l in levels] == [("01", "Region 1", False), ("02", "Region 2", True)]
    assert levels[1]["cells"] == ["frost_02_02"] and levels[0]["cells"] == []


def test_split_writes_a_local_config_then_prepares_the_split(tmp_path, monkeypatch):
    root = _world(tmp_path, linux_paths=True)
    seen = {}

    def fake_split(config, chunk_ids):
        seen["config"] = config
        seen["chunks"] = chunk_ids
        return {"results": [{"child_config": str(root / "subs" / "01" / "config.json"), "sub_level_count": 3}]}

    monkeypatch.setattr("tools.painted_map_pipeline.world_levels.splitter.split_run", fake_split)
    monkeypatch.setattr(studio_mod, "load_config", lambda path: Path(path))
    monkeypatch.setattr(studio_mod, "prepare_run", lambda config: seen.setdefault("prepared", config))
    studio = Studio(tmp_path)

    with pytest.raises(ValueError, match="no accepted art"):
        studio.split("frost", "03")
    with pytest.raises(ValueError, match="already split"):
        studio.split("frost", "02")
    studio.split("frost", "01", provider="grid")
    snapshot = _wait(studio)
    assert snapshot["error"] is None, snapshot
    assert snapshot["message"] == "split 01: 3 levels"
    assert seen["chunks"] == ["01"]
    assert seen["prepared"] == root / "subs" / "01" / "config.json"
    written = json.loads((root / "studio_split_config.json").read_text(encoding="utf-8"))
    assert written["world_map"] == str(tmp_path / "levels" / "Frostreach" / "world.png")
    assert written["output_root"] == str(root)
    assert written["split"]["proposer"]["provider"] == "grid"


def test_a_split_level_composes_and_scales_into_its_named_cell_folder(tmp_path, monkeypatch):
    _world(tmp_path)
    studio = Studio(tmp_path)
    assert studio.cell_name("frost/subs/02", "02") == "frost_02_02"
    with pytest.raises(ValueError):
        studio.cell_name("frost/subs/../02", "02")
    assert studio.compose_state("frost/subs/02", "02")["source"] == "accepted"

    def fake_bootstrap(source, out, **kwargs):
        out.mkdir(parents=True)
        return {"background_png": str(out / "background.png")}

    monkeypatch.setattr(studio_mod, "bootstrap_level", fake_bootstrap)
    studio.scale("frost/subs/02", "02", "")
    assert _wait(studio)["error"] is None
    source = json.loads((tmp_path / "generated" / "world_levels" / "frost_02_02" / "studio.json").read_text(encoding="utf-8"))
    assert (source["source_run"], source["source_level"]) == ("frost/subs/02", "02")


def test_the_log_is_live_and_a_failure_shows_its_trace(tmp_path):
    studio = Studio(tmp_path)
    step = threading.Event()

    def work():
        print("calling the image model")
        step.wait(5)
        raise RuntimeError("model refused the prompt")

    studio.start("compose x 01", work)
    for _ in range(100):
        if "calling the image model" in studio.status()["log"]:
            break
        time.sleep(0.02)
    status = studio.status()
    assert status["running"] and "calling the image model" in status["log"] and "elapsed" in status
    step.set()
    snapshot = _wait(studio)
    assert snapshot["error"] == "RuntimeError: model refused the prompt"
    log = "\n".join(studio.status()["log"])
    assert "Traceback" in log and "model refused the prompt" in log


def test_the_key_comes_from_the_clipboard_and_is_never_returned(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    studio = Studio(tmp_path)
    monkeypatch.setattr(studio_mod, "read_clipboard", lambda: "not a key")
    with pytest.raises(ValueError, match="does not hold"):
        studio.set_key()
    secret = "sk-" + "x" * 40
    monkeypatch.setattr(studio_mod, "read_clipboard", lambda: secret)
    httpd, base = _server(studio)
    try:
        status, body, _ = _request(f"{base}/api/studio/key", {})
        assert status == 200 and secret.encode() not in body
        assert studio.status()["openai_key"] is True
    finally:
        httpd.shutdown()
        httpd.server_close()
    import os
    assert os.environ["OPENAI_API_KEY"] == secret


def test_the_page_remembers_where_it_was(tmp_path):
    studio = Studio(tmp_path)
    httpd, base = _server(studio)
    try:
        status, _, _ = _request(f"{base}/api/studio/state", {"world": "frost", "chunk": "07", "level": "02", "step": "grid", "x": "y"})
        assert status == 200
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert Studio(tmp_path).state() == {"world": "frost", "chunk": "07", "level": "02", "step": "grid"}


def test_the_front_page_is_the_studio_and_review_links_back(tmp_path):
    studio = Studio(tmp_path)
    httpd, base = _server(studio)
    try:
        status, body, _ = _request(f"{base}/")
        assert status == 200 and b"Level studio" in body
        status, body, _ = _request(f"{base}/review")
        assert status == 200 and b"Level review" in body and b"Steps" in body
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_scale_comes_from_the_world_scale_and_the_grid_fits_the_model(tmp_path):
    _world(tmp_path)
    studio = Studio(tmp_path)
    # split level 02 is 16x12 px; the chain is 5 x 2 = 10 level px per world-map px
    plan = studio.scale_plan("frost/subs/02", "02", 70)
    assert plan["level_px_per_world_px"] == 10.0
    assert plan["world_px"] == [1.6, 1.2]
    assert plan["map_px"] == [150, 150]  # 112 x 84 rounded to whole 150 px game tiles
    with pytest.raises(ValueError, match="world scale"):
        studio.scale_plan("frost/subs/02", "02", 0)


def test_auto_grid_matches_the_documented_canvases():
    # GRID_PLAN_NOTES: 6x5 at 550 (18150x9900) has a 3344x2288 canvas
    assert studio_mod._cell_canvas(18150, 9900, 6, 5) == (3344, 2288)
    grid = studio_mod.auto_grid(19800, 10800)
    assert studio_mod.fits_model(*grid["canvas"])
    assert (grid["cols"], grid["rows"]) == (7, 5) and grid["canvas"] == [3152, 2480]
    assert not studio_mod.fits_model(*studio_mod._cell_canvas(19800, 10800, 6, 5))