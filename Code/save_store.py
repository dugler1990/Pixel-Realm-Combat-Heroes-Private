"""Save files: slots, records, one commit for several records (PLAN_game_modes.md 5.2 "Save", "Safety").

One save slot = one hero and his journey. A slot holds records, by key:
- "hero": the hero record, as hero_record.write gives it.
- "progress": the journey: world id, the piece he is in, where he stands in it, visited pieces, the
  world clock, story flags, score tables (Main2 writes it).
- "level/<piece>" (e.g. "level/frostreach/07/02"): one per level, its level state (the next step).

Each record is JSON with the save format number and a checksum. `SaveStore` is the interface (a server
back end comes later with the same JSON); `LocalFiles` keeps slots as folders on this computer:

    <saves>/<slot>/head.json            which generation is current, and the one before it
    <saves>/<slot>/head.bak.json        the head before the last commit
    <saves>/<slot>/g000007/hero.json    every record of generation 7, one file each

A commit writes a whole new generation folder (each file: a temporary file, flushed and fsynced, then
renamed into place), then renames a new head over the old one. Until that rename the old head names
the old generation, so after a crash at any moment the slot holds all of the old records or all of the
new. The generation before is kept as the backup: a damaged head, or a record whose checksum fails or
is missing, makes the slot read from it instead.

Old saves are upgraded one format step at a time (UPGRADES); a save from a newer game is refused.

Pure Python: no pygame, so the server can use it.
"""
import hashlib
import json
import logging
import os
import re
import shutil
import time

# The save format this game writes. A record of an older format is upgraded by UPGRADES on reading; a
# newer one is refused (SaveTooNew).
FORMAT = 1

# from format n -> a function (key, data) -> the data at format n + 1. None yet: format 1 is the first.
UPGRADES = {}

HERO = "hero"
PROGRESS = "progress"
LEVEL_PREFIX = "level/"

# Windows can hold a file for a moment (a virus scanner, the indexer): a rename that fails for that is
# tried again this many times, this long apart.
REPLACE_ATTEMPTS = 10
REPLACE_WAIT_S = 0.05

HEAD = "head.json"
HEAD_BACKUP = "head.bak.json"
SLOT_PREFIX = "slot_"

_log = logging.getLogger(__name__)


class SaveError(Exception):
    """A slot that cannot be read."""


class SaveTooNew(SaveError):
    """Made by a newer game than this one: not loaded."""


class SaveDamaged(SaveError):
    """Neither the current records nor the backup can be read."""


def saves_dir():
    """PRCH_SAVE_DIR when set, else the user's data folder: %APPDATA%\\Pixel Realm Combat Heroes\\saves."""
    override = os.environ.get("PRCH_SAVE_DIR")
    if override:
        return override
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "Pixel Realm Combat Heroes", "saves")


def level_key(piece):
    return LEVEL_PREFIX + piece


def hero_name(base, taken):
    """`base` ("Barbarian") if no hero has it, else "Barbarian 2", "Barbarian 3", ... the first free."""
    taken = set(taken)
    if base not in taken:
        return base
    n = 2
    while f"{base} {n}" in taken:
        n += 1
    return f"{base} {n}"


def drop_unknown_pieces(records, known):
    """Records without the pieces `known` (a set of piece ids) no longer has: visited pieces and level
    records of a level removed from the game are dropped and logged."""
    out = {}
    for key, data in records.items():
        if key.startswith(LEVEL_PREFIX) and key[len(LEVEL_PREFIX):] not in known:
            _log.warning("save: no level %r any more, its record dropped", key[len(LEVEL_PREFIX):])
            continue
        out[key] = data
    progress = out.get(PROGRESS)
    if progress is not None and "visited" in progress:
        gone = [p for p in progress["visited"] if p not in known]
        if gone:
            _log.warning("save: no level %r any more, dropped from visited", gone)
            progress = dict(progress, visited=[p for p in progress["visited"] if p in known])
            out[PROGRESS] = progress
    return out


class SlotInfo:
    """One line of the Load list."""

    def __init__(self, slot, saved_at=None, name=None, hero_class=None, hero_level=None, piece=None,
                 error=None, too_new=False, counters=None):
        self.slot = slot
        self.too_new = too_new        # the error is a save from a newer game
        self.saved_at = saved_at      # seconds since the epoch, when last played (saved)
        self.name = name
        self.hero_class = hero_class  # the hero record's "class" (the class folder)
        self.hero_level = hero_level
        self.piece = piece
        self.counters = dict(counters or {})   # the hero record's counters (hero_rules.COUNTERS)
        self.error = error            # why it cannot be loaded, else None

    def __repr__(self):
        return f"SlotInfo({self.slot!r}, {self.name!r}, {self.piece!r}, error={self.error!r})"


class SaveStore:
    """The storage interface. Records are plain JSON-able dicts, by key (HERO, PROGRESS, level_key)."""

    def list_slots(self):
        """Every slot that holds a save, most recently played first (SlotInfo)."""
        raise NotImplementedError

    def new_slot(self):
        """A new, empty slot id."""
        raise NotImplementedError

    def read(self, slot):
        """{key: data} of the slot, upgraded to FORMAT. SaveTooNew / SaveDamaged when it cannot be."""
        raise NotImplementedError

    def commit(self, slot, records):
        """Write `records` ({key: data}) as one change; the slot's other records stay as they are."""
        raise NotImplementedError


# --- one record -------------------------------------------------------------------------------------

def _checksum(envelope):
    body = {k: v for k, v in envelope.items() if k != "checksum"}
    text = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def seal(envelope):
    """`envelope` with its checksum."""
    out = {k: v for k, v in envelope.items() if k != "checksum"}
    out["checksum"] = _checksum(out)
    return out


def _too_new(fmt):
    return SaveTooNew(f"This save was made by a newer version of the game (save format {fmt}; this game "
                      f"reads up to {FORMAT}). It was not loaded.")


def _upgrade(key, fmt, data):
    while fmt < FORMAT:
        step = UPGRADES.get(fmt)
        if step is None:
            raise SaveDamaged(f"no upgrade from save format {fmt}")
        data = step(key, data)
        fmt += 1
    return data


def _now():
    return time.time()


def _file_name(key):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", key) + ".json"


# --- files ------------------------------------------------------------------------------------------

def _replace(src, dst):
    """os.replace, tried again while Windows holds the file."""
    for attempt in range(REPLACE_ATTEMPTS):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == REPLACE_ATTEMPTS - 1:
                raise
            time.sleep(REPLACE_WAIT_S)


def write_json(path, obj):
    """A temporary file, flushed and fsynced, renamed over `path`. Public: the score table writes this way
    too (score_table.py)."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
    _replace(tmp, path)


def read_sealed(path):
    """The envelope in `path` if its checksum holds; SaveTooNew for a newer format; else None."""
    try:
        with open(path, encoding="utf-8") as fh:
            envelope = json.load(fh)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        _log.warning("save: cannot read %s: %s", path, exc)
        return None
    if not isinstance(envelope, dict) or envelope.get("checksum") != _checksum(envelope):
        _log.warning("save: %s is damaged (checksum)", path)
        return None
    fmt = envelope.get("format")
    if not isinstance(fmt, int):
        _log.warning("save: %s has no format number", path)
        return None
    if fmt > FORMAT:
        raise _too_new(fmt)
    return envelope


class LocalFiles(SaveStore):
    """Slots as folders under `root` (saves_dir())."""

    def __init__(self, root=None):
        self.root = root or saves_dir()

    def _slot_dir(self, slot):
        return os.path.join(self.root, slot)

    @staticmethod
    def _gen_name(gen):
        return f"g{gen:06d}"

    # -- interface --

    def list_slots(self):
        if not os.path.isdir(self.root):
            return []
        out = []
        for slot in sorted(os.listdir(self.root)):
            if not os.path.isdir(self._slot_dir(slot)) or not self._has_save(slot):
                continue
            try:
                head, _, records = self._read(slot)
            except SaveError as exc:
                out.append(SlotInfo(slot, error=str(exc), too_new=isinstance(exc, SaveTooNew)))
                continue
            hero = records.get(HERO, {})
            progress = records.get(PROGRESS, {})
            out.append(SlotInfo(slot, saved_at=head.get("saved_at"), name=hero.get("name"),
                                hero_class=hero.get("class"), hero_level=hero.get("power_level"),
                                piece=progress.get("piece"), counters=hero.get("counters")))
        out.sort(key=lambda s: s.saved_at or 0, reverse=True)
        return out

    def new_slot(self):
        os.makedirs(self.root, exist_ok=True)
        numbers = [int(m.group(1)) for m in (re.fullmatch(SLOT_PREFIX + r"(\d+)", n) for n in os.listdir(self.root))
                   if m]
        slot = f"{SLOT_PREFIX}{(max(numbers) + 1) if numbers else 1:03d}"
        os.makedirs(self._slot_dir(slot))
        return slot

    def read(self, slot):
        return self._read(slot)[2]

    def commit(self, slot, records):
        folder = self._slot_dir(slot)
        os.makedirs(folder, exist_ok=True)
        head, used, old = None, None, {}
        if self._has_save(slot):
            try:
                head, used, old = self._read(slot)
            except SaveTooNew:
                raise                               # never write over a newer game's save
            except SaveDamaged as exc:
                _log.warning("save: slot %s unreadable (%s); written from what is given only", slot, exc)
        merged = dict(old)
        merged.update(records)
        gens = self._generations(folder)
        gen = max(gens + ([head["generation"]] if head else []) + [0]) + 1
        gen_dir = os.path.join(folder, self._gen_name(gen))
        if os.path.exists(gen_dir):
            shutil.rmtree(gen_dir)
        os.makedirs(gen_dir)
        files = {}
        for key in sorted(merged):
            name = _file_name(key)
            files[key] = name
            write_json(os.path.join(gen_dir, name), seal({"format": FORMAT, "key": key, "data": merged[key]}))
        new_head = seal({"format": FORMAT, "slot": slot, "generation": gen, "previous": used,
                         "saved_at": _now(), "records": files})
        head_path = os.path.join(folder, HEAD)
        if head is not None and used == head["generation"] and os.path.exists(head_path):
            write_json(os.path.join(folder, HEAD_BACKUP), head)
        write_json(head_path, new_head)
        for old_gen in self._generations(folder):
            if old_gen not in (gen, used):
                shutil.rmtree(os.path.join(folder, self._gen_name(old_gen)), ignore_errors=True)

    # -- inside --

    @staticmethod
    def _generations(folder):
        return sorted(int(n[1:]) for n in os.listdir(folder) if re.fullmatch(r"g\d{6}", n))

    def _read(self, slot):
        """(head, generation read, records): the current generation, else the one before it."""
        folder = self._slot_dir(slot)
        if not os.path.isdir(folder):
            raise SaveDamaged(f"no save slot {slot!r}")
        main = read_sealed(os.path.join(folder, HEAD))
        heads = [h for h in (main, read_sealed(os.path.join(folder, HEAD_BACKUP))) if h is not None]
        # The head's generation, the backup head's, then the generation each names as the one before.
        candidates = [(h, h.get("generation"), h.get("records")) for h in heads]
        candidates += [(h, h.get("previous"), None) for h in heads]
        tried = []
        for head, gen, files in candidates:
            if gen is None or gen in tried:
                continue
            tried.append(gen)
            records = self._read_generation(folder, gen, files)
            if records is not None:
                if main is None or gen != main.get("generation"):
                    _log.warning("save: slot %s read from its backup (generation %s)", slot, gen)
                return head, gen, records
        raise SaveDamaged(f"save slot {slot!r} is damaged and has no readable backup")

    def _has_save(self, slot):
        folder = self._slot_dir(slot)
        return any(os.path.exists(os.path.join(folder, n)) for n in (HEAD, HEAD_BACKUP))

    def _read_generation(self, folder, gen, files=None):
        """{key: data} of generation `gen`, or None when a record is missing or damaged. `files`: the
        head's list for that generation; without it (the backup generation), every file in the folder."""
        gen_dir = os.path.join(folder, self._gen_name(gen))
        if not os.path.isdir(gen_dir):
            return None
        if files is None:
            names = [n for n in os.listdir(gen_dir) if n.endswith(".json")]
        else:
            names = list(files.values())
        records = {}
        for name in names:
            envelope = read_sealed(os.path.join(gen_dir, name))
            if envelope is None:
                return None
            key = envelope.get("key")
            if files is not None and files.get(key) != name:
                _log.warning("save: %s holds %r, not what the head says", name, key)
                return None
            records[key] = _upgrade(key, envelope["format"], envelope.get("data"))
        return records
