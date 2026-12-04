"""Chinampa durations, yields, and roll weights.

Shipped numbers target about 3.8 food per minute from one tended block,
against a jungle drain of 0.8 food per person per minute.
"""

import random


DEFAULTS = {
    "plotCount": 6,
    "width": 162,
    "height": 96,
    "bankMargin": 10,
    "sownSec": 300,
    "standingSec": 360,
    "ripeSec": 45,
    "mudSinkSec": 90,
    "failedStandingSec": 60,
    "spoilSec": 30,
    "dredgeSec": 8,
    "sowSec": 3,
    "cutSec": 4,
    "clearSec": 1.5,
    "yieldFull": 9,
    "yieldThin": 4,
    "yieldFailed": 0,
    "weightFull": 0.60,
    "weightThin": 0.25,
    "weightFailed": 0.15,
    "bundleSize": 2,
    "dropoffKind": "village_hearth",
    "category": "food",
    "clockScale": 1,
}


class ChinampaConfig:
    def __init__(self, data=None, rng=None):
        raw = dict(DEFAULTS)
        if data:
            raw.update(data)
        self.plot_count = int(raw["plotCount"])
        self.width = int(raw["width"])
        self.height = int(raw["height"])
        self.bank_margin = int(raw["bankMargin"])
        self.sown_sec = float(raw["sownSec"])
        self.standing_sec = float(raw["standingSec"])
        self.ripe_sec = float(raw["ripeSec"])
        self.mud_sink_sec = float(raw["mudSinkSec"])
        self.failed_standing_sec = float(raw["failedStandingSec"])
        self.spoil_sec = float(raw["spoilSec"])
        self.dredge_sec = float(raw["dredgeSec"])
        self.sow_sec = float(raw["sowSec"])
        self.cut_sec = float(raw["cutSec"])
        self.clear_sec = float(raw["clearSec"])
        self.yield_full = int(raw["yieldFull"])
        self.yield_thin = int(raw["yieldThin"])
        self.yield_failed = int(raw["yieldFailed"])
        self.weight_full = float(raw["weightFull"])
        self.weight_thin = float(raw["weightThin"])
        self.weight_failed = float(raw["weightFailed"])
        self.bundle_size = int(raw["bundleSize"])
        self.dropoff_kind = str(raw["dropoffKind"])
        self.category = str(raw["category"])
        self.clock_scale = float(raw["clockScale"])
        self.rng = rng if rng is not None else random.Random()

    def action_seconds(self, action):
        return {
            "dredge": self.dredge_sec,
            "sow": self.sow_sec,
            "cut": self.cut_sec,
            "clear": self.clear_sec,
        }.get(action, 0.0)

    def yield_for(self, roll):
        if roll == "full":
            return self.yield_full
        if roll == "thin":
            return self.yield_thin
        return self.yield_failed

    def pick_roll(self):
        roll = float(self.rng.random())
        if roll < self.weight_full:
            return "full"
        if roll < self.weight_full + self.weight_thin:
            return "thin"
        return "failed"


def config_from_building(building, rng=None, clock_scale=None):
    data = dict(getattr(building, "farm", None) or {})
    cfg = ChinampaConfig(data, rng=rng)
    if clock_scale is not None:
        cfg.clock_scale = float(clock_scale)
    return cfg
