"""A template: an ordered list of steps for a body type, with the settings a character may change.

  Use    one step: what it works on (`on`), and its settings' values: a constant, or Ask(name of a template setting). A
         setting given neither is the character's to change as "<use>.<setting>"
  Block  uses run one or more times; a character may switch a block or a use off by name; `needs` = run only when he has that
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field

from ..blocks.settings import Setting
from ..body.body_type import BodyType
from .steps import STEPS


class TemplateError(ValueError):
    pass


@dataclass(frozen=True)
class Ask:
    name: str


@dataclass(frozen=True)
class Use:
    step: str
    name: str
    on: dict = field(default_factory=dict)
    values: dict = field(default_factory=dict)

    def settings(self) -> list[Setting]:
        """The step's settings this use reads."""
        step = STEPS[self.step]
        reads = step.ways.get(self.on.get("way"))
        return [s for s in step.settings if reads is None or s.name in reads]


@dataclass(frozen=True)
class Block:
    name: str
    uses: tuple
    times: int = 1
    tubes_of: tuple = ()                # needs: these parts have tubes
    trunk: str = ""                     # needs: one part of this group has a tube
    limbs: str = ""                     # needs: every limb of this group

    def ready(self, pose) -> bool:
        kind = pose.body.kind
        return (all(pose.has_tube(p) for p in self.tubes_of)
                and (not self.trunk or any(pose.has_tube(p) for p in getattr(kind, self.trunk)))
                and (not self.limbs or len(pose.group(self.limbs)) == len(kind.limb_groups[self.limbs])))


def take(step: str, setting: str, name: str = "", default=None, doc: str = "") -> Setting:
    """A step's setting, offered by a template under a name of its own."""
    s = next(x for x in STEPS[step].settings if x.name == setting)
    return dataclasses.replace(s, name=name or s.name, default=s.default if default is None else default, doc=doc or s.doc)


@dataclass(frozen=True)
class Template:
    name: str
    kind: BodyType
    settings: tuple
    uses: tuple

    def flat(self, uses=None) -> list[Use]:
        out = []
        for u in self.uses if uses is None else uses:
            out += self.flat(u.uses) if isinstance(u, Block) else [u]
        return out

    def names(self, uses=None) -> list[str]:
        """Everything a character may switch off."""
        out = []
        for u in self.uses if uses is None else uses:
            out += [u.name] + (self.names(u.uses) if isinstance(u, Block) else [])
        return out

    def declared(self) -> list[Setting]:
        """Every setting a character may change, the template's value as its default."""
        out = list(self.settings)
        for u in self.flat():
            out += [dataclasses.replace(s, name=f"{u.name}.{s.name}") for s in u.settings() if s.name not in u.values]
        return out

    def values_of(self, use: Use, values: dict) -> dict:
        out = {}
        for s in use.settings():
            v = use.values.get(s.name)
            out[s.name] = (values[v.name] if isinstance(v, Ask) else v) if s.name in use.values else values[f"{use.name}.{s.name}"]
        return out

    def run(self, pose, values: dict, off=(), uses=None) -> None:
        """values: {setting: value} of every declared setting. Changes the pose."""
        for u in self.uses if uses is None else uses:
            if u.name in off:
                continue
            if isinstance(u, Block):
                if u.ready(pose):
                    for _ in range(u.times):
                        self.run(pose, values, off, u.uses)
            else:
                STEPS[u.step].run(pose, self.values_of(u, values), u.on)

    def check(self) -> None:
        """A template that asks for what it does not declare, or names two things alike, is refused."""
        names = self.names()
        known = {s.name for s in self.settings}
        twice = sorted({n for n in names if names.count(n) > 1})
        asked = {v.name for u in self.flat() for v in u.values.values() if isinstance(v, Ask)}
        if twice or asked - known:
            raise TemplateError(f"{self.name}: names twice {twice}, asks for {sorted(asked - known)}")
