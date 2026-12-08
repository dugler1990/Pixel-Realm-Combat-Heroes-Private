"""A Single map mode's rules, in one place (docs/game_modes/PLAN_step6_modes.md 2).

One rules object per mode run, made from the match's mode (`rules_for`; None for Skirmish). The level holds
it as `level.rules` and calls it from three places: `tick` every unpaused frame, `on_kill` for each enemy
death, `on_hero_down` when a hero falls. Main2 reads `result` in one place and ends the match. `view()` is
what the screen shows.

It runs only where enemies are simulated: playing alone, or on the server. It reads the heroes through
`level.heroes()` (on the server every connected player's hero), never only `level.player`.

The numbers and each level's places are data: Code/config/level_modes.json.

Pure Python: no pygame, so the server and the tests can use it. It acts on the level only through the
level's own methods.
"""
import json
import os

from game_session import ARCADE, ENDLESS, SKIRMISH, STRONGHOLD

MODES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "level_modes.json")

# How a match ended.
WON, LOST, TIME_UP = "won", "lost", "time_up"
OUTCOME_NAMES = {WON: "Won", LOST: "Lost", TIME_UP: "Time up"}

_data_cache = {}


def load(path=MODES_PATH):
    """The modes file, read once per path."""
    if path not in _data_cache:
        with open(path, encoding="utf-8") as fh:
            _data_cache[path] = json.load(fh)
    return _data_cache[path]


def level_entry(level_number, data=None):
    data = load() if data is None else data
    return (data.get("levels") or {}).get(str(level_number))


def modes_for(level_number, data=None):
    """The modes a level offers, Skirmish first; only Skirmish for a level not in the file."""
    entry = level_entry(level_number, data)
    return [SKIRMISH] + list((entry or {}).get("modes", []))


def rules_for(mode, level_number, data=None):
    """The rules object of `mode` on that level; None for Skirmish (no mode rules) or a mode the level does
    not offer."""
    if mode in (None, SKIRMISH):
        return None
    data = load() if data is None else data
    entry = level_entry(level_number, data)
    if entry is None or mode not in entry.get("modes", []):
        return None
    cls = {STRONGHOLD: Stronghold, ENDLESS: EndlessStronghold, ARCADE: Arcade}.get(mode)
    return cls(level_number, data) if cls is not None else None


class MatchRules:
    """The base: no spawn areas, a clock of its own (counted from tick, which does not run while paused),
    no result. A mode overrides what it needs."""

    mode = None
    spawn_areas = False       # the map's spawn areas do not run in a mode

    def __init__(self, level_number, data):
        self.level_number = level_number
        self.numbers = data["numbers"]
        self.place = level_entry(level_number, data) or {}
        self.time = 0.0           # seconds of play in this mode, pauses left out
        self.result = None        # None while it runs; then a dict (outcome, ...)
        self.level = None

    def start(self, level):
        """The level is built and the heroes are in it."""
        self.level = level

    def tick(self, level, dt):
        self.time += max(0.0, float(dt or 0.0))

    def on_kill(self, enemy, killer):
        """An enemy died; `killer` is the body whose hit killed it (None: unknown)."""

    def on_hero_down(self, hero):
        """A hero fell."""

    def _end(self, outcome, **extra):
        if self.result is None:
            self.result = dict(outcome=outcome, mode=self.mode, level=self.level_number,
                               time_s=self.time, **extra)

    def view(self):
        """What the screen shows: the mode, the timer (its label and seconds) and the result once there."""
        return {"mode": self.mode, "time_s": self.time, "timer_s": self.time, "timer_label": "Time",
                "result": self.result}


class Stronghold(MatchRules):
    """A fixed set of waves at the heart; won when the last wave is dead, lost when the heart falls."""

    mode = STRONGHOLD


class EndlessStronghold(Stronghold):
    """The waves, then again, each round larger, until the heart falls."""

    mode = ENDLESS


class Arcade(MatchRules):
    """Score against the clock; time up or death ends the run."""

    mode = ARCADE
