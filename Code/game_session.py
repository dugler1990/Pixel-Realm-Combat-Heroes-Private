"""What is being played. docs/game_modes/PLAN_game_modes.md, section 4.

A match is one level, one mode, then it is over (Single map, alone or online). A journey is one
hero's way across a world (a world file, world_file.py), level by level: its levels cross into each
other at their borders (Main2). The save slot joins it with the save.
"""
from dataclasses import dataclass

SKIRMISH = "skirmish"      # with no opponents: free play
STRONGHOLD = "stronghold"  # a fixed set of waves at the heart, won by surviving them
ENDLESS = "endless_stronghold"   # the waves repeat, larger each round, until the heart falls
ARCADE = "arcade"          # score against the clock; death ends the run

# What the mode list shows.
MODE_NAMES = {SKIRMISH: "Skirmish", STRONGHOLD: "Stronghold", ENDLESS: "Endless Stronghold", ARCADE: "Arcade"}

FRESH = "fresh"            # every hero starts equal
CARRIED = "carried"        # you bring your saved hero


@dataclass(frozen=True)
class Match:
    level: int             # the level number; becomes the piece ("frostreach/07/02") with the world file
    mode: str = SKIRMISH
    hero_rule: str = FRESH
    seats: tuple = ()


@dataclass(frozen=True)
class Journey:
    world: str             # the world file's id, "frostreach/07"
    piece: str             # the level he is in, "frostreach/07/02"
    level: int             # its level number (level_layouts): what Main2.start_level builds
    slot: str = None       # the save slot (save_store); None: nothing is saved (PRCH_START_LEVEL)
