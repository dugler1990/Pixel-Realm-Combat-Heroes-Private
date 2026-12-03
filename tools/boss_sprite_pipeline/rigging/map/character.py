"""A character: body type, rig version, template, and its differences. generated/bosses/characters/<id>/character.json

{"id", "body": body type, "rig": N, "template", "follow", "map": {settings}, "off": [steps or blocks switched off], "note"}

follow true (default): the template's values are live; map holds only this character's differences. follow false: map holds
every value, the character's own; a template edit does not reach it.

Results (pose-check angles, proportions) are never stored here; they live in each bake's run.json."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from ..blocks import paths
from ..blocks.settings import Setting, SettingError, resolve as _resolve
from ..rig import version
from . import pairs, templates

TABLES = ("roles_bool",)            # settings that are a table by part: differences are kept per part
KEYS = ("id", "body", "rig", "template", "follow", "map", "off")


def path(cid: str) -> Path:
    return paths.character_dir(cid) / "character.json"


def exists(cid: str) -> bool:
    return path(cid).is_file()


def all_ids() -> list[str]:
    root = paths.characters()
    if not root.is_dir():
        return []
    return sorted(p.name for p in root.iterdir() if (p / "character.json").is_file())


def bind_flags(values: dict, parts: list[str]) -> dict[str, bool]:
    """Which parts are lined up with the source."""
    return {p: bool(values["bind"].get(p, values["bind_default"])) for p in parts}


@dataclass
class Character:
    id: str
    body: str                       # body type
    rig: int                        # rig version
    template: str
    follow: bool = True
    map: dict = field(default_factory=dict)
    off: list = field(default_factory=list)
    note: str = ""

    @classmethod
    def from_json(cls, d: dict) -> "Character":
        for key in KEYS:
            if key not in d:
                old = " (a file from before the templates)" if "mode" in d.get("map", {}) else ""
                raise SettingError(f"character file: missing {key}{old}")
        return cls(**{k: d[k] for k in KEYS}, note=d.get("note", ""))

    @classmethod
    def load(cls, cid: str) -> "Character":
        return cls.from_json(json.loads(path(cid).read_text(encoding="utf-8")))

    @classmethod
    def create(cls, cid: str, template: str, rig: int, note: str = "", follow: bool = True) -> "Character":
        char = cls(cid, templates.get(template).kind.name, rig, template, note=note)
        char = char if follow else char.frozen()
        char.save()
        return char

    def to_json(self) -> dict:
        return asdict(self)

    def save(self) -> None:
        self.validate()
        p = path(self.id)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.to_json(), indent=1), encoding="utf-8")

    def steps(self):
        """Its template."""
        return templates.get(self.template)

    def declared(self) -> list[Setting]:
        return self.steps().declared()

    def validate(self) -> None:
        t = self.steps()
        if self.body != t.kind.name:
            raise SettingError(f"template {t.name} is for {t.kind.name}, not {self.body}")
        unknown = sorted(set(self.off) - set(t.names()))
        if unknown:
            raise SettingError(f"{t.name} has no step or block {unknown}")
        self.resolve()

    def resolve(self, source: str = "") -> dict:
        """Every setting for one bake of `source` onto it: {name: {"value", "from"}}. The pair exception merges into the
        per-part tables; nothing else falls back anywhere."""
        decls = self.declared()
        if not self.follow:
            missing = sorted({s.name for s in decls} - set(self.map))
            if missing:
                raise SettingError(f"{self.id} keeps its own values and lacks {missing}")
        out = _resolve(decls, [("character", self.map)])
        for s in decls:
            got = out[s.name]
            if got["from"] == "default":
                got["from"] = "template"
            if s.type in TABLES:
                layers = [("template", s.default)] if self.follow else []
                layers += [("character", self.map.get(s.name)), (f"pair:{source}", pairs.get(source, self.id).get(s.name))]
                layers = [(who, table) for who, table in layers if table]
                got["value"] = {k: v for _, table in layers for k, v in table.items()}
                got["from"] = "+".join(who for who, _ in layers) or "template"
        return out

    def values(self, source: str = "") -> dict:
        return {k: v["value"] for k, v in self.resolve(source).items()}

    def frozen(self) -> "Character":
        """With its own copy of every value."""
        return replace(self, follow=False, map=self.values())

    def following(self) -> "Character":
        """Following its template, keeping only the values that differ from it."""
        out = {}
        for s in self.declared():
            v = self.map.get(s.name, s.default)
            if s.type in TABLES:
                v = {k: x for k, x in v.items() if (s.default or {}).get(k) != x}
                if v:
                    out[s.name] = v
            elif v != s.default:
                out[s.name] = v
        return replace(self, follow=True, map=out)

    def set_map(self, patch: dict) -> "Character":
        """Panel edit, saved."""
        char = self.patched(patch)
        char.save()
        return char

    def patched(self, patch: dict) -> "Character":
        """With a panel edit: the settings (None = back to the template's), what is off, and whether it follows. Not saved."""
        patch = dict(patch)
        off, follow = patch.pop("off", None), patch.pop("follow", None)
        tables = {s.name for s in self.declared() if s.type in TABLES}
        m = dict(self.map)
        for k, v in patch.items():
            if k in tables and isinstance(v, dict):
                table = dict(m.get(k) or {})
                for part, flag in v.items():
                    if flag is None:
                        table.pop(part, None)
                    else:
                        table[part] = bool(flag)
                m[k] = table
            elif v is None:
                m.pop(k, None)
            else:
                m[k] = v
        char = replace(self, map=m, off=self.off if off is None else list(off))
        if follow is not None and bool(follow) != char.follow:
            char = char.following() if follow else char.frozen()
        char.validate()
        return char

    def set_rig(self, n: int) -> "Character":
        """Make an accepted rig version its current one; saved."""
        if not version.load(self.id, n).get("accepted"):
            version.accept(self.id, n)
        char = replace(self, rig=n)
        char.save()
        return char
