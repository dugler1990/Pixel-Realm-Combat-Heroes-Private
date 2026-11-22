"""The entity web page's server. A fake driver stands in for the CLI. No paid call, no game."""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

import pytest

from tools.entity_pipeline import cli
from tools.entity_pipeline import web
from tools.review_web import Jobs

FAKE = """import sys, time
print(" ".join(sys.argv[1:]), flush=True)
time.sleep(0.6)
"""


def patch_roots(monkeypatch, tmp_path):
    work = (tmp_path / "work").resolve()
    monsters = (tmp_path / "monsters").resolve()
    maps = (tmp_path / "maps").resolve()
    work.mkdir()
    monsters.mkdir()
    maps.mkdir()
    monkeypatch.setattr(web, "WORK", work)
    monkeypatch.setattr(web, "MONSTERS", monsters)
    monkeypatch.setattr(web, "MEDIA_ROOTS", [work, monsters])
    monkeypatch.setattr(web, "MAP_ROOTS", [work, maps])
    return work, monsters, maps


@pytest.fixture()
def server(tmp_path, monkeypatch):
    work, monsters, maps = patch_roots(monkeypatch, tmp_path)
    fake = tmp_path / "fake_driver.py"
    fake.write_text(FAKE, encoding="utf-8")
    jobs = Jobs([sys.executable, str(fake)], tmp_path)
    srv = web.make_server(0, jobs)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    yield {"base": base, "work": work, "monsters": monsters, "maps": maps, "jobs": jobs}
    srv.shutdown()


def fetch(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read(), r.headers
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers


def post(url, body):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def wait_idle(jobs, timeout=10):
    t0 = time.time()
    while jobs.running and time.time() - t0 < timeout:
        time.sleep(0.05)


def _session(work, maps):
    folder = work / "s"
    (folder / "cells").mkdir(parents=True)
    (folder / "cells" / "s_a.png").write_bytes(b"\x89PNG")
    (folder / "uploads").mkdir()
    attach = folder / "uploads" / "ref.png"
    attach.write_bytes(b"\x89PNG")
    image = maps / "map.png"
    image.write_bytes(b"\x89PNG")
    return folder, image, attach


def test_redraw_all_forces_one_warrior_or_every_warrior(tmp_path, monkeypatch):
    work, _monsters, _maps = patch_roots(monkeypatch, tmp_path)
    (work / "s" / "cells").mkdir(parents=True)
    (work / "s" / "cells" / "s_a.png").write_bytes(b"")
    _key, args, _locks = web.build_argv({"step": "anim", "session": "s", "name": "s_a", "force": True})
    parsed = cli.build_parser().parse_args(args)
    assert parsed.force and parsed.action is None and parsed.func is cli.cmd_anim
    _key, args, _locks = web.build_argv({"step": "anim-all", "session": "s", "force": True})
    parsed = cli.build_parser().parse_args(args)
    assert parsed.force and parsed.func is cli.cmd_anim_all


def test_stats_are_edited_by_hand_with_the_reply_rules(tmp_path, monkeypatch):
    work, _monsters, _maps = patch_roots(monkeypatch, tmp_path)
    w = work / "s"
    (w / "cells").mkdir(parents=True)
    (w / "cells" / "s_a.png").write_bytes(b"")
    row = {"label": "archer", "name": "a", "speed": 5, "damage": 5, "bulk": 5, "reach": "ranged", "size": 1.0}
    (w / "stats.json").write_text(json.dumps({"scores": {"s_a": row}}), encoding="utf-8")
    _key, args, locks = web.build_argv({"step": "stats-edit", "session": "s", "name": "s_a",
                                        "scores": {"size": "1.8", "reach": "melee", "speed": "7"}})
    assert locks == {"session:s"}
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "session_dir", lambda name: work / name)
    assert cli.main(args) == 0
    saved = json.loads((w / "stats.json").read_text(encoding="utf-8"))["scores"]["s_a"]
    assert (saved["size"], saved["reach"], saved["speed"], saved["label"]) == (1.8, "melee", 7, "archer")
    for bad in ({"size": "3"}, {"speed": "7.5"}, {"reach": "far"}, {"name": "x"}, {"label": ""}):
        with pytest.raises(ValueError):
            web.build_argv({"step": "stats-edit", "session": "s", "name": "s_a", "scores": bad})


def test_batch_redraw_draws_only_the_ticked_clips(tmp_path, monkeypatch):
    work, _monsters, _maps = patch_roots(monkeypatch, tmp_path)
    (work / "s" / "cells").mkdir(parents=True)
    for n in ("s_a", "s_b", "s_c"):
        (work / "s" / "cells" / f"{n}.png").write_bytes(b"")
    _key, args, _locks = web.build_argv({"step": "anim-all", "session": "s",
                                         "clips": [["s_a", "idle"], ["s_c", "attack"], ["s_a", "move"]]})
    assert args[-6:] == ["--only", "s_a:idle", "--only", "s_c:attack", "--only", "s_a:move"]
    for bad in ([], [["s_zz", "idle"]], [["s_a", "dance"]], "s_a"):
        with pytest.raises(ValueError):
            web.build_argv({"step": "anim-all", "session": "s", "clips": bad})
    drawn, packed = [], []
    monkeypatch.setattr(cli, "session_dir", lambda name: work / name)
    monkeypatch.setattr(cli, "committed_monster", lambda name: False)
    monkeypatch.setattr(cli, "cmd_anim", lambda a: drawn.append((a.name, a.action, a.force)) or 0)
    monkeypatch.setattr(cli, "cmd_frames", lambda a: packed.append(a.name) or 0)
    assert cli.main(args) == 0
    assert drawn == [("s_a", "idle", True), ("s_a", "move", True), ("s_c", "attack", True)]
    assert packed == ["s_a", "s_c"]
    assert cli.main(["anim-all", "--session", "s", "--yes", "--only", "s_b:dance"]) == 1


def test_every_command_parses(tmp_path, monkeypatch):
    work, _monsters, maps = patch_roots(monkeypatch, tmp_path)
    _folder, image, attach = _session(work, maps)
    rows = {
        "scene": ({"map": str(image), "force": True, "why": "too dark", "attach": str(attach)}, cli.cmd_scene),
        "sheet": ({"force": True, "why": "flat", "attach": str(attach)}, cli.cmd_sheet),
        "cut": ({}, cli.cmd_cut),
        "stats": ({"force": True}, cli.cmd_stats),
        "anim": ({"name": "s_a", "action": "move", "force": True, "why": "slow"}, cli.cmd_anim),
        "anim-all": ({}, cli.cmd_anim_all),
        "frames": ({"name": "s_a", "band": "center"}, cli.cmd_frames),
        "brawl": ({"each": 2, "hold": 30}, cli.cmd_brawl),
    }
    for step, (extra, func) in rows.items():
        key, args, locks = web.build_argv({"step": step, "session": "s", **extra})
        parsed = cli.build_parser().parse_args(args)
        assert key == "s"
        assert parsed.func is func
        assert ("--yes" in args) is (step != "stats")
        if step == "brawl":
            assert locks == {"session:s", "game"}
            assert parsed.each == 2 and parsed.hold == 30
        else:
            assert locks == {"session:s"}
        if step == "anim":
            assert parsed.action == "move" and parsed.why == "slow" and parsed.force
        if step == "frames":
            assert parsed.name == "s_a"
        if step == "scene":
            assert parsed.why == "too dark" and parsed.force and Path(parsed.attach).name == "ref.png"


def test_bad_commands_are_400(server):
    ctx = server
    _session(ctx["work"], ctx["maps"])
    outside = ctx["work"].parent / "outside.png"
    outside.write_bytes(b"\x89PNG")
    bad = [
        {"step": "nope", "session": "s"},
        {"step": "cut", "session": "a/b"},
        {"step": "anim", "session": "s", "name": "s_a", "why": "x"},
        {"step": "scene", "session": "s", "map": str(outside)},
        {"step": "brawl", "session": "s", "each": 0, "hold": 60},
        {"step": "brawl", "session": "s", "each": 1, "hold": 0},
    ]
    for body in bad:
        code, reply = post(ctx["base"] + "/api/do", body)
        assert code == 400, (body, reply)


def test_locks_keep_one_command_per_session_and_one_game(server):
    ctx = server
    base = ctx["base"]
    code, reply = post(base + "/api/do", {"step": "cut", "session": "s"})
    assert code == 200, reply
    code, reply = post(base + "/api/do", {"step": "sheet", "session": "s"})
    assert code == 400 and "busy" in reply["error"]
    code, reply = post(base + "/api/do", {"step": "cut", "session": "t"})
    assert code == 200, reply
    wait_idle(ctx["jobs"])
    code, reply = post(base + "/api/do", {"step": "brawl", "session": "s", "each": 1, "hold": 1})
    assert code == 200, reply
    code, reply = post(base + "/api/do", {"step": "brawl", "session": "t", "each": 1, "hold": 1})
    assert code == 400 and "game" in reply["error"]


def test_media_stays_inside_and_honours_a_range(server):
    ctx = server
    png = ctx["work"] / "pic.png"
    png.write_bytes(b"\x89PNG")
    text = ctx["work"] / "note.txt"
    text.write_bytes(b"secret")
    video = ctx["work"] / "clip.mp4"
    video.write_bytes(b"0123456789")
    outside = ctx["work"].parent / "secret.png"
    outside.write_bytes(b"nope")
    assert fetch(ctx["base"] + "/media?path=" + quote(str(outside)))[0] == 404
    assert fetch(ctx["base"] + "/media?path=" + quote(str(text)))[0] == 404
    assert fetch(ctx["base"] + "/media?path=" + quote(str(png)))[0] == 200
    code, data, headers = fetch(
        ctx["base"] + "/media?path=" + quote(str(video)), headers={"Range": "bytes=0-3"})
    assert code == 206
    assert data == b"0123"
    assert headers["Content-Range"] == "bytes 0-3/10"


def test_state_reports_keys_set_or_not_and_never_the_value(server, monkeypatch):
    sentinel = "sk-" + ("x" * 24)
    monkeypatch.delenv("LEONARDO_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", sentinel)
    code, raw, _headers = fetch(server["base"] + "/api/state")
    assert code == 200
    text = raw.decode("utf-8")
    assert sentinel not in text
    assert os.environ["OPENAI_API_KEY"] not in text
    body = json.loads(raw)
    assert body["keys"] == {"openai": True, "leonardo": False}


def test_status_follows_inputs(server):
    ctx = server
    w = ctx["work"] / "s"
    w.mkdir()
    (w / "scene.png").write_bytes(b"\x89PNG")
    sheet = w / "sheet.png"
    layout = w / "layout.json"
    sheet.write_bytes(b"\x89PNG")
    layout.write_text("{}", encoding="utf-8")
    (w / "cells").mkdir()
    (w / "cells" / "s_a.png").write_bytes(b"\x89PNG")
    old, new = 1_700_000_000, 1_700_000_100
    os.utime(sheet, (old, old))
    os.utime(layout, (new, new))

    def detail():
        code, raw, _headers = fetch(ctx["base"] + "/api/session?name=s")
        assert code == 200
        return json.loads(raw)

    assert detail()["steps"]["cut"] == "done"
    os.utime(sheet, (new + 50, new + 50))
    body = detail()
    assert body["steps"]["cut"] == "stale"
    assert body["steps"]["anim"] == "missing"
    clip = w / "anim" / "s_a" / "idle.mp4"
    clip.parent.mkdir(parents=True)
    clip.write_bytes(b"clip")
    os.utime(w / "cells" / "s_a.png", (old, old))
    os.utime(clip, (new, new))
    assert detail()["steps"]["anim"] == "partial"


def test_log_shows_the_running_command(server):
    ctx = server
    code, reply = post(ctx["base"] + "/api/do", {"step": "cut", "session": "s"})
    assert code == 200, reply
    seen = ""
    t0 = time.time()
    while time.time() - t0 < 5:
        _code, raw, _headers = fetch(ctx["base"] + "/api/log?name=s")
        body = json.loads(raw)
        seen = "\n".join(body.get("lines") or [])
        if "cut" in seen and "--session" in seen:
            break
        time.sleep(0.05)
    else:
        raise AssertionError(seen)
    wait_idle(ctx["jobs"])


def test_unknown_session_is_404_and_creates_nothing(server):
    code, raw, _headers = fetch(server["base"] + "/api/session?name=nope")
    assert code == 404
    assert not (server["work"] / "nope").exists()


def test_a_leonardo_402_reads_as_out_of_credits():
    text = ('Leonardo rejected the request (HttpException): An error occurred processing your request. | body: '
            '[{"extensions": {"statusCode": 402}, "message": "Insufficient tokens"}]')
    assert "out of credits" in cli.plain_error(text)
    assert cli.plain_error("Leonardo API POST x failed: timed out") is None


def test_anim_all_pays_nothing_when_a_cell_shares_a_committed_monster_name(tmp_path, monkeypatch, capsys):
    cells = tmp_path / "s" / "cells"
    cells.mkdir(parents=True)
    for name in ("warrior_00", "s_warrior_01"):
        (cells / f"{name}.png").write_bytes(b"")
    monkeypatch.setattr(cli, "session_dir", lambda _s: tmp_path / "s")
    monkeypatch.setattr(cli, "committed_monster", lambda name: name == "warrior_00")
    paid = []
    monkeypatch.setattr(cli, "cmd_anim", lambda a: paid.append(a.name) or 0)
    monkeypatch.setattr(cli, "cmd_frames", lambda a: 0)
    args = cli.build_parser().parse_args(["anim-all", "--session", "s", "--yes"])
    assert cli.cmd_anim_all(args) == 1
    assert paid == []
    assert "warrior_00" in capsys.readouterr().err
    args = cli.build_parser().parse_args(["anim-all", "--session", "s", "--yes", "--overwrite"])
    assert cli.cmd_anim_all(args) == 0
    assert paid == ["s_warrior_01", "warrior_00"]


def test_anim_all_prints_which_warrior_of_how_many(tmp_path, monkeypatch, capsys):
    cells = tmp_path / "s" / "cells"
    cells.mkdir(parents=True)
    for name in ("s_a", "s_b"):
        (cells / f"{name}.png").write_bytes(b"")
    monkeypatch.setattr(cli, "session_dir", lambda _s: tmp_path / "s")
    monkeypatch.setattr(cli, "committed_monster", lambda name: False)
    monkeypatch.setattr(cli, "cmd_anim", lambda a: 0)
    monkeypatch.setattr(cli, "cmd_frames", lambda a: 0)
    cli.cmd_anim_all(cli.build_parser().parse_args(["anim-all", "--session", "s", "--yes"]))
    out = capsys.readouterr().out
    assert "anim-all: 1/2 s_a" in out and "anim-all: 2/2 s_b" in out


def test_frames_refuses_a_committed_monster_folder(monkeypatch, capsys):
    monkeypatch.setattr(cli, "committed_monster", lambda name: True)
    args = cli.build_parser().parse_args(["frames", "--session", "s", "--name", "warrior_00", "--yes"])
    assert cli.cmd_frames(args) == 1
    assert "committed warrior" in capsys.readouterr().err


def test_committed_monster_asks_git():
    assert cli.committed_monster("warrior_00") is True
    assert cli.committed_monster("no_such_warrior_zz") is False


def test_detail_carries_the_last_clip_cost(tmp_path, monkeypatch):
    work, _monsters, _maps = patch_roots(monkeypatch, tmp_path)
    (work / "s").mkdir()
    (work / "s" / "session.json").write_text(json.dumps({"calls": [
        {"step": "anim:a:idle", "cost_usd": 0.1794}, {"step": "stats", "cost_usd": None}]}), encoding="utf-8")
    assert web.session_detail("s")["clip_cost"] == 0.1794
    (work / "s" / "session.json").write_text("{}", encoding="utf-8")
    assert web.session_detail("s")["clip_cost"] is None


# ---- start images and new sessions ----

def _png_data_url(color=(200, 30, 30)) -> str:
    import base64
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), color).save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def test_a_chosen_file_lands_in_starts_and_a_clash_gets_a_number(tmp_path, monkeypatch):
    work, _monsters, _maps = patch_roots(monkeypatch, tmp_path)
    first = web.save_start("pyramid interior.png", _png_data_url())
    second = web.save_start("pyramid interior.png", _png_data_url())
    assert first == work / "_starts" / "pyramid_interior.png"
    assert second == work / "_starts" / "pyramid_interior_2.png"
    assert {x["name"] for x in web.list_starts()} == {"pyramid_interior.png", "pyramid_interior_2.png"}
    with pytest.raises(ValueError):
        web.save_start("notes.txt", _png_data_url())
    with pytest.raises(ValueError):
        web.save_start("fake.png", "data:image/png;base64,aGVsbG8=")


def test_starts_is_never_a_session(tmp_path, monkeypatch):
    work, _monsters, _maps = patch_roots(monkeypatch, tmp_path)
    web.save_start("a.png", _png_data_url())
    (work / "real_v1").mkdir()
    assert [x["name"] for x in web.sessions()] == ["real_v1"]
    with pytest.raises(ValueError):
        web.build_argv({"step": "new", "session": "_starts", "start": "a.png", "kind": "map"})


def test_new_needs_a_start_image_a_kind_and_a_free_name(tmp_path, monkeypatch):
    work, _monsters, _maps = patch_roots(monkeypatch, tmp_path)
    path = web.save_start("a.png", _png_data_url())
    key, args, _locks = web.build_argv({"step": "new", "session": "a_v1", "start": "a.png", "kind": "sheet"})
    assert key == "a_v1"
    assert args == ["new", "--session", "a_v1", "--image", str(path.resolve()), "--kind", "sheet", "--yes"]
    for bad in ({"start": "missing.png", "kind": "map"}, {"start": "a.png", "kind": "video"},
                {"start": "../a.png", "kind": "map"}):
        with pytest.raises(ValueError):
            web.build_argv({"step": "new", "session": "a_v1", **bad})
    (work / "a_v1").mkdir()
    (work / "a_v1" / "session.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError):
        web.build_argv({"step": "new", "session": "a_v1", "start": "a.png", "kind": "map"})


def _start_image(tmp_path) -> Path:
    from PIL import Image
    path = tmp_path / "elsewhere" / "pyr.jpg"
    path.parent.mkdir()
    Image.new("RGB", (16, 16), (10, 10, 10)).save(path)
    return path


def test_new_map_copies_the_image_in_then_draws_the_scene(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    src = _start_image(tmp_path)
    seen = []
    monkeypatch.setattr(cli, "cmd_scene", lambda a: seen.append(a.image) or 0)
    assert cli.main(["new", "--session", "pyr_v1", "--image", str(src), "--kind", "map", "--yes"]) == 0
    work = tmp_path / "generated" / "entity_pipeline" / "pyr_v1"
    assert (work / "start.jpg").is_file()
    data = json.loads((work / "session.json").read_text(encoding="utf-8"))
    assert data["start"] == {"image": "pyr.jpg", "kind": "map"}
    assert Path(seen[0]) == Path("generated/entity_pipeline/pyr_v1/start.jpg")
    assert cli.main(["new", "--session", "pyr_v1", "--image", str(src), "--kind", "map", "--yes"]) == 1


def test_new_sheet_starts_at_cut_and_skips_the_scene(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    src = _start_image(tmp_path)
    cut = []
    monkeypatch.setattr(cli, "cmd_cut", lambda a: cut.append(a.session) or 0)
    monkeypatch.setattr(cli, "cmd_scene", lambda a: pytest.fail("scene must not run for a sheet"))
    assert cli.main(["new", "--session", "pyr_v1", "--image", str(src), "--kind", "sheet", "--yes"]) == 0
    work = tmp_path / "generated" / "entity_pipeline" / "pyr_v1"
    assert (work / "sheet.png").is_file() and cut == ["pyr_v1"]
    steps = web.step_status(work)
    assert steps["scene"] == "skipped" and steps["sheet"] == "done"


# ---- remove: set aside, never delete ----

def _cut_session(tmp_path, names=("s_a", "s_b", "s_c")) -> Path:
    from PIL import Image
    w = tmp_path / "generated" / "entity_pipeline" / "s"
    (w / "cells").mkdir(parents=True)
    for i, name in enumerate(names):
        Image.new("RGBA", (4, 4)).save(w / "cells" / f"{name}.png")
        (w / "anim" / name).mkdir(parents=True)
        (w / "anim" / name / "idle.mp4").write_bytes(b"x")
    boxes = [[name, [i * 10, 0, i * 10 + 5, 5]] for i, name in enumerate(names)]
    (w / "layout.json").write_text(json.dumps({"named_boxes": boxes}), encoding="utf-8")
    return w


def test_a_removed_cell_leaves_the_cut_and_its_clips_go_with_it(tmp_path, monkeypatch):
    from tools.entity_pipeline.stats import adopt_names, sheet_cells
    monkeypatch.chdir(tmp_path)
    w = _cut_session(tmp_path)
    assert cli.main(["remove", "--what", "cell", "--session", "s", "--name", "s_b"]) == 0
    assert [n for n, _box in sheet_cells(w)] == ["s_a", "s_c"]
    assert not (w / "anim" / "s_b").exists()
    assert list((w / "cells" / "old").glob("*/s_b.png")) and list((w / "cells" / "old").glob("*/s_b/idle.mp4"))
    scores = {"s_a": {"name": "s_spear"}, "s_c": {"name": "s_c"}}
    adopt_names(w, sheet_cells(w), scores, monsters=tmp_path / "monsters")
    layout = json.loads((w / "layout.json").read_text(encoding="utf-8"))
    assert [n for n, _box in layout["named_boxes"]] == ["s_spear", "s_b", "s_c"]
    assert [n for n, _box in sheet_cells(w)] == ["s_spear", "s_c"]


def test_remove_a_clip_a_start_and_a_session(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    w = _cut_session(tmp_path)
    assert cli.main(["remove", "--what", "clip", "--session", "s", "--name", "s_a", "--action", "idle"]) == 0
    assert not (w / "anim" / "s_a" / "idle.mp4").exists()
    starts = w.parent / "_starts"
    starts.mkdir()
    (starts / "map.png").write_bytes(b"x")
    assert cli.main(["remove", "--what", "start", "--name", "map.png"]) == 0
    assert not (starts / "map.png").exists() and list((starts / "old").glob("*/map.png"))
    assert cli.main(["remove", "--what", "session", "--session", "s"]) == 0
    assert not w.exists() and list((w.parent / "_old").glob("*/s/layout.json"))
    assert cli.main(["remove", "--what", "session", "--session", "s"]) == 1


def test_remove_frames_never_touches_a_committed_warrior(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    _cut_session(tmp_path)
    monkeypatch.setattr(cli, "committed_monster", lambda name: True)
    assert cli.main(["remove", "--what", "frames", "--session", "s", "--name", "s_a"]) == 1
    assert "committed" in capsys.readouterr().err


def test_the_page_can_only_remove_what_the_session_has(tmp_path, monkeypatch):
    work, _monsters, _maps = patch_roots(monkeypatch, tmp_path)
    (work / "s" / "cells").mkdir(parents=True)
    (work / "s" / "cells" / "s_a.png").write_bytes(b"")
    _key, args, locks = web.build_argv({"step": "remove", "what": "clip", "session": "s", "name": "s_a", "action": "move"})
    assert args == ["remove", "--what", "clip", "--session", "s", "--name", "s_a", "--action", "move"]
    assert locks == {"session:s"}
    _key, args, _locks = web.build_argv({"step": "remove", "what": "session", "session": "s"})
    assert args == ["remove", "--what", "session", "--session", "s"]
    for bad in ({"what": "cell", "name": "s_zz"}, {"what": "clip", "name": "s_a", "action": "dance"},
                {"what": "everything", "name": "s_a"}):
        with pytest.raises(ValueError):
            web.build_argv({"step": "remove", "session": "s", **bad})
    with pytest.raises(ValueError):
        web.build_argv({"step": "remove", "what": "start", "name": "../s/cells/s_a.png"})
    web.save_start("m.png", _png_data_url())
    key, args, locks = web.build_argv({"step": "remove", "what": "start", "name": "m.png"})
    assert (key, args, locks) == ("starts", ["remove", "--what", "start", "--name", "m.png"], {"starts"})
    (work / "old").mkdir()
    assert [x["name"] for x in web.sessions()] == ["s"]


# ---- editable prompts, presets, default ----

def test_presets_start_with_built_in_and_keep_a_default(tmp_path, monkeypatch):
    patch_roots(monkeypatch, tmp_path)
    p = web.load_prompts()
    assert p["scene"] == {"default": "built-in", "presets": {"built-in": cli.SCENE_PROMPT}}
    web.save_prompt({"step": "scene", "name": "tomb", "text": " A crypt fight. ", "default": True})
    web.save_prompt({"step": "sheet", "name": "eight", "text": "Eight warriors."})
    p = web.load_prompts()
    assert p["scene"]["default"] == "tomb" and p["scene"]["presets"]["tomb"] == "A crypt fight."
    assert p["sheet"]["default"] == "built-in" and p["sheet"]["presets"]["eight"] == "Eight warriors."
    web.save_prompt({"step": "scene", "name": "built-in", "default": True})
    assert web.load_prompts()["scene"]["default"] == "built-in"
    for bad in ({"step": "scene", "name": "built-in", "text": "x"}, {"step": "anim", "name": "a", "text": "x"},
                {"step": "scene", "name": "", "text": "x"}, {"step": "scene", "name": "a", "text": "  "},
                {"step": "scene", "name": "nope", "default": True}):
        with pytest.raises(ValueError):
            web.save_prompt(bad)


def test_a_prompt_from_the_page_reaches_the_cli_as_a_file(tmp_path, monkeypatch):
    work, _monsters, _maps = patch_roots(monkeypatch, tmp_path)
    (work / "s").mkdir()
    _key, args, _locks = web.build_argv({"step": "sheet", "session": "s", "prompt": "Six warriors, black gaps."})
    assert args[:4] == ["sheet", "--session", "s", "--yes"] and args[4] == "--prompt-file"
    assert Path(args[5]).read_text(encoding="utf-8") == "Six warriors, black gaps."
    _key, args, _locks = web.build_argv({"step": "sheet", "session": "s"})
    assert "--prompt-file" not in args


def test_a_given_prompt_stays_with_the_session(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "map.png").write_bytes(b"x")
    (tmp_path / "p.txt").write_text("A crypt fight.\n", encoding="utf-8")
    sent = []
    monkeypatch.setattr(cli, "_gate", lambda args, step, dest, base, *rest, **kw: sent.append(base) or True)
    assert cli.main(["scene", "--session", "s", "--image", "map.png", "--yes", "--prompt-file", "p.txt"]) == 0
    assert cli.main(["scene", "--session", "s", "--image", "map.png", "--yes", "--force"]) == 0
    assert cli.main(["scene", "--session", "t", "--image", "map.png", "--yes"]) == 0
    assert sent == ["A crypt fight.", "A crypt fight.", cli.SCENE_PROMPT]
