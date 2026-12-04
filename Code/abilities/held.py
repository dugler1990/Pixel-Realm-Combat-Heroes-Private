"""Held / instant player actions for weapon and magic slots."""

from __future__ import annotations

from abilities.base import PlayerAbility
from Settings import magic_data, weapon_data


class HeldWeaponAbility(PlayerAbility):
    ability_id = "weapon"

    def __init__(self, create_attack, attack_sound):
        self.create_attack = create_attack
        self.attack_sound = attack_sound

    def try_start(self, entity, context, **kwargs) -> bool:
        import pygame

        wounds = getattr(entity, "wounds", None)
        if wounds is not None and not wounds.can_swing(entity.weapon_arm()):
            return False                         # the arm that holds the weapon is broken (wounds.py)
        entity.attacking = True
        entity.attack_time = pygame.time.get_ticks()
        entity.attack_kind = "attack"            # the mesh clip it plays (player_mesh)
        self.create_attack()
        if self.attack_sound is not None:
            self.attack_sound.play()
        return True

    def suppresses_locomotion(self, entity) -> bool:
        return False


class HeldMagicAbility(PlayerAbility):
    ability_id = "magic"

    def __init__(self, create_magic):
        self.create_magic = create_magic

    def try_start(self, entity, context, **kwargs) -> bool:
        import pygame

        entity.attacking = True
        entity.attack_time = pygame.time.get_ticks()
        entity.attack_kind = "cast"
        style = list(magic_data.keys())[entity.magic_index]
        # Only heal reads it; an attack spell is priced by its def.
        strength = list(magic_data.values())[entity.magic_index].get("strength", 0) + entity.stats["magic"]
        cost = list(magic_data.values())[entity.magic_index]["cost"]
        self.create_magic(style, strength, cost)
        return True

    def suppresses_locomotion(self, entity) -> bool:
        return False
