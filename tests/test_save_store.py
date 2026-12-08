"""save_store: slots, one commit for several records, the backup, format upgrades (PLAN_game_modes.md 5.2,
step 2b). On a temp folder; no game, no level."""

import json
import logging
import os
import sys
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = REPO_ROOT / "Code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import pytest  # noqa: E402

import save_store  # noqa: E402
from save_store import HERO, PROGRESS, LocalFiles, SaveDamaged, SaveTooNew, level_key  # noqa: E402

PIECE = "frostreach/07/02"


def _hero(gold=10, name="Barbarian"):
    return {"version": 1, "id": "h1", "revision": 0, "class": "../Graphics/Player/barb/", "name": name,
            "power_level": 3, "gold": gold, "items": [{"slot": "pack_0", "item_id": "frozen_fish", "qty": 2,
                                                       "durability": None}]}


def _progress(piece=PIECE, x=100.0):
    return {"world": "frostreach/07", "piece": piece, "position": [x, 200.0], "visited": [piece],
            "world_clock": {"current_time": 7.5}, "story_flags": {}, "scores": {}}


class _Crash(Exception):
    """Stands for the process dying at that moment."""


def _crash_on(monkeypatch, when):
    """Make save_store's rename raise _Crash on the call where `when(src, dst)` is true."""
    real = save_store._replace

    def replace(src, dst):
        if when(src, dst):
            raise _Crash(dst)
        real(src, dst)
    monkeypatch.setattr(save_store, "_replace", replace)


def test_saves_dir_follows_the_env(monkeypatch, tmp_path):
    monkeypatch.setenv("PRCH_SAVE_DIR", str(tmp_path))
    assert save_store.saves_dir() == str(tmp_path)
    monkeypatch.delenv("PRCH_SAVE_DIR")
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    assert save_store.saves_dir() == str(tmp_path / "roaming" / "Pixel Realm Combat Heroes" / "saves")


def test_round_trip(tmp_path):
    store = LocalFiles(str(tmp_path))
    slot = store.new_slot()
    level = {"version": "abc", "killed": ["e1", "e2"]}
    store.commit(slot, {HERO: _hero(), PROGRESS: _progress(), level_key(PIECE): level})
    again = LocalFiles(str(tmp_path)).read(slot)
    assert again == {HERO: _hero(), PROGRESS: _progress(), level_key(PIECE): level}
    # A commit of some records keeps the others.
    store.commit(slot, {HERO: _hero(gold=99)})
    again = store.read(slot)
    assert again[HERO]["gold"] == 99 and again[PROGRESS] == _progress() and again[level_key(PIECE)] == level
    # Only the current generation and the one before are kept.
    store.commit(slot, {HERO: _hero(gold=100)})
    assert len([n for n in os.listdir(tmp_path / slot) if n.startswith("g")]) == 2


def test_crash_before_the_head_rename_keeps_all_old_records(tmp_path, monkeypatch):
    store = LocalFiles(str(tmp_path))
    slot = store.new_slot()
    store.commit(slot, {HERO: _hero(gold=1), PROGRESS: _progress(x=1)})
    # The new head is written to its temporary file; the process dies before the rename.
    _crash_on(monkeypatch, lambda src, dst: os.path.basename(dst) == save_store.HEAD)
    with pytest.raises(_Crash):
        store.commit(slot, {HERO: _hero(gold=2), PROGRESS: _progress(x=2)})
    assert (tmp_path / slot / (save_store.HEAD + ".tmp")).exists()
    monkeypatch.undo()
    again = LocalFiles(str(tmp_path)).read(slot)
    assert again[HERO]["gold"] == 1 and again[PROGRESS]["position"][0] == 1
    # The next commit goes through over the leftovers.
    store.commit(slot, {HERO: _hero(gold=3)})
    assert store.read(slot)[HERO]["gold"] == 3 and store.read(slot)[PROGRESS]["position"][0] == 1


def test_crash_between_two_files_of_one_commit_keeps_all_old_records(tmp_path, monkeypatch):
    store = LocalFiles(str(tmp_path))
    slot = store.new_slot()
    store.commit(slot, {HERO: _hero(gold=1), PROGRESS: _progress(x=1)})
    written = []

    def second_file(src, dst):
        written.append(dst)
        return len(written) == 2            # hero.json is in; the process dies on progress.json
    _crash_on(monkeypatch, second_file)
    with pytest.raises(_Crash):
        store.commit(slot, {HERO: _hero(gold=2), PROGRESS: _progress(x=2)})
    monkeypatch.undo()
    assert os.path.basename(written[0]) == "hero.json"
    again = LocalFiles(str(tmp_path)).read(slot)
    assert again[HERO]["gold"] == 1 and again[PROGRESS]["position"][0] == 1


def _current_gen_dir(root, slot):
    head = json.loads((root / slot / save_store.HEAD).read_text(encoding="utf-8"))
    return root / slot / f"g{head['generation']:06d}"


def test_a_damaged_record_falls_back_to_the_whole_backup(tmp_path, caplog):
    store = LocalFiles(str(tmp_path))
    slot = store.new_slot()
    store.commit(slot, {HERO: _hero(gold=1), PROGRESS: _progress(x=1)})
    store.commit(slot, {HERO: _hero(gold=2), PROGRESS: _progress(x=2)})
    path = _current_gen_dir(tmp_path, slot) / "progress.json"
    text = path.read_text(encoding="utf-8")
    assert "frostreach/07/02" in text
    path.write_text(text.replace("frostreach/07/02", "frostreach/07/03"), encoding="utf-8")   # one byte
    with caplog.at_level(logging.WARNING, logger="save_store"):
        again = store.read(slot)
    # Both records from the generation before: never the new hero with the old progress.
    assert again[HERO]["gold"] == 1 and again[PROGRESS]["position"][0] == 1
    assert "damaged" in caplog.text and "backup" in caplog.text


def test_a_damaged_head_falls_back_to_the_backup_head(tmp_path):
    store = LocalFiles(str(tmp_path))
    slot = store.new_slot()
    store.commit(slot, {HERO: _hero(gold=1)})
    store.commit(slot, {HERO: _hero(gold=2)})
    (tmp_path / slot / save_store.HEAD).write_text('{"format": 1, "generat', encoding="utf-8")
    assert store.read(slot)[HERO]["gold"] == 1
    # Everything damaged: refused, not a crash.
    for gen in os.listdir(tmp_path / slot):
        if gen.startswith("g"):
            for f in os.listdir(tmp_path / slot / gen):
                (tmp_path / slot / gen / f).write_text("{}", encoding="utf-8")
    with pytest.raises(SaveDamaged):
        store.read(slot)
    assert [s.error is not None for s in store.list_slots()] == [True]


def test_a_save_from_a_newer_game_is_refused(tmp_path):
    store = LocalFiles(str(tmp_path))
    slot = store.new_slot()
    store.commit(slot, {HERO: _hero()})
    path = _current_gen_dir(tmp_path, slot) / "hero.json"
    envelope = json.loads(path.read_text(encoding="utf-8"))
    envelope["format"] = save_store.FORMAT + 1
    path.write_text(json.dumps(save_store.seal(envelope)), encoding="utf-8")
    with pytest.raises(SaveTooNew) as err:
        store.read(slot)
    assert "newer version of the game" in str(err.value)
    with pytest.raises(SaveTooNew):              # and not written over
        store.commit(slot, {HERO: _hero(gold=5)})
    info = store.list_slots()[0]
    assert "newer version" in info.error and info.too_new


def test_old_formats_are_upgraded_step_by_step(tmp_path, monkeypatch):
    """No real step yet (format 1 is the first): a fake format 0 -> 1 step shows the mechanism runs."""
    monkeypatch.setattr(save_store, "UPGRADES", {0: lambda key, data: dict(data, upgraded_from_0=key)})
    store = LocalFiles(str(tmp_path))
    slot = store.new_slot()
    store.commit(slot, {HERO: _hero()})
    path = _current_gen_dir(tmp_path, slot) / "hero.json"
    old = save_store.seal({"format": 0, "key": HERO, "data": _hero(gold=7)})   # as a format-0 game wrote it
    path.write_text(json.dumps(old), encoding="utf-8")
    assert store.read(slot)[HERO] == dict(_hero(gold=7), upgraded_from_0=HERO)
    monkeypatch.setattr(save_store, "UPGRADES", {})
    with pytest.raises(save_store.SaveError):    # no step for that format: refused, not loaded wrong
        store.read(slot)


def test_slots_listed_most_recent_first_and_heroes_named(tmp_path, monkeypatch):
    store = LocalFiles(str(tmp_path))
    assert store.list_slots() == []
    clock = iter([1000.0, 2000.0, 3000.0])
    monkeypatch.setattr(save_store, "_now", lambda: next(clock))
    a, b = store.new_slot(), store.new_slot()
    assert (a, b) == ("slot_001", "slot_002")
    empty = store.new_slot()                      # made, never saved: not listed
    store.commit(a, {HERO: _hero(name="Barbarian"), PROGRESS: _progress("frostreach/07/01")})
    store.commit(b, {HERO: _hero(name="Barbarian 2"), PROGRESS: _progress()})
    store.commit(a, {PROGRESS: _progress("frostreach/07/03")})
    listed = store.list_slots()
    assert [s.slot for s in listed] == [a, b] and empty not in [s.slot for s in listed]
    first = listed[0]
    assert (first.name, first.hero_class, first.hero_level, first.piece, first.saved_at) == \
        ("Barbarian", "../Graphics/Player/barb/", 3, "frostreach/07/03", 3000.0)
    taken = [s.name for s in listed]
    assert save_store.hero_name("Barbarian", taken) == "Barbarian 3"
    assert save_store.hero_name("Mage", taken) == "Mage"


def test_unknown_pieces_are_dropped_and_logged(caplog):
    records = {HERO: _hero(), PROGRESS: dict(_progress(), visited=[PIECE, "frostreach/99/01"]),
               level_key(PIECE): {"k": 1}, level_key("frostreach/99/01"): {"k": 2}}
    with caplog.at_level(logging.WARNING, logger="save_store"):
        out = save_store.drop_unknown_pieces(records, {PIECE})
    assert out[PROGRESS]["visited"] == [PIECE] and set(out) == {HERO, PROGRESS, level_key(PIECE)}
    assert "frostreach/99/01" in caplog.text


class _Slot:
    def __init__(self, slot_id):
        self.id, self.item, self.quantity = slot_id, None, 0

    @property
    def empty(self):
        return self.item is None

    def clear(self):
        self.item, self.quantity = None, 0


def test_an_unknown_item_id_is_dropped_on_load(tmp_path, caplog):
    """Saved, read back, put on a hero: an item the game no longer has is dropped and logged
    (hero_record.apply), the rest kept."""
    import hero_record
    store = LocalFiles(str(tmp_path))
    slot = store.new_slot()
    hero = _hero()
    hero["items"].append({"slot": "pack_1", "item_id": "no_such_item", "qty": 1, "durability": None})
    hero["hand"] = None
    store.commit(slot, {HERO: hero})
    record = store.read(slot)[HERO]
    record = {k: record[k] for k in ("items", "hand")}
    inv = SimpleNamespace(slots=[_Slot("pack_0"), _Slot("pack_1")], hand_item=None, hand_qty=0,
                          _changed=lambda: None)
    player = SimpleNamespace(inventory=inv)
    known = {"frozen_fish"}
    with caplog.at_level(logging.WARNING, logger="hero_record"):
        hero_record.apply(record, player, lambda item_id: SimpleNamespace(item_id=item_id) if item_id in known
                          else None, now=0)
    assert inv.slots[0].item.item_id == "frozen_fish" and inv.slots[0].quantity == 2
    assert inv.slots[1].empty
    assert "no_such_item" in caplog.text
