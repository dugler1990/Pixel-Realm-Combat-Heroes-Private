"""The hero record: everything kept about a hero, as plain data (JSON-able), and back
(docs/game_modes/PLAN_game_modes.md 5.2). A crossing, the end of a match and a save all use these.

`write(player)` copies a live hero out; `apply(record, player, make_item)` puts it onto a hero the level
has just built (Level4 builds him from the record's class, mesh pack and stats). The record is always a
copy: nothing in it is shared with the live hero.

Times on the live hero are the game clock's (ms); in the record they are counted from the moment it was
written (time left, age), so a record outlives the clock.

Left out, on purpose: where he stands (the entry place is the level's), what he is doing this instant
(attacking, dashing, sitting, swimming, carrying), the arrows stuck in him (drawn only), what is worked
out from the rest (defence, gear weight, belt pockets, max stats), and warmth sources: they belong to
the level that placed them.
"""
import logging

import pygame

VERSION = 1

_log = logging.getLogger(__name__)


def _now(now):
    return pygame.time.get_ticks() if now is None else now


def fresh(player_class, mesh_pack, stats, name=None):
    """A new hero: who he is and the stats chosen on the attribute screen. Everything else starts as a
    new hero's does (start gear not given yet)."""
    return {"version": VERSION, "class": player_class, "mesh_pack": mesh_pack, "name": name,
            "stats": dict(stats), "start_gear_given": False}


def _item_row(item, quantity, slot_id=None):
    row = {"item_id": item.item_id, "qty": int(quantity), "durability": getattr(item, "durability", None)}
    if slot_id is not None:
        row["slot"] = slot_id
    return row


def write(player, hero_id=None, revision=0, name=None, now=None):
    """Everything kept about this hero, as plain data."""
    now = _now(now)
    level = getattr(player, "level", None)
    inv = player.inventory
    wounds = player.wounds
    record = {
        "version": VERSION,
        "id": hero_id,
        "revision": revision,
        "class": player.character_assets,
        "mesh_pack": getattr(level, "mesh_pack", None),
        "name": name,
        "stats": dict(player.stats),
        "unspent_points": player.player_config.remaining_points,
        "power_level": player.power_level,
        "exp": player.exp,
        "upgrade_cost": dict(player.upgrade_cost),
        "gold": player.gold,
        "health": player.health,
        "energy": player.energy,
        "stamina": player.stamina,
        "stamina_owed": float(getattr(player, "_stamina_owed", 0.0) or 0.0),
        "stamina_rest_ms": max(0, int(getattr(player, "_stamina_recover_at", 0) or 0) - now),
        "items": [_item_row(s.item, s.quantity, s.id) for s in inv.slots if not s.empty],
        "hand": None if inv.hand_item is None else _item_row(inv.hand_item, inv.hand_qty),
        "start_gear_given": bool(getattr(player, "start_gear_given", False)),
        "weapon_index": player.weapon_index,
        "magic_index": player.magic_index,
        "evasion_index": player.current_evasion_index,
        "wounds": {
            "limb_hp": dict(wounds.limb_hp),
            "broken": sorted(wounds.broken),
            "bleed_left_ms": {limb: end - now for limb, end in wounds.bleeds.items()},
            "bleed_owed": float(getattr(player, "_bleed_owed", 0.0)),
        },
        "conditions": _conditions_out(player, level, now),
        "venoms": _venom().carried(player, now),
        "warmth": _temperature().carried(player, now),
        "counters": dict(_rules().counters(player)),
    }
    return record


def apply(record, player, make_item, now=None):
    """Put `record` onto `player`, a hero the level has just built. `make_item(item_id)` -> a new item or
    None. Fields the record does not have are left as the build made them; an item or condition that no
    longer exists is dropped and logged."""
    now = _now(now)
    if "stats" in record:
        player.stats = dict(record["stats"])
        player.player_config.reopen(player.stats)
    if "unspent_points" in record:
        player.player_config.remaining_points = record["unspent_points"]
    for key in ("power_level", "exp", "gold"):
        if key in record:
            setattr(player, key, record[key])
    if "upgrade_cost" in record:
        player.upgrade_cost = dict(record["upgrade_cost"])
    if "weapon_index" in record:
        from Settings import weapon_data, magic_data
        player.weapon_index = record["weapon_index"]
        player.weapon = list(weapon_data)[player.weapon_index]
        player.magic_index = record["magic_index"]
        player.magic = list(magic_data)[player.magic_index]
        player.current_evasion_index = record["evasion_index"]
    if "items" in record:
        _items_in(player, record, make_item)
    if "start_gear_given" in record:
        player.start_gear_given = bool(record["start_gear_given"])
    for key in ("health", "energy", "stamina"):
        if key in record:
            setattr(player, key, record[key])
    if "stamina_owed" in record:
        player._stamina_owed = record["stamina_owed"]
        player._stamina_recover_at = now + record["stamina_rest_ms"]
    if "wounds" in record:
        w = record["wounds"]
        player.wounds.limb_hp = dict(w["limb_hp"])
        player.wounds.broken = set(w["broken"])
        player.wounds.bleeds = {limb: now + left for limb, left in w["bleed_left_ms"].items()}
        player._bleed_owed = w["bleed_owed"]
        player._bleed_ms = now
    if "conditions" in record:
        _conditions_in(player, record["conditions"], now)
    if "venoms" in record:
        _venom().carry_in(player, record["venoms"], now)
    if record.get("warmth"):
        _temperature().carry_in(player, record["warmth"], now)
    if "counters" in record:
        player.counters = dict(record["counters"])
    return player


def afflictions(player, now=None):
    """His conditions, venoms and warmth as plain data (as in a record). Death drops them from a body
    (Entity.die), so the player keeps this copy from the moment he falls, for a journey's respawn."""
    now = _now(now)
    return {"conditions": _conditions_out(player, getattr(player, "level", None), now),
            "venoms": _venom().carried(player, now),
            "warmth": _temperature().carried(player, now)}


def restore_afflictions(player, data, now=None):
    """Put `afflictions` back on a live hero."""
    now = _now(now)
    _conditions_in(player, data.get("conditions") or [], now)
    _venom().carry_in(player, data.get("venoms") or {}, now)
    if data.get("warmth"):
        _temperature().carry_in(player, data["warmth"], now)


# --- inside -----------------------------------------------------------------------------------------

def _rules():
    import hero_rules
    return hero_rules


def _venom():
    import venom
    return venom


def _temperature():
    import temperature
    return temperature


def _items_in(player, record, make_item):
    inv = player.inventory
    for slot in inv.slots:
        slot.clear()
    inv.hand_item, inv.hand_qty = None, 0
    by_id = {s.id: s for s in inv.slots}

    def made(row):
        item = make_item(row["item_id"])
        if item is None:
            _log.warning("hero record: no item %r, dropped", row["item_id"])
            return None
        item.durability = row.get("durability")
        return item

    for row in record["items"]:
        slot = by_id.get(row.get("slot"))
        if slot is None:
            _log.warning("hero record: no slot %r for %r, dropped", row.get("slot"), row["item_id"])
            continue
        item = made(row)
        if item is not None:
            slot.item, slot.quantity = item, row["qty"]
    hand = record.get("hand")
    if hand:
        item = made(hand)
        if item is not None:
            inv.hand_item, inv.hand_qty = item, hand["qty"]
    inv._changed()


def _conditions_out(player, level, now):
    clock = getattr(level, "condition_clock", None)
    if clock is None:
        return []
    names = {d.id: d.name for d in clock.defs}
    return [{"name": names[cond_id], "age_ms": now - start, "left_ms": end - now, "strength": strength}
            for cond_id, start, end, strength in clock.records(player) if end > now]


def _conditions_in(player, rows, now):
    clock = getattr(getattr(player, "level", None), "condition_clock", None)
    if clock is None:
        return
    records = []
    for row in rows:
        defn = clock.by_name.get(row["name"])
        if defn is None:
            _log.warning("hero record: no condition %r, dropped", row["name"])
            continue
        records.append((defn.id, now - row["age_ms"], now + row["left_ms"], row["strength"]))
    clock.apply_records(player, records, now)
