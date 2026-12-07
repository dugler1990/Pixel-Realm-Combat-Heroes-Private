"""What is being played. docs/game_modes/PLAN_game_modes.md, section 4.

A match is one level, one mode, then it is over (Single map, alone or online). The other kind,
a journey (Adventure: a world and a save slot), arrives with the save.
"""
from dataclasses import dataclass

SKIRMISH = "skirmish"      # with no opponents: free play
STRONGHOLD = "stronghold"
ARCADE = "arcade"

FRESH = "fresh"            # every hero starts equal
CARRIED = "carried"        # you bring your saved hero


@dataclass(frozen=True)
class Match:
    level: int             # the level number; becomes the piece ("frostreach/07/02") with the world file
    mode: str = SKIRMISH
    hero_rule: str = FRESH
    seats: tuple = ()
