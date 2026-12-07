"""Whole-map Flux upscale (PLAN_leo_cells.md): the tile arithmetic, the pod side with the model replaced
by "return the control tile", and the studio's whole flow against a fake pod. No pod, no API call."""

from __future__ import annotations

import contextlib
import io
import json
import re
import shutil
import time
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from tools.painted_map_pipeline.world_levels import flux_run, flux_tiles_pod as pod, flux_upscale as fx
from tools.painted_map_pipeline.world_levels.pod_upscale import PodError, SshTarget, connect_session


def test_the_07_02_grid_matches_the_handoff():
    g = fx.grid([23250, 12750], 256)
    assert (g["cols"], g["rows"], g["tiles"]) == (20, 11, 220)
    assert g["xs"][-1] + 1408 == 23250 and g["ys"][-1] + 1408 == 12750  # last tiles flush
    assert fx.grid([23250, 12750], 512)["tiles"] == 26 * 14
    with pytest.raises(ValueError, match="smaller than one 1408"):
        pod.starts(1400, 1408, 256)


def test_ramps_never_reach_zero_even_when_the_last_overlap_is_wide():
    xs = pod.starts(1408 + 1152 + 1, 1408, 256)  # the flush tile overlaps its neighbour by 1407 px
    assert xs == [0, 1152, 1153]
    for i in range(len(xs)):
        w = pod.tile_weight(xs, [0], i, 0, 1408)
        assert w.min() > 0


def test_a_control_tile_is_the_full_stretch_cut_there():
    source = Image.fromarray(np.random.default_rng(1).integers(0, 255, (300, 400, 3), np.uint8))
    full = source.resize((2600, 1950), Image.LANCZOS)
    tile = pod.control_tile(source, 2600, 1950, 1152, 542, 1408)
    diff = np.abs(np.asarray(tile, np.int16) - np.asarray(full.crop((1152, 542, 2560, 1950)), np.int16))
    assert diff.max() <= 2 and (diff > 1).sum() <= 3  # PIL's box resize: a pixel or two at 2/255


def _identity(monkeypatch):
    """The model replaced by 'return the control tile': the blend must then give the plain stretch."""
    monkeypatch.setattr(pod, "draw_tile", lambda api, comfy, control, tag, s, seed, timeout: control.copy())


def test_the_pod_run_writes_exactly_w_x_h_and_blends_back_to_the_stretch(tmp_path, monkeypatch):
    _identity(monkeypatch)
    source = Image.fromarray(np.random.default_rng(2).integers(0, 255, (300, 400, 3), np.uint8))
    source.save(tmp_path / "input.png")
    launch = {"job": str(tmp_path), "name": "full", "input": "input.png", "width": 2000, "height": 1500,
              "settings": fx.check({}), "only": None}
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        pod.run(launch)
    assert "TILES_DONE 4" in out.getvalue()
    with Image.open(tmp_path / "out.png") as result:
        assert result.size == (2000, 1500)
        got = np.asarray(result, np.int16)
    want = np.asarray(source.resize((2000, 1500), Image.LANCZOS), np.int16)
    assert np.abs(got - want).max() <= 2


def test_a_pod_run_refuses_a_wrong_tile_and_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(pod, "draw_tile", lambda *a: (_ for _ in ()).throw(pod.Failed("tile r00c00: ComfyUI returned 1024x1024, expected 1408x1408")))
    Image.new("RGB", (400, 300)).save(tmp_path / "input.png")
    (tmp_path / "launch.json").write_text(json.dumps({"job": str(tmp_path), "name": "full", "input": "input.png",
                                                     "width": 2000, "height": 1500, "settings": fx.check({})}))
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert pod.main(["x", str(tmp_path / "launch.json")]) == 1
    assert "TILES_FAILED tile r00c00: ComfyUI returned 1024x1024" in out.getvalue()


def test_settings_defaults_are_the_tested_values_and_others_are_named():
    s = fx.check({})
    assert fx.untested(s) == []
    assert fx.untested(fx.check({"strength": 0.7, "overlap": 512})) == ["strength 0.7 (tested 0.6)",
                                                                         "overlap 512 (tested 256)"]
    with pytest.raises(ValueError, match="overlap"):
        fx.check({"overlap": 300})


def test_route_b_input_size_for_07_02():
    assert fx.leonardo_input((3648, 2000)) == (4, (3456, 1888))


def test_the_job_folder_changes_with_input_and_settings_only():
    s = fx.check({})
    base = fx.job_name("lvl", "abc", [2000, 1500], s)
    assert fx.job_name("lvl", "abd", [2000, 1500], s) != base
    assert fx.job_name("lvl", "abc", [2000, 1500], fx.check({"steps": 30})) != base
    assert fx.job_name("lvl", "abc", [2000, 1500], fx.check({})) == base


def test_a_test_spot_picks_the_full_runs_tiles():
    assert fx.tiles_at([23250, 12750], 256, 700, 700, 1) == [[0, 0]]
    assert fx.tiles_at([23250, 12750], 256, 23000, 12500, 2) == [[9, 18], [9, 19], [10, 18], [10, 19]]


def test_an_install_error_never_shows_the_token():
    token = "hf_" + "A" * 30

    class Remote:
        def run(self, script, timeout=None):
            if "MISSING" in script and "READY" in script:
                return "MISSING"
            raise PodError(f"download failed for HF_TOKEN={token}")

    with pytest.raises(PodError) as caught:
        fx.prepare(Remote(), token)
    assert token not in str(caught.value) and "[token]" in str(caught.value)


# -- the studio's flow against a fake pod -----------------------------------------------------------


class FakePod:
    """Reads the scripts flux_upscale sends and does them on a folder standing in for /workspace;
    a launch runs the pod script at once (model = return the control tile)."""

    def __init__(self, root: Path):
        self.root = root
        self.scripts: list[str] = []

    def local(self, remote: str) -> Path:
        return self.root / remote.removeprefix("/workspace/")

    def run(self, script, timeout=None):
        self.scripts.append(script)
        if script == fx.CHECK_SH:
            return "READY"
        if script == fx.START_SH:
            return "COMFY_UP"
        if "CONNECTED" in script:
            return "CONNECTED\nGPU 0: fake"
        if script.startswith("echo GPU="):
            return "GPU=GPU 0: fake A40\nCOMMIT=abc123\n"
        if script.startswith("mkdir -p "):
            self.local(script.split()[2]).mkdir(parents=True, exist_ok=True)
            return ""
        if script.startswith("stat -c"):
            path = self.local(script.split()[3])
            return str(path.stat().st_size) if path.is_file() else "0"
        match = re.match(r"cat > (\S+) <<'JSON'\n(.*)\nJSON\ncd (\S+) && nohup .* > (\S+) 2>&1", script, re.S)
        if match:
            launch = json.loads(match.group(2))
            launch["job"] = str(self.local(launch["job"]))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                pod.main(["x", self._write(match.group(1), launch)])
            self.local(match.group(4)).write_text(out.getvalue())
            return "STARTED"
        if script.startswith("cat "):
            path = self.local(script.split()[1])
            return path.read_text() if path.is_file() else ""
        if script.startswith("pkill"):
            return ""
        raise AssertionError(f"unexpected script: {script[:80]}")

    def _write(self, remote: str, launch: dict) -> str:
        path = self.local(remote)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(launch))
        return str(path)

    def put(self, local, remote, timeout=300):
        dest = self.local(remote)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(local, dest)

    def get(self, remote, local, timeout=300):
        Path(local).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.local(remote), local)


def _level(tmp_path: Path) -> tuple[Path, str]:
    runs = tmp_path / "generated" / "world_levels"
    folder = runs / "lvl_flux"
    (folder / "scale").mkdir(parents=True)
    composed = tmp_path / "composed.png"
    Image.fromarray(np.random.default_rng(3).integers(40, 255, (300, 400, 3), np.uint8)).save(composed)
    (folder / "studio.json").write_text(json.dumps({"map_px": [2000, 1500], "source_png": str(composed)}))
    (folder / "scale" / "landmass_polygon.json").write_text(json.dumps(
        {"polygon": [[100, 100], [1900, 100], [1900, 1400], [100, 1400]]}))
    return runs, "lvl_flux"


def _wait(path: Path, state="done") -> dict:
    for _ in range(500):
        try:
            data = json.loads(path.read_text()) if path.is_file() else {}
        except (json.JSONDecodeError, PermissionError):  # the follower is writing it: look again
            data = {}
        if data.get("state") in (state, "failed"):
            return data
        time.sleep(0.02)
    raise AssertionError(f"{path.name} never reached {state}")


def test_the_whole_flow_test_tile_approve_run_cut(tmp_path, monkeypatch):
    _identity(monkeypatch)
    runs, name = _level(tmp_path)
    fake = FakePod(tmp_path / "pod")
    flux = flux_run.FluxRuns(runs, poll_seconds=0.01)
    connect_session(flux.pod, SshTarget("root", "pod", 22, Path("k")), lambda target: fake)
    folder = runs / name / "flux"

    # a test tile at a spot, compared with the plain stretch; then approved
    flux.start_test(name, 700, 700, 1)
    test = _wait(folder / "tests" / "test_001.json")
    assert test["state"] == "done", test
    with Image.open(folder / "tests" / "test_001.png") as done, Image.open(folder / "tests" / "test_001_stretch.png") as plain:
        assert done.size == plain.size == (1408, 1408)
        assert np.abs(np.asarray(done, np.int16) - np.asarray(plain, np.int16)).max() <= 2
    assert test["gpu"] == "GPU 0: fake A40" and test["comfy_commit"] == "abc123"
    flux.approve(name, 1)
    assert flux.differences(name) == []

    # other settings than the approved test: the run asks first
    flux.save_settings(name, None, {"strength": 0.7})
    with pytest.raises(ValueError, match=r"^CONFIRM: strength 0.7 \(approved 0.6\)"):
        flux.start_run(name)
    flux.save_settings(name, None, {})

    flux.start_run(name)
    run = _wait(folder / "run.json")
    assert run["state"] == "done", run
    log = (folder / "pod_log.txt").read_text()
    assert "r00c00 kept" in log  # the approved test tile is that tile of the run
    for key in ("input", "input_sha256", "leonardo", "settings", "seconds_per_tile", "gpu", "comfy_commit",
                "started", "ended", "tiles", "result_px", "cut"):
        assert key in run
    assert run["result_px"] == [2000, 1500] and run["cut"] == "landmass_polygon"
    with Image.open(folder / "flux_raw.png") as raw, Image.open(folder / "flux_map.png") as cut:
        raw_a, cut_a = np.asarray(raw.convert("RGB")), np.asarray(cut.convert("RGB"))
    assert cut_a.shape == (1500, 2000, 3)
    assert (cut_a[:90, :] == 0).all() and (cut_a[:, 1910:] == 0).all()  # black outside the shape
    assert (cut_a[200:1300, 200:1800] == raw_a[200:1300, 200:1800]).all()  # the land untouched
    assert (runs / name / "assembled_world.png").is_file() and (folder / "preview.png").is_file()
    assert "lvl_flux: input composed.png, 4 tiles" in (runs / flux_run.RUNS_LOG).read_text()


def test_the_token_is_set_in_the_top_bar_kept_but_never_shown(tmp_path, monkeypatch):
    import os

    from tools.painted_map_pipeline.world_levels import studio as studio_mod

    runs, name = _level(tmp_path)
    studio = studio_mod.Studio(tmp_path)
    monkeypatch.setattr(studio_mod, "read_clipboard", lambda: "sk-not-it-" + "x" * 20)
    with pytest.raises(ValueError, match="hf key"):
        studio_mod.dispatch_studio(studio, "POST", ["key"], {}, {"which": "hf"})
    token = "hf_" + "b" * 34
    monkeypatch.setattr(studio_mod, "read_clipboard", lambda: token)
    answer = studio_mod.dispatch_studio(studio, "POST", ["key"], {}, {"which": "hf"})
    assert answer == {"hf_key": True} and studio.flux.token == token
    shown = json.dumps([studio.status(), studio.flux.state(name)])
    assert token not in shown and studio.status()["hf_key"] is True
    assert token not in json.dumps(dict(os.environ))
    with pytest.raises(KeyError):
        studio_mod.dispatch_studio(studio, "POST", ["flux", "token"], {}, {})

def test_one_input_image_any_picture_and_the_leonardo_upscale_is_one_of_them(tmp_path, monkeypatch):
    _identity(monkeypatch)
    runs, name = _level(tmp_path)
    calls = []

    def leonardo(*, input_image, output_path, factor, creativity, config):
        with Image.open(input_image) as sent:
            calls.append((sent.size, factor, creativity))
            sent.resize((sent.width * factor, sent.height * factor)).save(output_path, format="JPEG")
        return {"generation_id": "g1", "cost_usd": 2.79}

    flux = flux_run.FluxRuns(runs, leonardo=leonardo)
    state = flux.state(name)
    assert [i["label"] for i in state["inputs"]] == ["composed picture"] and state["inputs"][0]["chosen"]
    assert state["plan"]["stretch"] == 5.0  # 400 px -> 2000 px

    flux.make_leonardo_input(name, "low")
    assert calls == [((400, 288), 8, "low")]
    state = flux.state(name)
    leo = next(i for i in state["inputs"] if i["label"] == "Leonardo whole-level upscale")
    assert leo["input_px"] == [3200, 2304] and not leo["chosen"]  # made, not picked by itself

    flux.save_settings(name, leo["path"], {})
    assert flux.state(name)["plan"]["input_px"] == [3200, 2304]
    assert flux._leonardo_record(name, flux.input_path(name))["cost_usd"] == 2.79

    other = tmp_path / "elsewhere.png"
    Image.new("RGB", (1000, 750)).save(other)
    flux.save_settings(name, str(other), {})
    picked = [i for i in flux.state(name)["inputs"] if i["chosen"]]
    assert picked[0]["label"] == "picked by path" and picked[0]["stretch"] == 2.0
    with pytest.raises(ValueError, match="not a picture"):
        flux.save_settings(name, str(tmp_path / "missing.png"), {})


def test_whole_level_one_call_no_grid_in_any_folder_and_paid_once(tmp_path, monkeypatch):
    _identity(monkeypatch)
    runs, name = _level(tmp_path)
    calls = []

    def leonardo(*, input_image, output_path, factor, creativity, config):
        with Image.open(input_image) as sent:
            calls.append((sent.size, factor, creativity))
            sent.resize((sent.width * factor, sent.height * factor)).save(output_path, format="JPEG")
        return {"generation_id": "g1", "cost_usd": 2.79}

    claimed = []
    flux = flux_run.FluxRuns(runs, leonardo=leonardo, claim=claimed.append)
    w = flux.whole_state(name)
    assert w["made"] is None and w["plan"] == {"factor": 8, "sent": [400, 288], "returned": [3200, 2304]}
    flux.make_whole_level(name, "low")
    assert calls == [((400, 288), 8, "low")] and claimed == []          # same call as Flux's; no method claimed
    folder = runs / name / "leonardo_whole"
    with Image.open(folder / "leonardo_whole.png") as made, Image.open(folder / "overview_10pct.png") as small:
        assert made.format == "PNG" and made.size == (3200, 2304) and small.size == (320, 230)
    w = flux.whole_state(name)
    assert w["made"]["cost_usd"] == 2.79 and w["path"].endswith("leonardo_whole.png")
    with pytest.raises(ValueError, match="already made"):
        flux.make_whole_level(name, "low")
    assert len(calls) == 1


def test_upscale_exact_holds_the_sizes_and_writes_png(tmp_path):
    from tools.painted_map_pipeline.leonardo_api import LeonardoApiError, upscale_exact

    def fake(*, input_image, output_path, factor, creativity, config, extra=0):
        with Image.open(input_image) as sent:
            assert sent.format == "PNG" and sent.size == (40, 30)
            sent.resize((sent.width * factor + extra, sent.height * factor)).save(output_path, format="JPEG")
        return {"cost_usd": 0.5}

    picture = Image.new("RGB", (400, 300), (10, 20, 30))
    out = upscale_exact(picture=picture, sent_size=(40, 30), factor=4, creativity="low", dest=tmp_path / "a.png",
                        config={}, enlarge_to=(320, 240), upscale=fake)
    with Image.open(tmp_path / "a.png") as written:
        assert written.format == "PNG" and written.size == (320, 240)
    assert out["returned_size_leonardo"] == [160, 120] and out["cost_usd"] == 0.5
    with pytest.raises(LeonardoApiError, match=r"returned 168x120, expected 160x120"):
        upscale_exact(picture=picture, sent_size=(40, 30), factor=4, creativity="low", dest=tmp_path / "b.png",
                      config={}, upscale=lambda **k: fake(**k, extra=8))
    assert not (tmp_path / "b.png").exists()


def test_a_pod_tool_installs_once_and_never_shows_its_secret():
    from tools.painted_map_pipeline.world_levels.pod_tool import PodTool

    class Remote:
        def __init__(self, ready):
            self.ready, self.scripts = ready, []

        def run(self, script, timeout=None):
            self.scripts.append(script)
            if script == "CHECK":
                return "READY" if self.ready else "MISSING"
            raise PodError(f"pip failed; token was {script.split()[-1]}")

    tool = PodTool("the thing", "CHECK", lambda secret: f"install {secret}", needs_secret="need the secret")
    ready = Remote(True)
    assert tool.prepare(ready, secret="s3cret-value") == "The thing is already on the pod." and ready.scripts == ["CHECK"]
    with pytest.raises(ValueError, match="need the secret"):
        tool.prepare(Remote(False))
    with pytest.raises(PodError) as caught:
        tool.prepare(Remote(False), secret="s3cret-value")
    assert "s3cret-value" not in str(caught.value) and "[secret]" in str(caught.value)
