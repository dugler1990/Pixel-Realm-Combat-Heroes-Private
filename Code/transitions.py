"""Transition times: how long the blend from the pose on screen into a starting animation lasts
(docs/PLAN_transitions.md). One table for the game, Code/config/animation.json:

    {"crossfade_frames": 4,                                  every switch that has no row
     "transitions": {"attack>idle": 8, "*>attack": 2},       "from > to" rows
     "categories": {"offense": ["attack"]}}                  optional: a name for several families

Times are frames of 1/30 s (one game tick). A side of a row is a family, a category or *. The most specific row
wins (T1): family > family; category > family, then family > category; * > family; family > *; the default.
Families are the game's roles under the table's names (family_of); never a pack clip, a style or a sample.
A timed action's transitions shrink with its speed (T3, T4: scaled). No pygame here.
"""
import json
import math
import os

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "animation.json")
# The game's role names (player_mesh.choose_clip) that the table calls otherwise.
FAMILY = {"move": "walk", "jump": "leap"}
ANY = "*"


def family_of(role):
    """The table's name for the animation a role plays."""
    return FAMILY.get(role, role)


class Transitions:
    def __init__(self, data, source="transitions"):
        self.default = data.get("crossfade_frames")
        self.rows = dict(data.get("transitions") or {})
        self.category = {}                                   # family -> its category
        for name, families in (data.get("categories") or {}).items():
            for family in families:
                self.category[family] = name
        numbers = [self.default] + list(self.rows.values())
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 for v in numbers):
            raise ValueError(f"{source}: crossfade_frames and every row are frames, 0 or more")
        if not all(key.count(">") == 1 and all(side for side in key.split(">")) for key in self.rows):
            raise ValueError(f"{source}: a row is \"from>to\"")

    def frames(self, came_from, into):
        """(frames, the row they come from) for a switch from family `came_from` into family `into`."""
        a, b = self.category.get(came_from), self.category.get(into)
        for key in (f"{came_from}>{into}", a and f"{a}>{into}", b and f"{came_from}>{b}", f"{ANY}>{into}",
                    f"{came_from}>{ANY}"):
            if key and key in self.rows:
                return float(self.rows[key]), key
        return float(self.default), "default"


def scaled(frames, speed):
    """Whole ticks a transition of `frames` lasts when its action plays at `speed` (1 normal, 2 twice as fast):
    frames / speed rounded half up; under half a tick there is no transition (0)."""
    return int(math.floor(float(frames) / max(float(speed), 1e-6) + 0.5))


def speed_for(left, entered):
    """The speed a transition is divided by. `left`, `entered`: (is a timed action, its speed) of the animation
    left and of the one starting. Into a timed action: its speed; out of one into anything else: the speed of
    the one left; otherwise 1."""
    if entered[0]:
        return entered[1]
    if left[0]:
        return left[1]
    return 1.0


_LOADED = {}


def load(path=FILE):
    """The game's table, read once; None when there is no file (every switch is then at once)."""
    if path not in _LOADED:
        if not os.path.isfile(path):
            _LOADED[path] = None
        else:
            with open(path, encoding="utf-8") as fh:
                _LOADED[path] = Transitions(json.load(fh), source=path)
    return _LOADED[path]
