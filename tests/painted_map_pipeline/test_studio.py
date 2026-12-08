"""The level studio, without a paid image call and without a browser."""

from __future__ import annotations

import csv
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


def test_compose_builds_the_prompt_from_its_layers(tmp_path, monkeypatch):
    from tools.painted_map_pipeline.world_levels import compose_prompts

    root = _source(tmp_path)
    monkeypatch.setattr(
        "tools.painted_map_pipeline.world_levels.compose.edit_image",
        lambda **kwargs: Image.new("RGB", (kwargs["width"], kwargs["height"]), (20, 80, 40)).save(
            kwargs["output_path"]) or {},
    )
    studio = Studio(tmp_path)
    httpd, base = _server(studio)
    box = root / "levels" / "07" / "composed"
    try:
        layers = {"addons": ["mountains"], "level": "Snow in the north."}
        status, body, _ = _request(f"{base}/api/studio/compose", {
            "run": "src", "level": "07", "prompt": "ignored when layers are sent", "layers": layers,
            "quality": "low", "player_px": None,
        })
        assert status == 200, body
        assert _wait(studio)["error"] is None
        sent = (box / "prompt_from_studio.txt").read_text(encoding="utf-8").strip()
        assert sent == compose_prompts.build(["mountains"], "Snow in the north.")
        lib = compose_prompts.library()
        assert sent.startswith(lib["base"]["head"]) and sent.endswith(lib["base"]["tail"])
        assert json.loads((box / "prompt_layers.json").read_text(encoding="utf-8")) == layers

        status, body, _ = _request(f"{base}/api/studio/compose?run=src&level=07")
        state = json.loads(body)
        assert state["layers"] == layers and [a["key"] for a in state["library"]["addons"]] == [
            a["key"] for a in lib["addons"]]

        status, body, _ = _request(f"{base}/api/studio/compose", {
            "run": "src", "level": "07", "layers": {"addons": ["lava"]}, "quality": "low", "player_px": None,
        })
        assert status == 400 and b"no such add-on: lava" in body
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_the_compose_layers_never_ask_for_pixels():
    """'pixel-art' or pixel sizes in a compose prompt turned 07/01's rock into 3-4 px blocks (2026-12-06)."""
    from tools.painted_map_pipeline.world_levels import compose_prompts

    lib = compose_prompts.library()
    texts = [lib["base"]["head"], lib["base"]["tail"], *(item["text"] for item in lib["addons"])]
    for text in texts:
        assert text.isascii()
        assert "pixel-art" not in text.lower() and "pixel art" not in text.lower(), text
        assert not __import__("re").search(r"\d+\s*(px|pixel)", text.lower()), text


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


# -- Leonardo upscaler as a cell model (PLAN_leo_cells.md) ---------------------------------------


def test_leonardo_grid_for_07_02_rounds_to_the_factor_and_fits_105_mp():
    spec = studio_mod.cell_spec("leonardo", 6, 1, 256)
    assert spec["overlap"] == 1536 and spec["multiple"] == 96
    grid = studio_mod.auto_grid(23250, 12750, spec)
    w, h = grid["canvas"]
    assert w % 96 == 0 and h % 96 == 0
    assert grid["send_size"] == [w // 6, h // 6] and all(v % 16 == 0 for v in grid["send_size"])
    assert grid["return_size"] == [w, h] and w * h <= 105_000_000
    # gpt-image-2 keeps today's grid
    assert studio_mod.auto_grid(19800, 10800) == studio_mod.auto_grid(19800, 10800, studio_mod.cell_spec())
    assert studio_mod.auto_grid(19800, 10800)["canvas"] == [3152, 2480]


def test_leonardo_settings_are_checked():
    with pytest.raises(ValueError, match="factor"):
        studio_mod.cell_spec("leonardo", 5)
    with pytest.raises(ValueError, match="detail"):
        studio_mod.cell_spec("leonardo", 6, 5)
    with pytest.raises(ValueError, match="creativity"):
        studio_mod.cell_spec("leonardo", 6, 1, None, "wild")
    with pytest.raises(ValueError, match="cell model"):
        studio_mod.cell_spec("dall-e")
    assert studio_mod.default_factor(23250, 3648) == 6


def test_level_width_in_tiles_sets_the_world_scale(tmp_path):
    _world(tmp_path)
    studio = Studio(tmp_path)
    # level 02 is 1.6 x 1.2 world-map px: 3 tiles wide = 281.25 game px per world-map px
    by_tiles = studio.scale_plan("frost/subs/02", "02", width_tiles=3)
    assert by_tiles["tiles"] == [3, 2] and by_tiles["world_scale"] == pytest.approx(281.25)
    by_scale = studio.scale_plan("frost/subs/02", "02", 281.25)
    assert by_scale["tiles"] == [3, 2] and by_scale["map_px"] == by_tiles["map_px"] == [450, 300]
    leo = studio.scale_plan("frost/subs/02", "02", 281.25, model="leonardo")
    assert leo["cell_model"] == "leonardo" and leo["cell"]["factor"] == leo["default_factor"]


def _leo_land(tmp_path: Path) -> Path:
    """A 960x576 map that is all land, as the snap leaves it."""
    scale = tmp_path / "generated" / "world_levels" / "leogrid" / "scale"
    scale.mkdir(parents=True)
    Image.new("RGB", (960, 576), (200, 180, 120)).save(scale / "background_snapped.png")
    (scale / "landmass_polygon.json").write_text(json.dumps({
        "polygon": [[1, 1], [958, 1], [958, 574], [1, 574]],
    }), encoding="utf-8")
    (scale.parent / "studio.json").write_text(json.dumps({"map_px": [960, 576]}) + "\n", encoding="utf-8")
    return scale.parent


def test_leonardo_grid_uses_the_padding_and_rounds_the_real_canvas(tmp_path, monkeypatch):
    job = _leo_land(tmp_path)
    studio = Studio(tmp_path)
    info = studio.write_grid("leogrid", 2, 1, model="leonardo", factor=2, detail=1, padding=8)
    w, h = info["canvas"]
    assert w % 32 == 0 and h % 32 == 0  # 16 x factor 2
    assert info["overlap_buffer"] == 16 and info["send_size"] == [w // 2, h // 2]
    with (job / "plan.csv").open() as handle:
        assert {row["overlap_buffer_px"] for row in csv.DictReader(handle)} == {"16"}
    grid = json.loads((job / "grid.json").read_text(encoding="utf-8"))
    assert grid["cell_model"] == "leonardo" and grid["upscale_factor"] == 2 and grid["padding_sent_px"] == 8
    monkeypatch.setattr(studio_mod, "UPSCALE_MAX_PIXELS", 1000)
    with pytest.raises(ValueError, match=r"1,000 px"):
        studio.write_grid("leogrid", 2, 1, model="leonardo", factor=2, detail=1, padding=8)
    assert not (job / "grid.json").exists()


def _fake_leonardo(monkeypatch, *, factor: int, wrong: bool = False) -> dict:
    """Leonardo's API without the network: upload keeps the picture, the result is it x factor."""
    from tools.painted_map_pipeline import leonardo_api

    seen: dict = {"uploads": [], "requests": [], "downloads": []}
    monkeypatch.setenv("LEONARDO_API_KEY", "test-key-not-real")

    def upload(path, config):
        with Image.open(path) as opened:
            seen["uploads"].append((Path(path).suffix, opened.format, opened.size, opened.copy()))
        return "up1"

    def request_json(method, url, key, payload=None, timeout=120):
        seen["requests"].append((method, url, payload))
        if method == "POST":
            return {"generate": {"generationId": "g1", "cost": {"unit": "DOLLARS", "amount": 0.25}}}
        return {"generations_by_pk": {"status": "COMPLETE", "generated_images": [{
            "url": "https://upload", "generated_image_variation_generics": [{"url": "https://result"}]}]}}

    def download(url, out, timeout=120):
        seen["downloads"].append(url)
        image = seen["uploads"][-1][3]
        size = (image.width * factor + (8 if wrong else 0), image.height * factor)
        image.convert("RGB").resize(size).save(out, format="JPEG")  # Leonardo sends JPEG bytes

    monkeypatch.setattr(leonardo_api, "upload_init_image", upload)
    monkeypatch.setattr(leonardo_api, "_request_json", request_json)
    monkeypatch.setattr(leonardo_api, "download_url", download)
    return seen


def _leo_config(factor: int, divisor: int, size) -> dict:
    return {"provider": "leonardo", "api_version": "v2", "model": "aurora-upscaler-creative",
            "upscale_factor": factor, "detail_divisor": divisor, "creativity": "low",
            "width": size[0], "height": size[1], "poll_interval_seconds": 0}


def test_leonardo_client_sends_the_shrunk_canvas_and_takes_the_variation(tmp_path, monkeypatch):
    from tools.painted_map_pipeline.image_client import make_image_client

    seen = _fake_leonardo(monkeypatch, factor=3)
    canvas = tmp_path / "input.png"
    Image.new("RGBA", (288, 192), (10, 200, 30, 255)).save(canvas)
    previous = tmp_path / "previous_attempt.png"
    Image.new("RGB", (288, 192)).save(previous)
    out = tmp_path / "generated.png"
    result = make_image_client(_leo_config(3, 2, (288, 192))).generate("not sent", [str(canvas), str(previous)], str(out))
    # sent: C / (F x k) = 288x192 / 6, PNG, only the input canvas
    assert [(s, f, size) for s, f, size, _ in seen["uploads"]] == [(".png", "PNG", (48, 32))]
    method, url, body = seen["requests"][0]
    assert method == "POST" and url.endswith("/v2/generations")
    assert body == {"model": "aurora-upscaler-creative", "public": False, "parameters": {
        "width": 48, "height": 32, "upscale_factor": 3, "creativity": "low",
        "guidances": {"image_reference": [{"image": {"id": "up1", "type": "UPLOADED"}}]}}}
    assert "prompt" not in json.dumps(body)
    assert seen["downloads"] == ["https://result"]  # the variation, not the upload
    with Image.open(out) as written:
        assert written.format == "PNG" and written.size == (288, 192)  # returned 144x96 (D 1/2), enlarged to C
    assert result["returned_size_leonardo"] == [144, 96] and result["cost_usd"] == 0.25
    assert result["prompt_sent"] is False


def test_leonardo_client_refuses_a_wrong_returned_size(tmp_path, monkeypatch):
    from tools.painted_map_pipeline.image_client import ImageClientError, make_image_client

    _fake_leonardo(monkeypatch, factor=2, wrong=True)
    canvas = tmp_path / "input.png"
    Image.new("RGB", (128, 64)).save(canvas)
    with pytest.raises(ImageClientError, match=r"returned 136x64, expected 128x64"):
        make_image_client(_leo_config(2, 1, (128, 64))).generate("", [str(canvas)], str(tmp_path / "g.png"))


def test_a_leonardo_cell_runs_through_prepare_job_backend_and_ingest(tmp_path, monkeypatch):
    """The whole cell flow on an all-land map (the cells' polygons nearly fill their canvases)."""
    from tools.painted_map_pipeline.world_levels.generation_backend import make_generation_backend
    from tools.painted_map_pipeline.world_levels.job_builder import create_job
    from tools.painted_map_pipeline.world_levels.package_refresher import refresh_level
    from tools.painted_map_pipeline.world_levels.result_ingest import ingest_result

    job_dir = _leo_land(tmp_path)
    studio = Studio(tmp_path)
    info = studio.write_grid("leogrid", 2, 1, model="leonardo", factor=2, detail=1, padding=8)
    studio.prepare("leogrid")
    snapshot = _wait(studio)
    assert snapshot["error"] is None, snapshot
    config = json.loads((job_dir / "config.json").read_text(encoding="utf-8"))
    generation = config["generation"]
    assert generation["provider"] == "leonardo" and generation["model"] == "aurora-upscaler-creative"
    assert (generation["upscale_factor"], generation["detail_divisor"], generation["creativity"]) == (2, 1, "low")
    assert generation["mask_edits"] is True and generation["renderer"] == "warp"
    assert [config["canvas"]["width"], config["canvas"]["height"]] == info["canvas"]

    seen = _fake_leonardo(monkeypatch, factor=2)
    refresh_level(job_dir, "01")
    job = create_job(job_dir, "01")
    output = make_generation_backend(dict(generation, poll_interval_seconds=0)).generate(job)
    assert seen["uploads"][0][2] == tuple(v // 2 for v in info["canvas"])
    with Image.open(output) as written:
        assert list(written.size) == info["canvas"]
    result = json.loads((job.directory / "generation_result.json").read_text(encoding="utf-8"))
    assert result["cost_usd"] == 0.25 and not result.get("size_mismatch")
    ingest_result(job_dir, "01", output, attempt=job.attempt)


def test_build_refuses_a_map_that_is_not_the_level_size(tmp_path):
    from tools.painted_map_pipeline.world_levels.review_web import ReviewPage

    root = tmp_path / "run"
    root.mkdir()
    (root / "studio.json").write_text(json.dumps({"map_px": [960, 576]}), encoding="utf-8")
    page = ReviewPage.__new__(ReviewPage)
    page.root = root
    page._check_map_size(Image.new("RGB", (960, 576)))
    with pytest.raises(ValueError, match=r"960x575.*960x576"):
        page._check_map_size(Image.new("RGB", (960, 575)))


def test_a_leonardo_cell_whose_land_fills_its_canvas_is_not_refused(tmp_path):
    """Why Leonardo runs with ``mask_edits`` on: off, the warp renderer reads the outline back from
    the pixels and refuses a cell whose polygon covers over 98% of its canvas. The upscaler keeps
    every pixel in place, so the polygon is the outline, as under gpt-image-2's mask."""
    from tools.painted_map_pipeline.world_levels.job_builder import create_job
    from tools.painted_map_pipeline.world_levels.package_refresher import refresh_level
    from tools.painted_map_pipeline.world_levels.renderers.base import PreflightRejected

    scale = tmp_path / "generated" / "world_levels" / "leofull" / "scale"
    scale.mkdir(parents=True)
    Image.new("RGB", (1024, 576), (200, 180, 120)).save(scale / "background_snapped.png")
    (scale / "landmass_polygon.json").write_text(json.dumps({
        "polygon": [[1, 1], [1022, 1], [1022, 574], [1, 574]]}), encoding="utf-8")
    job_dir = scale.parent
    (job_dir / "studio.json").write_text("{}\n", encoding="utf-8")
    studio = Studio(tmp_path)
    assert studio.write_grid("leofull", 1, 1, model="leonardo", factor=2, padding=8)["canvas"] == [1024, 576]
    studio.prepare("leofull")
    assert _wait(studio)["error"] is None
    refresh_level(job_dir, "01")
    create_job(job_dir, "01")
    resolved = job_dir / "config.resolved.json"
    config = json.loads(resolved.read_text(encoding="utf-8"))
    config["generation"]["mask_edits"] = False
    resolved.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(PreflightRejected, match="covers"):
        create_job(job_dir, "01")


def test_the_page_keeps_a_cell_folder_typed_in(tmp_path):
    studio = Studio(tmp_path)
    kept = studio.save_state({"world": "frost", "chunk": "07", "level": "02", "step": "grid", "cell": "frost_07_02_leo"})
    assert kept["cell"] == "frost_07_02_leo" and Studio(tmp_path).state()["cell"] == "frost_07_02_leo"
    with pytest.raises(ValueError):
        studio.save_state({"cell": "../elsewhere"})
