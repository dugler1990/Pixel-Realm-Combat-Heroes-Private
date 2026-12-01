"""PLAN_studio_tabs.md: one method per folder, and Build in the studio for both methods. No API, no pod."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from tools.painted_map_pipeline.world_levels import studio as studio_mod
from tools.painted_map_pipeline.world_levels.review_web import ReviewPage
from tools.painted_map_pipeline.world_levels.studio import Studio, dispatch_studio


def _wait(studio: Studio) -> dict:
    for _ in range(500):
        snapshot = studio.job.snapshot()
        if not snapshot.get("running"):
            return snapshot
        time.sleep(0.02)
    raise AssertionError("the command never finished")


def _folder(tmp_path: Path, name: str, **studio_json) -> Path:
    job = tmp_path / "generated" / "world_levels" / name
    job.mkdir(parents=True)
    (job / "studio.json").write_text(json.dumps({"source_run": "frost/subs/07", "source_level": "02",
                                                 "map_px": [4, 3], **studio_json}), encoding="utf-8")
    return job


def _snapped(job: Path) -> None:
    scale = job / "scale"
    scale.mkdir()
    image = Image.new("RGB", (80, 48), (0, 0, 0))
    ImageDraw.Draw(image).rectangle([1, 1, 78, 46], fill=(200, 180, 120))
    image.save(scale / "background_snapped.png")
    (scale / "landmass_polygon.json").write_text(json.dumps({"polygon": [[1, 1], [78, 1], [78, 46], [1, 46]]}))


def test_a_folders_method_is_stored_by_its_first_action_or_read_from_what_it_holds(tmp_path):
    studio = Studio(tmp_path)
    cells = _folder(tmp_path, "frost_07_02")
    _snapped(cells)
    assert studio.folder_method("frost_07_02") == ""
    studio.write_grid("frost_07_02", 2, 2)
    assert json.loads((cells / "studio.json").read_text())["method"] == "cells"

    old_cells = _folder(tmp_path, "old_cells")
    (old_cells / "run.json").write_text("{}")
    old_flux = _folder(tmp_path, "old_flux")
    (old_flux / "flux").mkdir()
    (old_flux / "flux" / "settings.json").write_text("{}")
    assert studio.folder_method("old_cells") == "cells" and studio.folder_method("old_flux") == "flux"

    flux = _folder(tmp_path, "frost_07_02_flux")
    studio.flux.claim("frost_07_02_flux")
    assert json.loads((flux / "studio.json").read_text())["method"] == "flux"


def test_the_other_method_is_refused_naming_a_free_folder(tmp_path):
    studio = Studio(tmp_path)
    cells = _folder(tmp_path, "frost_07_02", method="cells")
    _snapped(cells)
    _folder(tmp_path, "frost_07_02_flux", method="cells")  # taken by the other method
    with pytest.raises(ValueError, match="frost_07_02 is a Cells folder: use frost_07_02_flux_2"):
        studio.flux.claim("frost_07_02")
    with pytest.raises(ValueError, match="is a Cells folder"):
        dispatch_studio(studio, "POST", ["flux", "settings"], {}, {"name": "frost_07_02"})
    _folder(tmp_path, "frost_07_02_x", method="flux")
    with pytest.raises(ValueError, match="frost_07_02_x is a Flux folder: use frost_07_02_cells"):
        studio.write_grid("frost_07_02_x", 2, 2)
    with pytest.raises(ValueError, match="is a Flux folder"):
        studio.prepare("frost_07_02_x")
    state = studio.job_state("frost_07_02")
    assert state["method"] == "cells" and state["suggest"] == {"cells": "frost_07_02_cells", "flux": "frost_07_02_flux_2"}


class _Published(dict):
    pass


def _fake_pages(monkeypatch, published: _Published, world_size=(4, 3)):
    """The studio's Build routes on review pages whose stitch, publish, slots and card lookup are fakes."""

    class FakePage(ReviewPage):
        def __init__(self, root, levels, **kwargs):
            super().__init__(
                root, levels, **kwargs,
                assemble=lambda root, fallback=True: (Image.new("RGB", world_size, (1, 2, 3)),
                                                      {"levels_placed": 1, "levels_total": 2, "missing": ["02"]}),
                publish=lambda png, slug, title, slot: (published.update(png=Path(png), slug=slug, title=title, slot=slot)
                                                        or {"level_number": 13, "slot": list(slot or (0, 1))}),
                slots=lambda repo: {(0, 0)},
                existing=lambda repo, slug: None,
            )

    monkeypatch.setattr(studio_mod, "ReviewPage", FakePage)


def test_build_for_a_cells_folder_stitches_then_adds_to_the_menu(tmp_path, monkeypatch):
    published = _Published()
    _fake_pages(monkeypatch, published)
    job = _folder(tmp_path, "frost_07_02", method="cells")
    (job / "run.json").write_text(json.dumps({"levels": {"01": {"state": "accepted"}, "02": {"state": "ready"}}}))
    studio = Studio(tmp_path)
    info = dispatch_studio(studio, "GET", ["menu"], {"name": ["frost_07_02"]}, {})
    assert info["method"] == "cells" and info["cells"] == {"accepted": 1, "total": 2} and info["assembled"] is None
    assert [0, 0] not in info["open"] and [0, 1] in info["open"]

    dispatch_studio(studio, "POST", ["menu", "build"], {}, {"name": "frost_07_02"})
    done = _wait(studio)
    assert done["error"] is None and "stitched 1/2" in done["message"]
    with Image.open(job / "assembled_world.png") as world:
        assert world.size == (4, 3)
    assert (job / "assembled_small.png").is_file()
    assert dispatch_studio(studio, "GET", ["menu"], {"name": ["frost_07_02"]}, {})["assembled"]["size"] == [4, 3]

    dispatch_studio(studio, "POST", ["menu", "add"], {}, {"name": "frost_07_02", "slug": "frost_07_02_play",
                                                           "card": "Glacier", "slot": [0, 1]})
    done = _wait(studio)
    assert done["error"] is None, done
    assert published == {"png": job / "assembled_world.png", "slug": "frost_07_02_play", "title": "Glacier", "slot": (0, 1)}


def test_build_map_refuses_a_map_that_is_not_the_level_size(tmp_path, monkeypatch):
    _fake_pages(monkeypatch, _Published(), world_size=(5, 3))
    job = _folder(tmp_path, "frost_07_02", method="cells")
    (job / "run.json").write_text(json.dumps({"levels": {"01": {"state": "accepted"}}}))
    studio = Studio(tmp_path)
    studio.build_map("frost_07_02")
    assert "5x3" in _wait(studio)["error"] and not (job / "assembled_world.png").exists()


def test_build_for_a_flux_folder_uses_the_flux_map_and_has_no_stitch(tmp_path, monkeypatch):
    published = _Published()
    _fake_pages(monkeypatch, published)
    job = _folder(tmp_path, "frost_07_02_flux", method="flux")
    studio = Studio(tmp_path)
    with pytest.raises(ValueError, match="not a Cells folder"):
        studio.build_map("frost_07_02_flux")
    with pytest.raises(ValueError, match="has not finished"):
        studio.add_to_menu("frost_07_02_flux", {"slug": "x_play", "name": "X", "slot": [0, 1]})
    Image.new("RGB", (4, 3)).save(job / "assembled_world.png")  # what a finished Flux run leaves
    info = studio.build_info("frost_07_02_flux")
    assert info["method"] == "flux" and info["assembled"]["size"] == [4, 3] and "cells" not in info
    studio.add_to_menu("frost_07_02_flux", {"slug": "x_play", "name": "X", "slot": [0, 1]})
    assert _wait(studio)["error"] is None
    assert published["png"] == job / "assembled_world.png"


def test_the_page_remembers_the_method_and_old_tab_names_still_open(tmp_path):
    studio = Studio(tmp_path)
    kept = studio.save_state({"world": "frost", "step": "grid", "method": "flux"})
    assert kept["method"] == "flux" and kept["step"] == "grid"  # the page maps grid -> size on load
    html = (Path(studio_mod.__file__).parent / "web" / "studio.html").read_text(encoding="utf-8")
    assert '({ grid: "size", cells: "upscale" })' in html
    assert 'data-step="size"' in html and 'data-step="upscale"' in html and 'data-step="build"' in html


def test_add_to_menu_writes_into_the_studios_repo(tmp_path, monkeypatch):
    """The studio run with --repo <folder> publishes into that folder, not the repo of its code."""
    from tools.painted_map_pipeline.world_levels import orchestrate, review_web

    seen = {}
    monkeypatch.setattr(review_web, "taken_slots", lambda repo: seen.setdefault("slots", repo) and {(0, 0)})
    monkeypatch.setattr(review_web, "find_existing", lambda repo, slug: seen.setdefault("existing", repo) and None)
    monkeypatch.setattr(review_web, "ensure_name", lambda repo, number, title: seen.setdefault("names", repo) and False)

    def build(args, root, png, size, repo=None):
        seen.update(level_dir=Path(args.level_dir), repo=repo)
        return {"level_number": 13, "slot": [0, 1]}

    monkeypatch.setattr(orchestrate, "_build_and_register", build)
    job = _folder(tmp_path, "frost_07_02_flux", method="flux")
    Image.new("RGB", (4, 3)).save(job / "assembled_world.png")
    studio = Studio(tmp_path)
    info = studio.build_info("frost_07_02_flux")
    assert info["repo"] == tmp_path.name and seen["slots"] == tmp_path.resolve()
    studio.add_to_menu("frost_07_02_flux", {"slug": "glacier_play", "name": "Glacier", "slot": [0, 1]})
    assert _wait(studio)["error"] is None
    assert seen["repo"] == tmp_path.resolve() and seen["names"] == tmp_path.resolve()
    assert seen["level_dir"] == tmp_path.resolve() / "levels" / "Frostreach" / "glacier_play"
    assert ReviewPage(job, []).repo == review_web.REPO  # the review page on its own: unchanged


def test_read_json_gives_missing_for_an_optional_file(tmp_path):
    from tools.painted_map_pipeline.world_levels.state_store import read_json

    assert read_json(tmp_path / "none.json", missing={}) == {}
    with pytest.raises(FileNotFoundError):
        read_json(tmp_path / "none.json")
    (tmp_path / "a.json").write_text('{"x": 1}')
    assert read_json(tmp_path / "a.json", missing={}) == {"x": 1}


def test_one_status_for_the_studio_and_its_review_pages(tmp_path, monkeypatch):
    import threading

    gate = threading.Event()

    class SlowPage(ReviewPage):
        def __init__(self, root, levels, **kwargs):
            super().__init__(root, levels, **kwargs,
                             assemble=lambda root, fallback=True: (gate.wait(5), (Image.new("RGB", (4, 3)), {}))[1])

    monkeypatch.setattr(studio_mod, "ReviewPage", SlowPage)
    job = _folder(tmp_path, "frost_07_02", method="cells")
    (job / "run.json").write_text(json.dumps({"levels": {"01": {"state": "accepted"}}}))
    studio = Studio(tmp_path)
    studio.open_review("frost_07_02")
    studio.review.assemble_map()  # the review page's own button
    status = studio.status()
    assert status["running"] and "Stitching" in status["label"] and "started" in status
    with pytest.raises(studio_mod.Busy):
        dispatch_studio(studio, "POST", ["snap"], {}, {"name": "frost_07_02"})
    gate.set()
    assert _wait(studio)["error"] is None


def test_a_followed_flux_run_shows_in_the_status(tmp_path):
    import threading

    studio = Studio(tmp_path)
    hold = threading.Event()
    thread = threading.Thread(target=hold.wait, args=(5,), daemon=True)
    thread.start()
    studio.flux.following["lvl_flux"] = thread
    studio.flux.live["lvl_flux"] = {"done_tiles": 37, "total": 220, "failed": None, "kind": "full run",
                                    "seconds_per_tile": 62.0}
    assert studio.status()["runs"] == ["Flux lvl_flux full run: 37/220 tiles, ~3.2 h left"]
    hold.set()


def test_one_pod_connection_for_flux_and_the_review_page(tmp_path, monkeypatch):
    from tools.painted_map_pipeline.world_levels.pod_upscale import SshTarget

    class Remote:
        def run(self, script, timeout=None):
            return "CONNECTED\nGPU 0: fake"

    monkeypatch.setattr(studio_mod, "target_for", lambda line: SshTarget("root", "pod", 22, Path("k")))
    studio = Studio(tmp_path)
    studio.remote_factory = lambda target: Remote()
    dispatch_studio(studio, "POST", ["pod", "connect"], {}, {"ssh": "ssh root@pod -p 22 -i k"})
    assert _wait(studio)["error"] is None
    assert studio.status()["pod"]["connected"] and studio.flux.pod is studio.pod
    job = _folder(tmp_path, "frost_07_02", method="cells")
    (job / "run.json").write_text(json.dumps({"levels": {"01": {"state": "accepted"}}}))
    studio.open_review("frost_07_02")
    assert studio.review.pod is studio.pod and studio.review.pod.snapshot()["connected"]
    dispatch_studio(studio, "POST", ["pod", "disconnect"], {}, {})
    assert not studio.flux.pod.snapshot()["connected"]
    with pytest.raises(KeyError):
        dispatch_studio(studio, "POST", ["flux", "connect"], {}, {"ssh": "x"})


def test_cell_settings_are_saved_on_change_used_by_lay_grid_and_labelled(tmp_path):
    studio = Studio(tmp_path)
    job = _folder(tmp_path, "frost_07_02")
    _snapped(job)
    studio.save_cells_settings("frost_07_02", {"name": "frost_07_02", "model": "leonardo", "factor": 2,
                                               "detail": 1, "padding": 8, "creativity": "low"})
    assert studio.job_state("frost_07_02")["cells_settings"]["factor"] == 2  # survives a reload
    dispatch_studio(studio, "POST", ["grid"], {}, {"name": "frost_07_02", "cols": 1, "rows": 1})
    assert _wait(studio)["error"] is None
    grid = json.loads((job / "grid.json").read_text())
    assert grid["cell_model"] == "leonardo" and grid["upscale_factor"] == 2 and grid["padding_sent_px"] == 8
    assert studio_mod.cell_untested(studio_mod.cell_spec("leonardo", 3, 1, 256, "low")) == []
    assert studio_mod.cell_untested(studio_mod.cell_spec("leonardo", 6, 1, 256, "low")) == ["factor 6 (tested 3)"]
    assert studio_mod.cell_untested(studio_mod.cell_spec()) == []
    _folder(tmp_path, "x_flux", method="flux")
    with pytest.raises(ValueError, match="Flux folder"):
        studio.save_cells_settings("x_flux", {"model": "gpt-image-2"})
