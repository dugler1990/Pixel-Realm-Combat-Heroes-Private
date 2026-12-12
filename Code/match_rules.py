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
import math
import os
import random

import world_file
from game_session import ARCADE, ENDLESS, SKIRMISH, STRONGHOLD

MODES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "level_modes.json")

# How a match ended.
WON, LOST, TIME_UP = "won", "lost", "time_up"
OUTCOME_NAMES = {WON: "Won", LOST: "Lost", TIME_UP: "Time up"}
# Why a match was lost: the result's "reason", in words for the result screen.
REASON_NAMES = {"heart": "The heart fell", "revives": "No revives left", "fallen": "You fell"}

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
        # Per hero id, from the start (co-op needs no change): points, and enemies his hits killed.
        self.scores = {}
        self.kills = {}

    def start(self, level):
        """The level is built and the heroes are in it."""
        self.level = level
        for hero_id in level.heroes():
            self.scores.setdefault(hero_id, 0)
            self.kills.setdefault(hero_id, 0)

    def tick(self, level, dt):
        self.time += max(0.0, float(dt or 0.0))

    # -- score --

    def points(self, source, thing=None):
        """What one `source` of points is worth (the data's "points" table): a number, or "experience" (the
        killed enemy's). A source not in the table is worth nothing."""
        value = (self.numbers.get("points") or {}).get(source, 0)
        if value == "experience":
            return int(getattr(thing, "exp", 0) or 0)
        return int(value or 0)

    def score(self, hero_id, amount):
        self.scores[hero_id] = self.scores.get(hero_id, 0) + int(amount)

    def hero_of(self, body):
        """The id of the hero `body` is, or None (an enemy, a summon, the ground's heat, nobody)."""
        if body is None or self.level is None:
            return None
        for hero_id, hero in self.level.heroes().items():
            if hero is body:
                return hero_id
        return None

    def on_kill(self, enemy, killer):
        """An enemy died; `killer` is the body whose hit killed it (None: unknown). A hero's kill scores the
        enemy's points for him; anything else's scores nothing."""
        hero_id = self.hero_of(killer)
        if hero_id is None:
            return
        self.kills[hero_id] = self.kills.get(hero_id, 0) + 1
        self.score(hero_id, self.points("kill", enemy))

    def total_score(self):
        return sum(self.scores.values())

    def on_hero_down(self, hero):
        """A hero fell."""

    def _end(self, outcome, **extra):
        """The match is over: the result, once (Main2 ends the match on it)."""
        if self.result is None:
            self.result = dict(outcome=outcome, mode=self.mode, level=self.level_number, time_s=self.time,
                               score=self.total_score(), kills=sum(self.kills.values()),
                               scores=dict(self.scores), **extra)

    def view(self):
        """What the screen shows: the mode, the timer (its label and seconds) and the result once there."""
        return {"mode": self.mode, "time_s": self.time, "timer_s": self.time, "timer_label": "Time",
                "result": self.result, "scores": dict(self.scores), "kills": dict(self.kills),
                "score": self.total_score()}


class WaveRules(MatchRules):
    """Waves from the data: each at its time, its groups laid out at their entry points (`entry_points`, per
    mode), every enemy walking to the mode's goal (`march_goal`) when nothing is in reach. A wave is cleared
    when every enemy it brought is dead. `endless`: after the last wave they come again, round after round,
    each `endless_growth` larger, the same time apart."""

    endless = False

    def __init__(self, level_number, data):
        super().__init__(level_number, data)
        self.wave_data = list(data.get("waves", []))
        self.next_wave = 0        # the next wave's number, from 0 (in Endless it counts on through the rounds)
        self.waves = []           # per wave spawned: {"number", "at_s", "spawned_s", "size", "alive", "points"}
        self.cleared = 0

    # -- the schedule --

    def _round_period(self):
        """Seconds from one round's first wave to the next round's: the waves' span plus one more gap."""
        times = [w["at_s"] for w in self.wave_data]
        gap = times[-1] - times[-2] if len(times) > 1 else times[0]
        return times[-1] - times[0] + gap

    def wave_plan(self, number):
        """(at_s, [(type, count, entry)]) of wave `number`, or None when there is none (past the last wave,
        not endless). Endless: wave k of round r comes `r` round periods later, its counts times
        (1 + growth) ** r rounded up, all scaled down together to max_wave_enemies at most."""
        k = len(self.wave_data)
        if k == 0 or (number >= k and not self.endless):
            return None
        rnd, i = divmod(number, k)
        wave = self.wave_data[i]
        at = wave["at_s"] + rnd * self._round_period()
        grow = (1.0 + float(self.numbers.get("endless_growth", 0.0))) ** rnd
        groups = [(g["type"], int(math.ceil(g["count"] * grow - 1e-9)), int(g.get("entry", 0)))
                  for g in wave["groups"]]
        cap = int(self.numbers.get("max_wave_enemies", 0) or 0)
        total = sum(c for _, c, _ in groups)
        if cap and total > cap:
            scale = cap / float(total)
            groups = [(t, max(1, int(c * scale)), e) for t, c, e in groups]
        return at, groups

    def waves_total(self):
        """How many waves there are: None when endless."""
        return None if self.endless else len(self.wave_data)

    def next_wave_in(self):
        """Seconds until the next wave, or None when no more come."""
        plan = self.wave_plan(self.next_wave)
        return None if plan is None else max(0.0, plan[0] - self.time)

    # -- in play --

    def tick(self, level, dt):
        super().tick(level, dt)
        if self.result is not None:
            return
        while True:
            plan = self.wave_plan(self.next_wave)
            if plan is None or self.time < plan[0]:
                break
            self._spawn_wave(level, self.next_wave, plan[1])
            self.next_wave += 1

    def _spawn_wave(self, level, number, groups):
        points = self.entry_points(level, number)
        cols = max(1, int(self.numbers.get("group_columns", 5)))
        step = float(self.numbers.get("group_step_px", 48))
        used = {}                 # per entry, how many bodies are laid out there already
        wave = {"number": number, "at_s": self.wave_plan(number)[0], "spawned_s": self.time, "size": 0,
                "alive": set(), "feet": []}
        for monster, count, entry in groups:
            cx, cy = points[entry % len(points)]
            for _ in range(count):
                n = used.get(entry, 0)
                used[entry] = n + 1
                row, col = divmod(n, cols)
                feet = (cx + (col - (cols - 1) / 2.0) * step, cy + row * step)
                enemy = level.spawn_wave_enemy(monster, feet, number, self.march_goal)
                if enemy is None:
                    continue
                wave["alive"].add(enemy)
                wave["feet"].append(feet)
                wave["size"] += 1
        self.waves.append(wave)

    def on_kill(self, enemy, killer):
        super().on_kill(enemy, killer)
        number = getattr(enemy, "match_wave", None)
        for wave in self.waves:
            if wave["number"] == number and enemy in wave["alive"]:
                wave["alive"].discard(enemy)
                if not wave["alive"]:
                    self.cleared += 1
                    self.on_wave_cleared(wave)
                return

    def on_wave_cleared(self, wave):
        """Every enemy of `wave` is dead: its points to every hero in play."""
        for hero_id in self.level.heroes() if self.level is not None else ():
            self.score(hero_id, self.points("wave_cleared"))

    def alive_count(self):
        return sum(len(w["alive"]) for w in self.waves)

    # -- per mode --

    def entry_points(self, level, number):
        """[(x, y)] per entry index, where wave `number` comes in."""
        raise NotImplementedError

    def march_goal(self, enemy):
        """Where `enemy`, a wave enemy with nothing in reach, walks; None: it stands."""
        return None

    def _on_land(self, p):
        land = self.land
        if not land:
            return (float(p[0]), float(p[1]))
        return world_file.onto_land(p, land, float(self.numbers.get("entry_land_margin_px", 150)))

    def start(self, level):
        super().start(level)
        land = level.land_outline() if hasattr(level, "land_outline") else None
        if not land and self.place.get("land_outline_game_px"):
            land = [[(float(x), float(y)) for x, y in poly] for poly in self.place["land_outline_game_px"]]
        self.land = land or None

    def _end(self, outcome, **extra):
        super()._end(outcome, waves=self.cleared, waves_total=self.waves_total(), **extra)

    def view(self):
        out = super().view()
        out.update(wave=len(self.waves), waves_total=self.waves_total(), cleared=self.cleared,
                   alive=self.alive_count(), next_wave_s=self.next_wave_in())
        return out


class Stronghold(WaveRules):
    """A fixed set of waves at the heart; won when the last wave is dead, lost when the heart falls."""

    mode = STRONGHOLD

    def __init__(self, level_number, data):
        super().__init__(level_number, data)
        self.heart = None
        self.entries = []
        self.revives_left = {}    # per hero id
        self.revive_at = {}       # per hero id down and coming back: the rules' time he comes back

    def tick(self, level, dt):
        super().tick(level, dt)
        if self.result is not None:
            return
        if self.heart is not None and (self.heart.is_dead or self.heart.health <= 0):
            self._end(LOST, reason="heart")
            return
        heroes = level.heroes()
        for hero_id, at in list(self.revive_at.items()):
            if self.time >= at:
                del self.revive_at[hero_id]
                body = heroes.get(hero_id)
                if body is not None:
                    level.revive_hero(body, self.revive_point())
        if (not self.endless and self.waves and self.wave_plan(self.next_wave) is None
                and self.alive_count() == 0):
            self._end(WON)

    def on_hero_down(self, hero):
        """Back at the heart after revive_after_s while he has revives left (each hero his own); with
        none left his death ends the match, lost."""
        hero_id = self.hero_of(hero)
        if hero_id is None or self.result is not None:
            return
        left = self.revives_left.setdefault(hero_id, int(self.numbers.get("revives", 0)))
        if left > 0:
            self.revives_left[hero_id] = left - 1
            self.revive_at[hero_id] = self.time + float(self.numbers.get("revive_after_s", 0))
        else:
            self._end(LOST, reason="revives")

    def revive_point(self):
        """Where a hero comes back: beside the heart, one body below its centre."""
        hx, hy = self.heart.centre
        return (hx, hy + float(self.numbers.get("revive_below_heart_px", 0)))

    def start(self, level):
        super().start(level)
        for hero_id in level.heroes():
            self.revives_left.setdefault(hero_id, int(self.numbers.get("revives", 0)))
        self.heart = level.add_heart(self.place["heart"], self.numbers["heart_health"])
        distance = float(self.numbers["entry_distance_px"])
        hx, hy = self.heart.centre
        self.entries = [self._on_land((hx + distance * math.cos(math.radians(deg)),
                                       hy + distance * math.sin(math.radians(deg))))
                        for deg in self.place["entry_directions_deg"]]

    def entry_points(self, level, number):
        return self.entries

    def march_goal(self, enemy):
        heart = self.heart
        if heart is None or heart.is_dead:
            return None
        return heart.centre

    def view(self):
        out = super().view()
        heart = self.heart
        if heart is not None:
            out.update(heart=max(0.0, heart.health), heart_max=heart.max_health)
        out.update(revives_left=dict(self.revives_left),
                   revive_in={h: max(0.0, at - self.time) for h, at in self.revive_at.items()})
        nxt = out.get("next_wave_s")
        if nxt is not None:
            out.update(timer_s=nxt, timer_label="Next wave")
        return out


class EndlessStronghold(Stronghold):
    """The waves, then again, each round larger, until the heart falls."""

    mode = ENDLESS
    endless = True


class Arcade(WaveRules):
    """Score against the clock: the data's waves, each coming in round the hero on land at the entry distance,
    walking to the nearest hero; time up or a hero's death ends the run."""

    mode = ARCADE

    def __init__(self, level_number, data):
        super().__init__(level_number, data)
        self.random = random.Random()

    def tick(self, level, dt):
        super().tick(level, dt)
        if self.result is None and self.time >= float(self.numbers["arcade_seconds"]):
            self._end(TIME_UP)

    def on_hero_down(self, hero):
        if self.hero_of(hero) is not None:
            self._end(LOST, reason="fallen")

    def time_left(self):
        return max(0.0, float(self.numbers["arcade_seconds"]) - self.time)

    def _clear_way(self, a, b):
        """Every point from a to b on land, `entry_land_margin_px` from its edge (sampled every group step)."""
        land = self.land
        if not land:
            return True
        margin = float(self.numbers.get("entry_land_margin_px", 150))
        step = float(self.numbers.get("group_step_px", 48))
        n = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) // step))
        for k in range(n + 1):
            p = (a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)
            if world_file.distance_to_land(p, land) > 0:
                return False
            if min(world_file.nearest_on_line(p, poly, closed=True)[0] for poly in land) < margin:
                return False
        return True

    def entry_points(self, level, number):
        """Per entry index, a point the entry distance from a hero (the first alive), in a random direction
        whose straight way to him is land; tried round the circle `arcade_entry_tries` times from a random
        start; none clear: the first, moved onto the land."""
        heroes = [b for b in level.heroes().values() if not getattr(b, "is_dead", False)]
        if not heroes:
            return [self._on_land(self.place["heart"])]
        hx, hy = _feet(heroes[0])
        distance = float(self.numbers["entry_distance_px"])
        tries = max(1, int(self.numbers.get("arcade_entry_tries", 16)))
        count = 1 + max((g.get("entry", 0) for w in self.wave_data for g in w["groups"]), default=0)
        points = []
        for _ in range(count):
            start = self.random.uniform(0.0, 2 * math.pi)
            chosen = None
            for k in range(tries):
                a = start + 2 * math.pi * k / tries
                p = (hx + distance * math.cos(a), hy + distance * math.sin(a))
                if self._clear_way((hx, hy), p):
                    chosen = p
                    break
            if chosen is None:
                chosen = self._on_land((hx + distance * math.cos(start), hy + distance * math.sin(start)))
            points.append(chosen)
        return points

    def march_goal(self, enemy):
        """The nearest hero alive."""
        best = None
        ex, ey = enemy.rect.center if hasattr(enemy, "rect") else enemy.feet
        for body in (self.level.heroes().values() if self.level is not None else ()):
            if getattr(body, "is_dead", False):
                continue
            fx, fy = _feet(body)
            d = (fx - ex) ** 2 + (fy - ey) ** 2
            if best is None or d < best[0]:
                best = (d, (fx, fy))
        return None if best is None else best[1]

    def view(self):
        out = super().view()
        out.update(timer_s=self.time_left(), timer_label="Time left")
        return out


def _feet(body):
    """A body's feet, game px: its hitbox's bottom middle (a stand-in in the tests: `feet`)."""
    box = getattr(body, "hitbox", None)
    if box is not None:
        return box.midbottom
    return body.feet
