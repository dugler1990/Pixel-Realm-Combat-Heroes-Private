"""How fast a hero attacks (docs/PLAN_transitions.md T2).

The weapon gives an attack its normal time: the hero's `attack_cooldown` + the weapon's "cooldown"
(Settings.weapon_data). Attack speed divides it: 1 is the normal time, 2 half of it. It rises with agility:
1 + agility x Settings.ATTACK_SPEED_PER_AGILITY (the stat plus live buffs and venoms' debuffs). The attack's end
(Player.cooldowns), the attack and cast clips (player_mesh) and, later, their transitions read these two
functions; nothing else holds the attack's time.
"""
import Settings
from conditions import bonus


def attack_speed_of(entity):
    """`entity`'s attack speed: 1 for a body without stats or with no agility."""
    stats = getattr(entity, "stats", None) or {}
    agility = max(0.0, float(stats.get("agility", 0)) + bonus(entity, "agility"))
    return 1.0 + agility * Settings.ATTACK_SPEED_PER_AGILITY


def normal_attack_ms(entity):
    """How long `entity`'s attack with the weapon it holds lasts at attack speed 1 (ms)."""
    return float(entity.attack_cooldown + Settings.weapon_data[entity.weapon]["cooldown"])


def attack_time_ms(entity):
    """How long `entity`'s attack (a swing, a cast) with the weapon it holds lasts now (ms)."""
    return normal_attack_ms(entity) / attack_speed_of(entity)
