"""Everything that changes a hero, in one place: experience, hero level, attribute points, upgrades,
gold, pickups. Single-player play and the online client both call these (docs/game_modes/PLAN_game_modes.md
5.2). Plain rules: no pygame, no screens; the level shows the effects (level-up flash, gold popup).

Equipping is Inventory's (every change ends in Inventory._changed). Damage and death are Entity's
(take_damage, die)."""
from stamina import max_stamina

LEVEL_UP_POINTS = 20            # attribute points a level-up gives
UPGRADE_GAIN = 1.2              # an upgrade multiplies the stat by this
UPGRADE_COST_GAIN = 1.4         # and its next cost by this

# What one attribute point raises: attribute -> (derived stat, amount per point).
PER_POINT = {
    "strength": ("attack", 2),
    "magic": ("energy", 50),
    "vitality": ("health", 50),
    "agility": ("speed", 0.2),
}
# A new hero's derived stat starts from this stat of its class (the hero screen's numbers).
_DERIVED_FROM = {"attack": "attack", "energy": "magic", "health": "vitality", "speed": "speed"}


# --- attributes -------------------------------------------------------------------------------------

def derive_stats(base, chosen):
    """A new hero's stats: `chosen` (its class stats with the attribute points spent) and the derived
    stats worked out from its class stats `base`."""
    out = dict(chosen)
    for attr, (derived, per) in PER_POINT.items():
        out[derived] = base[_DERIVED_FROM[derived]] + out[attr] * per
    out["stamina"] = max_stamina(out)
    return out


def raise_stats(current, chosen):
    """A level-up: `chosen` is `current` with the new points spent. Each derived stat goes up by what the
    points added to its attribute, once."""
    out = dict(chosen)
    for attr, (derived, per) in PER_POINT.items():
        out[derived] = current[derived] + (out[attr] - current[attr]) * per
    out["stamina"] = max_stamina(out)
    return out


# --- experience and hero level ----------------------------------------------------------------------

def level_up_threshold(power_level):
    return 1000 * power_level ** 2


def gain_exp(player, amount):
    player.exp += amount


def try_level_up(player):
    """One hero level when the experience reaches it: experience back to 0, LEVEL_UP_POINTS to spend.
    True if he levelled."""
    if player.exp < level_up_threshold(player.power_level):
        return False
    player.power_level += 1
    player.exp = 0
    player.player_config.add_remaining_points(LEVEL_UP_POINTS)
    return True


def buy_upgrade(player, key):
    """Spend experience on one stat (the P screen). Nothing when he cannot pay or it is at its cap."""
    cur = player.stats.get(key, 0)
    cap = player.max_stats[key]
    if player.exp >= player.upgrade_cost[key] and cur < cap:
        player.exp -= player.upgrade_cost[key]
        player.stats[key] = cur * UPGRADE_GAIN
        player.upgrade_cost[key] *= UPGRADE_COST_GAIN
    if player.stats.get(key, 0) > cap:
        player.stats[key] = cap


# --- gold ------------------------------------------------------------------------------------------

def gain_gold(player, amount):
    player.gold = int(getattr(player, "gold", 0)) + int(amount)


def can_afford(player, price):
    return int(getattr(player, "gold", 0)) >= price


def spend_gold(player, price):
    player.gold = int(player.gold) - price


# --- counters ---------------------------------------------------------------------------------------
# Kept in the hero record ("counters") and shown on the Load list: deaths, kills, seconds played, and
# how many levels of his journey he has been in (Main2 sets it from the journey's visited list).

COUNTERS = ("deaths", "kills", "played_s", "levels_visited")


def counters(player):
    """The hero's counters, a dict on the live hero, made at zero the first time."""
    out = getattr(player, "counters", None)
    if out is None:
        out = player.counters = {}
    for key in COUNTERS:
        out.setdefault(key, 0)
    return out


def count_kill(player):
    """An enemy died and gave him its experience."""
    counters(player)["kills"] += 1


def count_death(player):
    counters(player)["deaths"] += 1


def add_play_time(player, seconds):
    counters(player)["played_s"] += float(seconds)


def set_levels_visited(player, count):
    counters(player)["levels_visited"] = int(count)


# --- death on a journey -----------------------------------------------------------------------------

def revive(player):
    """Back from death at a spawn point (a journey): alive, health and energy full. Everything else he
    had stays (experience, gold, items, gear, wounds); his conditions are put back from what he had the
    moment he fell (hero_record.afflictions, kept by Player.die). No penalty for now."""
    player.is_dead = False
    player.health = player.stats["health"]
    player.energy = player.stats["energy"]


# --- pickups --------------------------------------------------------------------------------------

def gold_of(item):
    """The gold a gold item holds; None for any other item."""
    if getattr(item, "effect_type", None) != "gold":
        return None
    effect = getattr(item, "effect", None) or {}
    return int(effect.get("gold", 0))


def can_pick_up(player, item):
    """Would pick_up take it? Gold always; other items need room in the pack."""
    if gold_of(item) is not None:
        return True
    return player.inventory.has_room_for(item)


def pick_up(player, item):
    """Gold into the purse, anything else into the pack. True if taken."""
    gold = gold_of(item)
    if gold is not None:
        if gold <= 0:
            return False
        gain_gold(player, gold)
        return True
    return player.inventory.add_item(item)
