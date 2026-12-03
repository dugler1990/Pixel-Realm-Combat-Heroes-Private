"""The level review page, without a browser: a fake orchestrate call, a real run on disk."""

from __future__ import annotations

import io
import json
import shutil
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from test_world_levels import _write_fixture
from tools.painted_map_pipeline.world_levels.config import load_config
from tools.painted_map_pipeline.world_levels.job_builder import canvas_asset, create_job
from tools.painted_map_pipeline.world_levels.package_builder import prepare_run
from tools.painted_map_pipeline.world_levels.package_refresher import refresh_level
from tools.painted_map_pipeline.world_levels.result_ingest import ingest_result
from tools.painted_map_pipeline.world_levels.review_run import (
    CommandFailed,
    attempt_of,
    reingest_args,
)
from tools.painted_map_pipeline.world_levels.review_web import (
    REPO,
    ReviewPage,
    _call_here,
    _OwnPortServer,
    dispatch,
    make_handler,
)
from tools.painted_map_pipeline.world_levels.state_store import read_json


class FakeCall:
    """Records each orchestrate command; answers with ``payload`` or raises ``refuse``."""

    def __init__(self, payload=None, refuse=None):
        self.calls: list[tuple[list[str], dict]] = []
        self.payload = payload or {}
        self.refuse = refuse

    def __call__(self, *args, **kwargs):
        self.calls.append((list(args), kwargs))
        if self.refuse:
            raise CommandFailed(self.refuse)
        return self.payload


def _run(tmp_path):
    """01 accepted; 02 with two attempts, each with its own generated.png."""
    config = load_config(_write_fixture(tmp_path))
    prepare_run(config)
    root = config.output_root
    refresh_level(root, "01")
    first = create_job(root, "01")
    ingest_result(root, "01", first.input_path, attempt=first.attempt, auto_accept=True)
    for _ in range(2):
        job = create_job(root, "02")
        shutil.copy2(job.input_path, job.directory / "generated.png")
    return root


def _page(tmp_path, call=None, **kwargs):
    root = _run(tmp_path)
    return ReviewPage(root, ["01", "02"], call=call or FakeCall(), **kwargs)


def _wait(page):
    for _ in range(200):
        if not page.run.running:
            return page.run.snapshot()
        time.sleep(0.02)
    raise AssertionError("the command never finished")


def test_reingest_args_match_the_console_and_carry_the_offset(tmp_path):
    args = reingest_args(tmp_path, "02", image="g.png", attempt=3, feather=8, align=True)
    assert args == ["ingest", str(tmp_path), "--level", "02", "--image", "g.png",
                    "--attempt", "3", "--feather", "8", "--align-colours"]
    shifted = reingest_args(tmp_path, "02", image="g.png", attempt=3, offset=(-3, 2), padding=False)
    assert shifted[-3:] == ["--padding", "none", "--padding-offset=-3,2"]


def test_attempt_of_reads_the_folder_name():
    assert attempt_of("x/attempts/attempt_012/placement_003.png") == 12
    assert attempt_of("x/jobs/attempt_002/generated.png") == 2
    assert attempt_of("x/accepted/image.png") is None


def test_place_runs_ingest_on_the_pinned_attempt_with_the_offset(tmp_path):
    call = FakeCall({"placement_path": "x/colour_align_001.png"})
    page = _page(tmp_path, call)
    info = page.level_info("02", 1)
    assert info["attempts"] == [1, 2] and info["attempt"] == 1

    page.place("02", {"attempt": 1, "feather": 0, "align": True, "padding": True, "offset": [2, -1]})
    assert _wait(page)["error"] is None

    args, kwargs = call.calls[0]
    raw = page.root / "levels" / "02" / "jobs" / "attempt_001" / "generated.png"
    assert args == reingest_args(page.root, "02", image=raw, attempt=1, align=True, offset=(2, -1))
    assert kwargs == {"fatal": False, "cwd": REPO}
    assert page.level_info("02")["settings"]["offset"] == [2, -1]
    assert page.level_info("02")["attempt"] == 1


def test_a_refused_place_leaves_the_settings_as_they_were(tmp_path):
    page = _page(tmp_path, FakeCall(refuse="warp refused: polygon fills the canvas"))
    before = dict(page.level_info("02", 2)["settings"])
    page.place("02", {"attempt": 2, "warp": True, "padding": True, "offset": [1, 1]})
    snapshot = _wait(page)
    assert snapshot["error"] == "REFUSED: warp refused: polygon fills the canvas"
    assert page.level_info("02", 2)["settings"] == before


def test_an_offset_on_a_frame_attempt_is_refused_before_any_command(tmp_path):
    call = FakeCall()
    page = _page(tmp_path, call)
    job_path = page.root / "levels" / "02" / "jobs" / "attempt_002" / "job.json"
    job = read_json(job_path)
    job["renderer"] = "frame"
    job_path.write_text(json.dumps(job), encoding="utf-8")
    with pytest.raises(ValueError, match="needs the warp renderer"):
        page.place("02", {"attempt": 2, "offset": [1, 0]})
    assert call.calls == []


def test_images_come_from_the_pinned_attempt(tmp_path):
    page = _page(tmp_path)
    assert page.image("02", "raw", 1).parent.name == "attempt_001"
    assert page.image("02", "raw", 2).parent.name == "attempt_002"


def test_the_padding_image_is_transparent_outside_the_mask(tmp_path):
    page = _page(tmp_path)
    with Image.open(__import__("io").BytesIO(page.padding_png("02", 1))) as opened:
        alpha = np.asarray(opened.convert("RGBA"))[..., 3]
    job_dir = page.root / "levels" / "02" / "jobs" / "attempt_001"
    with Image.open(canvas_asset(job_dir, "locked_mask")) as mask:
        assert np.array_equal(alpha, np.asarray(mask.convert("L")))
    assert alpha.any()


def test_generate_sends_the_retry_and_pins_the_new_attempt(tmp_path):
    call = FakeCall()
    page = _page(tmp_path, call, prompt_file="p.txt")
    produced = page.root / "levels" / "02" / "attempts" / "attempt_002" / "current.png"
    call.payload = {"results": [{"level_id": "02", "attempt": 2, "placement_path": str(produced)}]}
    page.generate("02", {"retry": True, "reason": "too dark", "image": "", "note": ""})
    assert _wait(page)["error"] is None
    args = call.calls[0][0]
    assert args == ["run", str(page.root), "--levels", "02", "--prompt-file", "p.txt",
                    "--retry-reason", "too dark"]
    assert page.level_info("02")["attempt"] == 2


def test_a_failed_generation_is_reported(tmp_path):
    page = _page(tmp_path, FakeCall({"results": [{"level_id": "02", "state": "failed",
                                                   "error": "missing API key"}]}))
    page.generate("02", {})
    assert _wait(page)["error"] == "ValueError: GENERATION FAILED: missing API key"


@pytest.fixture
def server(tmp_path):
    page = _page(tmp_path)
    httpd = _OwnPortServer(("127.0.0.1", 0), make_handler(page))
    thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    yield page, f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def _get(url, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, response.read(), response.headers
    except urllib.error.HTTPError as error:
        return error.code, error.read(), error.headers


def test_routes(server):
    page, base = server
    status, body, _ = _get(f"{base}/api/levels")
    assert status == 200 and [lv["id"] for lv in json.loads(body)["levels"]] == ["01", "02"]
    status, body, _ = _get(f"{base}/api/level/02?attempt=1")
    info = json.loads(body)
    assert status == 200 and info["attempt"] == 1 and info["has_padding"]
    status, body, headers = _get(f"{base}/api/level/02/image/padding?attempt=1&v=1")
    assert status == 200 and headers["Content-Type"] == "image/png" and body[:4] == b"\x89PNG"
    assert "max-age" in headers["Cache-Control"]
    assert _get(f"{base}/api/level/99")[0] == 404
    assert _get(f"{base}/api/level/02/image/raw")[0] == 400
    status, body, _ = _get(f"{base}/")
    assert status == 200 and b"Level review" in body and b"Build map" in body and b"Add to menu" in body
    assert b"Upscale" in body and b"upscale/connect" in body


def test_every_route_is_refused_while_a_command_runs(server):
    page, base = server
    page.run.start("02", "busy")
    try:
        for path, body in [("level/02/place", {"attempt": 1}), ("level/02/checks", {"attempt": 1}),
                           ("level/02/generate", {}), ("level/02/accept", {"attempt": 1}),
                           ("assemble", {}), ("menu", {}),
                           ("level/02?attempt=1", None)]:
            assert _get(f"{base}/api/{path}", body)[0] == 409, path
        status, body, _ = _get(f"{base}/api/progress")
        assert status == 200 and json.loads(body)["running"]
    finally:
        page.run.update(running=False)


def test_an_old_unlabelled_alignment_does_not_carry_the_old_method_over(tmp_path):
    page = _page(tmp_path)
    job_path = page.root / "levels" / "02" / "jobs" / "attempt_001" / "job.json"
    job = read_json(job_path)
    job.update({"placement_path": "x.png", "placement_align_colours": True,
                "placement_colour_alignment": {"strength": 1.0}})
    job_path.write_text(json.dumps(job), encoding="utf-8")
    assert page.level_info("02", 1)["settings"]["colour_method"] == "match"


def test_place_passes_the_swap_method_when_asked(tmp_path):
    call = FakeCall({"placement_path": "x/colour_align_001.png"})
    page = _page(tmp_path, call)
    page.place("02", {"attempt": 1, "align": True, "colour_method": "swap"})
    assert _wait(page)["error"] is None
    assert call.calls[0][0][-2:] == ["--colour-method", "swap"]


def test_the_in_process_call_returns_the_printed_json():
    def main(argv):
        print("working...")
        print(json.dumps({"placement_path": "/x/placement_003.png", "argv": argv}))
        print("open: /x/placement_003.png")

    payload = _call_here("ingest", "root", "--level", "06", main=main)
    assert payload == {"placement_path": "/x/placement_003.png",
                       "argv": ["ingest", "root", "--level", "06"]}


def test_the_in_process_call_turns_errors_and_exits_into_refusals():
    def stale(argv):
        raise ValueError("job context is stale; refresh and create a new job")

    def bad_flag(argv):
        raise SystemExit(2)

    def done(argv):
        raise SystemExit(0)

    with pytest.raises(CommandFailed, match="ValueError: job context is stale"):
        _call_here("ingest", main=stale)
    with pytest.raises(CommandFailed, match="ingest failed"):
        _call_here("ingest", main=bad_flag)
    assert _call_here("ingest", main=done) == {}


def test_generate_keeps_its_own_call_when_one_is_given(tmp_path):
    place_call, generate_call = FakeCall(), FakeCall(payload={"results": []})
    page = _page(tmp_path, call=place_call, generate_call=generate_call)
    page.generate("02", {})
    _wait(page)
    assert generate_call.calls and not place_call.calls


def test_the_fit_route_scores_an_offset_and_finds_the_best(tmp_path):
    page = _page(tmp_path)
    result = dispatch(page, "GET", ["level", "02", "fit"], {"attempt": ["1"], "offset": ["0,0"], "best": ["1"]}, {})
    assert set(result) == {"current", "best"}
    assert result["current"]["offset"] == [0, 0]
    assert result["best"]["missing_px"] <= result["current"]["missing_px"]
    holes = dispatch(page, "GET", ["level", "02", "image", "holes"], {"attempt": ["1"], "offset": ["5,0"]}, {})
    outline = dispatch(page, "GET", ["level", "02", "image", "outline"], {"attempt": ["1"]}, {})
    for png in (holes, outline):
        with Image.open(io.BytesIO(png)) as opened:
            assert opened.mode == "RGBA" and opened.size == tuple(page.level_info("02", 1)["raw_size"])


def _menu_page(tmp_path, **kwargs):
    published = {}

    def publish(png, slug, title, slot):
        published.update(png=Path(png), slug=slug, title=title, slot=slot)
        return {"level_number": 13, "slot": list(slot or (1, 3))}

    page = _page(
        tmp_path,
        publish=kwargs.get("publish", publish),
        slots=kwargs.get("slots", lambda repo: {(0, 0)}),
        existing=kwargs.get("existing", lambda repo, slug: None),
        assemble=kwargs.get("assemble"),
    )
    return page, published


def test_menu_info_lists_open_slots_and_an_existing_card(tmp_path):
    page, _ = _menu_page(tmp_path, existing=lambda repo, slug: (12, (1, 2)) if slug == "kept" else None)
    info = page.menu_info("kept")
    assert info["current"] == {"number": 12, "slot": [1, 2]}
    assert [0, 0] not in info["open"] and [1, 3] in info["open"]
    assert info["rows"] == 3 and info["columns"] == 4


def test_add_to_menu_uses_the_open_slot_and_an_existing_png(tmp_path):
    page, published = _menu_page(tmp_path)
    Image.new("RGB", (2, 2)).save(page.root / "assembled_world.png")
    page.add_to_menu({"slug": "bitter_floe_7x6_play", "name": "Bitter Floe", "slot": [1, 3]})
    done = _wait(page)
    assert done["error"] is None and "row 2, column 4" in done["message"]
    assert published["slot"] == (1, 3) and published["slug"] == "bitter_floe_7x6_play"
    assert published["title"] == "Bitter Floe"


def test_add_to_menu_refuses_a_taken_slot(tmp_path):
    page, published = _menu_page(tmp_path)
    with pytest.raises(ValueError, match="not open"):
        page.add_to_menu({"slug": "bitter_floe_7x6_play", "name": "Bitter Floe", "slot": [0, 0]})
    assert published == {}


def test_add_to_menu_keeps_the_slot_a_level_already_has(tmp_path):
    page, published = _menu_page(tmp_path, existing=lambda repo, slug: (12, (1, 2)))
    Image.new("RGB", (2, 2)).save(page.root / "assembled_world.png")
    page.add_to_menu({"slug": "bitter_floe_7x6_play", "name": "Bitter Floe", "slot": [2, 0]})
    assert _wait(page)["error"] is None
    assert published["slot"] is None


def test_add_to_menu_stitches_first_when_there_is_no_image(tmp_path):
    def assemble(root, *, fallback=True):
        assert fallback is True
        return Image.new("RGB", (4, 3), (1, 2, 3)), {"levels_placed": 1, "levels_total": 2, "missing": ["02"]}

    page, published = _menu_page(tmp_path, assemble=assemble)
    page.add_to_menu({"slug": "bitter_floe_7x6_play", "name": "Bitter Floe", "slot": [1, 3]})
    done = _wait(page)
    assert done["error"] is None and "02" in done["message"]
    assert published["png"].is_file()
    with Image.open(published["png"]) as opened:
        assert opened.size == (4, 3)


def test_build_map_writes_the_stitched_png_and_names_what_is_missing(tmp_path):
    image = Image.new("RGB", (4, 3), (1, 2, 3))

    def fake(root, *, fallback=True):
        assert Path(root) == page.root and fallback is True
        return image, {"levels_placed": 1, "levels_total": 2, "missing": ["02"], "placed": ["01"]}

    page = _page(tmp_path, assemble=fake)
    page.assemble_map()
    done = _wait(page)
    assert done["error"] is None
    assert "assembled_world.png" in done["message"] and "02" in done["message"]
    with Image.open(page.root / "assembled_world.png") as opened:
        assert opened.size == (4, 3)


def test_the_fit_is_refused_on_a_frame_attempt(tmp_path):
    page = _page(tmp_path)
    job_path = page.root / "levels" / "02" / "jobs" / "attempt_002" / "job.json"
    job = read_json(job_path)
    job["renderer"] = "frame"
    job_path.write_text(json.dumps(job), encoding="utf-8")
    with pytest.raises(ValueError, match="warp renderer"):
        page.fit("02", 2, "0,0", False)


# -- padding sources and postpone (PLAN_review_padding.md) ------------------------------------

def _padded_run(tmp_path):
    """01 accepted; 02 refreshed after that, so its attempt's padding comes from 01."""
    config = load_config(_write_fixture(tmp_path))
    prepare_run(config)
    root = config.output_root
    refresh_level(root, "01")
    first = create_job(root, "01")
    ingest_result(root, "01", first.input_path, attempt=first.attempt, auto_accept=True)
    refresh_level(root, "02")
    job = create_job(root, "02")
    shutil.copy2(job.input_path, job.directory / "generated.png")
    return root, job.attempt


def test_padding_sources_say_who_gives_padding_and_where(tmp_path):
    root, attempt = _padded_run(tmp_path)
    page = ReviewPage(root, ["01", "02"], call=FakeCall())
    two = dispatch(page, "GET", ["level", "02", "padding_sources"], {"attempt": [str(attempt)]}, {})
    assert [(s["id"], s["status"]) for s in two["sources"]] == [("01", "used")]
    assert two["used"] == 1 and two["accepted"] == 1 and two["later"] is False
    assert two["sources"][0]["pixels"] > 0 and two["sources"][0]["colour"].startswith("#")
    one = dispatch(page, "GET", ["level", "01", "padding_sources"], {}, {})
    assert [(s["id"], s["status"]) for s in one["sources"]] == [("02", "not done")]
    # the two cells see each other from opposite sides
    opposite = {"E": "W", "W": "E", "N": "S", "S": "N", "NE": "SW", "SW": "NE", "NW": "SE", "SE": "NW"}
    assert opposite[one["sources"][0]["side"]] == two["sources"][0]["side"]

    png = dispatch(page, "GET", ["level", "02", "image", "padding_map"], {}, {})
    picture = np.asarray(Image.open(io.BytesIO(png)))
    job = read_json(root / "levels" / "02" / "jobs" / f"attempt_{attempt:03d}" / "job.json")
    assert picture.shape[:2] == (job["canvas_size"][1], job["canvas_size"][0])
    # coloured exactly where 01's padding was pasted into 02
    locked = np.asarray(Image.open(canvas_asset(root / "levels" / "02" / "jobs" / f"attempt_{attempt:03d}",
                                                "locked_mask")).convert("L")) > 0
    assert (picture[..., 3] > 0)[locked].all()


def test_postpone_and_best_next(tmp_path):
    root, _ = _padded_run(tmp_path)
    page = ReviewPage(root, ["01", "02"], call=FakeCall())
    assert dispatch(page, "GET", ["best_next"], {}, {}) == {"id": "02", "accepted_neighbours": 1}
    assert dispatch(page, "POST", ["level", "02", "postpone"], {}, {"later": True})["later"] == ["02"]
    assert [lv["later"] for lv in page.level_list()["levels"]] == [False, True]
    assert read_json(root / "review_marks.json") == {"later": ["02"]}
    assert dispatch(page, "POST", ["level", "02", "postpone"], {}, {"later": False})["later"] == []
    assert not any(lv["later"] for lv in page.level_list()["levels"])


def test_padding_routes_answer_on_the_studio_too(tmp_path):
    from tools.painted_map_pipeline.world_levels.studio import Studio, make_handler as studio_handler

    root, attempt = _padded_run(tmp_path)
    studio = Studio(tmp_path)
    studio.review = ReviewPage(root, ["01", "02"], call=FakeCall())
    httpd = _OwnPortServer(("127.0.0.1", 0), studio_handler(studio))
    threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        for path in (f"/api/level/02/padding_sources?attempt={attempt}", "/api/level/02/image/padding_map",
                     "/api/best_next", "/api/upscale/status?level=02"):
            status, _, _ = _get(base + path)
            assert status == 200, path
        status, _, _ = _get(base + "/api/level/02/postpone", {"later": True})
        assert status == 200
    finally:
        httpd.shutdown()
        httpd.server_close()


# -- colours: drift, safe align, lasso areas (PLAN_colour_control.md) ----------------------------



@pytest.fixture
def small_padding(monkeypatch):
    """The fixture's cells are tiny: let their few padding pixels be enough to learn from."""
    from tools.painted_map_pipeline.world_levels import colour_align, colour_reference

    monkeypatch.setattr(colour_reference, "MIN_BIN", 1)
    monkeypatch.setattr(colour_align, "MIN_PAIRS", 1)
    monkeypatch.setattr(colour_align, "MIN_BIN_SAMPLES", 1)


AREA = [[2, 2], [30, 2], [30, 30], [2, 30]]


def test_place_passes_the_safe_settings_and_the_lasso_areas(tmp_path):
    page = _page(tmp_path, call := FakeCall())
    body = {"attempt": 1, "align": True, "colour_method": "safe", "colour_strength": 0.5,
            "colour_reach": 20, "colour_learn": "map"}
    page.place("02", body)
    _wait(page)
    args = call.calls[-1]
    text = " ".join(str(a) for a in args[0])
    assert "--colour-method safe --colour-strength 0.5 --colour-reach 20.0 --colour-learn map" in text
    assert "--colour-regions" not in text
    saved = page.save_regions("02", {"attempt": 1, "regions": [{"polygon": AREA, "mode": "leave"}]})
    assert saved["regions"][0]["strength"] == 1.0
    assert page.level_info("02", 1)["regions"] == saved["regions"]
    page.place("02", body)
    _wait(page)
    assert "--colour-regions" in " ".join(str(a) for a in call.calls[-1][0])
    assert page.level_info("02", 1)["settings"]["colour_learn"] == "map"


def test_a_bad_area_or_setting_is_refused(tmp_path):
    page = _page(tmp_path)
    for region in ({"polygon": AREA[:2], "mode": "leave"}, {"polygon": AREA, "mode": "paint"},
                   {"polygon": AREA, "mode": "cell", "cell": "01"}):
        with pytest.raises(ValueError):
            page.save_regions("02", {"attempt": 1, "regions": [region]})
    with pytest.raises(ValueError, match="learn from"):
        page.place("02", {"attempt": 1, "align": True, "colour_method": "safe", "colour_learn": "moon"})


def test_safe_places_for_real_with_padding_map_and_areas(tmp_path, small_padding):
    root, attempt = _padded_run(tmp_path)
    page = ReviewPage(root, ["01", "02"])
    page.save_regions("02", {"attempt": attempt, "regions": [
        {"polygon": AREA, "mode": "leave"},
        {"polygon": AREA, "mode": "cell", "cell": "01",
         "cell_polygon": [[0, 0], [10000, 0], [10000, 10000], [0, 10000]]}]})
    generated = root / "levels" / "02" / "jobs" / f"attempt_{attempt:03d}" / "generated.png"
    regions = root / "levels" / "02" / "attempts" / f"attempt_{attempt:03d}" / "colour_regions.json"
    for learn in ("padding", "both", "map"):
        ingest_result(root, "02", generated, attempt=attempt, align_colours=True, colour_method="safe",
                      colour_learn=learn, colour_regions=regions)
        job = read_json(root / "levels" / "02" / "jobs" / f"attempt_{attempt:03d}" / "job.json")
        done = job["placement_colour_alignment"]
        assert done["method"] == "safe" and done["learn"] == learn and len(done["regions"]) == 2
    assert page.level_info("02", attempt)["settings"]["colour_learn"] == "map"


def test_colour_routes_answer_on_both_servers(tmp_path, small_padding):
    from tools.painted_map_pipeline.world_levels.review_web import make_handler
    from tools.painted_map_pipeline.world_levels.studio import Studio, make_handler as studio_handler

    root, attempt = _padded_run(tmp_path)
    ingest_result(root, "02", root / "levels" / "02" / "jobs" / f"attempt_{attempt:03d}" / "generated.png",
                  attempt=attempt)
    page = ReviewPage(root, ["01", "02"], call=FakeCall())
    studio = Studio(tmp_path)
    studio.review = page
    for handler in (make_handler(page), studio_handler(studio)):
        httpd = _OwnPortServer(("127.0.0.1", 0), handler)
        threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        base = f"http://127.0.0.1:{httpd.server_address[1]}/api/level/02"
        ask = f"attempt={attempt}&offset=0,0"
        try:
            for path in (f"/colours?{ask}&which=raw", f"/colours?{ask}&which=result",
                         f"/image/colour_heat?{ask}&which=result",
                         f"/colour_shares?{ask}&reach=32&learn=padding",
                         f"/image/colour_preview?{ask}&reach=32&learn=both"):
                status, _, _ = _get(base + path)
                assert status == 200, path
            status, _, _ = _get(base.replace("/02", "/01") + "/image/accepted")
            assert status == 200
            for action, body in (("reference", {"use": False}), ("reference", {"use": True}),
                                 ("colour_regions", {"attempt": attempt, "regions": []})):
                status, _, _ = _get(f"{base}/{action}", body)
                assert status == 200, action
        finally:
            httpd.shutdown()
            httpd.server_close()


def test_drift_is_small_for_the_original_and_an_unticked_cell_does_not_teach(tmp_path):
    from tools.painted_map_pipeline.world_levels.colour_reference import ColourReference

    root, _ = _padded_run(tmp_path)
    reference = ColourReference(root)
    assert reference.teachers() == ["01"] and reference.teachers(but="01") == []
    original = Image.open(root / "levels" / "02" / "dense_template.png").convert("RGBA")
    score = reference.score("02", original)
    assert score["from_original"] == 0.0 and score["from_original_words"] == "no overall shift"
    assert score["from_map"] is None and score["cells"] == 1   # 3 accepted cells needed
    lighter = original.point(lambda v: min(255, int(v * 1.0) + 25))
    assert "lighter" in reference.score("02", lighter)["from_original_words"]
    reference.set_excluded("01", True)
    assert reference.teachers() == [] and reference.table().empty
    reference.set_excluded("01", False)
    assert reference.teachers() == ["01"]


# -- colours fixed by hand (colour_edits.py) ------------------------------------------------------


def _fix_run(tmp_path):
    """02 generated as its input made 30 lighter: land that is clearly off, padding from 01."""
    root, attempt = _padded_run(tmp_path)
    generated = root / "levels" / "02" / "jobs" / f"attempt_{attempt:03d}" / "generated.png"
    with Image.open(generated) as opened:
        picture = np.asarray(opened.convert("RGBA")).copy()
    land = picture[..., :3].sum(axis=2) > 0
    picture[..., :3][land] = np.clip(picture[..., :3][land].astype(int) + 30, 0, 255).astype(np.uint8)
    Image.fromarray(picture).save(generated)
    return root, attempt, generated


def _placed(root, attempt, generated, **kwargs):
    return np.asarray(Image.open(
        ingest_result(root, "02", generated, attempt=attempt, **kwargs)["placement_path"]).convert("RGB")).astype(int)


def _land(page, attempt):
    """A spot of the new cell the model drew on."""
    fixer = page._fixer("02", {"attempt": attempt})[0]
    ys, xs = np.where(fixer._new > 0.9)
    k = len(ys) // 2
    return [float(xs[k] * 4 + 2), float(ys[k] * 4 + 2)]


def test_a_fix_places_what_the_live_picture_shows_and_is_kept(tmp_path):
    root, attempt, generated = _fix_run(tmp_path)
    page = ReviewPage(root, ["01", "02"], call=(call := FakeCall()))
    ask = {"attempt": attempt, "feather": 4}
    point = _land(page, attempt)
    picked = page.fix_pick("02", {**ask, "source": "drawn", "point": point})
    fix = {"colour": picked["colour"], "alike": 20, "do": "match", "target": [60, 150, 100]}
    saved = page.save_fixes("02", {"attempt": attempt, "fixes": [fix, {"colour": picked["colour"]}]})["fixes"]
    assert len(saved) == 1 and saved[0]["strength"] == 1.0   # one still being made is not saved
    info = page.level_info("02", attempt)
    assert len(info["fixes"]) == 1 and info["fixes_placed"] == []
    page.place("02", ask)
    _wait(page)
    assert "--colour-edits" in [str(a) for a in call.calls[-1][0]]

    before = _placed(root, attempt, generated, feather=4)
    edits = page._fixes_path("02", attempt)
    after = _placed(root, attempt, generated, feather=4, colour_edits=edits)
    assert (before != after).any()
    assert len(page.level_info("02", attempt)["fixes_placed"]) == 1
    from tools.painted_map_pipeline.world_levels.colour_edits import check_fixes

    shown = page._fixed("02", ask, check_fixes([fix]))[1].astype(int)
    assert np.abs(shown - after).max() <= 1
    live = page.fix_preview("02", {**ask, "fixes": [fix], "show": 0})
    assert live["outline_from"].startswith("data:image/png") and live["outline_to"].startswith("data:image/png")
    assert (_placed(root, attempt, generated, feather=4, colour_edits=edits) == after).all()
    locked = np.asarray(Image.open(canvas_asset(generated.parent, "locked_mask")).convert("L")) > 0
    plain = _placed(root, attempt, generated, colour_edits=edits)
    padding = np.asarray(Image.open(canvas_asset(generated.parent, "locked_pixels")).convert("RGB"))
    assert (plain[locked] == padding[locked]).all()


def test_a_fix_works_with_no_padding(tmp_path):
    config = load_config(_write_fixture(tmp_path))
    prepare_run(config)
    root = config.output_root
    refresh_level(root, "02")
    job = create_job(root, "02")
    generated = job.directory / "generated.png"
    shutil.copy2(job.input_path, generated)
    page = ReviewPage(root, ["01", "02"], call=FakeCall())
    picked = page.fix_pick("02", {"attempt": job.attempt, "point": _land(page, job.attempt)})
    page.save_fixes("02", {"attempt": job.attempt, "fixes": [
        {"colour": picked["colour"], "do": "match", "target": [60, 150, 100]}]})
    before = _placed(root, job.attempt, generated)
    assert (before != _placed(root, job.attempt, generated,
                              colour_edits=page._fixes_path("02", job.attempt))).any()


def test_fix_routes_answer_on_both_servers(tmp_path):
    from tools.painted_map_pipeline.world_levels.studio import Studio, make_handler as studio_handler

    root, attempt, _ = _fix_run(tmp_path)
    page = ReviewPage(root, ["01", "02"], call=FakeCall())
    point = _land(page, attempt)
    studio = Studio(tmp_path)
    studio.review = page
    for handler in (make_handler(page), studio_handler(studio)):
        httpd = _OwnPortServer(("127.0.0.1", 0), handler)
        threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        base = f"http://127.0.0.1:{httpd.server_address[1]}/api/level/02"
        fix = {"polygon": AREA, "do": "leave"}
        try:
            for action, body in (("fix_pick", {"point": point}), ("fix_pick", {"point": point, "source": "shown"}),
                                 ("fix_preview", {"fixes": [fix], "show": 0, "before": True}),
                                 ("colour_fixes", {"fixes": [fix]})):
                status, _, _ = _get(f"{base}/{action}", {"attempt": attempt, **body})
                assert status == 200, action
            for body in ({"point": [-5, 0]}, {"point": point, "source": "02"}):
                status, _, _ = _get(f"{base}/fix_pick", {"attempt": attempt, **body})
                assert status in (400, 404)
        finally:
            httpd.shutdown()
            httpd.server_close()


def test_a_bad_fix_is_refused(tmp_path):
    page = _page(tmp_path)
    for fix in ({"do": "leave"}, {"colour": [1, 2, 3], "do": "match"}, {"colour": [1, 2], "do": "leave"},
                {"polygon": AREA[:2], "do": "leave"}, {"colour": [1, 2, 3], "do": "paint"}):
        with pytest.raises(ValueError):
            page.save_fixes("02", {"attempt": 1, "fixes": [fix]})


class _SeamPod:
    """A fake pod for the blend: answers the probe, the install check and the run; the result is
    the picture it was sent, 9 lighter in the band (so the test sees what changed)."""

    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.scripts: list[str] = []

    def run(self, script, timeout=None):
        self.scripts.append(script)
        if "nvidia-smi" in script:
            return "CONNECTED\n"
        if "SETUP_OK ]; then echo READY; else" in script:
            return "READY\n"
        if "seam_pod.py" in script and "venv/bin/python" in script:
            return "PIECE 1/1\nSEAM_OK\n"
        return ""

    def put(self, local, remote):
        self.files[remote] = Path(local).read_bytes()

    def get(self, remote, local):
        job = remote.rsplit("/", 1)[0]
        picture = np.asarray(Image.open(io.BytesIO(self.files[f"{job}/picture.png"])).convert("RGB")).astype(int)
        weight = np.asarray(Image.open(io.BytesIO(self.files[f"{job}/weight.png"])).convert("L")) > 0
        picture[weight] += 9
        Path(local).parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(np.clip(picture, 0, 255).astype(np.uint8)).save(local)


def test_blend_colour_step_seam_pass_and_use(tmp_path):
    import json as _json

    root, attempt, generated = _fix_run(tmp_path)
    pod = _SeamPod()
    page = ReviewPage(root, ["01", "02"], call=FakeCall(), remote_factory=lambda target: pod)
    ask = {"attempt": attempt, "feather": 0, "padding": True}
    with pytest.raises(ValueError, match="Connect to the pod"):
        page.blend_run("02", ask)
    key = tmp_path / "id_ed25519"
    key.write_text("not a key", encoding="utf-8")
    page.connect_pod({"ssh": f"ssh root@203.0.113.5 -p 22 -i {key}", "install": False})
    _wait(page)
    assert page.pod.snapshot()["connected"] and not any("git clone" in s for s in pod.scripts)

    page.blend_run("02", ask)
    done = _wait(page)
    assert not done.get("error"), done
    files = page.level_info("02", attempt)["blend"]
    assert files["colour"] and files["blended"] and files["made"]["seam"]["size"] == 2
    folder = page._blend_dir("02", attempt)
    colour = np.asarray(Image.open(folder / "colour.png").convert("RGB")).astype(int)
    blended = np.asarray(Image.open(folder / "blended.png").convert("RGB")).astype(int)
    locked = np.asarray(Image.open(canvas_asset(generated.parent, "locked_mask")).convert("L")) > 0
    padding = np.asarray(Image.open(canvas_asset(generated.parent, "locked_pixels")).convert("RGB")).astype(int)
    assert (colour[locked] == padding[locked]).all()               # the padding exactly as it was
    before = _placed(root, attempt, generated)
    cell = ~locked & (before.sum(axis=2) > 0)
    # 02 was drawn 30 lighter than its padding's neighbour: the colour step takes it back toward it.
    assert colour[cell].mean() < before[cell].mean()
    assert _json.loads(pod.files["/workspace/seam_blend/job/settings.json"])["strength"] == 0.4

    page.blend_use("02", {"attempt": attempt, "which": "blended"})
    job = _json.loads((generated.parent / "job.json").read_text())
    assert Path(job["placement_path"]).name == "blend_001.png" and job["placement_blend"]["seam"]["band"] == 160
    current = np.asarray(Image.open(Path(job["current_path"])).convert("RGB")).astype(int)
    assert (current == blended).all()
    assert not folder.exists()
    _placed(root, attempt, generated)                                 # a Re-place starts again
    assert _json.loads((generated.parent / "job.json").read_text())["placement_blend"] is None


def test_blend_colour_step_alone_needs_no_pod_and_padding(tmp_path):
    root, attempt, _ = _fix_run(tmp_path)
    page = ReviewPage(root, ["01", "02"], call=FakeCall())
    page.blend_colour("02", {"attempt": attempt, "padding": True})
    assert not _wait(page).get("error")
    assert page.level_info("02", attempt)["blend"]["colour"]
    page.blend_colour("02", {"attempt": attempt, "padding": False})
    assert "no padding" in _wait(page)["error"]
    page.blend_discard("02", {"attempt": attempt})
    assert page.level_info("02", attempt)["blend"]["colour"] is None


# -- the whole area (PLAN_review_whole_area.md) -----------------------------------------------

def test_the_area_places_the_source_map_and_every_outline_in_the_canvas(tmp_path):
    from PIL import ImageDraw

    from tools.painted_map_pipeline.world_levels.coordinates import ScaledSpace

    page = _page(tmp_path)
    area = page.level_info("02")["area"]
    config = read_json(page.root / "config.resolved.json")
    transform = read_json(page.root / "levels" / "02" / "manifest.json")["transform"]
    with Image.open(config["world_map"]) as world:
        size = world.size
    scaled = ScaledSpace(transform["scale"])
    assert [area["x"], area["y"]] == [transform["canvas_offset"][n] - transform["scaled_crop_origin"][n]
                                      for n in (0, 1)]
    assert (area["width"], area["height"]) == (scaled.coordinate(size[0]), scaled.coordinate(size[1]))
    assert sorted(level["id"] for level in area["levels"]) == sorted(read_json(page.root / "run.json")["levels"])

    # Not the same sum again: this level's outline, drawn on its canvas, is its own core mask.
    with Image.open(page.root / "levels" / "02" / "masks" / "core.png") as opened:
        core = np.asarray(opened.convert("L")) > 0
    drawn = Image.new("L", (core.shape[1], core.shape[0]), 0)
    mine = next(level for level in area["levels"] if level["id"] == "02")
    ImageDraw.Draw(drawn).polygon([tuple(point) for point in mine["points"]], fill=255)
    drawn = np.asarray(drawn) > 0
    assert core.any()
    assert (drawn & core).sum() / (drawn | core).sum() > 0.98

    assert dispatch(page, "GET", ["level", "02", "image", "area"], {}, {}) == Path(config["world_map"])


def test_no_area_when_the_source_map_is_not_on_this_machine(tmp_path):
    page = _page(tmp_path)
    path = page.root / "config.resolved.json"
    config = read_json(path)
    config["world_map"] = str(tmp_path / "gone.png")
    path.write_text(json.dumps(config), encoding="utf-8")
    assert page.level_info("02")["area"] is None
    with pytest.raises(KeyError):
        page.image("02", "area", 0)


def test_the_piece_is_the_placed_image_cut_to_the_level_shape(tmp_path):
    page = _page(tmp_path)
    png = dispatch(page, "GET", ["level", "01", "image", "piece"], {"attempt": ["1"]}, {})
    piece = np.asarray(Image.open(io.BytesIO(png)).convert("RGBA"))
    job_dir = page.root / "levels" / "01" / "jobs" / "attempt_001"
    with Image.open(canvas_asset(job_dir, "generation_mask")) as opened:
        shape = np.asarray(opened.convert("L"))
    with Image.open(page.image("01", "result", 1)) as opened:
        placed = np.asarray(opened.convert("RGB"))
    assert np.array_equal(piece[..., 3], shape)
    assert shape.any() and not shape.all()
    assert np.array_equal(piece[..., :3], placed)
