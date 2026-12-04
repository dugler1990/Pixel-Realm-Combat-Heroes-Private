"""Wounds on the mesh hero, from a hit to the limb (docs/PLAN_mesh_pose_step3.md 3.3): the body part the armour
code finds for the hit's pixel (body_regions.hit_layers) is the limb that is wounded; the arm that holds the
weapon is the one that stops the swing. The real barb, no GL."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = ROOT / "Code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))
os.chdir(CODE_DIR)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((64, 64))

import body_regions as br  # noqa: E402
import defence_profile as dp  # noqa: E402
import hit_core  # noqa: E402
import Player as player_module  # noqa: E402
import wounds  # noqa: E402
from abilities.held import HeldMagicAbility, HeldWeaponAbility  # noqa: E402
from damage_data import body  # noqa: E402
from Interaction import InteractionContext  # noqa: E402
from Player import BasePlayer  # noqa: E402
from player_mesh import PlayerMesh  # noqa: E402

SPRITE = ROOT / "Graphics" / "barb" / "down_idle" / "0.png"
SWORD = "barb_weapons/sword"
BARB = body("barb")


@pytest.fixture(autouse=True)
def on_points(monkeypatch):
    monkeypatch.setattr(player_module, "MESH_HERO_HIT_BODY", "points")


def hero(pieces=()):
    image = pygame.image.load(str(SPRITE)).convert_alpha()
    h = BasePlayer.__new__(BasePlayer)
    h.image = image
    h.rect = image.get_rect(topleft=(500, 500))
    h.mask = pygame.mask.from_surface(image)
    h.hitbox = h.rect.inflate(-6, -20)
    h.team_id = "player"
    h.body_def = BARB
    h.is_dead = False
    h.health = 300.0
    h.hit_time = None
    h.wounds = wounds.WoundState()
    skin = PlayerMesh("barb", image.get_bounding_rect().height)
    skin.set_pieces(list(pieces))
    skin.facing_deg = 90.0
    h.mesh_skin = skin
    h._mesh_drew = True
    h.piece_layers = {}
    h.defence = dp.build_profile(BARB, dp.worn_from_items([]))
    hit_core.reaches_past_rect(h)
    return h


def pixel_on(h, region, side):
    """A world pixel of his hit shape that the armour code places on `region`, `side`."""
    outline, feet = h.hit_outline()
    ys, xs = np.nonzero(outline.labels >= 0)
    for x, y in zip(xs, ys):
        world = (feet[0] + outline.dx + x + 0.5, feet[1] + outline.dy + y + 0.5)
        if dp.SLOTS[br.hit_layers(h, world).slot] == (region, side):
            return world
    return None


def blow(contact, amount=15.0, source_kind="enemy", source=None):
    return InteractionContext(kind="damage", source_kind=source_kind, source=source, amount=amount, contact=contact)


def test_a_hit_on_his_right_forearm_wounds_his_right_arm_and_no_other_limb():
    h = hero()
    at = pixel_on(h, "forearm", "r")
    assert at is not None
    h.receive_interaction(blow(at))
    assert h.health == 285.0
    assert h.wounds.limb_hp == {"arm_r": wounds.LIMB_HP - 15.0, "arm_l": wounds.LIMB_HP,
                                "leg_r": wounds.LIMB_HP, "leg_l": wounds.LIMB_HP}
    h.receive_interaction(blow(at, 30.0))
    assert h.wounds.broken == {"arm_r"} and h.wounds.limb_hp["arm_r"] == 0.0


@pytest.mark.parametrize("region, side, limb", [("upper_arm", "l", "arm_l"), ("hand", "r", "arm_r"),
                                                ("thigh", "r", "leg_r"), ("shin", "l", "leg_l")])
def test_each_limb_is_wounded_by_a_hit_on_its_own_parts(region, side, limb):
    h = hero()
    at = pixel_on(h, region, side)
    assert at is not None
    h.receive_interaction(blow(at))
    assert [name for name, hp in h.wounds.limb_hp.items() if hp < wounds.LIMB_HP] == [limb]


def test_the_trunk_the_ground_and_a_hit_that_cost_nothing_wound_no_limb():
    h = hero()
    fresh = dict(h.wounds.limb_hp)
    chest = next(p for p in (pixel_on(h, "chest", None), pixel_on(h, "back", None)) if p is not None)
    h.receive_interaction(blow(chest))
    arm = pixel_on(h, "forearm", "r")
    h.receive_interaction(blow(arm, source_kind="environment"))
    h.receive_interaction(blow(arm, source_kind="temperature"))
    h.receive_interaction(blow(arm, amount=0.0))
    assert h.health == 300.0 - 45.0 and h.wounds.limb_hp == fresh
    h.mesh_skin = None                                   # a sprite hero takes the damage and no wound
    h.receive_interaction(blow(arm))
    assert h.health == 300.0 - 60.0 and h.wounds.limb_hp == fresh


def test_a_hit_without_a_pixel_uses_the_middle_of_the_sources_overlap():
    h = hero()
    at = pixel_on(h, "shin", "l")
    source = SimpleNamespace(rect=pygame.Rect(0, 0, 3, 3))
    source.rect.center = (int(at[0]), int(at[1]))
    want = wounds.limb_of_region(*dp.SLOTS[br.hit_layers(h, source.rect.clip(h.hitbox).center).slot])
    h.receive_interaction(blow(None, source=source))
    assert [name for name, hp in h.wounds.limb_hp.items() if hp < wounds.LIMB_HP] == ([want] if want else [])
    h.receive_interaction(blow(None))                    # no pixel and no source: damage only
    assert h.health == 270.0


def test_the_arm_that_holds_the_weapon_stops_the_swing_and_magic_still_starts():
    if not (ROOT / "Graphics" / "Meshes" / SWORD / "grip.json").is_file():
        pytest.skip("the sword is not installed")
    h = hero()
    assert h.mesh_skin.weapon_arm() is None and h.weapon_arm() == "arm_r"        # bare hands: his right
    h.mesh_skin.set_pieces([SWORD])
    assert h.mesh_skin.weapon_arm() == "arm_r" and h.weapon_arm() == "arm_r"
    swings, spells = [], []
    weapon, magic = HeldWeaponAbility(lambda: swings.append(1), None), HeldMagicAbility(lambda *spell: spells.append(spell))
    h.attacking = False
    h.wounds.hit("arm_l", wounds.LIMB_HP, 0)
    assert weapon.try_start(h, None) is True and swings == [1]
    h.attacking = False
    h.wounds.hit("arm_r", wounds.LIMB_HP, 0)
    assert weapon.try_start(h, None) is False and swings == [1] and h.attacking is False
    h.mesh_skin.update(SimpleNamespace(attacking=False, distance_moved=0.0, direction=pygame.math.Vector2(),
                                       status="down_idle", wounds=h.wounds), 1 / 60)
    assert h.mesh_skin.pose().key[2:] == (SWORD, ("arm_r", "arm_l"))
    h.magic_index, h.stats = 0, {"magic": 0}
    assert magic.try_start(h, None) is True and len(spells) == 1     # a spell is not a swing


def test_a_break_bleeds_whole_points_through_the_resolver_and_wounds_nothing(monkeypatch):
    """Health goes down only in Entity.take_damage (tests/damage/test_one_path_guard.py): the bleed is a priced
    hit from the ground's team, like venom's."""
    h = hero()
    sent = []

    def apply(ctx):
        sent.append((ctx.kind, ctx.source_kind, ctx.source_team, ctx.amount))
        h.receive_interaction(ctx)

    h.level = SimpleNamespace(interaction_resolver=SimpleNamespace(apply=apply))
    clock = [0]
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: clock[0])
    h._bleed_ms, h._bleed_owed = 0, 0.0
    h.wounds.hit("leg_l", wounds.LIMB_HP, 0)             # 2 hp a second for 20 s
    limb_hp = dict(h.wounds.limb_hp)
    for clock[0] in (100, 400, 600, 1250, 30000):        # 0.2, 0.8, 1.2, 2.5 hp owed, then the rest of the 40
        h._bleed()
    assert sent == [("damage", "bleed", "environment", 1), ("damage", "bleed", "environment", 1),
                    ("damage", "bleed", "environment", 38)]
    assert h.health == 300.0 - 40.0 and h.wounds.limb_hp == limb_hp and h.wounds.bleeds == {}
    assert h.wounds.speed_factor() == wounds.SPEED_ONE_LEG
