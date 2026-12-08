import pygame
import sounds
import temperature
from Support import import_folder, position_surface_mask_midbottom_at
from Settings import *
from game_logging import get_debug_logger
from Entity import Entity

_player_item_log = get_debug_logger("player_item")
_combat_log = get_debug_logger("combat")
import os
from Inventory import Inventory
from PlayerConfiguration import PlayerConfiguration
from inputManager import InputManager
from AttackSelection import AttackSelection
from Settings import *
from Support import frames_to_masks, mesh_feet_world
import hit_core
import hero_rules
import math
import mesh_points
import sinking
from Interaction import InteractionContext
from damage_data import body
from conditions import speed_of
from attack_speed import attack_time_ms
import defence_profile
import equipment
import logging
from abilities.registry import build_action_controller, load_evasion_loadout
from stamina import max_stamina, recover
import wounds as wound_rules
import stamina
import swimming

class BasePlayer(Entity):
    # Bare direction names are the walk cycles; every other status ("_idle", "_attack",
    # "sit_*", "jump_*", "land_*", "leap_*") is not locomotion and stays time-based.
    WALK_STATUSES = frozenset({"up", "down", "left", "right"})
    # Draw-only 3D mesh (player_mesh.PlayerMesh) when the selected hero has a mesh_pack; None = sprite.
    mesh_skin = None
    # Body def (bodies.json) of every hero for now; one per hero when a second hero has a mesh.
    BODY = "barb"
    _hit_rect_key = None
    _hit_rect_value = None

    def __init__(self,
                 pos,
                 groups,
                 obstacle_sprites,
                 create_attack,
                 destroy_attack,
                 create_magic,
                 create_trap,
                 initial_stats,
                 level,
                 input_manager,
                 character_assets,
                 QuadTree,
                 entity_quad_tree,
                 layout_callback_update_quad_tree = None):
        
        super().__init__(groups,layout_callback_update_quad_tree)
        
        #self.TILESIZE = TILESIZE * 0.4# hardcoded bs fix it.
        self.type = 'player'
        # Set once in __init__ so update()/recovery never hit AttributeError (e.g. threaded sprite updates).
        self.is_dead = False
        self.previous_tile = None
        self.power_level = 1
        # What is between a hit and the flesh (defence_profile.py); rebuilt on equip.
        self.body_def = body(self.BODY)
        self.defence = defence_profile.natural_profile(self.body_def)
        self.detail = "full"   # the cold curve and every lightning arc; monsters default to simple
        self.inventory = Inventory(self, input_manager)
        
        self.level = level
        if level is not None:
            temperature.join(self, level, pygame.time.get_ticks())
        self.input_manager = input_manager
        self.last_p_press_time = 0
        self.last_i_press_time = 0
        self.last_q_press_time = 0
        # Graphics Setup
        self.import_player_assets(character_assets)
        self.status = "down"
        self.masks = self.convert_animations_to_masks(self.animations)
        # Movement
        self.attacking = False
        self.attack_kind = "attack"   # "attack" (weapon) or "cast" (magic): set when it starts (abilities/held.py)
        self.attack_cooldown = 400
        self.attack_time = None

        self.obstacle_sprites = obstacle_sprites
        self.QuadTree = QuadTree
        # Weapon
        self.create_attack = create_attack
        self.destroy_attack = destroy_attack
        self.weapon_index = 0
        self.weapon = list(weapon_data.keys())[self.weapon_index]
        self.can_switch_weapon = True
        self.weapon_switch_time = None
        self.switch_duration_cooldown = 200

        # Magic
        self.magic_available = magic_data
        self.create_magic = create_magic
        self.magic_index = 0
        self.magic = list(magic_data.keys())[self.magic_index]
        self.can_switch_magic = True
        self.magic_switch_time = None

        self.attack_selection = AttackSelection(self, input_manager)
        self.seated_object = None
        self.seat_anchor_world = None
        self.seat_player_offset = (0, 0)
        self.post_seat_status = "down_idle"


        # Evasions / player action dispatch
        self.evasion_types = load_evasion_loadout(character_assets)
        self.create_trap = create_trap
        self._dash_runtime = None
        self._charge_runtime = None
        self._leap_runtime = None
        self.running = False                 # double-tapped a direction (_update_running)
        self._direction_pressed_at = {}      # direction key -> ticks of its last press
        self.character_assets = character_assets
        self.can_switch_evasion = True
        self.evasion_switch_time = None
        self.switch_evasion_cooldown = 200
        # Stats    BAS ARE IN /Graphics/PlayerSelectionDict.json
        # self.base_stats = {"health": 1000,
        #                     "energy": 60,
        #                     "attack": 10,
        #                     "magic": 4,
        #                     "speed": 10, 
        #                     "strength": 5,
        #                     "intelligence":7,
        #                     "agility":6,
        #                     "charisma":3}
        
        
        
        self.stats = dict(initial_stats)   # his own: upgrades and level-ups change him, not the stats he was built from
        self.player_config = PlayerConfiguration( input_manager = input_manager,
                                                  base_stats = self.stats,
                                                  remaining_points=2,
                                                  level_up=True)
        
        
        ## WL 
        # I need to set new magic , new energy, new health, there should be health recovery too.
        
        ### New neregy value, but magic need to be accounted for too, magic is jsut mana regen , right ? 
        
        #   I should add health regen here, add vitality.
        
        # 
        
        
        
        
        self.max_stats = {"health": 300, "energy": 140, "attack": 20, "magic": 10, "speed": 10}
        self.upgrade_cost = {"health": 100, "energy": 100, "attack": 100, "magic": 100, "speed": 100}
        # Upgrade UI must match max_stats / upgrade_cost keys (not len(self.stats), which may include vitality etc.)
        self.upgrade_stat_order = tuple(self.max_stats.keys())
        self.keeps_arrows = True          # arrows that go in stay stuck on his mesh (stuck_arrows.py)
        self.health = self.stats["health"]
        self.energy = self.stats["energy"]
        self.stamina = max_stamina(self.stats)
        self._stamina_recover_at = 0
        self.exp = 0
        self.gold = 0
        self.start_gear_given = False     # his class's start gear is handed out once (Level4._seed_start_equipment)
        self.has_belt = False
        self.belt_capacity = 0
        self.speed = self.stats["speed"]
        self.speed_multiplier = 1 
        
        self.hit_time = None  # when the last hit landed (ms), stamped by take_damage
        self.wounds = wound_rules.WoundState()   # limb wounds (wounds.py); they show and act on a mesh hero only
        self._bleed_ms = pygame.time.get_ticks()
        self._bleed_owed = 0.0                   # bled health not yet a whole point

        # Import Sound
        self.weapon_attack_sound = sounds.get("../Audio/Sword.wav", 0.2)

        self.action_controller = build_action_controller(
            self,
            create_attack,
            destroy_attack,
            create_magic,
            create_trap,
            self.weapon_attack_sound,
            evasion_loadout=load_evasion_loadout(character_assets),
        )
        self.current_evasion_index = 0

        self.scale_animation()
        self.team_id = "player"
        
        
    

    def on_hurt(self, ctx: InteractionContext):
        """Shows the attack's particles, if it has any."""
        attack_type = ctx.attack_type
        if attack_type and attack_type != "melee" and ctx.source_kind != "environment":
            # LayoutManager is passed as obstacle_sprites; animation_player lives on level
            animation_player = getattr(self.level, "animation_player", None)
            if animation_player is not None and attack_type in getattr(animation_player, "frames", {}):
                animation_player.create_particles(
                    attack_type, self.rect.center, [self.obstacle_sprites.visible_sprites]
                )
        _combat_log.debug(
            "player_damage source_kind=%r source_team=%r amount=%r attack_type=%r health_after=%r",
            ctx.source_kind,
            ctx.source_team,
            ctx.amount,
            attack_type,
            self.health,
        )

    def weapon_arm(self):
        """The arm that holds his weapon (a roles.py limb): the held weapon's grip hand; bare hands, his right."""
        skin = getattr(self, "mesh_skin", None)
        return (skin.weapon_arm() if skin is not None else None) or wound_rules.BARE_ARM

    def receive_interaction(self, ctx: InteractionContext):
        """Damage goes through Entity.take_damage as before. A mesh hero's lost health also wounds the limb the
        hit landed on: the body part the armour found for it (body_regions.hit_layers), so armour and wounds
        agree. A hit without a pixel uses the middle of the source's overlap with his hitbox. The ground,
        temperature, stamina and his own bleeding never wound."""
        health_before = self.health
        super().receive_interaction(ctx)
        if getattr(self, "mesh_skin", None) is None or self.health >= health_before:
            return                    # no mesh, or no health lost (a server-mode player only records the hit)
        if ctx.kind != "damage" or ctx.source_kind in ("environment", "temperature", "stamina", "bleed"):
            return
        contact = ctx.contact
        if contact is None:
            box = getattr(ctx.source, "rect", None)
            if box is None:
                return
            overlap = box.clip(self.hitbox)
            contact = overlap.center if overlap.w and overlap.h else box.center
        import body_regions
        region, side = defence_profile.SLOTS[body_regions.hit_layers(self, contact, ctx.toward).slot]
        limb = wound_rules.limb_of_region(region, side)
        broke = limb is not None and self.wounds.hit(limb, health_before - self.health, pygame.time.get_ticks())
        _combat_log.debug(
            "wound_hit region=%s side=%s limb=%s broke=%s limb_hp=%s source=%s contact=%s",
            region, side, limb, broke, self.wounds.limb_hp.get(limb),
            type(ctx.source).__name__ if ctx.source is not None else None, contact,
        )

    def _bleed(self):
        """A fresh break bleeds (wounds.py): whole health points, through the resolver like venom's, so health
        still goes down in one place. It wounds no limb."""
        now = pygame.time.get_ticks()
        self._bleed_owed += self.wounds.bleed(now, self._bleed_ms)
        self._bleed_ms = now
        whole = int(self._bleed_owed)
        if whole < 1:
            return
        self._bleed_owed -= whole
        resolver = getattr(getattr(self, "level", None), "interaction_resolver", None)
        if resolver is not None:
            resolver.apply(InteractionContext(kind="damage", source_kind="bleed", source_team="environment",
                                              target=self, amount=whole, tags={"bleed"}))

    def _wound_debug_keys(self):
        """F9-F12 break a limb, F13 heals all. Only with PRCH_WOUND_DEBUG=1, and only on a mesh hero. (F6-F8 are
        the benchmark toggles in Level4.)"""
        if os.environ.get("PRCH_WOUND_DEBUG") != "1" or getattr(self, "mesh_skin", None) is None:
            return
        now = pygame.time.get_ticks()
        for key, limb in ((pygame.K_F9, "arm_r"), (pygame.K_F10, "arm_l"),
                          (pygame.K_F11, "leg_r"), (pygame.K_F12, "leg_l")):
            if self.input_manager.is_key_just_pressed(key):
                self.wounds.hit(limb, wound_rules.LIMB_HP, now)
        if self.input_manager.is_key_just_pressed(pygame.K_F13):
            self.wounds.heal_all()

    def scale_animation(self):
        if hasattr(self, "TILESIZE"):
            for state, frames in self.animations.items():
                for i, frame in enumerate(frames):
                    self.animations[state][i] = pygame.transform.scale(frame, (self.TILESIZE, self.TILESIZE))


    def import_player_assets(self, character_path):
        #print("\n\n attempt at import \n\n")
        #print(character_path)
        self.animations = {
            "up": [], "down": [], "left": [], "right": [],
            "right_idle": [], "left_idle": [], "up_idle": [], "down_idle": [],
            "right_attack": [], "left_attack": [], "up_attack": [], "down_attack": [],
            "slide_right":[],"slide_left":[],
            "leap_windup_right": [], "leap_windup_left": [],
            "leap_windup_up": [], "leap_windup_down": [],
            "jump_right": [], "jump_left": [],
            "jump_up": [], "jump_down": [],
            "land_right": [], "land_left": [],
            "land_up": [], "land_down": [],
            "sit_down": [], "sit_idle": [], "sit_up": []
        }

        for animation in self.animations.keys():
            full_path = character_path + animation
            self.animations[animation] = import_folder(full_path)
            
    def convert_animations_to_masks(self, animations_dict):
        masks = {}
        for key in animations_dict.keys():
            animation_set = animations_dict[key]
            mask_set = frames_to_masks(animation_set)
            masks.update( {key:mask_set} )
        return masks


    def update_derived_attributes(self):
        self.health = self.stats["health"]
        self.energy = self.stats["energy"]
        self.stamina = max_stamina(self.stats)
        self.speed = self.stats["speed"]
        self.magic_power = self.stats["magic"]

    def set_speed_multiplier(self, multiplier):
        """Set the speed multiplier to temporarily adjust the player's speed."""
        self.speed_multiplier = multiplier
        
        
        
    def apply_item_effect(self, effect):
        """Apply consumable effect dict (e.g. health/mana from standard_items.json)."""
        if not effect:
            return
        if "health" in effect:
            cap = self.stats.get("health", self.health)
            self.health = min(self.health + effect["health"], cap)
        if "cure" in effect:
            import venom
            venom.cure(self, effect["cure"], pygame.time.get_ticks())
        if "mana" in effect:
            cap = self.stats.get("energy", self.energy)
            self.energy = min(self.energy + effect["mana"], cap)
        if "stamina" in effect:
            cap = max_stamina(self.stats)
            self.stamina = min(float(self.stamina) + float(effect["stamina"]), cap)

    def pickup_item(self, item):
        _player_item_log.debug("item.effect_type:%s", item.effect_type)
        if hasattr(self, "TILESIZE"):
            _player_item_log.debug("%s", self.TILESIZE)
        taken = hero_rules.pick_up(self, item)
        gold = hero_rules.gold_of(item)
        if taken and gold is not None:
            if getattr(self, "level", None) is not None and hasattr(self.level, "notify_gold_pickup"):
                self.level.notify_gold_pickup(gold)
        return taken

    # --- what attacks hit (hit_core) --------------------------------------------------------
    # A mesh hero is hit where he is drawn: his posed body capsules, at the frame, yaw and size the
    # camera draws him with, at the camera's feet (mesh_feet_world). The capsules can reach past the
    # sprite's rect (a foot stepping toward the camera: 15 px below it), so hit_rect is their box,
    # for hit_core's first test (listed there by _attach_mesh: hit_core.reaches_past_rect). A sprite hero, or a mesh hero the backend could not draw (CPU: the
    # sprite is what you see), is hit on his sprite as before.

    def _drawn_skin(self):
        skin = self.mesh_skin
        if skin is None or not (getattr(self, "_mesh_drew", True) or MESH_HIT_WHEN_UNDRAWN):
            return None
        return skin

    def hit_points(self):
        """True: hit on the mesh's own points (mesh_points); False: on body.json's capsules."""
        return MESH_HERO_HIT_BODY == "points"

    def _mesh_scale(self, skin):
        return skin.height_px / max(skin.skin.pack.height_units, 1e-6)

    @property
    def hit_rect(self):
        """A box holding his hit shape this pose; None: hit_core uses rect. Worked out when an attack
        asks, kept until his pose or place changes. Points: the frame's reach at any facing (cheap, a
        little big); capsules: their box."""
        skin = self._drawn_skin()
        if skin is None:
            return None
        body, pose = skin.skin, skin.pose()
        yaw = round(skin.yaw_deg()) % 360
        key = (self.rect.topleft, id(self.mask), pose.key, yaw, skin.height_px, self.hit_points(),
               tuple(skin.pieces), round(sinking.sink_px(self), 1))
        if key != self._hit_rect_key:
            fx, fy = mesh_feet_world(self)
            if self.hit_points():
                dx, dy, w, h = self._worn_cloud(skin).reach_box(pose, self._mesh_scale(skin))
            else:
                dx, dy, w, h, _ = body.body_bounds(yaw, skin.height_px, pose=pose)
            self._hit_rect_value = pygame.Rect(int(fx + dx), int(fy + dy), int(math.ceil(w)), int(math.ceil(h)))
            self._hit_rect_key = key
        return self._hit_rect_value

    _outline_key = None
    _outline_value = None
    _swing_key = None
    _swing_value = None

    def swing_shape(self):
        """What his melee swing hits (mask_hit_collision.plan.md decision 1: the attacker's whole frame, weapon
        included): his mesh where it is drawn now, worn pieces and the held weapon in it (PLAN_weapons.md; his
        hurtbox, hit_outline, leaves the weapon out). None: not a mesh hero drawn now, or the capsules path
        (Weapon.hit_shape then uses the weapon's picture). Kept until his pose, pieces or place change."""
        skin = self._drawn_skin()
        if skin is None or not self.hit_points():
            return None
        body, pose = skin.skin, skin.pose()
        key = (pose.key, round(skin.yaw_deg()) % 360, skin.height_px, tuple(skin.pieces),
               self.rect.topleft, id(self.mask), round(sinking.sink_px(self), 1))
        if key != self._swing_key:
            cloud = mesh_points.worn_cloud(body.pack, [(name, piece.pack) for name, piece in skin.pieces.items()])
            outline = cloud.outline(pose, skin.yaw_deg(), self._mesh_scale(skin),
                                    clip_px=sinking.sink_px(self))
            fx, fy = mesh_feet_world(self)
            self._swing_value = hit_core.Shape(outline.mask, int(fx) + outline.dx, int(fy) + outline.dy)
            self._swing_key = key
        return self._swing_value

    def _worn_cloud(self, skin):
        """His body and the pieces he wears now, as one point cloud (mesh_points.worn_cloud)."""
        return mesh_points.worn_cloud(skin.skin.pack, [(name, piece.pack) for name, piece in skin.pieces.items()
                                                        if name not in skin.held])   # a held weapon is not his body

    def hit_outline(self):
        """(mesh_points.Outline, feet) of his pose now, worn pieces in it, for the points path; None
        otherwise. Kept until his pose, pieces or place change."""
        skin = self._drawn_skin()
        if skin is None or not self.hit_points():
            return None
        pose = skin.pose()
        key = (pose.key, round(skin.yaw_deg()) % 360, skin.height_px, tuple(skin.pieces),
               self.rect.topleft, id(self.mask), round(sinking.sink_px(self), 1))
        if key != self._outline_key:
            outline = self._worn_cloud(skin).outline(pose, skin.yaw_deg(), self._mesh_scale(skin),
                                                     clip_px=sinking.sink_px(self))
            self._outline_value = (outline, mesh_feet_world(self))
            self._outline_key = key
        return self._outline_value

    def hit_shape(self):
        """His mesh where it is drawn (its points, or its capsules); None: hit on the sprite (drawn as a
        sprite and sunk in deep ground: the part of it above the ground, sinking.sunk_shape)."""
        skin = self._drawn_skin()
        if skin is None:
            return sinking.sunk_shape(self)
        if self.hit_points():
            outline, (fx, fy) = self.hit_outline()
            return hit_core.Shape(outline.mask, int(fx) + outline.dx, int(fy) + outline.dy)
        mask, dx, dy = skin.skin.body_mask(round(skin.yaw_deg()) % 360, skin.height_px, pose=skin.pose())
        fx, fy = mesh_feet_world(self)
        return hit_core.Shape(mask, int(fx + dx), int(fy + dy))

    def refresh_equipment(self):
        """What is worn changed. His defence profile and gear weight (knockback) follow every hero; a mesh
        player also wears the pieces in its body slots (Inventory.worn_pieces). Called after every inventory
        change (Inventory.sync_belt_from_waist)."""
        worn = [s.item for s in self.inventory.body_slots() if not s.empty]
        self.defence = defence_profile.build_profile(self.body_def, defence_profile.worn_from_items(worn))
        self.gear_weight = self.defence.weight
        temperature.refresh(self, pygame.time.get_ticks())
        # mesh piece (as drawn: Graphics/Meshes/<piece>) -> its item's layer, for hits on the points
        self.piece_layers = defence_profile.piece_layers(worn)
        skin = getattr(self, "mesh_skin", None)
        if skin is not None:
            skin.set_pieces(self.inventory.worn_pieces())
            skin.held = set(equipment.held_pieces(worn))
            # A mesh hero's weapon is the one in his hand slot (PLAN_weapons.md D4); an empty hand: unarmed.
            weapon = equipment.held_weapon(worn) or "unarmed"
            if weapon not in weapon_data:
                logging.getLogger(__name__).warning("worn weapon %r has no weapon_data entry: unarmed", weapon)
                weapon = "unarmed"
            self.weapon, self.weapon_index = weapon, list(weapon_data).index(weapon)

    def can_pickup(self, item):
        """Non-mutating: would pickup_item() succeed? Gold always fits; other
        items need inventory room. Used by co-op to pre-check a shared pickup."""
        return hero_rules.can_pick_up(self, item)

    def _apply_air_steering_input(self):
        if self.input_manager.is_key_pressed(pygame.K_LEFT):
            self.direction.x = -1
        elif self.input_manager.is_key_pressed(pygame.K_RIGHT):
            self.direction.x = 1
        else:
            self.direction.x = 0

        if self.input_manager.is_key_pressed(pygame.K_UP):
            self.direction.y = -1
        elif self.input_manager.is_key_pressed(pygame.K_DOWN):
            self.direction.y = 1
        else:
            self.direction.y = 0

    _DIRECTION_KEYS = (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT)

    def _update_running(self):
        """A direction pressed again within RUN_DOUBLE_TAP_MS of its last press: he runs until no direction is held.
        A single press walks (update: WALK_SPEED_FACTOR)."""
        now = pygame.time.get_ticks()
        for key in self._DIRECTION_KEYS:
            if self.input_manager.is_key_just_pressed(key):
                last = self._direction_pressed_at.get(key)
                if last is not None and now - last <= RUN_DOUBLE_TAP_MS:
                    self.running = True
                self._direction_pressed_at[key] = now
        if not any(self.input_manager.is_key_pressed(key) for key in self._DIRECTION_KEYS):
            self.running = False

    def _apply_movement_input(self):
        if self.action_controller.allows_air_steering(self):
            self._apply_air_steering_input()
            return
        if self.action_controller.is_movement_locked(self):
            return
        self._update_running()
        released_keys = [
            key
            for key in self.input_manager.previous_key_states
            if self.input_manager.previous_key_states[key]
            and not self.input_manager.current_key_states[key]
        ]
        for key in released_keys:
            if key == pygame.K_UP:
                self.direction.y = 0
            elif key == pygame.K_DOWN:
                self.direction.y = 0
            elif key == pygame.K_LEFT:
                self.direction.x = 0
            elif key == pygame.K_RIGHT:
                self.direction.x = 0

        if self.attacking:
            return

        if self.input_manager.is_key_pressed(pygame.K_UP):
            self.direction.y = -1
            self.status = "up"
        elif self.input_manager.is_key_pressed(pygame.K_DOWN):
            self.direction.y = 1
            self.status = "down"
        else:
            self.direction.y = 0

        if self.input_manager.is_key_pressed(pygame.K_RIGHT):
            self.direction.x = 1
            self.status = "right"
        elif self.input_manager.is_key_pressed(pygame.K_LEFT):
            self.direction.x = -1
            self.status = "left"
        else:
            self.direction.x = 0

    def input(self):
        # The test-suite wave menu uses the arrows. While it is open, walking stays still.
        if getattr(getattr(self, "level", None), "wave_menu_open", False):
            self.attacking = False
            self.direction.x = 0
            self.direction.y = 0
            return
        self._wound_debug_keys()
        dialogue = getattr(getattr(self, "level", None), "dialogue", None)
        if dialogue is not None and dialogue.blocks_gameplay():
            dialogue.handle_input(self.input_manager)
            self.attacking = False
            self.direction.x = 0
            self.direction.y = 0
            return
        interact_fn = getattr(self.level, "try_interact_nearby_environment", None)
        if interact_fn is None:
            interact_fn = getattr(self.level, "try_open_nearby_chest", None)
        if interact_fn and interact_fn():
            if dialogue is not None and dialogue.blocks_gameplay():
                self.attacking = False
                self.direction.x = 0
                self.direction.y = 0
            return
        if self.status.startswith("sit_") or self.seated_object is not None:
            self.attacking = False
            self.direction.x = 0
            self.direction.y = 0
            return

        if self.input_manager.is_key_just_pressed(pygame.K_v) and swimming.try_v(self):   # dive / climb out
            return
        self._apply_movement_input()
        self.action_controller.handle_input(self, self.input_manager)

    def get_direction_as_string(self):
        if getattr(self, "_charge_runtime", None) is not None:
            charge_dir = self._charge_runtime.get("direction")
            if charge_dir in ("left", "right", "up", "down"):
                return charge_dir

        dx = self.direction.x
        dy = self.direction.y
        if abs(dy) > abs(dx):
            if dy < 0:
                return "up"
            if dy > 0:
                return "down"
        if dx < 0:
            return "left"
        if dx > 0:
            return "right"

        base = self.status.split("_")[0]
        if base in ("up", "down", "left", "right"):
            return base
        return "right"


    def get_status(self):
        if self.status.startswith("sit_"):
            self.attacking = False
            self.direction.x = 0
            self.direction.y = 0
            return
        if getattr(self, "_dash_runtime", None) is not None or swimming.busy(self):
            self.attacking = False
            self.direction.x = 0
            self.direction.y = 0
            return
        if getattr(self, "_charge_runtime", None) is not None:
            self.attacking = False
            return
        if getattr(self, "_leap_runtime", None) is not None:
            self.attacking = False
            if self._leap_runtime.get("phase") != "airborne":
                self.direction.x = 0
                self.direction.y = 0
            return
        if self.direction.x == 0 and self.direction.y == 0:
            if not "idle" in self.status and not "attack" in self.status:
                self.status += "_idle"
        else:
            if self.attacking:
                self.direction.x = 0
                self.direction.y = 0
                if not "attack" in self.status:
                    if "idle" in self.status:
                        self.status = self.status.replace("_idle", "_attack")
                    else:
                        self.status = self.status + "_attack"
            else:
                if "attack" in self.status:
                    self.status = self.status.replace("_attack", "")

    def cooldowns(self):
        current_time = pygame.time.get_ticks()
        if self.attacking:
            if current_time - self.attack_time >= attack_time_ms(self):      # the weapon's time / attack speed
                self.attacking = False
                self.destroy_attack()
        if not self.can_switch_evasion:
            if current_time - self.evasion_switch_time >= self.switch_evasion_cooldown:
                self.can_switch_evasion = True
                
        if not self.can_switch_weapon:
            if current_time - self.weapon_switch_time >= self.switch_duration_cooldown:
                self.can_switch_weapon = True

        if not self.can_switch_magic:
            if current_time - self.magic_switch_time >= self.switch_duration_cooldown:
                self.can_switch_magic = True


    def animate(self):
       #print("\n\nANIMATIONS#print \n\n")
       #print(self.frame_index)
       #print(self.status)
        #print(self.animations)
        animation = self.animations.get(self.status) or []
        masks = self.masks.get(self.status) or []
        if not animation or not masks:
            if getattr(self, "_dash_runtime", None) is not None or getattr(self, "_charge_runtime", None) is not None or getattr(self, "_leap_runtime", None) is not None:
                fallback_status = "down_idle"
                animation = self.animations.get(fallback_status, [])
                masks = self.masks.get(fallback_status, [])
                if not animation or not masks:
                    return
            else:
                fallback_status = "down_idle"
                animation = self.animations.get(fallback_status, [])
                masks = self.masks.get(fallback_status, [])
                self.status = fallback_status
                self.frame_index = 0
                if not animation or not masks:
                    return
        self.frame_index += self.advance_frame()
        if self.frame_index >= len(animation):
            if self.status == "sit_down":
                self.status = "sit_idle"
                self.frame_index = 0
                animation = self.animations.get(self.status) or animation
                masks = self.masks.get(self.status) or masks
            elif self.status == "sit_up":
                self.status = self.post_seat_status
                self.seated_object = None
                self.seat_anchor_world = None
                self.seat_player_offset = (0, 0)
                self.frame_index = 0
                animation = self.animations.get(self.status) or animation
                masks = self.masks.get(self.status) or masks
            else:
                self.frame_index = 0
        self.image = animation[int(self.frame_index)]
        self.mask = masks[int(self.frame_index)]
        if self.status.startswith("sit_"):
            self._position_sprite_for_seat()
        else:
            self.plant_sprite_on_hitbox()

    def get_value_by_index(self, index):
        key = self.upgrade_stat_order[index]
        return self.stats.get(key, self.max_stats.get(key, 0))

    def die(self):
        """As every body; first his conditions, venoms and warmth are kept as they were
        (`afflictions_at_death`), since dying drops them and a journey brings him back with them."""
        if not self.is_dead:
            import hero_record
            self.afflictions_at_death = hero_record.afflictions(self)
        super().die()

    def on_death(self):
        """The player stays on screen, dead (`is_dead`, set by die): co-op and the level read it."""
        self.health = 0

    def get_cost_by_index(self, index):
        key = self.upgrade_stat_order[index]
        return self.upgrade_cost[key]

    def energy_recovery(self):
        if self.is_dead or self.health <= 0:
            return
        if self.energy < self.stats["energy"]:
            self.energy += 0.05 * self.stats["magic"]
        else:
            self.energy = self.stats["energy"]

    def stamina_recovery(self):
        recover(self, self.stats, pygame.time.get_ticks())


    def health_recovery(self):
        if self.is_dead or self.health <= 0:
            return
        if self.health < self.stats["health"]:
            self.health += 0.05 * self.stats["vitality"]
        else:
            self.health = self.stats["health"]


    def update(self, QuadTree,entity_quad_tree, dt=None,layout_switch= False):#
        if self.is_dead:
            return

        self.input()
        self.cooldowns()
        self.get_status()
        self.animate()
        self.action_controller.tick(self, dt, QuadTree, entity_quad_tree)
        if swimming.busy(self):                                    # a dive or a climb out moves him
            swimming.tick(self, dt)
        elif not self.action_controller.suppresses_locomotion(self):
            speed = speed_of(self) * self.wounds.speed_factor()   # a broken leg slows him (wounds.py)
            if not self.running and self._leap_runtime is None:   # a plain press walks; the leap's air steer as before
                speed *= WALK_SPEED_FACTOR
            self.move(speed, QuadTree, entity_quad_tree)
            if self.running and self.distance_moved > 0:           # running, swimming fast: stamina while it lasts
                cost = stamina.SWIM_FAST_COST_PER_S if self.swimming else stamina.RUN_COST_PER_S
                stamina.drain(self, cost, dt if dt else 1.0 / FPS, pygame.time.get_ticks())
        self._bleed()
        if self.is_dead:
            return
        if self.mesh_skin is not None:
            self.mesh_skin.update(self, dt)
        self.energy_recovery()
        self.stamina_recovery()
        self.health_recovery()

    def _resolve_post_seat_status(self):
        if "left" in self.status:
            return "left_idle"
        if "right" in self.status:
            return "right_idle"
        if "up" in self.status:
            return "up_idle"
        return "down_idle"

    def _seat_world_target(self):
        if self.seat_anchor_world is None:
            return None
        ax, ay = self.seat_anchor_world
        ox, oy = self.seat_player_offset
        return (ax + ox, ay + oy)

    def _position_sprite_for_seat(self):
        target = self._seat_world_target()
        if target is None:
            self.plant_sprite_on_hitbox()
            return
        self.rect = position_surface_mask_midbottom_at(self.image, self.mask, target)
        # Seat world point is the authority here (not hitbox). Locomotion uses
        # the opposite split: hitbox owns position, rect is planted from it.
        if hasattr(self, "hitbox"):
            self.hitbox.center = self.rect.center

    def _import_sit_animation_override(self, sit_paths):
        if not isinstance(sit_paths, dict):
            return
        changed = False
        for key in ("sit_down", "sit_idle", "sit_up"):
            raw_path = sit_paths.get(key)
            if not raw_path or not os.path.isdir(raw_path):
                continue
            try:
                frames = import_folder(raw_path)
            except Exception:
                frames = []
            if not frames:
                continue
            if hasattr(self, "TILESIZE"):
                frames = [
                    pygame.transform.scale(frame, (self.TILESIZE, self.TILESIZE))
                    for frame in frames
                ]
            self.animations[key] = frames
            self.masks[key] = frames_to_masks(frames)
            changed = True
        if changed:
            self.frame_index = 0

    def begin_seated_interaction(self, seat_obj, anchor_world, player_offset=(0, 0), sit_paths=None):
        self.attacking = False
        self.direction.x = 0
        self.direction.y = 0
        self.post_seat_status = self._resolve_post_seat_status()
        if sit_paths:
            self._import_sit_animation_override(sit_paths)
        self.seated_object = seat_obj
        self.seat_anchor_world = (int(anchor_world[0]), int(anchor_world[1]))
        self.seat_player_offset = (int(player_offset[0]), int(player_offset[1]))
        self.status = "sit_down"
        self.frame_index = 0

    def begin_stand_from_seat(self):
        if self.status == "sit_up":
            return
        self.attacking = False
        self.direction.x = 0
        self.direction.y = 0
        self.status = "sit_up"
        self.frame_index = 0
        

class SpecificPlayer(BasePlayer):
    sinks = True        # the local hero stands in the ground (sinking.py); remote puppets don't
    swims = True        # and wades, swims, dives (swimming.py)

    def __init__(self,
                 selected_player_info_dir,
                 pos,
                 groups,
                 obstacle_sprites, 
                 create_attack,
                 destroy_attack,
                 create_magic,
                 create_trap,
                 initial_stats,
                 level,
                 input_manager,
                 QuadTree,
                 entity_quad_tree,
                 layout_callback_update_quad_tree = None,
                 mesh_pack = None):
        
        character_assets = selected_player_info_dir
        super().__init__(pos,
                         groups,
                         obstacle_sprites,
                         create_attack,
                         destroy_attack,
                         create_magic,
                         create_trap,
                         initial_stats,
                         level,
                         input_manager,
                         character_assets,
                         QuadTree,
                         entity_quad_tree,
                         layout_callback_update_quad_tree )
        

        # Set the initial image for the specific player
        self.image = pygame.image.load(character_assets + "down_idle/0.png").convert_alpha()
#        print(character_assets + "/down_idle/0.png")
        self.rect = self.image.get_rect(topleft=pos)
         # Initialize hitbox for SpecificPlayer
        self.hitbox = self.rect.inflate(-6, HITBOX_OFFSET["player"])
        self.capture_feet_anchor()
        if mesh_pack:
            self._attach_mesh(mesh_pack)

    def _attach_mesh(self, mesh_pack):
        """Draw-only mesh over the sprite body, sized to the sprite figure. Missing pack: stays a sprite."""
        try:
            from player_mesh import PlayerMesh
            figure_px = self.image.get_bounding_rect().height
            self.mesh_skin = PlayerMesh(mesh_pack, figure_px)
            hit_core.reaches_past_rect(self)
        except (OSError, ValueError, KeyError) as exc:
            _combat_log.warning("mesh_pack %r not loaded, sprite player: %s", mesh_pack, exc)
            self.mesh_skin = None
# You can add more specific player classes here in a similar fashion.
