### Plan here is to make a Level class that uses Layout classes to 
#   re-render the level when a <trigger> (door) is stepped on.
from Eskimo import Eskimo
import temperature
import venom
import json
from Spawner import Spawner
from ItemSpawner import ItemSpawner
from Item import Item
from Inventory import draw_belt_hud
import equipment
from abilities.charge_hud import draw_charge_bar
from ItemVisual import ItemVisual
import pygame
from Settings import *
import conditions
import logging
from game_logging import get_debug_logger

_game_flow_log = get_debug_logger("game_flow")
_combat_log = get_debug_logger("combat")
_net_log = get_debug_logger("network")
from Tile import Tile
from Trigger import Trigger
from Player import SpecificPlayer
from Debug import debug
from Support import *
from random import choice, randint
from Weapon import Weapon
import hit_core
from UI import UI
from Particles import AnimationPlayer
from Magic import MagicPlayer
from Evasion import EvasionPlayer
from meteor_strike import MeteorStrike
from gpu_fluid_smoke import GpuFluidSmoke
from Upgrade import Upgrade
import copy
import hero_record
import hero_rules
import level_state
import os
import sys
import random
import time
from loot_table import resolve_gold_drop, resolve_loot_table
from AnimationSprite import AnimationSprite
from Trap import Trap
from Tree import Tree 
from Torch import Torch
from Weather import Weather, climate_by_name
from AnimatedEnvironmentSprite import AnimatedEnvironmentSprite
from WaterTile import WaterTile
from WeatherOverlay import WeatherOverlay
from DaytimeBrightnessOverlay import DaytimeBrightnessOverlay
import math
from GrassManager import GrassManager
from QuadTree import QuadTree
from QuadTree import QuadTreeManager
from QuadTreeItem import QuadTreeItem
from pygame.math import Vector2
from pygame.mask import from_surface  

from hashRect import HashableRect
from Entity import Entity
from tmx_layout_manager import LayoutManager
from benchmark_runtime import BENCHMARK_RUNTIME
from rts_validation_runtime import RTS_VALIDATION_RUNTIME
from test_suite_runtime import TEST_SUITE_RUNTIME
from ice_fog import level_regions as fog_level_regions
from Interaction import InteractionContext, InteractionResolver
from damage_data import attack_of
from dialogue.session import DialogueSession
from rts import RtsSession, RtsWorldSim
from rts.world_adapter import RtsWorldAdapter
from Support import resolve_env_interactable_path
# Multiplayer (additive; inert unless a multiplayer bootstrap set self.mp_client).
from network import (
    MSG_ENEMY_DIED,
    MSG_HIT_PLAYER,
    MSG_ITEM_DROPPED,
    MSG_ITEM_REMOVED,
    MSG_JOIN_REJECTED,
    MSG_PLAYER_JOINED,
    MSG_PLAYER_LEFT,
    MSG_STATE_UPDATE,
)
from RemotePlayer import RemotePlayer
from EnemyPuppet import EnemyPuppet
#with open('triggers.json',r) as file
#triggers = json.loads(file.read())


#tmxdata = load_pygame("../levels/tmx//map.tmx")
#### Imports to move  : 



class BrightnessCircle:
    def __init__(self, center, radius, brightness):
        self.center = center
        self.radius = radius
        self.brightness = brightness
    
    def intersects(self, other_circle):
        """Check if two circles overlap by comparing distances between centers and their radii."""
        distance = Vector2(self.center).distance_to(other_circle.center)
        return distance < (self.radius + other_circle.radius)

    def get_surface(self, size):
        """Create a surface for this circle's brightness."""
        surface = pygame.Surface(size, pygame.SRCALPHA)
        brightness_color = (255 * self.brightness, 255 * self.brightness, 255 * self.brightness, 255)
        pygame.draw.circle(surface, brightness_color, self.center, self.radius)
        return surface


def draw_circle_with_max_brightness(surface, circle, max_brightness_mask, mask_pos):
    """Draws the circle on the surface with max brightness in overlapping areas."""
    brightness_color = (255 * circle.brightness, 255 * circle.brightness, 255 * circle.brightness, 255)
    pygame.draw.circle(max_brightness_mask, brightness_color, mask_pos, circle.radius)
    surface.blit(max_brightness_mask, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)


class LevelRtsWorldAdapter(RtsWorldAdapter):
    """Narrow RTS host adapter for the current action-RPG level."""

    def __init__(self, level):
        self.level = level

    def get_player(self):
        return self.level.player

    def get_render_backend(self):
        return self.level.backend

    def get_display_surface(self):
        # Deprecated Phase 0 — use get_render_backend().
        return self.level.backend.raw_surface

    def get_visible_sprites(self):
        return self.level.layout_manager.visible_sprites

    def get_map_bounds(self):
        visible = self.level.layout_manager.visible_sprites
        ground = getattr(visible, "ground_surface", None)
        if ground is not None and hasattr(visible, "min_x") and hasattr(visible, "min_y"):
            return pygame.Rect(visible.min_x, visible.min_y, ground.get_width(), ground.get_height())
        sprites = getattr(visible, "sprites", lambda: [])()
        rects = [sprite.rect for sprite in sprites if hasattr(sprite, "rect")]
        if not rects:
            return None
        bounds = rects[0].copy()
        for rect in rects[1:]:
            bounds.union_ip(rect)
        return bounds

    def request_player_stand(self):
        self.level._stand_from_seat()

    def is_player_dead(self):
        return bool(getattr(self.level.player, "is_dead", False))

    def get_obstacle_sprites(self):
        return getattr(self.level.layout_manager, "obstacle_sprites", None)

    def get_obstacle_quad_tree(self):
        return getattr(self.level.layout_manager, "obstacle_quad_tree", None)

    def get_walk_grid_cache(self):
        return getattr(self.level.layout_manager, "walk_grid_cache", None)

    def get_rts_registry(self):
        return getattr(self.level.layout_manager, "rts_registry", None)

    def get_layout_callback_update_quad_tree(self):
        return self.level.layout_manager.add_obstacle_sprite_to_quad_tree

    def get_selectable_sprites(self, throne_profile_id=""):
        lm = self.level.layout_manager
        registry = getattr(lm, "rts_registry", None)
        selectables = list(getattr(lm, "environment_interactables", None) or [])
        for sprite in lm.visible_sprites.sprites():
            if getattr(sprite, "rts_selectable", False) and sprite not in selectables:
                selectables.append(sprite)
        if throne_profile_id and registry is not None:
            chief = registry.get_chief_for_throne(throne_profile_id)
            filtered = []
            for sprite in selectables:
                kind = str(getattr(sprite, "kind", "")).strip().lower()
                if kind == "chief":
                    if sprite is chief:
                        filtered.append(sprite)
                    continue
                if kind in ("resource_node", "chinampa"):
                    fid = getattr(self.level.rts_session, "faction", None)
                    if fid is not None and getattr(sprite, "faction_id", "") == fid.id:
                        filtered.append(sprite)
                    elif fid is None:
                        filtered.append(sprite)
                    continue
                if kind == "build_site":
                    fid = getattr(self.level.rts_session, "faction", None)
                    if fid is not None and getattr(sprite, "faction_id", "") == fid.id:
                        filtered.append(sprite)
                    elif fid is None:
                        filtered.append(sprite)
                    continue
                filtered.append(sprite)
            return filtered
        return selectables

    def get_sprite_groups(self):
        lm = self.level.layout_manager
        return [lm.obstacle_sprites, lm.visible_sprites]

    def get_rts_population_count(self, faction_id=""):
        from rts.assets import normalize_faction_id

        fid = normalize_faction_id(faction_id)
        registry = self.get_rts_registry()
        if registry and fid:
            return len(registry.workers_by_faction.get(fid, []))
        return super().get_rts_population_count()


def subtract_circle(circle1, circle2, surface):
    """Subtract circle2's overlapping region from circle1's brightness."""
    mask1 = pygame.mask.from_surface(circle1.get_surface(surface.get_size()))
    mask2 = pygame.mask.from_surface(circle2.get_surface(surface.get_size()))
    
    # Get the intersecting area
    intersection_mask = mask1.overlap_mask(mask2, (0, 0))
    
    # Subtract the intersection from circle1
    inverse_intersection = pygame.mask.Mask(mask1.get_size())
    inverse_intersection.invert()
    clipped_mask = mask1.overlap_mask(inverse_intersection, (0, 0))

    return clipped_mask

def mask_to_surface(mask, color, size):
    """Convert a mask to a surface with the given color and size."""
    mask_surface = pygame.Surface(size, pygame.SRCALPHA)
    mask_surface.fill((0, 0, 0, 0))  # Fill with transparent
    
    # Get the mask's pixels and draw them on the surface with the desired color
    for x in range(size[0]):
        for y in range(size[1]):
            if mask.get_at((x, y)):
                mask_surface.set_at((x, y), color)
    
    return mask_surface

#####


### Layouts will be instanciated with a path to its triggers fill

       
DEV_STATE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.dev_reload_state.json')

from level_layouts import LAYOUT_TO_LEVEL
from minimap import Minimap
from journey import SPAWN_POINT_RADIUS_PX

# A spawn point's mark on the ground, drawn in code until a picture replaces it: a gold ring round a
# faint gold disc, with a smaller ring inside.
SPAWN_MARK_COLOUR = (240, 212, 138)


def spawn_mark_surface(radius=SPAWN_POINT_RADIUS_PX, colour=SPAWN_MARK_COLOUR):
    size = 2 * radius + 1
    out = pygame.Surface((size, size), pygame.SRCALPHA)
    c = (radius, radius)
    pygame.draw.circle(out, (*colour, 60), c, radius)
    pygame.draw.circle(out, (*colour, 230), c, radius, max(2, radius // 12))
    pygame.draw.circle(out, (*colour, 170), c, radius * 2 // 3, max(1, radius // 25))
    for k in range(4):   # four ticks across the inner ring
        a = k * math.pi / 2 + math.pi / 4
        p0 = (c[0] + math.cos(a) * radius * 0.4, c[1] + math.sin(a) * radius * 0.4)
        p1 = (c[0] + math.cos(a) * radius * 0.9, c[1] + math.sin(a) * radius * 0.9)
        pygame.draw.line(out, (*colour, 200), p0, p1, max(1, radius // 25))
    return out


class Level4:
    def __init__(self, input_manager, selected_player_info_dir, layouts_dir, player_stats, level_number=None, game_settings=None, backend=None, is_server=False, mesh_pack=None, hero=None, world_clock=None, rules=None, show_crossings=True):
        self.level_number = level_number
        # The mode's rules (match_rules.py); None: no mode rules (Skirmish, a journey).
        self.rules = rules
        self._hero_down_told = False
        # The crossing strips' red line and the spawn points' marks are drawn (a journey); not in a match.
        self.show_crossings = show_crossings
        # The Weather of the level he came from (a border crossing): the world's clock and weather go on
        # instead of starting again. None: a new Weather.
        self.world_clock = world_clock
        # The hero record (hero_record.py) the player is built from; None: a hero of these stats.
        self.hero = hero
        # Graphics/Meshes/<pack> the player draws as (draw-only, over the sprite body); None = sprite.
        self.mesh_pack = mesh_pack
        self.game_settings = game_settings
        # Server-authoritative pivot: True only when the headless server runs this
        # Level4 (it simulates but never renders). Inert for now -- later slices
        # use it to drive the sim-only path and multi-player world semantics.
        # Default False keeps singleplayer/client byte-identical.
        self.is_server = bool(is_server)
        # Server-authoritative co-op: the networked players, as in-world
        # server-mode RemotePlayers (player_id -> RemotePlayer). They live in
        # visible_sprites + the entity quad tree so the server's enemies aggro
        # and damage them; the real self.player stays a parked sentinel (combat
        # context default_target). Empty + unused unless is_server.
        self.server_players = {}
        # Server-authoritative death/loot capture: instead of applying XP +
        # spawning local ItemVisuals (singleplayer), the server records events
        # the GameServer broadcasts (enemy_died / item_dropped) and arbitrates
        # shared pickups against this registry. Unused unless is_server.
        self._server_deaths = []
        self._server_item_drops = []
        self._server_dropped_items = {}  # drop_id -> drop (for pickup arbitration)
        self._server_next_drop_id = 0
        self.benchmark_runtime = BENCHMARK_RUNTIME
        self._benchmark_summary_written = False
        self._benchmark_player_anchor = None
        self._benchmark_walls = []
        self._benchmark_wall_items = []
        self._benchmark_walls_spawned = False
        self._benchmark_wall_next_id = -1
        self.start_map(input_manager=input_manager,
                       selected_player_info_dir=selected_player_info_dir,
                       layouts_dir=layouts_dir,
                       player_stats=player_stats,
                       backend=backend)
        self.minimap = None if self.is_server else Minimap(self.backend)
        if self.minimap is not None:
            # The crossing strips' red line and the spawn points, on the minimap too.
            self.minimap.set_marks(self.layout_manager.visible_sprites.ground_lines,
                                   [p.at for p in self.spawn_points])
        if self.rules is not None:
            self.rules.start(self)


    def _player_spawn(self):
        """Where the player appears. A `player_spawn` object in the map, or the old default.

        Map pixels are scaled the same way the painted ground is. A level with no such
        object still starts at tile (15, 25).
        """
        default = (15 * TILESIZE, 25 * TILESIZE)
        tmx = getattr(self.layout_manager, "tmxdata", None)
        if tmx is None or not tmx.tilewidth or not tmx.tileheight:
            return default
        for layer in tmx.layers:
            if getattr(layer, "name", None) != "player_spawn":
                continue
            for obj in layer:
                return (
                    obj.x * TILESIZE / tmx.tilewidth,
                    obj.y * TILESIZE / tmx.tileheight,
                )
        return default

    FLOOR_ITEMS_PATH = '../Graphics/Standard_Items/floor_items.json'
    FLOOR_ITEMS_PER_ROW = 6
    FLOOR_ITEMS_STEP = 90         # px between items (an icon is TILESIZE / 2 = 75): all on screen at the start
    FLOOR_ITEMS_GAP = 100         # px from the spawn to the first column, so he does not pick them up at once

    def _lay_floor_items(self):
        """Items laid on the ground beside the player's spawn, per level (floor_items.json: level number -> item
        ids), to pick up and try (walked over: picked up): a grid to the right of the spawn, centred on it.
        Laid on every build; a level record read after (read_state) takes them up again and puts back
        those still there, so on a journey they are laid once per level."""
        if not os.path.isfile(self.FLOOR_ITEMS_PATH):
            return
        with open(self.FLOOR_ITEMS_PATH, encoding='utf-8') as fh:
            by_level = json.load(fh)
        level = LAYOUT_TO_LEVEL.get(self.layouts_dir, self.level_number)
        ids = by_level.get(str(level)) or []
        mapping = getattr(self.item_spawner, 'item_mapping', None) or {}
        x0, y0 = self._player_spawn()
        rows = (len(ids) + self.FLOOR_ITEMS_PER_ROW - 1) // self.FLOOR_ITEMS_PER_ROW
        x0 += self.FLOOR_ITEMS_GAP
        y0 -= (rows - 1) * self.FLOOR_ITEMS_STEP / 2
        for n, item_id in enumerate(ids):
            cfg = mapping.get(item_id)
            if cfg is None:
                _game_flow_log.warning("floor item %r: not in the item list", item_id)
                continue
            row, col = divmod(n, self.FLOOR_ITEMS_PER_ROW)
            pos = [x0 + col * self.FLOOR_ITEMS_STEP, y0 + row * self.FLOOR_ITEMS_STEP]
            item = self.item_spawner.create_item(copy.deepcopy(cfg), pos)
            item.state_id = f"{level_state.FLOOR}{n}"
            self.layout_manager.add_item_visual(item)

    # -- level state (level_state.py; PLAN_game_modes.md 5.5) ------------------------------------------

    def write_state(self):
        """This level's state as plain data: what differs from its map (level_state.write)."""
        return level_state.write(self)

    def read_state(self, record):
        """Put a record from write_state onto this level, built a moment ago. False when it is dropped
        (another version of the level, or not a level record): the level stays as built."""
        return level_state.read(self, record)

    def state_version(self):
        """The version of this level a record names: its map file and its world file entry, hashed."""
        if getattr(self, "_state_version", None) is None:
            edge = getattr(self, "land_edge", None)
            entry = edge.world.levels.get(edge.piece) if edge is not None and edge.world is not None else None
            self._state_version = level_state.level_version(os.path.join(self.layouts_dir, "map.tmx"), entry)
        return self._state_version

    def show_loot_container_opened(self, chest):
        """A chest a level record says is open: open at once, as it was left; no loot rolled."""
        if hasattr(chest, "prepare_for_open"):
            chest.prepare_for_open()
        chest.opened = True
        lm = self.layout_manager
        if chest in lm.environment_interactables:
            lm.environment_interactables.remove(chest)
        self._apply_loot_container_open_visual(chest, chest.rect.center, chest.rect.centerx, chest.rect.bottom)
        if hasattr(chest, "finish_open"):
            chest.finish_open()

    def start_map(self,
                  input_manager,
                  selected_player_info_dir,
                  layouts_dir,
                  player_stats=None,
                  backend=None,
                  layout_manager= None,
                  Player = None,
                  restart = False,
                  player_position = None):
        
        self.player_base_stats = player_stats
        ## callback methods these do not actually need to be in init i think, just seems lgocial.
        self.persistent_enemy_data = {}
        standard_items_path = '../Graphics/Standard_Items/standard_items.json'
        self.item_spawner = ItemSpawner()
        self.item_spawner.load_item_mapping(standard_items_path)
        self.particle_dict = {}
        
        self.last_trigger_time = None
        self.trigger_cooldown = 5000  # 1 second cooldown
        
        assert backend is not None, "Level4 requires a render backend from Main2"
        self.backend = backend

        self.weather_overlay = WeatherOverlay(self.backend)
        self.game_paused = False
        self._gold_popup_until_ms = 0
        self._gold_popup_amount = 0
        self.player_dead = False
        self.upgrade_menu_open = False
        self.inventory_open = False
        self._show_interact_prompt = False
        self._interact_font = pygame.font.Font(None, 28)
        self._interact_surfaces = {}
        self._interact_prompt_text = "[Space] Interact"
        self.dialogue = DialogueSession()
        self.attack_selection_open = False 
        self.player_config_open = False
        self._frame_number = 0
        self.condition_clock = conditions.ConditionClock()
        self.selected_player_info_dir = selected_player_info_dir
        self.layouts_dir = layouts_dir
        self.input_manager = input_manager
        self.input_manager.reset()
        self.current_layout = None
        self.layouts_dir = layouts_dir
        self.ui=UI(self.backend)
        with open(f"{layouts_dir}/initial_layout_name.txt", "r") as file:
            initial_layout_dir = file.read().strip()
        _game_flow_log.debug("layout dir  : %s", layouts_dir)
        try:
            with open(f"{layouts_dir}/layout_general_config.txt", "r") as file:
                layout_general_config = file.read().strip()   # for now just indicates daylight, need to develop this .json format and files
        except:
            layout_general_config = "True"
        #print(f"resulting layout general config : {layout_general_config}")
        #print(type(layout_general_config))
        layout_general_config = layout_general_config.strip()
        self.daytime_layout  = layout_general_config != "False" # indicates whether we use the daytime overlay, really this should be a part of the general brightness overlay ? 
        #print(f"resulting daytime layount in level start map method : {self.daytime_layout}")
        self.wind_timer = 0
        self.wind_interval = 2000
        
        #print( initial_layout_dir )
        self.attack_sprites = pygame.sprite.Group()
        self.attackable_sprites = pygame.sprite.Group()
        self.enemy_attack_sprites = pygame.sprite.Group()
        sink = (
            self.benchmark_runtime.metrics
            if self.benchmark_runtime.enabled and self.benchmark_runtime.metrics_enabled
            else None
        )
        self.interaction_resolver = InteractionResolver(telemetry_sink=sink)
        # Lasting ids for what is made in play (level_state.py): enemies spawned, items laid.
        self.run_ids = level_state.RunIds()


        if layout_manager :
            #print("layout was passed to the restart")
            self.layout_manager = layout_manager
            
        else:
            # Initialize LayoutManager with callbacks
            self.layout_manager = LayoutManager(
                selected_player_info_dir, 
                #tmxdata,
                TILESIZE, 
                restore_persistent_enemies_callback=self.restore_persistent_enemies,
                initialize_map_items_callback=self.initialize_map_items,  # Pass the method reference directly
                benchmark_runtime=self.benchmark_runtime,
                backend=self.backend,
                )
        self.layout_manager.run_ids = self.run_ids

        # Level-wide caps for Spawner (read in Spawner.__init__ via getattr(level, "global_spawn_limits")).
        self.global_spawn_limits = {
            "general": 130,
            "enemy": 120,
            "neutral": 10,
        }

# After player initialization in Level4
        self.spawner = Spawner( self, self.persistent_enemy_data,self.fire_projectile )
        self.layout_manager.set_spawner( self.spawner, self.layout_manager.add_obstacle_sprite_to_quad_tree )
        self.layout_manager.set_item_spawner(self.item_spawner)
        self._build_land_edge()

        
        #print("JUST SET DISPLAY SCREEN ")
        #print(self.display_surface)
        #if display_surface:
            #print(display_surface)
        #else:print("None")
        
        if not restart :
            self.layout_manager.daytime_brightness_overlay.set_backend(self.backend)
            if self.layout_manager.lighting:
                self.layout_manager.lighting.set_backend(self.backend)
            self.layout_manager.initialize_layout( initial_layout_dir ) # Convention: initial layout is defined by naming convention
            self._bind_layout_heightmap()
        
        self.current_layout = initial_layout_dir

      
        #self.add_item_to_level_callback = add_item_to_level # random af not sure what this was used for .
        
        
        if not Player:
            # Instantiate the player here
            self.player = SpecificPlayer(
                self.selected_player_info_dir,
                self._player_spawn(),
                [self.layout_manager.visible_sprites],  # Pass the visible_sprites from LayoutManager
                self.layout_manager,  # Pass the obstacle_sprites from LayoutManager
                self.create_attack,
                self.destroy_attack,
                self.create_magic,
                self.create_trap,
                self.player_base_stats,
                self,
                self.input_manager,
                self.layout_manager.obstacle_quad_tree,
                self.layout_manager.entity_quad_tree,
                layout_callback_update_quad_tree = self.layout_manager.add_obstacle_sprite_to_quad_tree,  ## TODO : rename this, its for entities, obstacles are done in the init only.
                mesh_pack=getattr(self, "mesh_pack", None),
            )
            if getattr(self, "hero", None) is not None:
                hero_record.apply(self.hero, self.player, self.make_item)

            # Pass the player to the LayoutManager for interaction handling
            self.layout_manager.set_player(self.player)
        
        
        self.layout_manager.set_player(self.player)
        self.attackable_sprites.add(self.player)
        self._seed_start_equipment()
        if not restart:
            self._lay_floor_items()
        # Level-authored climate when the layout specifies one (tmx 'climate_name'
        # property surfaces as layout_manager.climate_name), else the Settings default.
        climate = climate_by_name(getattr(self.layout_manager, 'climate_name', None))
        if getattr(self, "world_clock", None) is not None:
            self.weather = self.world_clock   # crossed a border: the clock and weather go on
            self.weather.set_climate(climate)
        else:
            self.weather = Weather(climate)
        if BENCHMARK_RUNTIME.enabled:
            self.weather.weather_type = 'clear'
        if self.game_settings:
            self.weather.time_speed_multiplier = self.game_settings.environment_speed
        
        
        self.upgrade = Upgrade(self.player, self.input_manager, self.backend)
        self.animation_player = AnimationPlayer()
        self.magic_player = MagicPlayer(self.animation_player)
        self.evasion_player = EvasionPlayer(self.animation_player, self.create_trap)
        self.fluid_smoke = GpuFluidSmoke(self.backend)
        self.current_attack = None
        self.rts_world_adapter = LevelRtsWorldAdapter(self)
        self.rts_world_sim = RtsWorldSim()
        self.rts_world_sim.bind_navigation(self.rts_world_adapter)
        self.rts_session = RtsSession(
            self.rts_world_adapter, self.input_manager, self.rts_world_sim
        )

        self._rts_validation_driver = None
        if RTS_VALIDATION_RUNTIME.enabled:
            from rts_validation_driver import RtsValidationDriver

            self._rts_validation_driver = RtsValidationDriver()
            self._apply_benchmark_player_survivability()
        elif TEST_SUITE_RUNTIME.enabled:
            from test_suite_driver import TestSuiteDriver

            # The benchmark arena (magenta walls), an unkillable hero, contact dots on; no map spawns.
            self._apply_benchmark_player_survivability()
            if not self._benchmark_walls_spawned:
                self._spawn_benchmark_boundaries()
                self._benchmark_walls_spawned = True
            self.layout_manager.visible_sprites.runtime_debug_contacts = True
            self.weather.weather_type = 'clear'
            self._rts_validation_driver = TestSuiteDriver()
        elif self.benchmark_runtime.enabled:
            self._initialize_benchmark_mode()

        if restart:
            #print(f"Player position being set to {player_position} in start_map")
            self.player.rect.topleft = player_position
            self.player.hitbox.topleft = player_position
            #print(self.player.rect.center)
            self.player.update(layout_switch = False,
                               QuadTree=self.layout_manager.obstacle_quad_tree,
                               entity_quad_tree= self.layout_manager.entity_quad_tree)
            
            # # why am i updating here twice  ? 
            # for sprite in self.layout_manager.visible_sprites:
            #     if hasattr(sprite, 'type'):
            #         if sprite.type == 'player':
            #             sprite.update()
            #print("pre")
            #self.layout_manager.obstacle_quad_tree.print_all()
            #print(f"Player position as in start map func : {player_position}")
            
            
            
            
            ###### One solution is to just get the value of whether the destination place should have daytime layout again and set it true/false.
            
            
            
            #print(f'JUST BEFORE LAST INITIALIZE LAYOUT DAYTIME VALUE : {self.daytime_layout}')
            
            
            self.layout_manager.initialize_layout( self.layouts_dir,
                                                  player_position=player_position,# Im doing something shitty here.# just need to remove, the position is actually set in this method. 
                                                  restart = True,
                                                  Player = self.player, ## unecesary, we can set player from level with the set player method.
                                                  daytime_layout = self.daytime_layout,
                                                  prepared_daytimeoverlay = None #self.layout_manager.daytime_brightness_overlay # so silly i set it above
                                                  )
            
            if self.layout_manager.daytime_brightness_overlay:
                self.layout_manager.daytime_brightness_overlay.set_backend(self.backend) # TODO: done separately in both restart and not restart....terrible
            if self.layout_manager.lighting:
                self.layout_manager.lighting.set_backend(self.backend)
            self._bind_layout_heightmap()

        # The layout's fog regions (Code/config/fog_regions/<layout>.json). Last: they need the hero, the
        # walk grid and the fluid. A layout change comes back through here and replaces them.
        self.fog_regions = fog_level_regions.rebuild(
            self, getattr(self.layout_manager, "tmx_folder", ""), getattr(self, "fog_regions", ()))

    def _build_land_edge(self):
        """A level in a world file, or with a land outline in level_modes.json: a wall ring along its
        land outline (land_edge.py), handed to the layout manager before it builds the obstacle quad
        tree and the walk grids from its walls. Other levels: none (land_edge None)."""
        from land_edge import LandEdge
        self.land_edge = LandEdge.for_level(self.layouts_dir, getattr(self, "level_number", None))
        self.layout_manager.land_wall_items = self.land_edge.wall_items if self.land_edge is not None else []
        # The red line along each crossing strip, on the ground. Not in a match: crossing is journeys only.
        shown = (self.land_edge is not None and self.land_edge.world is not None
                 and getattr(self, "show_crossings", True))
        self.layout_manager.visible_sprites.ground_lines = self.land_edge.red_lines() if shown else []
        # A journey's spawn points (the world file), each a mark drawn on the ground.
        self.spawn_points = self.land_edge.world.spawn_points(self.land_edge.piece) if shown else []
        mark = spawn_mark_surface() if self.spawn_points else None
        self.layout_manager.visible_sprites.ground_marks = [(mark, p.at) for p in self.spawn_points]

    def _bind_layout_heightmap(self):
        from terrain_height import try_load_chunk_00_01, world_scale_for_layout

        try:
            scale = world_scale_for_layout(self.layout_manager)
        except ValueError:
            scale = 0.0
        self.layout_manager.heightmap = try_load_chunk_00_01(
            self.layouts_dir, world_scale=scale
        )
        visible = getattr(self.layout_manager, "visible_sprites", None)
        if visible is None:
            return
        hm = self.layout_manager.heightmap
        if hm is None:
            visible.height_overlay = None
            return
        import numpy as np
        import pygame

        rgba = np.ascontiguousarray(hm.debug_overlay_rgba())
        hh, ww = rgba.shape[:2]
        visible.height_overlay = pygame.image.frombuffer(
            rgba.tobytes(), (ww, hh), "RGBA"
        ).convert_alpha()
        visible.height_overlay_origin = (hm.origin_x, hm.origin_y)

    def _initialize_benchmark_mode(self):
        random.seed(self.benchmark_runtime.seed)
        self._apply_benchmark_player_survivability()
        self._benchmark_summary_written = False
        # Initialize benchmark arena boundaries once per level.
        if not self._benchmark_walls_spawned:
            self._spawn_benchmark_boundaries()
            self._benchmark_walls_spawned = True
        if self.benchmark_runtime.matrix_enabled:
            self.benchmark_runtime.begin_matrix()
            self._start_next_benchmark_case()
        else:
            self._spawn_benchmark_entities()
            self._reset_benchmark_grass_state()
            self.layout_manager.switch_entity_broadphase_backend(
                self.benchmark_runtime.broadphase_backend,
                grid_cell_size=self.benchmark_runtime.grid_cell_size,
            )
            self.benchmark_runtime.begin_warmup()
            print(
                f"[BENCH] Warmup started label={self.benchmark_runtime.run_label} "
                f"count={self.benchmark_runtime.entity_count} "
                f"backend={self.benchmark_runtime.broadphase_backend} "
                f"grid_cell_size={self.benchmark_runtime.grid_cell_size} "
                f"swarm_neighbors={self.benchmark_runtime.simple_swarm_neighbor_limit} "
                f"floor={self.benchmark_runtime.pushback_floor_enabled} "
                f"cap={self.benchmark_runtime.pushback_cap_enabled} "
                f"max_cap={self.benchmark_runtime.pushback_max_cap} "
                f"enemy={self.benchmark_runtime.enemy_display_label()} "
                f"warmup_s={self.benchmark_runtime.warmup_seconds}",
                flush=True,
            )
            _game_flow_log.debug(
                "Benchmark mode ON: count=%s seed=%s backend=%s floor=%s cap=%s max_cap=%s enemy=%s",
                self.benchmark_runtime.entity_count,
                self.benchmark_runtime.seed,
                self.benchmark_runtime.broadphase_backend,
                self.benchmark_runtime.pushback_floor_enabled,
                self.benchmark_runtime.pushback_cap_enabled,
                self.benchmark_runtime.pushback_max_cap,
                self.benchmark_runtime.enemy_type,
            )

    def _clear_benchmark_enemies(self):
        for enemy in list(self.spawner.enemies):
            enemy.kill()
        self.spawner.enemies.clear()

    def _reset_benchmark_grass_state(self):
        visible_sprites = getattr(self.layout_manager, "visible_sprites", None)
        if visible_sprites is not None and hasattr(visible_sprites, "last_player_grass_force_center"):
            visible_sprites.last_player_grass_force_center = None

    def _draw_benchmark_overlay(self):
        if not self.benchmark_runtime.enabled:
            return

        font = pygame.font.Font(None, 24)
        padding = 8
        line_gap = 4
        snap = self.benchmark_runtime.metrics.snapshot()
        current, total = self.benchmark_runtime.matrix_progress()
        phase = self.benchmark_runtime.case_phase.upper()
        if self.benchmark_runtime.case_phase == "measure":
            elapsed = max(0.0, time.time() - self.benchmark_runtime.run_started_at)
            phase_target = self.benchmark_runtime.auto_run_seconds
        elif self.benchmark_runtime.case_phase == "warmup":
            elapsed = max(0.0, time.time() - self.benchmark_runtime.warmup_started_at)
            phase_target = self.benchmark_runtime.warmup_seconds
        else:
            elapsed = 0.0
            phase_target = 0.0

        lines = [
            f"case {current}/{total}  {phase}",
            f"enemy {self.benchmark_runtime.enemy_display_label()}  count {self.benchmark_runtime.entity_count}",
            (
                f"{self.benchmark_runtime.collision_mode}  "
                f"n={self.benchmark_runtime.simple_swarm_neighbor_limit}  "
                f"{self.benchmark_runtime.broadphase_backend}  "
                f"cell={self.benchmark_runtime.grid_cell_size}"
            ),
            (
                f"floor={'on' if self.benchmark_runtime.pushback_floor_enabled else 'off'}  "
                f"cap={'on' if self.benchmark_runtime.pushback_cap_enabled else 'off'}  "
                f"max={self.benchmark_runtime.pushback_max_cap:g}"
            ),
            f"timer {elapsed:.1f}/{phase_target:.1f}s",
            f"fps {snap['avg_fps']:.2f}  p95 {snap['p95_frame_ms']:.2f}ms",
            f"queries {int(snap['broadphase_queries'])}  cand {int(snap['candidate_collisions'])}",
        ]

        surfaces = [font.render(line, True, (255, 255, 255)) for line in lines]
        max_width = max(surface.get_width() for surface in surfaces)
        total_height = sum(surface.get_height() for surface in surfaces) + line_gap * (len(surfaces) - 1)
        panel_width = max_width + padding * 2
        panel_height = total_height + padding * 2
        panel = pygame.Surface((panel_width, panel_height), pygame.SRCALPHA)
        panel.fill((0, 0, 0, 170))

        y = padding
        for surface in surfaces:
            panel.blit(surface, (padding, y))
            y += surface.get_height() + line_gap

        x = self.backend.get_size()[0] - panel_width - 12
        y = self.backend.get_size()[1] - panel_height - 12
        self.backend.blit(panel, (x, y))

    def _draw_rts_validation_overlay(self):
        """The RTS or test suite panel (whichever runs)."""
        runtime = TEST_SUITE_RUNTIME if TEST_SUITE_RUNTIME.enabled else RTS_VALIDATION_RUNTIME
        if not runtime.enabled or not runtime.overlay_enabled:
            return
        state = runtime.overlay_state
        lines = state.get("lines") if state else None
        if not lines:
            return

        font = pygame.font.Font(None, 24)
        padding = 8
        line_gap = 4
        phase = str(state.get("phase", "RUNNING")).upper()
        if phase == "PASS":
            phase_color = (80, 255, 120)
        elif phase == "FAIL":
            phase_color = (255, 80, 80)
        elif phase == "PROBE":
            phase_color = (255, 200, 80)
        else:
            phase_color = (255, 255, 255)

        surfaces = []
        for i, line in enumerate(lines):
            color = phase_color if i == 0 and line in ("RTS VALIDATION", "TEST SUITE") else (255, 255, 255)
            surfaces.append(font.render(line, True, color))
        max_width = max(surface.get_width() for surface in surfaces)
        total_height = sum(surface.get_height() for surface in surfaces) + line_gap * (len(surfaces) - 1)
        panel_width = max_width + padding * 2
        panel_height = total_height + padding * 2
        panel = pygame.Surface((panel_width, panel_height), pygame.SRCALPHA)
        panel.fill((0, 0, 0, 190))

        y = padding
        for surface in surfaces:
            panel.blit(surface, (padding, y))
            y += surface.get_height() + line_gap

        width = pygame.display.get_surface().get_width()
        self.backend.blit(panel, (width - panel_width - 12, 12))   # top right: the HUD is top left

    def _start_next_benchmark_case(self):
        case = self.benchmark_runtime.start_next_matrix_case()
        if case is None:
            print("[BENCH] Matrix complete. Exiting.", flush=True)
            pygame.event.post(pygame.event.Event(pygame.QUIT))
            return False
        self._clear_benchmark_enemies()
        self._reset_benchmark_grass_state()
        self.layout_manager.switch_entity_broadphase_backend(
            case["backend"],
            grid_cell_size=case.get("grid_cell_size"),
        )
        self._spawn_benchmark_entities()
        self.benchmark_runtime.begin_warmup()
        current, total = self.benchmark_runtime.matrix_progress()
        print(
            f"[BENCH] Case {current}/{total} warmup label={self.benchmark_runtime.run_label} "
            f"count={self.benchmark_runtime.entity_count} backend={self.benchmark_runtime.broadphase_backend} "
            f"grid_cell_size={self.benchmark_runtime.grid_cell_size} "
            f"swarm_neighbors={self.benchmark_runtime.simple_swarm_neighbor_limit} "
            f"floor={self.benchmark_runtime.pushback_floor_enabled} cap={self.benchmark_runtime.pushback_cap_enabled} "
            f"max_cap={self.benchmark_runtime.pushback_max_cap} enemy={self.benchmark_runtime.enemy_display_label()} "
            f"warmup_s={self.benchmark_runtime.warmup_seconds}",
            flush=True,
        )
        return True

    def _apply_benchmark_player_survivability(self):
        health_mult = max(1.0, float(BENCHMARK_PLAYER_HEALTH_MULTIPLIER))
        boosted_max = int(max(self.player.stats.get("health", 1), 1) * health_mult)
        # Benchmark-only guard: keep player effectively unkillable during stress tests.
        boosted_max = max(boosted_max, 1_000_000)
        self.player.stats["health"] = boosted_max
        self.player.health = boosted_max

    def _benchmark_arena_tile_bounds(self):
        """Return (min_tx, max_tx, min_ty, max_ty, radius_tiles) for wall perimeter; must stay in sync with wall spawn."""
        center_tile_x = int(self.player.rect.centerx / TILESIZE)
        center_tile_y = int(self.player.rect.centery / TILESIZE)
        radius_tiles = 4
        min_tx = max(1, center_tile_x - radius_tiles)
        max_tx = min(38, center_tile_x + radius_tiles)
        min_ty = max(1, center_tile_y - radius_tiles)
        max_ty = min(38, center_tile_y + radius_tiles)
        return min_tx, max_tx, min_ty, max_ty, radius_tiles

    def _populate_benchmark_arena_grass(self):
        """Fill interior of benchmark wall rectangle with grass (grass-benchmark runs only)."""
        if not self.benchmark_runtime.grass_benchmark_enabled:
            return
        min_tx, max_tx, min_ty, max_ty, _ = self._benchmark_arena_tile_bounds()
        gm = self.layout_manager.grass_manager
        placed = 0
        # Interior: strictly inside the wall ring (walls sit on min/max edges).
        for tx in range(min_tx + 1, max_tx):
            for ty in range(min_ty + 1, max_ty):
                gm.place_tile((tx, ty), BENCHMARK_ARENA_GRASS_DENSITY, BENCHMARK_ARENA_GRASS_OPTIONS)
                placed += 1
        # Runs after random.seed in _initialize_benchmark_mode and before entity spawn; consumes RNG for blade layout.
        print(f"[BENCH] Arena grass tiles placed={placed}", flush=True)

    def _spawn_benchmark_boundaries(self):
        """Spawn tile-based benchmark boundary walls around the anchored player."""
        min_tx, max_tx, min_ty, max_ty, radius_tiles = self._benchmark_arena_tile_bounds()

        # Clear previous references in case benchmark mode is reinitialized.
        self._benchmark_walls.clear()
        self._benchmark_wall_items.clear()

        from ImageCache import ImageCache
        wall_surface = pygame.Surface((TILESIZE, TILESIZE), pygame.SRCALPHA)
        wall_surface.fill((255, 0, 255, 140))
        # A rerun of benchmark setup reuses the first wall surface: held surfaces are never replaced.
        wall_surface = ImageCache.keep_frames(
            ImageCache.folder_cache_key("__benchmark_wall__"), [wall_surface]
        )[0]

        def spawn_wall_tile(tx, ty):
            surface = wall_surface
            wall = Tile(
                (int(tx * TILESIZE), int(ty * TILESIZE)),
                [self.layout_manager.visible_sprites, self.layout_manager.obstacle_sprites],
                "invisible",
                surface=surface,
            )
            self._benchmark_walls.append(wall)
            wall_item = HashableRect(
                wall.rect,
                _id=self._benchmark_wall_next_id,
                mask=wall.mask,
            )
            self._benchmark_wall_next_id -= 1
            self._benchmark_wall_items.append(wall_item)
            # Register in obstacle quadtree used by entity obstacle collision.
            self.layout_manager.obstacle_quad_tree.insert(
                wall_item,
                alive=True,
                remove_existing=True,
            )
        perimeter_tiles = []
        # Top and bottom rows.
        for tx in range(min_tx, max_tx + 1):
            perimeter_tiles.append((tx, min_ty))
            perimeter_tiles.append((tx, max_ty))
        # Left and right columns, excluding corners already added.
        for ty in range(min_ty + 1, max_ty):
            perimeter_tiles.append((min_tx, ty))
            perimeter_tiles.append((max_tx, ty))
        for tx, ty in perimeter_tiles:
            spawn_wall_tile(tx, ty)
        print(
            f"[BENCH] Spawned arena walls radius_tiles={radius_tiles} tiles={len(perimeter_tiles)}",
            flush=True,
        )
        self._populate_benchmark_arena_grass()

    def _restore_player_for_benchmark_spawn(self):
        """Reset player to the layout spawn position before each benchmark spawn ring."""
        if self._benchmark_player_anchor is None:
            self._benchmark_player_anchor = self.player.hitbox.center
        cx, cy = self._benchmark_player_anchor
        self.player.hitbox.center = (cx, cy)
        if hasattr(self.player, "plant_sprite_on_hitbox"):
            self.player.plant_sprite_on_hitbox()
        else:
            self.player.rect.center = self.player.hitbox.center
        self.player.velocity.update(0, 0)
        self.player.direction.update(0, 0)

    def _spawn_benchmark_entities(self):
        self._restore_player_for_benchmark_spawn()
        target_count = max(0, int(self.benchmark_runtime.entity_count))
        self.spawner.enemies.clear()
        center_tile_x = int(self.player.rect.centerx / TILESIZE)
        center_tile_y = int(self.player.rect.centery / TILESIZE)
        max_ring = max(1, int(BENCHMARK_SPAWN_MAX_RING))
        positions = []
        for ring in range(1, max_ring + 1):
            for dy in range(-ring, ring + 1):
                for dx in range(-ring, ring + 1):
                    if dx == 0 and dy == 0:
                        continue
                    if max(abs(dx), abs(dy)) != ring:
                        continue
                    tx = max(1, min(38, center_tile_x + dx))
                    ty = max(1, min(38, center_tile_y + dy))
                    positions.append((tx, ty))
                    if len(positions) >= target_count:
                        break
                if len(positions) >= target_count:
                    break
            if len(positions) >= target_count:
                break

        if not self.benchmark_runtime.deterministic_spawn:
            random.shuffle(positions)

        if not positions:
            positions = [(center_tile_x, center_tile_y)]

        if len(positions) < target_count:
            print(
                f"[BENCH] Spawn ring capped at {max_ring}; repeating {len(positions)} nearby slots to reach {target_count} entities.",
                flush=True,
            )
            repeats = (target_count + len(positions) - 1) // len(positions)
            positions = (positions * repeats)[:target_count]

        mix_types = self.benchmark_runtime.expanded_enemy_type_list(target_count)
        classic_count = int(os.environ.get("PRCH_BENCHMARK_CLASSIC_COUNT", "0"))
        for i, pos in enumerate(positions[:target_count]):
            et = mix_types[i] if mix_types else self.benchmark_runtime.enemy_type
            cfg = {"type": et, "pos": pos}
            if i < classic_count:
                cfg["mesh"] = False
            enemy = self.spawner.spawn_enemy(cfg)
            print(
                "[BENCH] spawn %d mesh_only=%s"
                % (i, bool(getattr(enemy, "mesh_only", False))),
                flush=True,
            )

    def _toggle_benchmark_backend(self):
        if self.benchmark_runtime.broadphase_backend == "quadtree":
            next_backend = "grid"
        else:
            next_backend = "quadtree"
        self.layout_manager.switch_entity_broadphase_backend(next_backend)
        self.benchmark_runtime.broadphase_backend = next_backend
        _game_flow_log.debug("Benchmark backend toggled to %s", next_backend)

    def _toggle_pushback_floor(self):
        self.benchmark_runtime.pushback_floor_enabled = not self.benchmark_runtime.pushback_floor_enabled
        _game_flow_log.debug("Benchmark pushback floor enabled=%s", self.benchmark_runtime.pushback_floor_enabled)

    def _toggle_pushback_cap(self):
        self.benchmark_runtime.pushback_cap_enabled = not self.benchmark_runtime.pushback_cap_enabled
        _game_flow_log.debug("Benchmark pushback cap enabled=%s", self.benchmark_runtime.pushback_cap_enabled)
        
           # print("post")
            #self.layout_manager.obstacle_quad_tree.print_all()

    #def initialize_map_items(self, layout_path):
    #    initial_items_path = os.path.join(layout_path, 'initial_map_items.json')
    #    items_info = self.item_spawner.spawn_fixed_items(initial_items_path)
    #    self.layout_manager.place_items_on_map(items_info)
    def check_trap_triggers(self, trap):
        # Use circle-based collision detection to determine if enemies are within the trap's radius
        enemies_in_range = pygame.sprite.spritecollide(trap, self.layout_manager.spawner.enemies, False, pygame.sprite.collide_circle)
        return enemies_in_range
    # def check_trap_triggers(self,trap):
    #      enemies_in_range =  [enemy for enemy in self.layout_manager.spawner.enemies if trap.rect.colliderect(enemy.rect.inflate(trap.radius, trap.radius))]
    #      return enemies_in_range
    def create_trap(self, trap_config):
        """Method to create a trap using the spawner."""
        return self.layout_manager.spawner.spawn_trap(trap_config)
    ##@profile
    def get_tile_valid_actions(self, position, only_tile_below = True):
        """
        Determines the type of tile at the given position.
        
        :param position: A tuple (x, y) representing the position to check.
        :return: A string representing the tile type, or None if not found.
        """
        #print(f"tile below :{only_tile_below}")
        #print(f"position: {position}")
        if not only_tile_below:
            tiles = {}
            tiles.update( {'on':self.layout_manager.tile_map.get(position)} )
            position = (position[0] + TILESIZE, position[1])
            tiles.update( {'right':self.layout_manager.tile_map.get(position)} )
            position = (position[0] - 2*TILESIZE, position[1])
            tiles.update( {'left':self.layout_manager.tile_map.get(position)} )
            position = (position[0], position[1] + TILESIZE)
            tiles.update( {'below':self.layout_manager.tile_map.get(position)} )
            position = (position[0], position[1] - 2*TILESIZE)
            tiles.update( {'above':self.layout_manager.tile_map.get(position)} )
            
            #print(f"TILES: {tiles}")
        else:
            tiles = {'on':self.layout_manager.tile_map.get(position)}
        #print(f"identified tile : {tile} at position :{position}") # valid_I_T:{tile.valid_interaction_types}")
        #print(self.layout_manager.tile_map)
        possible_interaction_types = tiles
        possible_interaction_types_set = set()
        for place in tiles.keys():
            
            if tiles[place]:
                interaction_types = tiles[place].valid_interaction_types
                possible_interaction_types[place] = interaction_types
                
                for interaction_type in interaction_types:
                    possible_interaction_types_set.add(interaction_type)
            
        if len(possible_interaction_types_set) > 0:
            #print(possible_interaction_types)
            #print(possible_interaction_types_set)
            return [possible_interaction_types,possible_interaction_types_set]  # Assuming each Tile has a 'tile_type' attribute
        return None


    def initialize_map_items(self, item_config_path):
        """Initialize map items from configuration."""
        self.item_spawner.load_item_config(item_config_path)
        items = self.item_spawner.spawn_fixed_items()
        #print(dir(items[0]))
        for item in items:
            item.pos[0] = item.pos[0]*TILESIZE # size defined in grid squares.
            item.pos[1] = item.pos[1]*TILESIZE

            # Change required to scale position here.
            item_instance = Item(
                item.image_path,
                item.pos,
                item.item_id,
                item.effect,
                item.effect_type,
                item_type=getattr(item, "item_type", ""),
                float_offset=item.float_offset,
                float_speed=item.float_speed,
                float_direction=item.float_direction,
                float_amplitude=item.float_amplitude,
                belt_allowed=getattr(item, "belt_allowed", False),
                base=getattr(item, "base", None),
                name=getattr(item, "name", None),
                description=getattr(item, "description", ""),
            )
            self.layout_manager.add_item_visual(item_instance)

    def _update_loot_container_proximity(self):
        from InteractableChest import InteractableChest

        self._show_interact_prompt = False
        env = getattr(self.layout_manager, "environment_interactables", None) or []
        if getattr(self, "game_paused", False) or getattr(self, "inventory_open", False):
            for sprite in env:
                if isinstance(sprite, InteractableChest) and not getattr(
                    sprite, "opened", False
                ):
                    sprite.notify_proximity(False)
            return
        for sprite in env:
            if not isinstance(sprite, InteractableChest):
                continue
            if getattr(sprite, "opened", False):
                continue
            margin = getattr(sprite, "interaction_margin", 48)
            in_range = self.player.rect.colliderect(
                sprite.rect.inflate(margin, margin)
            )
            sprite.notify_proximity(in_range)
            if in_range:
                self._show_interact_prompt = True

    def _resolve_sit_animation_paths(self, seat):
        cfg = getattr(seat, "env_config", None) or {}
        sit_cfg = cfg.get("sit_animations")
        if not isinstance(sit_cfg, dict):
            return {}
        out = {}
        tmx_folder = getattr(self.layout_manager, "tmx_folder", None)
        for key in ("sit_down", "sit_idle", "sit_up"):
            raw = sit_cfg.get(key)
            if not raw:
                continue
            resolved = resolve_env_interactable_path(str(raw).strip(), tmx_folder)
            if resolved:
                out[key] = resolved
        return out

    def _sit_on_seat(self, seat):
        player = self.player
        if not hasattr(player, "begin_seated_interaction"):
            return False
        if player.status == "sit_up":
            return False
        anchor_world = seat.get_seat_anchor() if hasattr(seat, "get_seat_anchor") else seat.rect.midbottom
        player_offset = getattr(seat, "player_offset", (0, 0))
        sit_paths = self._resolve_sit_animation_paths(seat)
        player.begin_seated_interaction(
            seat_obj=seat,
            anchor_world=anchor_world,
            player_offset=player_offset,
            sit_paths=sit_paths,
        )
        if hasattr(self, "rts_session"):
            self.rts_session.enter(throne=seat)
        return True

    def _stand_from_seat(self):
        player = self.player
        if getattr(player, "status", "") == "sit_up":
            return True
        if getattr(player, "seated_object", None) is None and not getattr(player, "status", "").startswith("sit_"):
            return False
        if hasattr(player, "begin_stand_from_seat"):
            player.begin_stand_from_seat()
            return True
        return False

    def _interact_prompt_surface(self, text):
        cached = self._interact_surfaces.get(text)
        if cached is None:
            cached = self._interact_font.render(text, True, (240, 240, 240))
            self._interact_surfaces[text] = cached
        return cached

    def _draw_interact_prompt(self):
        if getattr(self, "game_paused", False) or self.inventory_open:
            return
        dialogue = getattr(self, "dialogue", None)
        if dialogue is not None:
            import carry
            if carry.carried_by(self.player) is not None:
                text = "[Space] Throw"
            else:
                text = dialogue.focus_prompt()
            if not text:
                return
        else:
            if not getattr(self, "_show_interact_prompt", False):
                return
            text = getattr(self, "_interact_prompt_text", "[Space] Interact")
        surf = self._interact_prompt_surface(text)
        rect = surf.get_rect()
        # Above draw_belt_hud (slots ~H-54..H-18 plus slot labels)
        rect.midbottom = (
            self.backend.get_size()[0] // 2,
            self.backend.get_size()[1] - 80,
        )
        self.backend.blit(surf, rect)

    def _tick_dialogue(self, dt):
        dialogue = getattr(self, "dialogue", None)
        if dialogue is None or getattr(self, "is_server", False):
            return
        sprites = self.layout_manager.visible_sprites.sprites()
        env = getattr(self.layout_manager, "environment_interactables", None) or []
        dialogue.update_world(
            self.player,
            sprites,
            env,
            pygame.time.get_ticks(),
            dt,
            getattr(self, "game_settings", None),
        )

    def _draw_dialogue(self):
        dialogue = getattr(self, "dialogue", None)
        if dialogue is None:
            return
        dialogue.draw(
            self.backend,
            self.layout_manager.visible_sprites.offset,
            getattr(self, "game_settings", None),
        )

    def try_interact_nearby_environment(self):
        if not self.input_manager.is_key_just_pressed(pygame.K_SPACE):
            return False
        if getattr(self, "game_paused", False):
            return False
        if getattr(self, "inventory_open", False):
            return False
        dialogue = getattr(self, "dialogue", None)
        if dialogue is not None and dialogue.blocks_gameplay():
            return False
        rts_session = getattr(self, "rts_session", None)
        if rts_session is not None and rts_session.is_active():
            rts_session.exit(request_stand=True)
            return True
        if self._stand_from_seat():
            return True
        import carry
        if carry.carried_by(self.player) is not None:
            return carry.throw(self.player)
        if dialogue is not None and not getattr(self, "is_server", False):
            focus = dialogue.focus
            if focus is None:
                return False
            if focus.kind == "talk":
                return dialogue.try_start_focused()
            obj = focus.target
            if focus.kind == "loot_container":
                self._open_loot_container(obj)
                return True
            if focus.kind == "liftable":
                return carry.pickup(self.player, obj)
            if focus.kind == "seat":
                return self._sit_on_seat(obj)
            return False
        lm = self.layout_manager
        env = getattr(lm, "environment_interactables", None)
        if not env:
            return False
        for obj in list(env):
            if getattr(obj, "opened", False):
                continue
            margin = getattr(obj, "interaction_margin", 48)
            if not self.player.rect.colliderect(obj.rect.inflate(margin, margin)):
                continue
            kind = str(getattr(obj, "kind", "loot_container")).strip().lower()
            if kind == "loot_container":
                self._open_loot_container(obj)
                return True
            if kind == "liftable":
                return carry.pickup(self.player, obj)
            if kind == "seat":
                return self._sit_on_seat(obj)
            _game_flow_log.debug(
                "env interactable kind=%r has no handler yet", kind
            )
            continue
        return False

    def try_open_nearby_chest(self):
        return self.try_interact_nearby_environment()

    def _resolve_chest_asset_path(self, raw_path):
        from Support import resolve_env_interactable_path

        return resolve_env_interactable_path(
            raw_path, getattr(self.layout_manager, "tmx_folder", None)
        )

    def _scale_chest_surface(self, chest, surf):
        """Match open-animation / static open art to TMX-scaled hit sprite size."""
        ds = getattr(chest, "display_size", None)
        if not ds or len(ds) < 2:
            return surf
        w, h = int(ds[0]), int(ds[1])
        if w <= 0 or h <= 0:
            return surf
        if surf.get_width() == w and surf.get_height() == h:
            return surf
        return pygame.transform.scale(surf, (w, h))

    def _apply_loot_container_open_visual(self, chest, center, cx, bottom):
        open_anim = getattr(chest, "open_animation_path", None)
        image_open = getattr(chest, "image_open_path", None)

        path_anim = self._resolve_chest_asset_path(open_anim) if open_anim else None
        path_img = self._resolve_chest_asset_path(image_open) if image_open else None
        final_surface = None
        anchor_midbottom = (cx, bottom)

        if path_img and os.path.isfile(path_img):
            final_surface = pygame.image.load(path_img).convert_alpha()
            final_surface = self._scale_chest_surface(chest, final_surface)

        if path_anim and os.path.isdir(path_anim):
            frames = import_folder(path_anim)
            ds = getattr(chest, "display_size", None)
            if frames and ds and len(ds) >= 2:
                w, h = int(ds[0]), int(ds[1])
                if w > 0 and h > 0:
                    frames = [
                        pygame.transform.scale(f, (w, h))
                        if f.get_width() != w or f.get_height() != h
                        else f
                        for f in frames
                    ]
            if not frames:
                _game_flow_log.debug(
                    "open animation folder empty or unreadable: %s", path_anim
                )
            if frames:
                if hasattr(chest, "start_open_animation"):
                    chest.start_open_animation(
                        frames,
                        final_surface=final_surface,
                        anchor_midbottom=anchor_midbottom,
                    )
                else:
                    fallback = final_surface if final_surface is not None else frames[-1]
                    chest.image = fallback
                    chest.mask = pygame.mask.from_surface(fallback)
                    chest.rect = fallback.get_rect(midbottom=anchor_midbottom)
                return
        if final_surface is not None:
            if hasattr(chest, "start_open_animation"):
                chest.start_open_animation(
                    [],
                    final_surface=final_surface,
                    anchor_midbottom=anchor_midbottom,
                )
            else:
                chest.image = final_surface
                chest.mask = pygame.mask.from_surface(final_surface)
                chest.rect = final_surface.get_rect(midbottom=anchor_midbottom)

    def _open_loot_container(self, chest):
        if hasattr(chest, "prepare_for_open"):
            chest.prepare_for_open()
        chest.opened = True
        lm = self.layout_manager
        if chest in lm.environment_interactables:
            lm.environment_interactables.remove(chest)
        center = chest.rect.center
        bottom = chest.rect.bottom
        cx = chest.rect.centerx

        drop_info = getattr(chest, "loot_info", None) or {}
        profile = getattr(chest, "profile_id", "") or "?"

        _game_flow_log.debug(
            "Chest open: profile=%r resolved loot_info=%s",
            profile,
            drop_info,
        )

        item_tuples = resolve_loot_table(drop_info)
        rolled_ids = [i for i, _ in item_tuples]
        _game_flow_log.debug(
            "Chest resolve_loot_table profile=%r count=%d item_ids=%s",
            profile,
            len(item_tuples),
            rolled_ids,
        )

        spawned_ids = []
        unknown_ids = []
        for item_id, _q in item_tuples:
            base = self.item_spawner.item_mapping.get(item_id)
            if not base:
                unknown_ids.append(item_id)
                continue
            cfg = copy.deepcopy(base)
            pos = [center[0] + random.randint(-24, 24), center[1] + random.randint(-16, 16)]
            item = self.item_spawner.create_item(cfg, pos)
            lm.add_item_visual(item)
            spawned_ids.append(item_id)

        if unknown_ids:
            _game_flow_log.warning(
                "Chest open profile=%r: no item_mapping for item_id(s) %s",
                profile,
                unknown_ids,
            )

        gold_amt = resolve_gold_drop(drop_info, random)
        gold_spawned = None
        if gold_amt and gold_amt > 0:
            base = self.item_spawner.item_mapping.get("gold_coin")
            if base:
                cfg = copy.deepcopy(base)
                cfg["effect"] = {"gold": int(gold_amt)}
                pos = [center[0] + random.randint(-24, 24), center[1] + random.randint(-16, 16)]
                item = self.item_spawner.create_item(cfg, pos)
                lm.add_item_visual(item)
                gold_spawned = int(gold_amt)
            else:
                _game_flow_log.warning(
                    "Chest open profile=%r: gold_drop rolled %s but gold_coin missing from item_mapping",
                    profile,
                    gold_amt,
                )
        _game_flow_log.debug(
            "Chest resolve_gold_drop profile=%r amount_resolved=%s amount_spawned=%s",
            profile,
            gold_amt,
            gold_spawned,
        )

        if not spawned_ids and gold_spawned is None:
            _game_flow_log.info(
                "Chest opened with empty loot table (profile=%r rolled_item_ids=%s)",
                profile,
                rolled_ids,
            )
        else:
            _game_flow_log.debug(
                "Chest open result profile=%r spawned_items=%s gold=%s",
                profile,
                spawned_ids,
                gold_spawned,
            )

        self._apply_loot_container_open_visual(chest, center, cx, bottom)

    def get_level_up_threshold(self, level):
        return hero_rules.level_up_threshold(level)

    def check_level_up(self):
        if hero_rules.try_level_up(self.player):
            self.trigger_level_up_effect()
            # The points are spent on the stats he has now (upgrades bought since included).
            self.player.player_config.reopen(self.player.stats)
            self.toggle_player_config()


    def trigger_level_up_effect(self):
        # Example using an existing animation player
        # You might need to adjust the path and animation specifics
        animation_frames = import_folder('../Graphics/LevelUpAnimation')
        animation_position = self.player.rect.center 
        animation_speed = 30 
        self.layout_manager.trigger_animation(animation_frames, animation_position, animation_speed)


    def restore_persistent_enemies(self,layout_path):
        if layout_path in self.persistent_enemy_data:
            for enemy_state in self.persistent_enemy_data[layout_path]:
                self.spawner.restore_enemy(enemy_state)



    def handle_item_collection(self):
        """Check for collisions between the player and items to handle item collection.

        CS5b (server-authoritative co-op): shared items (tagged with `_drop_id`)
        are SERVER-arbitrated. EVERY multiplayer client treats them the same --
        it does NOT pick up locally; it claims the item from the server
        (send_pickup_item) and the award arrives via item_removed (only the
        awarded `to` player banks it; first claim wins). Untagged items
        (singleplayer) are picked up locally, unchanged.
        """
        is_mp = getattr(self, "mp_client", None) is not None
        for visual_item in [sprite for sprite in self.layout_manager.visible_sprites if isinstance(sprite, ItemVisual)]:
            if not self.player.rect.colliderect(visual_item.rect):
                continue
            drop_id = getattr(visual_item, "_drop_id", None)
            if is_mp and drop_id is not None:
                # Pre-check room so the server never awards us an item we can't
                # hold (else it'd be removed for everyone and lost). Gold always fits.
                if not self.player.can_pickup(visual_item.item):
                    visual_item.start_reject_shake()
                    continue
                if drop_id not in self._requested_pickups:
                    self._requested_pickups.add(drop_id)
                    self.mp_client.send_pickup_item(drop_id)
                continue  # the server owns the award; don't pick up locally
            ok = self.player.pickup_item(visual_item.item)
            if ok:
                self.item_spawner.remove_item(visual_item.item)
                visual_item.kill()
            else:
                visual_item.start_reject_shake()

    def check_enemy_deaths(self):
        dead_enemies = [enemy for enemy in self.spawner.enemies if enemy.is_dead]
        if self.rules is not None:
            # A mode hears of each death with the body whose hit killed it (Interaction: last_hit_by).
            for enemy in dead_enemies:
                self.rules.on_kill(enemy, getattr(enemy, "last_hit_by", None))

        # Server-authoritative: capture each death as an enemy_died event (FX/XP
        # ride it to every client, awarded there) + roll loot WITHOUT building
        # local ItemVisuals (the server renders nothing; clients recreate the
        # visual from item_dropped). Then drop the enemy from the sim.
        if self.is_server:
            for enemy in dead_enemies:
                self._server_deaths.append({
                    "id": enemy.id,
                    "x": enemy.rect.centerx,
                    "y": enemy.rect.centery,
                    "monster": getattr(enemy, "monster_name", ""),
                    "exp": getattr(enemy, "exp", 0),
                })
                self._server_roll_and_register_drops(enemy)
                self.spawner.enemies.remove(enemy)
            return

        #print("dead_enemies")
        #print(len(dead_enemies))

        # CS2+: in multiplayer the SERVER owns the enemy sim, so this client's
        # `spawner.enemies` is empty (enemies render as puppets) and this loop is a
        # no-op -- enemy death FX/XP/loot are all server-emitted (enemy_died /
        # item_dropped). This path is the SINGLEPLAYER drop logic, unchanged.
        processed_enemies = []
        for enemy in dead_enemies:
            dropped_items = self.item_spawner.drop_from_enemy(enemy)
            if dropped_items:
                for item in dropped_items:
                    self.layout_manager.add_item_visual(item)
            processed_enemies.append(enemy)
        # Remove processed enemies from the list of enemies managed by the spawner
        #print("processed enemies")
        #print(len(processed_enemies))
        #print("number enemies in spawner")
        #print(len(self.spawner.enemies))
        for enemy in processed_enemies:
            self.spawner.enemies.remove(enemy)
        #print("number enemies in spawner")
        #print(len(self.spawner.enemies))

    def save_enemy_states(self):
        # Save the state of all persistent enemies
        self.persistent_enemy_data[self.current_layout] = [
            {
                'type': enemy.type,
                'position': enemy.rect.topleft,
                'health': enemy.health
            }
            for enemy in self.spawner.enemies if enemy.persistent
        ]


    def check_triggers(self):
        
        current_time = pygame.time.get_ticks()
        if self.last_trigger_time is not None and current_time - self.last_trigger_time < self.trigger_cooldown:
            return  # Still in cooldown period, do not activate triggers

        for trigger in self.layout_manager.trigger_sprites:
            if self.player.rect.colliderect(trigger.rect):
                new_player_position = trigger.new_player_position

                #print("new position")
                #print(new_player_position)
                #print(new_player_position[0])
                #print(new_player_position[1])
                #print(" new version ")
                #print([pos * TILESIZE for pos in new_player_position])


                new_player_position[0] = new_player_position[0]*TILESIZE
                new_player_position[1] = new_player_position[1]*TILESIZE

                #print("old version")
                #print( new_player_position )
                 # Reset InputManager state
                self.input_manager.reset()
                self.last_trigger_time = current_time
                #print(f"trigger path : {trigger.destination_layout}")
                #print(f" new player position : {trigger.new_player_position}")
                
                
           
                
                
                
                self.start_map(input_manager = self.input_manager,
                               selected_player_info_dir = self.selected_player_info_dir,
                               layouts_dir = trigger.destination_layout,
                               backend=self.backend,
                               layout_manager=self.layout_manager,
                               Player = self.player,
                               restart = True,
                               player_position = new_player_position)
                
                ## So , the issue seems to be that i run level.run in main, in level.run, i check triggers, but this stops the game_loop,
                #       although, i does not, i guess as expected, what is does is is keep going but have display_surfce = None.
                
                
                #self.layout_manager.spawner.restore_persistent_enemies(trigger.destination_layout) # Done with callback.
                
                

    def _full_dev_reload(self):
        """Full dev reload: save state, restart process. Settings and all code reload."""
        level_number = LAYOUT_TO_LEVEL.get(self.layouts_dir, self.level_number or 6)
        dev_state = {
            'level_number': level_number,
            'layouts_dir': self.layouts_dir,
            'player_position': list(self.player.rect.topleft),
            'player_info_dir': self.selected_player_info_dir,
            'player_stats': self.player_base_stats,
            'mesh_pack': getattr(self, 'mesh_pack', None),
        }
        with open(DEV_STATE_PATH, 'w') as f:
            json.dump(dev_state, f, indent=2)
        pygame.quit()
        os.execv(sys.executable, [sys.executable] + sys.argv)

    def save_enemy_states(self, current_layout):
        self.persistent_enemy_data[current_layout] = [{'type': enemy.type, 'position': enemy.rect.topleft, 'health': enemy.health} for enemy in self.spawner.enemies if enemy.persistent]




    def create_attack(self):
        self.current_attack = Weapon(self.player, [self.layout_manager.visible_sprites, self.attack_sprites])

    def create_magic(self, style, strength, cost):
        #print("Magic cost")
        #print(cost)
        # Magic creation logic here
        if style == "heal":
            self.magic_player.heal(self.player, strength, cost, [self.layout_manager.visible_sprites])
        elif style == "flame":
            self.magic_player.flame(self.player, cost, [self.layout_manager.visible_sprites, self.attack_sprites],
                                    rehit_ms=magic_data["flame"].get("rehit_ms"),
                                    attack_def=attack_of(magic_data["flame"]))
        if style == 'ice_ball':
            particle = self.magic_player.ice_ball2(self.player, cost, [self.layout_manager.visible_sprites, self.attack_sprites], self.layout_manager.entity_quad_tree,
                                                   rehit_ms=magic_data["ice_ball"].get("rehit_ms"),
                                                   attack_def=attack_of(magic_data["ice_ball"]))
            # Register particle in the dictionary
            self.particle_dict[id(particle)] = particle
       
        
    def redirect_projectile_callback(self, projectile_id, new_direction):
        projectile = self.particle_dict.get(projectile_id)
        if projectile:
            projectile.movement = new_direction * projectile.movement.length()
            projectile.distance_moved = 0
            # Turned around by a parry: it is a new attack and may hit anyone again.
            projectile.hits = {}
            # Add the particle to the enemy_attack_sprites group
            if not projectile.groups().__contains__(self.enemy_attack_sprites):
                self.enemy_attack_sprites.add(projectile)
            owner_team = getattr(getattr(projectile, "owner", None), "team_id", None)
            projectile.source_team = owner_team if owner_team is not None else "enemy"
            projectile.source_kind = "enemy_projectile"
            projectile.attack_type = "magic"
            projectile.owner = None
            
                    
                
     
    def destroy_attack(self):
        if self.current_attack:
            self.current_attack.kill()
        self.current_attack = None

    def _strike_with_attack_sprites(self, group, also_exclude=()):
        """Every attack sprite in `group` hits each body its pixels touch.

        Each sprite is an AttackSprite (attack_sprite.py): it carries its owner, team, kind,
        damage, tags and repeat rule (hits, rehit_ms; see InteractionResolver.strike). A
        sprite never hits its owner or itself; one without an owner (a parried projectile)
        is its own source. A sprite with `stops` set (arrows, stones) stops at the first
        body it lands on.

        Each hit carries its contact (InteractionContext.contact): the shared pixel, or for
        a sprite moving this frame (is_moving, movement) the pixel where it entered the
        body, walked back along its movement (hit_core.entry_point).
        """
        # A copy: stop() kills the sprite, which takes it out of the group.
        for attack_sprite in list(group):
            owner = attack_sprite.owner
            shape = hit_core.shape_of(attack_sprite)
            found = hit_core.find_contacts(
                shape,
                self.attackable_sprites,
                exclude=(owner, attack_sprite) + tuple(also_exclude),
            )
            if not found:
                continue
            movement = getattr(attack_sprite, "movement", None) if getattr(attack_sprite, "is_moving", False) else None
            if movement is not None and (movement[0] or movement[1]):
                # This frame's travel plus the shot's own length: where it can have entered.
                reach = int(math.hypot(movement[0], movement[1])) + max(shape.rect.size)
                contacts = hit_core.EntryPoints(found, movement, reach)
            else:
                contacts = {id(target): point for target, point, _ in found}
            targets = [target for target, _, _ in found]
            fields = dict(
                kind=attack_sprite.interaction_kind,
                source_kind=attack_sprite.source_kind,
                source=owner if owner is not None else attack_sprite,
                owner=owner,
                source_team=attack_sprite.source_team,
                amount=attack_sprite.amount,
                attack_type=attack_sprite.attack_type,
                tags=set(attack_sprite.tags),
                attack_def=attack_sprite.attack_def,
                toward=(tuple(movement) if movement is not None and (movement[0] or movement[1]) else None),
            )
            hits, rehit_ms = attack_sprite.hits, attack_sprite.rehit_ms
            if attack_sprite.stops:
                for target in targets:
                    if self.interaction_resolver.strike([target], hits, rehit_ms, contacts=contacts, **fields):
                        attack_sprite.stop()
                        break
            else:
                self.interaction_resolver.strike(targets, hits, rehit_ms, contacts=contacts, **fields)

    def player_attack_logic(self):
        """The player's weapon swings and spells."""
        dialogue = getattr(self, "dialogue", None)
        if dialogue is not None and dialogue.blocks_gameplay():
            return
        self._strike_with_attack_sprites(self.attack_sprites, also_exclude=(self.player,))

    def enemy_projectile_logic(self):
        """Enemy projectiles, and player projectiles a parry turned around."""
        self._strike_with_attack_sprites(self.enemy_attack_sprites)

    def trigger_death_particles(self, pos, particle_type):
        # Server: the death FX ride the enemy_died event (each client plays them);
        # nothing is rendered here.
        if self.is_server:
            return
        # Particle effect logic here
        self.animation_player.create_particles(particle_type, pos, [self.layout_manager.visible_sprites])

    def add_exp(self, amount):
        # Server: XP rides the enemy_died event (each client awards it, co-op =
        # both full) -- the parked sentinel never accrues it.
        if self.is_server:
            return
        hero_rules.count_kill(self.player)   # every enemy death gives him its experience: a kill
        hero_rules.gain_exp(self.player, amount)
        self.check_level_up()


    # -- what a mode's rules act on (match_rules.py; PLAN_step6_modes.md) -----------------------------------

    def heroes(self):
        """{hero id: body} of the heroes in play: alone, the player; on the server, every connected player's
        hero (the server's own player is a parked stand-in)."""
        if self.is_server:
            return dict(self.server_players)
        return {self.hero_id(): self.player}

    def hero_id(self):
        """The local hero's id: his record's, else "local" (a Fresh match hero has none)."""
        return (getattr(self, "hero", None) or {}).get("id") or "local"

    def land_outline(self):
        """The level's land (polygons, game px), from its world file or level_modes.json; None if neither."""
        edge = getattr(self, "land_edge", None)
        return edge.land if edge is not None else None

    def add_heart(self, centre, health):
        """Stronghold's heart at `centre` (heart.py)."""
        from heart import Heart
        return Heart(self, centre, health)

    def spawn_wave_enemy(self, monster, feet, wave, goal):
        """A wave's enemy with its feet at `feet`, on team "enemy", seen by targeting at once (in the entity
        tree), walking to `goal()` when nothing is in reach (CombatUnit._march), tagged with its wave and left
        out of the level's saved state. None where enemies are not simulated (an online client)."""
        enemy = self.spawner.spawn_enemy({"type": monster, "pos": (feet[0] / TILESIZE, feet[1] / TILESIZE)})
        if enemy is None:
            return None
        enemy.hitbox.midbottom = (int(round(feet[0])), int(round(feet[1])))
        enemy.plant_sprite_on_hitbox()
        enemy.match_wave = wave
        enemy.state_id = None
        enemy.march_goal = goal
        enemy.layout_callback_update_quad_tree(
            HashableRect(enemy.rect, enemy.id, enemy.direction, enemy.sprite_type, enemy.mask, owner=enemy),
            alive=True, remove_existing=False)
        enemy.move_not_called_before = False   # its first move replaces this entry
        return enemy

    def revive_hero(self, body, feet):
        """A mode brings a fallen hero back (Stronghold, at the heart): alive, health and energy full, his
        conditions as he fell, standing at `feet`."""
        hero_rules.revive(body)
        hero_record.restore_afflictions(body, getattr(body, "afflictions_at_death", None) or {})
        body.afflictions_at_death = None
        from land_edge import place_feet
        place_feet(body, feet)
        if body is self.player:
            self.player_dead = False
            self._hero_down_told = False

    def _tell_rules_hero_down(self):
        """The rules hear once each time the hero falls."""
        if self.rules is None:
            return
        if self.player_dead and not self._hero_down_told:
            self._hero_down_told = True
            self.rules.on_hero_down(self.player)
        elif not self.player_dead:
            self._hero_down_told = False

    def toggle_menu(self):
        self.game_paused = not self.game_paused
        self.upgrade_menu_open = not self.upgrade_menu_open

    def _seed_start_equipment(self):
        """The hero's start gear (equipment.start_equipment: its PlayerSelectionDict.json entry's
        "start_equipment", else the simple belt), once per hero (`start_gear_given`, kept in his record): a hero
        brought into this level, naked or not, gets none again."""
        if not getattr(self, "player", None):
            return
        inv = self.player.inventory
        if not getattr(self.player, "start_gear_given", False):
            start = equipment.start_equipment(getattr(self, "mesh_pack", None), self.selected_player_info_dir)
            for item_id in equipment.give_start_equipment(inv, start, self.make_item):
                _game_flow_log.warning("start_equipment: no item %r", item_id)
            self.player.start_gear_given = True
        inv.sync_belt_from_waist()

    def make_item(self, item_id):
        """A new item of this id from the item list (not in the world); None if there is none."""
        cfg = self.item_spawner.item_mapping.get(item_id)
        return None if cfg is None else self.item_spawner.create_item(copy.deepcopy(cfg), [0, 0])

    def toggle_inventory(self):
        self.game_paused = not self.game_paused
        self.inventory_open = not self.inventory_open
        self.player.inventory.visible = self.inventory_open
        if not self.inventory_open:
            self.player.inventory.return_hand_to_backpack()
            self.player.inventory.sync_belt_from_waist()

    def notify_gold_pickup(self, amount):
        if amount <= 0:
            return
        if self.game_settings and getattr(self.game_settings, "gold_pickup_popup", True):
            self._gold_popup_amount = amount
            self._gold_popup_until_ms = pygame.time.get_ticks() + 1300

    def _draw_gold_pickup_popup(self):
        if pygame.time.get_ticks() >= getattr(self, "_gold_popup_until_ms", 0):
            return
        amt = getattr(self, "_gold_popup_amount", 0)
        if amt <= 0:
            return
        font = pygame.font.Font(None, 40)
        text = f"Gold +{amt}"
        surf = font.render(text, True, (255, 215, 0))
        shadow = font.render(text, True, (30, 22, 0))
        w, h = self.backend.get_size()
        x = (w - surf.get_width()) // 2
        y = int(h * 0.70)
        self.backend.blit(shadow, (x + 2, y + 2))
        self.backend.blit(surf, (x, y))

    def toggle_attack_selection(self):
        self.game_paused = not self.game_paused
        self.attack_selection_open = not self.attack_selection_open
        self.player.attack_selection.visible = self.attack_selection_open
        
    
    def toggle_player_config(self):
        self.game_paused = not self.game_paused
        self.player_config_open = not self.player_config_open
        self.player.player_config.visible = self.attack_selection_open # Dont think this is even being used.
        
    def update_player_stats(self): # TODO: bit messy in terms of calling player from level,,, i do interaction issues in level often but 
                                   # really this can be a player method, the only this is that the player config screen recieves level
                                   # so we call it from level as opposed to level.player....
        self.player.stats = dict(self.player.player_config.final_stats)
        temperature.settle(self.player, pygame.time.get_ticks())   # vitality is the thermostat
        
        # Define a method to get the direction vector from an angle
    def get_direction_from_angle(self, angle):
        # Convert angle to radians
        radians = math.radians(angle)
        # Calculate the x and y components of the direction vector
        direction_x = math.cos(radians)
        direction_y = -math.sin(radians)  # Negative sin because y-coordinates are flipped in pygame
        # Return the direction vector
        return pygame.math.Vector2(direction_x, direction_y)
    #@profile
    def fire_projectile(self, enemy_pos, target_pos, projectile_type, groups, owner=None, source_team=None, rehit_ms=None, attack_def=None): ### groups not actually used, we pass level references to the groups explicitely below , regardles,, this could be confusing ISSUE
    
        # Calculate the angle to the target
        angle_to_target = self.calculate_angle(enemy_pos, target_pos)
        # Round the angle to the nearest multiple of 20 degrees
        rounded_angle = self.round_angle(angle_to_target)
        # Determine the direction vector based on the rounded angle
        direction = self.get_direction_from_angle(rounded_angle)
        resolved_owner = owner
        if resolved_owner is None and groups:
            for sprite in groups:
                if hasattr(sprite, "team_id"):
                    resolved_owner = sprite
                    break
        resolved_source_team = source_team
        if resolved_source_team is None:
            resolved_source_team = getattr(resolved_owner, "team_id", "enemy")
        # Invoke the method responsible for creating the projectile, passing in the direction
        self.animation_player.create_particles(animation_type = projectile_type,
                                               pos = enemy_pos,
                                               groups = [self.enemy_attack_sprites, 
                                                         self.layout_manager.visible_sprites],
                                               quadtree=self.layout_manager.entity_quad_tree,
                                               direction=direction*12,# TODO :actually controls speed, i need to unify how i do it in magic and here, two similar params
                                               is_moving = True,
                                               total_distance=1000,
                                               owner=resolved_owner,
                                               source_team=resolved_source_team,
                                               source_kind="enemy_projectile",
                                               attack_type="magic",
                                               # The def says whether it stops at the first body
                                               # (arrows, stones); a shot without one flies through.
                                               stops=attack_def is not None and attack_def.stops,
                                               rehit_ms=rehit_ms,
                                               attack_def=attack_def,
                                               )

    def spawn_meteor(
        self,
        pos,
        *,
        scale=1.0,
        owner=None,
        source_team=None,
        dot_interval_ms=500,
        linger_ms=3000,
        impact_radius=90,
        knockback=252.0,
        knockback_follow_through=0.55,
        shake_scale_threshold=None,
        attack_def=None,
        residual_attack_def=None,
    ):
        """Ground-targeted meteor strike used by MeteorShower special attacks."""
        frames = self.animation_player.frames
        frames_by_phase = {
            "targeting": frames.get("meteor_targeting") or [],
            "descent": frames.get("meteor_descent") or [],
            "impact": frames.get("meteor_impact") or [],
            "residual": frames.get("meteor_residual") or [],
            "residual_v": frames.get("meteor_residual_v") or [],
        }
        if not any(frames_by_phase.values()):
            _combat_log.warning("spawn_meteor skipped: no meteor frames loaded")
            return None
        resolved_team = source_team or getattr(owner, "team_id", "enemy")
        return MeteorStrike(
            pos,
            [self.layout_manager.visible_sprites],
            frames_by_phase=frames_by_phase,
            level=self,
            owner=owner,
            source_team=resolved_team,
            scale=scale,
            dot_interval_ms=dot_interval_ms,
            linger_ms=linger_ms,
            impact_radius=impact_radius,
            knockback=knockback,
            knockback_follow_through=knockback_follow_through,
            shake_scale_threshold=shake_scale_threshold,
            attack_def=attack_def,
            residual_attack_def=residual_attack_def,
        )

    def _draw_smoke_fx(self):
        """Legacy sprite smoke disabled — fluid draws mid-frame via camera group."""
        return

    def draw_fluid_smoke_mid(self):
        """Ground + rise fluid passes (called between sprites and roofs)."""
        fx = getattr(self, "fluid_smoke", None)
        if fx is None or self.is_server:
            return
        fx.draw_ground()
        fx.draw_rise()

    def calculate_angle(self, source, target):
        dx = target[0] - source[0]
        dy = target[1] - source[1]
        return math.degrees(math.atan2(-dy, dx)) % 360  # Calculate angle in degrees

    # Define a method to round the angle to the nearest multiple of 20 degrees
    def round_angle(self, angle):
        return round(angle / 20) * 20  # Round to the nearest multiple of 20 degrees



    # -- Multiplayer (v0): drain the network inbox and reconcile RemotePlayers.
    #    Only ever called when self.mp_client exists (multiplayer bootstrap ran);
    #    runs entirely on the main thread, the only place RemotePlayers are
    #    created/destroyed or have apply_snapshot() called (plan: receive thread
    #    never touches pygame objects). See "Game flow integration" in the plan.
    def _process_multiplayer_inbox(self):
        if not hasattr(self, "remote_players"):
            self.remote_players = {}
        if not hasattr(self, "enemy_puppets"):
            self.enemy_puppets = {}   # host_enemy_id -> EnemyPuppet (joiner only)
        if not hasattr(self, "_mp_role"):
            self._mp_role = None      # None until host_id arrives; "host" | "joiner"
        if not hasattr(self, "_outbound_enemy_hits"):
            self._outbound_enemy_hits = []  # joiner -> host damage events (C2)
        if not hasattr(self, "_shared_items"):
            self._shared_items = {}         # drop_id -> ItemVisual (C2.5c, both sides)
            self._requested_pickups = set() # drop_ids this joiner asked the host for
            self._next_drop_id = 0          # host-side drop_id counter
        my_id = self.mp_client.player_id

        _msgs = self.mp_client.poll()
        for message in _msgs:
            mtype = message.get("type")

            if mtype == MSG_PLAYER_JOINED:
                pid = message["player_id"]
                if pid != my_id and pid not in self.remote_players:
                    self._spawn_remote_player(pid, message["character"],
                                              message["x"], message["y"])
                    _net_log.debug("%s: player_joined %s at (%s,%s)",
                                   my_id, pid, message["x"], message["y"])

            elif mtype == MSG_PLAYER_LEFT:
                pid = message["player_id"]
                remote = self.remote_players.pop(pid, None)
                if remote is not None:
                    remote.kill()  # removes it from every sprite group at once
                    _net_log.debug("%s: player_left %s", my_id, pid)

            elif mtype == MSG_STATE_UPDATE:
                # CS2 (server-authoritative enemies): the SERVER owns the enemy
                # sim, so EVERY client renders the server's enemies as render-only
                # puppets -- there is no host/joiner split for enemies. host_id is
                # still tracked for legacy C2/C2.5 routing (repointed to the server
                # in CS3-CS5) but no longer decides who simulates.
                host_id = message.get("host_id")
                if host_id is not None:
                    new_role = "host" if host_id == my_id else "joiner"
                    if new_role != self._mp_role:
                        _net_log.info("%s: role=%s (host_id=%s)", my_id, new_role, host_id)
                    self._mp_role = new_role
                # Drop any enemies this client spawned locally during level load
                # (before mp_client was set) -- the spawner is now suppressed for
                # ALL multiplayer clients and the server's enemies arrive as puppets.
                if not getattr(self, "_mp_local_enemies_cleared", False):
                    self._clear_local_enemies()
                    self._mp_local_enemies_cleared = True
                self._reconcile_enemy_puppets(message.get("enemies") or [])

                for pid, snap in message["players"].items():
                    if pid == my_id:
                        continue  # the server echoes our own entry; never apply it locally
                    remote = self.remote_players.get(pid)
                    if remote is None:
                        # Lazily spawn on first state_update too. This is load-
                        # bearing, not just defensive: a client that joins AFTER
                        # another player never receives a player_joined for that
                        # pre-existing player (the server only broadcasts joins
                        # to sockets present at join time), so state_update is
                        # the only way late joiners learn about them.
                        remote = self._spawn_remote_player(pid, snap["character"],
                                                           snap["x"], snap["y"])
                        _net_log.debug("%s: lazy-spawned %s from state_update", my_id, pid)
                    remote.apply_snapshot(snap["x"], snap["y"],
                                          snap["direction_x"], snap["direction_y"],
                                          snap["status"])
                    # Diagnostic (enable the "network" channel in debug_logging.json):
                    # log where I am vs where I render the remote, ~once/sec. This
                    # client's `gap` should be the exact negative of the other
                    # client's; any mismatch is a cross-screen position bug.
                    # Gated on the channel being enabled so it's a no-op (and
                    # touches no extra attributes) when the channel is off.
                    if _net_log.isEnabledFor(logging.DEBUG) and self._frame_number % 60 == 0:
                        me_c = self.player.rect.center
                        rp_c = remote.rect.center
                        _net_log.debug("%s: self=%s sees %s=%s gap=(%s,%s)",
                                       my_id, me_c, pid, rp_c,
                                       rp_c[0] - me_c[0], rp_c[1] - me_c[1])

            elif mtype == MSG_HIT_PLAYER:
                # CS4: a server-owned enemy hit a player. Apply to MY real player
                # only (each client filters by target_player_id); the resolver and the
                # local player handle i-frames + death.
                if message.get("target_player_id") == my_id:
                    self._apply_relayed_player_hit(message.get("amount"),
                                                   message.get("attack_type"))

            elif mtype == MSG_ENEMY_DIED:
                # CS5a: a server-owned enemy died -> EVERY client plays the death
                # FX/sound, removes the puppet, and gains the (full, co-op) XP.
                self._handle_enemy_died(message)

            elif mtype == MSG_ITEM_DROPPED:
                # CS5b: the server dropped a shared item -> EVERY client shows it.
                self._handle_item_dropped(message)

            elif mtype == MSG_ITEM_REMOVED:
                # CS5b: a shared item left the world (server-arbitrated pickup) ->
                # everyone clears the visual; only the awarded player (`to`) banks it.
                self._handle_item_removed(message.get("drop_id"), message.get("to"))

            elif mtype == MSG_JOIN_REJECTED:
                # The match server refused this player's ticket; Main2 leaves the level.
                self.mp_end_reason = "Could not join the match: " + str(message.get("reason", ""))

        # The match server has gone (match over, or the network dropped). Main2 sees
        # mp_end_reason after run() and takes the player back to the menus.
        if self.mp_client.disconnected and not _msgs and getattr(self, "mp_end_reason", None) is None:
            self.mp_end_reason = "The match has ended."

    def _spawn_remote_player(self, player_id, character, x, y):
        remote = RemotePlayer(
            player_id=player_id,
            character_assets=character,
            center=(x, y),
            groups=[self.layout_manager.visible_sprites],
            obstacle_sprites=self.layout_manager,
            initial_stats=self.player_base_stats,
            level=self,
            input_manager=self.input_manager,
            QuadTree=self.layout_manager.obstacle_quad_tree,
            entity_quad_tree=self.layout_manager.entity_quad_tree,
        )
        self.remote_players[player_id] = remote
        return remote

    # -- Server-authoritative co-op: networked players as in-world targets ----
    #    The HEADLESS SERVER runs this real Level4; each connected client is a
    #    server-mode RemotePlayer in visible_sprites + the entity quad tree, so
    #    the real enemy sim aggros + damages it. Health/death stay client-owned;
    #    the server only records hits to relay (drain_player_hits). These methods
    #    are only ever called when is_server (the GameServer drives them).

    def add_server_player(self, player_id, character, x, y, health=None):
        """Add a networked player to the server's world as a server-mode
        RemotePlayer. Returns the existing one if already present."""
        existing = self.server_players.get(player_id)
        if existing is not None:
            return existing
        remote = RemotePlayer(
            player_id=player_id,
            character_assets=character,
            center=(int(x), int(y)),
            groups=[self.layout_manager.visible_sprites],
            obstacle_sprites=self.layout_manager,
            initial_stats=self.player_base_stats,
            level=self,
            input_manager=self.input_manager,
            QuadTree=self.layout_manager.obstacle_quad_tree,
            entity_quad_tree=self.layout_manager.entity_quad_tree,
            server_mode=True,
        )
        if health is not None:
            remote.health = health
        self.server_players[player_id] = remote
        return remote

    def remove_server_player(self, player_id):
        """Drop a departed player: kill the sprite (removes it from every group)
        and clear its entity-tree entry so enemies disengage."""
        remote = self.server_players.pop(player_id, None)
        if remote is None:
            return
        try:
            self.layout_manager.entity_quad_tree.remove(remote.id)
        except Exception:
            pass
        remote.kill()

    def set_server_player_state(self, player_id, x, y, health=None):
        """Apply a client's latest report to its server-side RemotePlayer (its
        position drives enemy aggro; health gates it -- dead -> ignored)."""
        remote = self.server_players.get(player_id)
        if remote is not None:
            remote.set_network_state(x, y, health)
        return remote

    def drain_player_hits(self):
        """Collect + clear the enemy->player hits the sim recorded on every
        server player this tick, as MSG_HIT_PLAYER broadcast events. The victim's
        client applies each to its REAL player (its own i-frames/death)."""
        events = []
        for player_id, remote in self.server_players.items():
            for amount, attack_type in remote.drain_incoming_hits():
                events.append({
                    "type": MSG_HIT_PLAYER,
                    "target_player_id": player_id,
                    "amount": amount,
                    "attack_type": attack_type,
                })
        return events

    def _spawn_area_reference(self):
        """Proximity reference for handle_spawn_areas. Singleplayer: the local
        player (byte-identical). Server: a networked player (co-op players are
        usually together; per-area nearest is a later refinement) so spawn areas
        fire where the players actually are, not at the parked sentinel."""
        if self.is_server and self.server_players:
            return next(iter(self.server_players.values()))
        return self.player

    def sync_players(self, players):
        """Reconcile the server's networked players to `players` (an iterable of
        {player_id, character, x, y[, health]}): add joiners, apply each one's
        latest report, drop the departed. The GameServer calls this each tick
        before run()."""
        seen = set()
        for p in players:
            pid = p["player_id"]
            seen.add(pid)
            if pid in self.server_players:
                self.set_server_player_state(pid, p["x"], p["y"], p.get("health"))
            else:
                self.add_server_player(pid, p.get("character", ""), p["x"], p["y"],
                                       health=p.get("health"))
        for pid in list(self.server_players):
            if pid not in seen:
                self.remove_server_player(pid)

    def gather_enemy_relay(self):
        """Server: snapshot each live enemy's render state for the wire. SAME
        shape the clients' _reconcile_enemy_puppets already consumes:
        {id, type, x, y, status, dir, health}."""
        out = []
        for e in self.layout_manager.spawner.enemies:
            if getattr(e, "health", 0) <= 0 or not e.alive():
                continue
            monster_name = getattr(e, "monster_name", None)
            if monster_name is None:
                continue
            out.append({
                "id": e.id,
                "type": monster_name,
                "x": e.rect.centerx,
                "y": e.rect.centery,
                "status": getattr(e, "status", "idle"),
                "dir": e.get_direction_as_string() if hasattr(e, "get_direction_as_string") else "right",
                "health": getattr(e, "health", 0),
            })
        return out

    def apply_enemy_hit(self, enemy_id, amount, attack_type):
        """Server: apply a client's relayed attack to the authoritative enemy.

        The client resolved the amount from ITS player's stats (the server has no
        player combat stats) and relayed the number; we route it through the REAL
        InteractionResolver so the enemy's i-frames + retaliation behave exactly
        as in singleplayer. Health/death then ride the enemy broadcast back to
        every client. Returns True if an enemy was hit."""
        if enemy_id is None or amount is None:
            return False
        enemy = next((e for e in self.layout_manager.spawner.enemies if e.id == enemy_id), None)
        if enemy is None:
            return False  # already dead/despawned
        ctx = InteractionContext(
            kind="damage",
            source_kind="player_attack",
            source=None,            # the client's stats are already baked into amount
            source_team="player",
            target=enemy,
            amount=amount,
            attack_type=attack_type,
        )
        self.interaction_resolver.apply(ctx)
        return True

    def _server_roll_and_register_drops(self, enemy):
        """Server: roll an enemy's loot (item_ids + gold) WITHOUT building
        display-coupled Item objects -- only item_id + position (+ exact gold
        amount) are needed for the item_dropped event; each client recreates the
        visual. Each drop gets a stable drop_id + is registered for pickup
        arbitration. Mirrors ItemSpawner.drop_from_enemy's roll."""
        drop_info = getattr(enemy, "item_drop_info", None)
        if not drop_info:
            return
        x, y = enemy.rect.bottomright
        rolled = [{"item_id": item_id, "x": x, "y": y}
                  for item_id, _qty in resolve_loot_table(drop_info)]
        gold = resolve_gold_drop(drop_info, random)
        if gold and gold > 0:
            rolled.append({"item_id": "gold_coin", "x": x, "y": y, "gold": int(gold)})
        for drop in rolled:
            self._server_next_drop_id += 1
            drop_id = self._server_next_drop_id
            self._server_dropped_items[drop_id] = drop
            event = {"type": MSG_ITEM_DROPPED, "drop_id": drop_id,
                     "item_id": drop["item_id"], "x": drop["x"], "y": drop["y"]}
            if "gold" in drop:
                event["gold"] = drop["gold"]  # keep the rolled gold amount exact
            self._server_item_drops.append(event)

    def drain_deaths(self):
        """Server: collect + clear the enemies that died this tick as enemy_died
        broadcast events (each client plays the FX/sound, removes the puppet, and
        awards the full co-op XP via the existing _handle_enemy_died)."""
        events = [
            {"type": MSG_ENEMY_DIED, "id": d["id"], "x": d["x"], "y": d["y"],
             "monster": d["monster"], "exp": d["exp"]}
            for d in self._server_deaths
        ]
        self._server_deaths = []
        return events

    def drain_item_drops(self):
        """Server: collect + clear this tick's item_dropped events (server -> all)."""
        events = self._server_item_drops
        self._server_item_drops = []
        return events

    def arbitrate_pickup(self, drop_id, player_id):
        """Server: the first client to claim a shared drop wins. Remove it from
        the registry and return an item_removed event awarding it to the
        requester; None if it's already gone (a losing double-claim banks
        nothing)."""
        if drop_id not in self._server_dropped_items:
            return None
        del self._server_dropped_items[drop_id]
        return {"type": MSG_ITEM_REMOVED, "drop_id": drop_id, "to": player_id}

    # -- Co-op shared enemies (Stage C, C1): host relays its enemy sim; joiner
    #    renders the relayed enemies as render-only puppets (see EnemyPuppet). --

    def _reconcile_enemy_puppets(self, enemies):
        """Joiner: create/update/remove `EnemyPuppet`s to match the host's list.

        `enemies` is the host's relayed render state. New ids spawn a puppet;
        known ids get apply_snapshot; ids no longer present (dead/despawned on
        the host) are killed. Main thread only.
        """
        seen = set()
        for e in enemies:
            eid = e.get("id")
            if eid is None:
                continue
            seen.add(eid)
            puppet = self.enemy_puppets.get(eid)
            if puppet is None:
                puppet = self._spawn_enemy_puppet(eid, e.get("type"), e.get("x"), e.get("y"))
                if puppet is None:
                    continue
            puppet.apply_snapshot(e.get("x"), e.get("y"), e.get("status", "idle"),
                                  e.get("dir", "right"), e.get("health"))
        for eid in list(self.enemy_puppets):
            if eid not in seen:
                self.enemy_puppets.pop(eid).kill()  # removes from every sprite group

    def _spawn_enemy_puppet(self, enemy_id, monster_name, x, y):
        if not monster_name or x is None or y is None:
            return None
        try:
            puppet = EnemyPuppet(
                enemy_id=enemy_id,
                monster_name=monster_name,
                center=(x, y),
                # C2: also in attackable_sprites so the joiner's existing
                # player_attack_logic spritecollide detects hits on it.
                groups=[self.layout_manager.visible_sprites, self.attackable_sprites],
                obstacle_sprites=self.layout_manager.obstacle_sprites,
                level=self,
            )
        except Exception:  # unknown type / missing assets on this client
            _net_log.warning("could not build enemy puppet type=%r", monster_name, exc_info=True)
            return None
        self.enemy_puppets[enemy_id] = puppet
        _net_log.debug("spawned enemy puppet id=%s type=%s at (%s,%s)", enemy_id, monster_name, x, y)
        return puppet

    def _clear_local_enemies(self):
        """CS2: drop locally-spawned enemies (kill() removes them from
        visible_sprites/attackable_sprites; the list is plain so clear it too).
        In multiplayer the SERVER owns the enemy sim and every client renders its
        enemies as puppets, so no client keeps local enemies. Sets a flag so the
        Main2 connect-time call and the inbox fallback don't double-clear."""
        for enemy in list(self.spawner.enemies):
            enemy.kill()
        self.spawner.enemies.clear()
        self._mp_local_enemies_cleared = True
        _net_log.debug("cleared local enemies; rendering the server's instead")

    def _queue_enemy_hit(self, enemy_id, amount, attack_type):
        """Joiner: queue a damage event for an enemy puppet our attack hit (C2).
        Flushed to the host by the send hook each frame."""
        if not hasattr(self, "_outbound_enemy_hits"):
            self._outbound_enemy_hits = []
        self._outbound_enemy_hits.append({
            "enemy_id": enemy_id, "amount": amount, "attack_type": attack_type,
        })
        _net_log.debug("[joiner] hit puppet enemy=%s amt=%s type=%s", enemy_id, amount, attack_type)

    # (CS5: _mp_is_host/_mp_is_joiner were removed -- the server is authoritative,
    #  so no client behaviour depends on a host/joiner role anymore. `_mp_role`
    #  (derived from the broadcast host_id) is kept only as informational
    #  bookkeeping -- a hook for a future lobby/host-migration display.)

    # -- C2.5c: shared loot (host-authoritative items) --

    def _handle_item_dropped(self, message):
        """CS5b: show a shared item the SERVER dropped, tagged with its drop_id.
        For gold the server relays the rolled `gold` amount, so we override the
        base config's effect to keep the amount exact on every client."""
        cfg = self.item_spawner.item_mapping.get(message.get("item_id"))
        if cfg is None:
            return
        cfg = copy.deepcopy(cfg)  # don't mutate the shared item_mapping
        gold = message.get("gold")
        if gold is not None:
            cfg["effect"] = {"gold": int(gold)}
        item = self.item_spawner.create_item(cfg, [message.get("x"), message.get("y")])
        visual = self.layout_manager.add_item_visual(item)
        visual._drop_id = message.get("drop_id")
        self._shared_items[message.get("drop_id")] = visual

    def _handle_item_removed(self, drop_id, to=None):
        """All: a shared item left the world. Only the AWARDED player (`to`) adds
        it to their inventory -- this prevents a double-grant when the host and a
        joiner reach the same item. Everyone clears the visual."""
        self._requested_pickups.discard(drop_id)
        visual = self._shared_items.pop(drop_id, None)
        if visual is None:
            return
        if to is not None and to == self.mp_client.player_id:
            self.player.pickup_item(visual.item)
        self.item_spawner.remove_item(visual.item)
        visual.kill()

    # (CS5b: _apply_relayed_pickup was removed -- the SERVER arbitrates shared-loot
    #  pickups now (Level4.arbitrate_pickup, run server-side), not a host client.)

    def _handle_enemy_died(self, message):
        """Joiner (C2.5b): a host enemy died -> play its death particles + sound,
        award the SAME XP to our player (co-op = both get full), and remove the
        puppet with FX (instead of the silent C1 reconcile-kill)."""
        x, y = message.get("x"), message.get("y")
        if x is not None and y is not None:
            self.trigger_death_particles((x, y), message.get("monster", ""))
        puppet = self.enemy_puppets.pop(message.get("id"), None)
        if puppet is not None:
            try:
                puppet.death_sound.play()
            except Exception:
                pass
            puppet.kill()
        self.add_exp(message.get("exp", 0))

    # (CS2/CS3: the host-side _gather_enemy_relay + _apply_relayed_enemy_hit were
    #  removed -- the SERVER now owns the enemy sim. It runs THIS Level4 headless
    #  and gathers enemy render-state + applies relayed player->enemy hits via the
    #  server-mode methods on this class (gather_enemy_relay / apply_enemy_hit).)

    def _apply_relayed_player_hit(self, amount, attack_type):
        """CS4: a server-owned enemy hit MY player. The server already priced it
        and applied the team rule, so it enters the resolver after that rule
        (`land`): the local player's invulnerability, hurt reaction and death
        behave exactly as in singleplayer."""
        if amount is None:
            return
        self.interaction_resolver.land(InteractionContext(
            kind="damage",
            source_kind="relay",
            target=self.player,
            amount=amount,
            attack_type=attack_type,
        ))

    def _draw_minimap(self):
        if self.minimap is None:
            return
        faction_id = None
        session = getattr(self, "rts_session", None)
        faction = getattr(session, "faction", None) if session is not None else None
        if faction is not None:
            faction_id = faction.id
        settings = self.game_settings
        color_mode = "factions" if settings is None else settings.minimap_color_mode
        corner = "bottom_right" if settings is None else settings.minimap_corner
        # Friendly is a team, not a faction: today that is every faction's chief. Filtered
        # by team rather than kind, so a unit made friendly later counts with no change here.
        registry = getattr(self.layout_manager, "rts_registry", None)
        friendly_units = []
        if registry is not None:
            units = list(registry.chiefs.values())
            for workers in registry.workers_by_faction.values():
                units.extend(workers)
            friendly_units = [
                u for u in units
                if getattr(u, "team_id", None) == "friendly" and u.alive() and not getattr(u, "is_dead", False)
            ]
        # Co-op clients keep spawner.enemies empty; their enemies are the server's puppets.
        enemies = list(self.spawner.enemies) + list(getattr(self, "enemy_puppets", {}).values())
        enemies = [e for e in enemies if e.alive() and not getattr(e, "is_dead", False)]
        self.minimap.draw(
            self.layout_manager.visible_sprites,
            self.player.rect.center,
            faction_id,
            getattr(self.layout_manager, "environment_interactables", ()),
            friendly_units,
            enemies,
            color_mode,
            corner,
        )

    #@profile
    def run(self,dt):

        dt_real = dt   # dno what the dt divided by fps is .... some wierd desperate attempt to make something work..
        dt = dt / FPS
        dt = dt_real
        self.wind_timer += dt
        # Server-authoritative: the headless server runs this exact loop but
        # RENDERS NOTHING -- every draw-only call below is guarded by
        # `not self.is_server`. The guards preserve the original interleaved
        # sim/draw order (in the daytime branch custom_draw deliberately draws
        # BEFORE update_parallel advances positions, so a clean simulate()/render()
        # split would change the client's render-by-one-frame behavior). For the
        # client (is_server=False) every guard is `if not False` -> byte-identical.
        if not self.is_server:
            self.backend.fill((0, 0, 0))
        #print(FPS)
        #print(self.player.rect.center)
         
        self.check_triggers() # i guess i need to pass persist data ?
        if self.input_manager.is_key_just_pressed(pygame.K_F5):
            self._full_dev_reload()
        # Multiplayer (additive, inert unless PRCH_MULTIPLAYER_ENABLED=1): drain
        # the network inbox up front so RemotePlayers have this tick's latest
        # snapshot before update_parallel ticks them.
        if getattr(self, "mp_client", None) is not None:
            self._process_multiplayer_inbox()
        if self.benchmark_runtime.enabled:
            if self.input_manager.is_key_just_pressed(pygame.K_F6):
                self._toggle_pushback_floor()
            if self.input_manager.is_key_just_pressed(pygame.K_F7):
                self._toggle_pushback_cap()
            if self.input_manager.is_key_just_pressed(pygame.K_F8):
                self._toggle_benchmark_backend()
        #print(self.player.rect.center)
        #print(self.layout_manager.player.rect.center)
        self.layout_manager.spawner.on_layout_update()
        if hasattr(self, "rts_world_sim"):
            self.rts_world_sim.tick(dt_real, self.rts_world_adapter)
        if hasattr(self, "rts_session"):
            self.rts_session.update(dt_real)
        if getattr(self, "_rts_validation_driver", None) is not None:
            if self._rts_validation_driver.tick(self, dt_real):
                runtime = TEST_SUITE_RUNTIME if TEST_SUITE_RUNTIME.enabled else RTS_VALIDATION_RUNTIME
                runtime.write_results()
                runtime.request_shutdown(0 if runtime.all_passed else 1)
                pygame.event.post(pygame.event.Event(pygame.QUIT))
        camera_focus = (
            self.rts_session.camera_focus()
            if getattr(self, "rts_session", None) is not None and self.rts_session.is_active()
            else self.player
        )
        if CAMERA_ENEMY:
            enemies = list(getattr(self.layout_manager.spawner, "enemies", []) or [])
            if enemies:
                camera_focus = enemies[0]
        #print(f"\n\n after layout update {self.player.rect.x}\n\n")
        #self.layout_manager.visible_sprites.custom_draw(self.player,dt, self.weather.weather_intensity, self.weather.light_level)
       #print(f"\n\n after after custom draw {self.player.rect.x}\n\n")
        
        

        if self.game_paused:
            if self.upgrade_menu_open:
                self.upgrade.display()
            elif self.inventory_open:
                self.player.inventory.display(self.backend)
                self.player.inventory.input()
                for sprite in self.layout_manager.visible_sprites:
                    if isinstance(sprite, ItemVisual):
                        sprite.update(dt)
            elif self.attack_selection_open:
                self.player.attack_selection.display(self.backend)
                self.player.attack_selection.input()
                self.player.update_derived_attributes()
            elif self.player_config_open:
                self.player.player_config.draw(self.backend)
                self.player.player_config.handle_events(self)
                #self.player.stats = self.player.player_config.final_stats
                
        else:
            self._tick_dialogue(dt_real)
            fog_level_regions.tick(getattr(self, "fog_regions", ()), pygame.time.get_ticks())

            if self.layout_manager.daytime_layout:
                if self.game_settings:
                    self.weather.time_speed_multiplier = self.game_settings.environment_speed
                self.weather.update(dt)
                if DEBUG_PIN_WIND:
                    self.weather.wind_direction = DEBUG_PIN_WIND_DIRECTION
                    self.weather.wind_intensity = DEBUG_PIN_WIND_INTENSITY
                fluid = getattr(self, "fluid_smoke", None)
                if fluid is not None:
                    offset = self.layout_manager.visible_sprites.offset
                    size = self.backend.get_size()
                    fluid.step(dt, self.weather, (offset.x, offset.y), size)
                if not self.is_server:
                    shadow = (self.layout_manager.lighting.sun_shadow(self.weather.current_time)
                              if self.layout_manager.lighting else None)
                    self.layout_manager.visible_sprites.custom_draw(
                        self.player,
                        dt,
                        self.weather.weather_intensity,
                        self.weather.light_level,
                        camera_focus=camera_focus,
                        shadow=shadow,
                        mid_fx_draw=self.draw_fluid_smoke_mid,
                    )
                    self.weather_overlay.set_weather(self.weather.weather_type,
                                                     self.weather.weather_intensity,
                                                     self.weather.wind_direction)
                    if self.weather.weather_type != 'clear':
                        self.weather_overlay.update(dt)
                        self.weather_overlay.draw()

                wind_force = self.weather.calculate_wind_force()

                # GPU day/night lighting (Phase L): ambient darkness floor by time-of-day
                # + additive radial pools for the player, torches, and registered lights,
                # composited as a multiply light-map. Runs after the world + rain overlay
                # and before the HUD, so the world is lit but the UI stays full-bright.
                lighting = self.layout_manager.lighting
                if lighting is not None and not self.is_server:
                    W, H = self.backend.get_size()
                    offset = self.layout_manager.visible_sprites.offset
                    torches = [s for s in self.layout_manager.visible_sprites.sprites()
                               if isinstance(s, Torch)]
                    lighting.render(self.backend, self.weather.current_time,
                                    (offset.x, offset.y), (W, H),
                                    torches=torches, player_center=(W // 2, H // 2),
                                    inside=self.layout_manager.visible_sprites.building_inside())

               
                
               
                    
        
                self.layout_manager.visible_sprites.update_parallel( obstruction_quad_tree = self.layout_manager.obstacle_quad_tree,
                                                                     entity_quad_tree = self.layout_manager.entity_quad_tree,
                                                                     dt=dt,
                                                                     weather = self.weather, 
                                                                     wind_force=wind_force )
                    
                
                #print("new quad tree item mappings:")
                #print(self.layout_manager.entity_quad_tree.manager.item_mapping)
            else:
                #print("new quad tree item mappings:")
                #print(self.layout_manager.entity_quad_tree.manager.item_mapping)
                self.layout_manager.visible_sprites.update_parallel( obstruction_quad_tree = self.layout_manager.obstacle_quad_tree,
                                                                     entity_quad_tree = self.layout_manager.entity_quad_tree,
                                                                     dt=dt,
                                                                     weather = self.weather,
                                                                     wind_force = None )
                
                # Non-daytime layouts normally pass 0 wind (no grass sway). Grass benchmarks need a fixed strong sway so
                # legacy_tile vs shared_patch are meaningful (see BENCHMARK_GRASS_SWAY_INTENSITY / PRCH_BENCHMARK_GRASS_SWAY_INTENSITY).
                _grass_sway = (
                    self.benchmark_runtime.grass_sway_intensity
                    if (
                        self.benchmark_runtime.enabled
                        and self.benchmark_runtime.grass_benchmark_enabled
                    )
                    else 0
                )
                if not self.is_server:
                    if DEBUG_PIN_WIND:
                        self.weather.wind_direction = DEBUG_PIN_WIND_DIRECTION
                        self.weather.wind_intensity = DEBUG_PIN_WIND_INTENSITY
                    fluid = getattr(self, "fluid_smoke", None)
                    if fluid is not None:
                        offset = self.layout_manager.visible_sprites.offset
                        fluid.step(dt, self.weather, (offset.x, offset.y), self.backend.get_size())
                    self.layout_manager.visible_sprites.custom_draw(
                        self.player, dt, _grass_sway, 0.5, camera_focus=camera_focus,
                        mid_fx_draw=self.draw_fluid_smoke_mid,
                    )
            #self.layout_manager.update_weather(self.weather)
            
            # CS-fix: in multiplayer the SERVER owns enemy spawning (it runs the
            # map's spawn areas), so the client does NOT -- this also stops the
            # per-client (unsynced) neutral spawns. Singleplayer is unchanged.
            # A mode's rules turn them off too (match_rules.MatchRules.spawn_areas).
            if (getattr(self, "mp_client", None) is None and not TEST_SUITE_RUNTIME.enabled
                    and (self.rules is None or self.rules.spawn_areas)):
                self.layout_manager.spawner.handle_spawn_areas(self._spawn_area_reference(), dt_real)
            if self.rules is not None:
                self.rules.tick(self, dt_real)
            # Check for and update enemy sprites specifically
            if not self.is_server:
                fog_level_regions.draw(getattr(self, "fog_regions", ()), self.backend)
                self.ui.display(self.player)
                self._draw_benchmark_overlay()
                self._draw_rts_validation_overlay()

            self._frame_number += 1
            entity_id_map = {
                s.id: s
                for s in self.layout_manager.visible_sprites.sprites()
                if hasattr(s, "id")
            }
            # A render client applies records when a later chunk sends them. Everyone else ends buffs here.
            if getattr(self, "mp_client", None) is None:
                now_ms = pygame.time.get_ticks()
                self.condition_clock.tick(now_ms, entity_id_map)
                temperature.tick(self, now_ms)
                venom.tick(self, now_ms)
            for sprite in self.layout_manager.visible_sprites.sprites():
                if not sprite.alive():
                    continue  # died earlier this frame (a hit lands and kills at once)
                # debug
                # if hasattr(sprite, 'frozen'):
                #     if hasattr(sprite, 'frozen_image'):
                #         pygame.display.get_surface().blit(sprite.frozen_image, (100, 100))


                if hasattr(sprite, 'enemy_update'):
                    sprite.enemy_update(
                        None,
                        self.layout_manager.entity_quad_tree,
                        frame_number=self._frame_number,
                        entity_id_map=entity_id_map,
                    )
                elif isinstance( sprite, Trap):
                    enemies_in_range = self.check_trap_triggers(sprite)
                    # Prolly pass  enemies to activate to freeze them n that.
                    if len(enemies_in_range) > 0:
                        sprite.activate()
                
                # Check for effect collisions (separate from physics collisions)
                if isinstance(sprite, Entity):
                    sprite.check_effects(
                        self.layout_manager.effect_quad_trees,
                        self.layout_manager.effect_cell_grid,
                    )
                    sprite.apply_environmental_damage(dt, self.interaction_resolver)
                       
             
            spawned_items = self.item_spawner.update()

            #print(f"In level game loop, spawned items from item spawner update : {spawned_items}")

            for item in spawned_items:
                #print(f"\n\nATTEMPTING TO SPAWN FISH \n\n item:{item}\n id:{item.item_id}\n pos:{item.pos}")
                self.layout_manager.add_item_visual(item)            
            
            self.check_enemy_deaths()
            self.handle_item_collection()
            self._update_loot_container_proximity()
            #self.layout_manager.visible_sprites.enemy_update(self.player)  
           #print(f"\n\n after PRE ATTACK {self.player.rect.x}\n\n")
            self.player_attack_logic()
            self.enemy_projectile_logic()

        if self.benchmark_runtime.enabled and self.benchmark_runtime.metrics_enabled:
            if self.benchmark_runtime.case_phase == "warmup" and self.benchmark_runtime.warmup_elapsed():
                self.benchmark_runtime.begin_run(self.benchmark_runtime.run_label)
                print(
                    f"[BENCH] Measurement started label={self.benchmark_runtime.run_label} "
                    f"seconds={self.benchmark_runtime.auto_run_seconds} "
                    f"grid_cell_size={self.benchmark_runtime.grid_cell_size}",
                    flush=True,
                )

            if self.benchmark_runtime.case_phase == "measure":
                self.benchmark_runtime.metrics.record_frame(dt_real)
                self.benchmark_runtime.maybe_log_metrics()
                if self.benchmark_runtime.should_auto_stop() and not self._benchmark_summary_written:
                    row = self.benchmark_runtime.write_summary_row()
                    self.benchmark_runtime.case_phase = "complete"
                    print(
                        f"[BENCH] Case complete label={row['run_label']} "
                        f"avg_fps={row['avg_fps']:.2f} p95_ms={row['p95_frame_ms']:.2f} "
                        f"queries={int(row['broadphase_queries'])} candidates={int(row['candidate_collisions'])}",
                        flush=True,
                    )
                    if self.benchmark_runtime.matrix_enabled:
                        self._start_next_benchmark_case()
                    else:
                        self._benchmark_summary_written = True
                        pygame.event.post(pygame.event.Event(pygame.QUIT))

        self.save_enemy_states(self.current_layout)  # mkght be a big inefficiency
        if not self.is_server:
            # The HUD stays under nothing: not drawn while an overlay pauses the level.
            if not self.game_paused and self.rules is not None:
                # A mode: its own timer, and its line under it (mode_hud.py).
                view = self.rules.view()
                self.layout_manager.display_time(self.backend, seconds=view["timer_s"])
                if getattr(self, "_mode_hud", None) is None:
                    from mode_hud import ModeHud
                    self._mode_hud = ModeHud()
                self._mode_hud.draw(self.backend, view, self.hero_id())
            elif not self.game_paused:
                self.layout_manager.display_time(self.backend)
            self._draw_gold_pickup_popup()
            rts_active = (
                getattr(self, "rts_session", None) is not None
                and self.rts_session.is_active()
            )
            if not self.game_paused:
                draw_belt_hud(self.backend, self.player, self.player.inventory)
                if getattr(self.player, "_charge_runtime", None) is not None:
                    draw_charge_bar(
                        self.backend,
                        self.player,
                        self.player.action_controller.get_charge_ratio(self.player),
                    )
                if rts_active:
                    self.rts_session.draw()
                else:
                    self._draw_interact_prompt()
            self._draw_minimap()
            self._draw_dialogue()
        self.player_dead = getattr(self.player, "is_dead", False)
        self._tell_rules_hero_down()

        # Multiplayer (additive, inert unless PRCH_MULTIPLAYER_ENABLED=1 -- see
        # Code/multiplayer_runtime.py): report this frame's local player state to
        # the server now that update_parallel/custom_draw have run, so position
        # and direction/attacking reflect this frame. v0 is a position relay --
        # we send hitbox.center (world-position authority) so remotes plant
        # from the same origin we simulate, not a per-frame planted rect.
        if getattr(self, "mp_client", None) is not None:
            # CS2: the SERVER owns the enemy sim now, so clients no longer relay
            # enemy state -- every client just reports its own player and renders
            # the server's enemies as puppets.
            # CS4: also relay health so the server's enemy aggro drops a downed player.
            self.mp_client.send_state(
                self.player.hitbox.centerx,
                self.player.hitbox.centery,
                self.player.direction.x,
                self.player.direction.y,
                self.player.attacking,
                health=getattr(self.player, "health", None),
            )
            # C2: flush this frame's enemy-damage events (joiner: our attacks on
            # the shared enemies). The server forwards them to the host.
            outbound_hits = getattr(self, "_outbound_enemy_hits", None)
            if outbound_hits:
                _net_log.debug("[joiner] sending %d enemy hits to host", len(outbound_hits))
                for hit in outbound_hits:
                    self.mp_client.send_hit_enemy(hit["enemy_id"], hit["amount"], hit["attack_type"])
                outbound_hits.clear()

        # Grass  !

        ## Apply current wind force every certain time

        # if self.wind_timer >= self.wind_interval:
        #     wind_force = self.weather.calculate_wind_force()
        #     for row_index, row in enumerate(self.layout_manager.grass_tile_grid):
        #         for col_index, val in enumerate(row):
        #             if val:
        #                 tile_position = (col_index, row_index)
        #                 self.layout_manager.grass_manager.apply_force(tile_position, wind_force[0], wind_force[1])
        #     self.wind_timer = 0  # Reset the timer after applying force

        # # Finally, render the grass tiles
        # for row_index, row in enumerate(self.layout_manager.grass_tile_grid):
        #     for col_index, val in enumerate(row):
        #         if val:
        #             self.layout_manager.grass_manager.update_render(self.display_surface, dt)
    
 
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

class YSortCameraGroup(pygame.sprite.Group):
    def __init__(self, ground_sprites, grass_manager,overhead_areas):
        super().__init__()
        self.display_surface = pygame.display.get_surface()
        self.window_width, self.window_height = self.display_surface.get_size()
        self.half_width = self.display_surface.get_size()[0] // 2
        self.half_height = self.display_surface.get_size()[1] // 2

        self._apply_grass_viewport()
        
        self.offset = pygame.math.Vector2()
        self.grass_offset = pygame.math.Vector2()
        self.ground_sprites = ground_sprites
        self.ground_surface = None
        self.create_ground_surface()
        self.grass_manager = grass_manager
        self.update_grass_with_wind_frequency = 5000
        self.wind_last_affected_grass = 0
        self.t=0 # forgrass rotaryfunctin, name it better.
        self.last_player_grass_force_center = None
        self.grass_force_threshold_sq = 16  # 4px movement threshold before re-applying player force
        
        # Threading.
        self.executor = ThreadPoolExecutor(max_workers=4)
        self.lock = Lock()
        
        self.overhead_areas = overhead_areas

    def _apply_grass_viewport(self):
        W, H = self.display_surface.get_size()
        p = GRASS_VIEWPORT_PERCENT / 100.0
        gw = max(1, int(W * p))
        gh = max(1, int(H * p))
        x = (W - gw) // 2
        y = (H - gh) // 2
        clip_rect = pygame.Rect(x, y, gw, gh).clip(pygame.Rect(0, 0, W, H))
        self.grass_surface = self.display_surface.subsurface(clip_rect)
        self.grass_half_width = self.grass_surface.get_width() // 2
        self.grass_half_height = self.grass_surface.get_height() // 2

    #@profile
    def update_parallel_inview(self, dt=None, weather=None, wind_force=(0, 0), num_threads=8, *args, **kwargs):
        #print("attempted parallel update")
        sprites_in_view = self.get_sprites_in_view()
        sprite_batches = [sprites_in_view[i::num_threads] for i in range(num_threads)]
        futures = []

        for batch in sprite_batches:
            future = self.executor.submit(self.update_for_parallel, batch, dt, self.lock)
            futures.append(future)

        updated_sprites = []
        for future in futures:
            updated_sprites.extend(future.result())

        # Extend with non-visible sprites
        updated_sprites.extend(sprite for sprite in self.sprites() if sprite not in updated_sprites)

        # Update self.sprites with the updated sprites
        self.sprites().clear()
        self.sprites().extend(updated_sprites)
        

    #@profile
    def update_parallel(self, obstruction_quad_tree,entity_quad_tree, dt=None, weather=None, wind_force=(0, 0), num_threads=1, *args, **kwargs):
        if num_threads <= 1:
            updated_sprites = self._update_batch(
                obstruction_quad_tree,
                entity_quad_tree,
                self.sprites(),
                dt=dt,
                lock=None,
                weather=weather,
            )
        else:
            sprite_batches = [self.sprites()[i::num_threads] for i in range(num_threads)]
            futures = []

            for batch in sprite_batches:
                future = self.executor.submit(self.update_for_parallel,
                                            obstruction_quad_tree,
                                            entity_quad_tree,
                                            batch,
                                            dt,
                                            self.lock,
                                            weather,  # Pass down the weather information
                                            wind_force,)
                futures.append(future)

            updated_sprites = []
            for future in futures:
                updated_sprites.extend(future.result())

        # Extend with non-visible sprites
        #updated_sprites.extend(sprite for sprite in self.sprites() if sprite not in updated_sprites)

        # Update self.sprites with the updated sprites
        self.sprites().clear()
        self.sprites().extend(updated_sprites)

    def set_grass_render_window_size_with_timeofday(self, light_level):
        # Single percent-based viewport for all light levels (see GRASS_VIEWPORT_PERCENT).
        self._apply_grass_viewport()

    def set_grass_grid(self,grass_grid):
        self.grass_grid = grass_grid

    def update_tile_on_ground_surface(self, tile):
        if not self.ground_surface:
            self.create_ground_surface()
        else:
            # Redraw only the area of the changed tile
            self.ground_surface.blit(tile.image, tile.rect.move(-self.min_x, -self.min_y))

    def create_ground_surface(self):
        if not self.ground_sprites:
            return
        self.min_x = min(sprite.rect.left for sprite in self.ground_sprites)
        self.max_x = max(sprite.rect.right for sprite in self.ground_sprites)
        self.min_y = min(sprite.rect.top for sprite in self.ground_sprites)
        self.max_y = max(sprite.rect.bottom for sprite in self.ground_sprites)

        width = self.max_x - self.min_x
        height = self.max_y - self.min_y

        self.ground_surface = pygame.Surface((width, height)).convert_alpha()
        self.ground_surface.fill((0, 0, 0, 0))
        for sprite in self.ground_sprites:
            self.ground_surface.blit(sprite.image, sprite.rect.move(-self.min_x, -self.min_y))
    #@profile
    def custom_draw(self, player,dt, wind_intensity, light_intensity):
        
        if self.ground_surface is None:
            self.create_ground_surface()

        W, H = self.display_surface.get_size()
        self.window_width, self.window_height = W, H
        self.half_width = W // 2
        self.half_height = H // 2

        self.set_grass_render_window_size_with_timeofday(light_intensity)

        self.offset.x = player.rect.centerx - self.half_width 
        self.offset.y = player.rect.centery - self.half_height
        self.grass_offset.x = player.rect.centerx - self.grass_half_width 
        self.grass_offset.y = player.rect.centery - self.grass_half_height
        
        
        ground_rect = self.ground_surface.get_rect(topleft=(-self.offset.x, -self.offset.y))
        self.display_surface.blit(self.ground_surface, ground_rect.topleft)
            
        # Shared wind mode keeps one base sway angle for visible grass; legacy mode
        # preserves the current position-dependent wave across the field.
        self.t += dt*1500*wind_intensity
        if GRASS_WIND_MODE == "shared_patch":
            shared_angle = int(math.sin(self.t / 60) * 15)
            rot_function = lambda x, y, angle=shared_angle: angle
        else:
            rot_function = lambda x, y: int(math.sin(self.t / 60 + x / 100) * 15)
        
        # if player on grass
        
        player_center = player.rect.center
        if self.last_player_grass_force_center is None:
            self.grass_manager.apply_force(player_center, 25, 20)
            self.last_player_grass_force_center = player_center
        else:
            dx = player_center[0] - self.last_player_grass_force_center[0]
            dy = player_center[1] - self.last_player_grass_force_center[1]
            if (dx * dx + dy * dy) >= self.grass_force_threshold_sq:
                self.grass_manager.apply_force(player_center, 25, 20)
                self.last_player_grass_force_center = player_center
        
        
        #print( self.grass_offset )
        #print( self.offset )
        
        # Draw grass relative to player
        self.grass_manager.update_render(self.grass_surface,
                                         dt, 
                                         offset=(self.grass_offset.x , 
                                                 self.grass_offset.y ),
                                      rot_function=rot_function )
        player_drawn = False
        for sprite in sorted(self.sprites(), key=lambda sprite: sprite.rect.centery):
            #print(sprite)
            #print(dir(sprite))
            offset_pos = sprite.rect.topleft - self.offset
            self.display_surface.blit(sprite.image, offset_pos)
            if hasattr(sprite, "monster_name"):
                if sprite.monster_name == 'raccoon':
                    self.grass_manager.apply_force( sprite.rect.center , 110 , 40)
                    
            # if hasattr(sprite, "type") and sprite.type == "player":
            #     player_drawn = True
            #     # Draw overhead areas if the player is within one
        # Draw overhead areas if the player is within one
        #if player_drawn:
        #print("overhead")
        #print(self.overhead_areas)
        for area, image_section in self.overhead_areas:
            #print(f"area : {area}")
            #print(f"player pos : {player.rect.center}")
            if area.colliderect(player.rect):
                self.display_surface.blit(image_section, (area.x - self.offset.x, area.y - self.offset.y))

    

    #@profile
    
    def set_overhead_areas(self, overhead_areas):
        self.overhead_areas = overhead_areas
    
    def update(self, dt=None, weather=None, wind_force=(0, 0), *args, **kwargs):
        
        for sprite in self.sprites():
            if isinstance(sprite, AnimatedEnvironmentSprite):
                sprite.update(weather, self.display_surface)
            else:
                sprite.update(dt)
    def _update_single_sprite(
        self,
        sprite,
        obstacle_quad_tree,
        entity_quad_tree,
        dt=None,
        weather=None,
    ):
        if isinstance(sprite, AnimatedEnvironmentSprite):  # keep legacy torch/weather behavior
            if isinstance(sprite, Torch):
                sprite.update(weather)
            else:
                sprite.update(weather)
        elif isinstance(sprite, Entity):
            sprite.update(
                dt=dt,
                QuadTree=obstacle_quad_tree,
                entity_quad_tree=entity_quad_tree,
            )
        else:
            sprite.update(dt=dt)

    def _update_batch(
        self,
        obstacle_quad_tree,
        entity_quad_tree,
        batch,
        dt=None,
        lock=None,
        weather=None,
    ):
        updated_sprites = []
        for sprite in batch:
            self._update_single_sprite(
                sprite,
                obstacle_quad_tree,
                entity_quad_tree,
                dt=dt,
                weather=weather,
            )
            if lock is None:
                updated_sprites.append(sprite)
            else:
                with lock:
                    updated_sprites.append(sprite)
        return updated_sprites

    #@profile
    def update_for_parallel(self,obstacle_quad_tree, entity_quad_tree, batch, dt=None,lock=None, weather=None, wind_force=(0, 0) , *args, **kwargs):
        return self._update_batch(
            obstacle_quad_tree,
            entity_quad_tree,
            batch,
            dt=dt,
            lock=lock,
            weather=weather,
        )
                    
    def is_tile_in_view(self, tile_position):
        """
        Check if a tile at the given position is within the visible area.
        
        Args:
            tile_position (tuple): Position of the tile (x, y).
    
        Returns:
            bool: True if the tile is within the visible area, False otherwise.
        """
        tile_x, tile_y = tile_position
        tile_size = TILESIZE  # Adjust this based on your tile size
        screen_width, screen_height = self.display_surface.get_size()
        screen_left = self.offset.x
        screen_right = self.offset.x + screen_width
        screen_top = self.offset.y
        screen_bottom = self.offset.y + screen_height
        
        # Calculate the bounding box of the tile
        tile_left = tile_x
        tile_right = tile_x + tile_size
        tile_top = tile_y
        tile_bottom = tile_y + tile_size
        
        # Check if any part of the tile is within the visible area
        return (tile_left < screen_right and tile_right > screen_left and
                tile_top < screen_bottom and tile_bottom > screen_top)

    def get_sprites_in_view(self):
        # Determine the visible area based on the player's position and the game window size
        visible_rect = pygame.Rect(self.offset.x, self.offset.y, self.window_width, self.window_height)
        
        # Filter out sprites that are outside the visible area
        visible_sprites = [sprite for sprite in self.sprites() if visible_rect.colliderect(sprite.rect)]
        
        return visible_sprites
                
                
        #### I need to not iterate over the entire grid for this maybe ? still its taking 95% in 
        # the grass method so ... i guess not.
                
        
        
        
        
        ## Ideas to test : have constant force applied to single place to check what it does
        #                  only apply forced to tiles in view.
        
        
    # Pass wind force to the grass manager
 
             

class YSortCameraGroup_old(pygame.sprite.Group):
    def __init__(self,ground_sprites): # Ground sprites in this version because it defines the ground with tiles ( ground_sprites ) 
        super().__init__()
        self.display_surface = pygame.display.get_surface()
        self.half_width = self.display_surface.get_size()[0] // 2
        self.half_height = self.display_surface.get_size()[1] // 2
        self.offset = pygame.math.Vector2()
        self.ground_sprites = ground_sprites

#        self.floor_surf = pygame.image.load("../Graphics/Tilemap/Ground.png").convert()
#        self.floor_rect = self.floor_surf.get_rect(topleft = (0, 0))
    ###@profile #decorator to be used for profiling with line_profile, must run Main like this : kernprof -l -v Main2.py
    def custom_draw_withearthquakeeffect(self, player):
        
        self.offset.x = player.rect.centerx - self.half_width
        self.offset.y = player.rect.centery - self.half_height

        # Draw ground tiles with slight offset and blending
        for sprite in sorted(self.ground_sprites, key=lambda sprite: sprite.rect.centery):
            offset_pos = sprite.rect.topleft - self.offset
            # Slightly offset tile position
            offset_pos += pygame.math.Vector2(random.uniform(-1, 1), random.uniform(-1, 1))
            # Draw tile
            self.display_surface.blit(sprite.image, offset_pos)
            # Draw semi-transparent overlay on tile edges for blending
            overlay = pygame.Surface((sprite.rect.width, sprite.rect.height), pygame.SRCALPHA)
            pygame.draw.rect(overlay, (255, 255, 255, 128), overlay.get_rect(), 1)
            self.display_surface.blit(overlay, offset_pos)

        # Draw other sprites
        for sprite in sorted(self.sprites(), key=lambda sprite: sprite.rect.centery):
            offset_pos = sprite.rect.topleft - self.offset
            self.display_surface.blit(sprite.image, offset_pos)



    def custom_draw(self, player):
        self.offset.x = player.rect.centerx - self.half_width
        self.offset.y = player.rect.centery - self.half_height

  # Draw ground tiles first
        for sprite in sorted(self.ground_sprites, key=lambda sprite: sprite.rect.centery):
            offset_pos = sprite.rect.topleft - self.offset
            self.display_surface.blit(sprite.image, offset_pos)

        for sprite in sorted(self.sprites(), key=lambda sprite: sprite.rect.centery):
            offset_pos = sprite.rect.topleft - self.offset
            self.display_surface.blit(sprite.image, offset_pos)



    def update(self,dt = None, *args, **kwargs):
        # Update all sprites, passing the player as an argument to those that need it
        for sprite in self.sprites():

            # JUST A POTENTIAL EFFICIENCY IMPROVEMENT TO ONLY PASS PLAYER TO NECESSARY UPDATES ? NO, ITS JUST IF I MAKE THE ENEMY_UPDATE AND REGULAR SPRITE.update method the  same...
            # Pretty sure it was jst a bad idea, but there it is.

            #if hasattr(sprite, 'update_with_player') and sprite.update_with_players:
                #sprite.update(self, player)  # Custom method for sprites needing the player
            #else:
            if isinstance(sprite, Eskimo):
                #print(f"SPRITE BEFORE UPDATE : {sprite}")
                sprite.update(dt)
                #print(f"SPRITE AFTER UPDATE : {sprite}")
            else:
                sprite.update(*args, **kwargs)

