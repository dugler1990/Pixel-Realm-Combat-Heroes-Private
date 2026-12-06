"""Mesh player (player_mesh.py): clip choice, facing, the barb pack, selection wiring, camera draw. No GL."""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = REPO_ROOT / "Code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))
os.chdir(CODE_DIR)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((64, 64))

import player_mesh  # noqa: E402
from body_contact import model_to_ground  # noqa: E402
from player_mesh import PlayerMesh, choose_clip, clip_in, next_facing, yaw_for_heading  # noqa: E402


def test_choose_clip():
    assert choose_clip(True, True) == "attack"
    assert choose_clip(True, True, "cast") == "cast"
    assert choose_clip(False, True) == "move"
    assert choose_clip(False, True, running=True) == "run"
    assert choose_clip(True, True, jumping=True) == "jump"
    assert choose_clip(False, False) == "idle"
    assert clip_in({"idle": 0, "move": 0, "attack": 0}, "run") == "move"      # an older pack: the stand-in


def test_facing_diagonals_and_latch():
    assert next_facing(90.0, 1, 1, False, "right") == pytest.approx(45.0)
    assert next_facing(90.0, -1, -1, False, "left") == pytest.approx(225.0)
    # Standing still, or a dash / leap zeroing the direction: the last heading stays.
    assert next_facing(225.0, 0, 0, False, "left_idle") == 225.0


def test_attack_snaps_to_its_4way_direction():
    # Up+right held: the status (and the weapon's placement) says right, so the swing faces right.
    assert next_facing(315.0, 1, -1, True, "right_attack") == 0.0
    assert next_facing(45.0, 0, 0, True, "down_idle") == 90.0


@pytest.mark.parametrize("heading", [0, 45, 90, 135, 180, 225, 270, 315])
def test_yaw_turns_the_model_forward_onto_the_heading(heading):
    fwd = math.radians(player_mesh.MODEL_FORWARD_DEG)
    tip = np.array([[math.cos(fwd), math.sin(fwd), 0.0]])
    g = model_to_ground(tip, np.zeros(3), yaw_for_heading(heading), 1.0)[0]
    assert math.degrees(math.atan2(g[1], g[0])) % 360 == pytest.approx(heading % 360, abs=1e-6)


@pytest.mark.parametrize("pack_name", ["barb", "barb_armour"])
def test_barb_pack_loads_with_its_clips(pack_name):
    mesh = PlayerMesh(pack_name, figure_px=56)
    ranges = mesh.skin.pack.ranges
    six = {"idle", "move", "run", "attack", "cast", "jump"}
    assert six <= set(ranges)
    # the six sit in the pack's first frames; clips added later (add_clip_frames.py) come after them
    assert sorted(f for c in six for f in range(ranges[c][0], ranges[c][1] + 1)) == list(range(285))
    assert mesh.px_per_frame > 0
    # His rest pose facing the camera stands as tall on screen as the sprite figure.
    from mesh_boss import project_model_points
    pack = mesh.skin.pack
    scale = mesh.height_px / pack.height_units
    screen = project_model_points(pack.rest_pos, pack.pivot, yaw_for_heading(90.0), scale)
    assert float(np.ptp(screen[:, 1])) == pytest.approx(56, abs=0.5)


def _fake_player(**kw):
    p = SimpleNamespace(attacking=False, distance_moved=0.0, direction=pygame.math.Vector2(),
                        status="down_idle", attack_time=None, attack_cooldown=400, weapon="sword")
    p.__dict__.update(kw)
    return p


def test_move_is_phased_on_distance_and_attack_restarts():
    mesh = PlayerMesh("barb", figure_px=56)
    p = _fake_player(distance_moved=mesh.px_per_frame * 3, direction=pygame.math.Vector2(1, 1), status="right")
    mesh.update(p, 1 / 30)
    assert mesh.skin.action == "move" and mesh.skin.frame == pytest.approx(3.0)
    assert mesh.facing_deg == pytest.approx(45.0)

    p.attacking, p.attack_time, p.status = True, 1000, "right_attack"
    mesh.update(p, 1 / 30)
    assert mesh.skin.action == "attack" and 0 < mesh.skin.frame < 10
    for _ in range(40):                     # past the swing's 500 ms: holds its last frame
        mesh.update(p, 1 / 30)
    lo, hi = mesh.skin.pack.ranges["attack"]
    assert int(mesh.skin.frame) == hi - lo
    p.attack_time = 2000                    # the next swing starts from its first frame
    mesh.update(p, 1 / 30)
    assert mesh.skin.frame < 10


def test_crouch_eases_to_the_bottom_at_a_full_bar():
    from clip_timing import part_frame
    crouch = {"frames": [1, 19], "curve": "ease_out", "power": 3}
    assert part_frame(crouch, 0.0) == 1
    assert part_frame(crouch, 0.978) == 19          # the last ratio stored before the auto-launch
    assert part_frame(crouch, 0.5) > part_frame({"frames": [1, 19]}, 0.5)   # fast first


def test_leap_springs_holds_then_lands():
    mesh = PlayerMesh("barb", figure_px=56)
    parts = mesh.jump_timing
    now = pygame.time.get_ticks()
    mesh._jump_pose({"charge_ratio": 1.0}, None)
    assert mesh.skin.frame_index - mesh.skin.pack.ranges["jump"][0] + 1 == parts["crouch"]["frames"][1]
    shown = lambda: int(mesh.skin.frame) + 1                                   # noqa: E731
    mesh._jump_pose(None, {"charge_ratio": 1.0, "start_time": now, "end_time": now + 650})
    assert shown() <= parts["spring"]["frames"][0]                             # the spring starts at the crouch
    mesh._jump_pose(None, {"charge_ratio": 1.0, "start_time": now - 300, "end_time": now + 350})
    assert shown() == parts["air"]["hold"]
    mesh._jump_pose(None, {"charge_ratio": 1.0, "start_time": now - 650, "end_time": now})
    assert shown() == parts["land"]["frames"][0]


# --- clip sets by style (PLAN_armed_in_game.md step 4): the clips he plays while he holds a one-handed weapon ----

SWORD_SET = {"idle": "sword_1h_idle", "move": "sword_1h_move", "run": "sword_1h_run", "jump": "sword_1h_jump",
             "cast": "sword_1h_cast"}
ROLES = ("idle", "move", "run", "attack", "cast", "jump")


def _armed(pack="barb", weapon="weapons/sword"):
    mesh = PlayerMesh(pack, figure_px=56)
    mesh.set_pieces([weapon])
    return mesh


def test_a_one_handed_weapon_plays_the_sword_set():
    mesh = _armed()
    assert mesh.style() == "sword_1h"
    assert {role: mesh.clip_for(role) for role in ROLES} == {**SWORD_SET, "attack": "attack"}   # the swing: today's
    mesh.set_pieces([])                                              # the sword put away: today's six again
    assert mesh.style() is None and [mesh.clip_for(r) for r in ROLES] == list(ROLES)


def test_every_one_handed_grip_names_the_style_and_the_greatsword_none():
    import json
    grips = {p.stem: json.loads(p.read_text(encoding="utf-8")).get("style")
             for p in (REPO_ROOT / "Graphics" / "Meshes" / "barb" / "grips").glob("*.json")}
    assert grips.pop("greatsword_a") is None
    assert len(grips) == 12 and set(grips.values()) == {"sword_1h"}
    mesh = _armed(weapon="weapons/greatsword_a")                     # held, and no style: today's six
    assert mesh.grip() is not None and mesh.style() is None
    assert [mesh.clip_for(r) for r in ROLES] == list(ROLES)


def test_a_hero_without_sets_or_without_the_grip_plays_todays_clips():
    armour = _armed("barb_armour")                                   # no grips folder, no sets (G5)
    assert armour.sets == {} and armour.grip() is None
    assert [armour.clip_for(r) for r in ROLES] == list(ROLES)
    mesh = _armed()
    mesh.sets = {}                                                   # a pack whose clips.json has no sets
    assert [mesh.clip_for(r) for r in ROLES] == list(ROLES)
    mesh.sets = {"sword_1h": {"idle": "sword_1h_idle"}}              # a set without a role: that role's own clip
    assert mesh.clip_for("idle") == "sword_1h_idle" and mesh.clip_for("run") == "run"


def _shown_in(mesh, clip):
    lo, hi = mesh.skin.pack.ranges[clip]
    return mesh.skin.action == clip and lo <= mesh.skin.frame_index <= hi


def test_armed_states_show_frames_of_their_own_clip():
    mesh = _armed()
    v = pygame.math.Vector2
    for _ in range(200):                                             # standing: the armed idle, looping
        mesh.update(_fake_player(), 1 / 30)
        assert _shown_in(mesh, "sword_1h_idle")
    for running, clip in ((False, "sword_1h_move"), (True, "sword_1h_run")):
        p = _fake_player(distance_moved=2.0, direction=v(1, 0), status="right", running=running)
        for _ in range(200):
            mesh.update(p, 1 / 30)
            assert _shown_in(mesh, clip)
    p = _fake_player(attacking=True, attack_time=1000, attack_kind="cast", status="down_attack")
    for _ in range(40):                                              # past the cast's time: holds its last frame
        mesh.update(p, 1 / 30)
        assert _shown_in(mesh, "sword_1h_cast")
    lo, hi = mesh.skin.pack.ranges["sword_1h_cast"]
    assert mesh.skin.frame_index == hi
    p = _fake_player(attacking=True, attack_time=2000, attack_kind="attack", status="down_attack")
    mesh.update(p, 1 / 30)
    assert _shown_in(mesh, "attack")                                 # the swing is today's clip


def test_armed_idle_at_half_speed_and_walk_on_its_own_stride():
    mesh = _armed()
    for _ in range(10):
        mesh.update(_fake_player(), 1 / 30)
    assert mesh.skin.action == "sword_1h_idle" and mesh.skin.frame == pytest.approx(5.0)
    stride = mesh.stride_px["sword_1h_move"]
    assert stride > 0 and stride != mesh.stride_px["move"]
    mesh.update(_fake_player(distance_moved=stride * 3, direction=pygame.math.Vector2(1, 0), status="right"), 1 / 30)
    assert mesh.skin.action == "sword_1h_move" and mesh.skin.frame == pytest.approx(3.0)


def test_armed_cast_is_stretched_over_the_attack_time():
    mesh = _armed()
    p = _fake_player(attacking=True, attack_time=1000, attack_kind="cast", status="down_attack")
    mesh.update(p, 0.25)                                             # half of the sword's 500 ms
    lo, hi = mesh.skin.pack.ranges["sword_1h_cast"]
    assert mesh.skin.action == "sword_1h_cast" and mesh.skin.frame == pytest.approx((hi - lo + 1) / 2)


def test_armed_leap_uses_the_armed_jumps_parts():
    mesh = _armed()
    parts = mesh.timing_of("jump")
    assert parts == mesh.clip_data["sword_1h_jump"]["timing"] and parts != mesh.jump_timing
    now = pygame.time.get_ticks()
    shown = lambda: int(mesh.skin.frame) + 1                                   # noqa: E731
    mesh.update(_fake_player(_charge_runtime={"charge_ratio": 1.0}), 1 / 30)
    assert mesh.skin.action == "sword_1h_jump" and shown() == parts["crouch"]["frames"][1]
    leap = {"charge_ratio": 1.0, "start_time": now - 300, "end_time": now + 350}
    mesh.update(_fake_player(_leap_runtime=leap), 1 / 30)
    assert shown() == parts["air"]["hold"]
    mesh.update(_fake_player(_leap_runtime=dict(leap, start_time=now - 650, end_time=now)), 1 / 30)
    assert shown() == parts["land"]["frames"][0]
    for _ in range(40):                                              # standing: the land part plays out, then idle
        mesh.update(_fake_player(), 1 / 30)
    assert mesh.skin.action == "sword_1h_idle"


def test_missing_pack_stays_a_sprite():
    from Player import SpecificPlayer
    class _Stub:      # a real player is a sprite: hit_core keeps a weak reference to it
        pass
    stub = _Stub()
    stub.image, stub.mesh_skin = pygame.Surface((64, 63)), None
    SpecificPlayer._attach_mesh(stub, "no_such_pack")
    assert stub.mesh_skin is None
    SpecificPlayer._attach_mesh(stub, "barb")
    assert isinstance(stub.mesh_skin, PlayerMesh)


def test_selection_passes_mesh_pack():
    import PlayerSelection as PS
    i = PS.unlocked_player_names.index("barb_mesh")
    assert PS.unlocked_player_mesh_packs[i] == "barb"
    assert PS.unlocked_player_mesh_packs[PS.unlocked_player_names.index("barb_armour_mesh")] == "barb_armour"
    assert PS.unlocked_player_mesh_packs[PS.unlocked_player_names.index("barb")] is None
    sel = PS.PlayerSelection.__new__(PS.PlayerSelection)
    sel.game = SimpleNamespace(in_player_selection=True)
    sel.select_player(i)
    assert sel.selected_mesh_pack == "barb"
    sel.select_player(PS.unlocked_player_names.index("barb"))
    assert sel.selected_mesh_pack is None


class _Backend:
    def __init__(self, draws):
        self.draws = draws
        self.blits = []
        self.meshes = 0

    def draw_mesh_boss(self, *a, **k):
        self.meshes += 1
        return self.draws

    def blit(self, img, pos, cache_key=None):
        self.blits.append(img)

    def set_mesh_clip(self, *a, **k):     # every backend has it (RenderBackend's is a no-op); the camera sets it
        pass


def _camera(backend):
    from YsortCameraGroup import YSortCameraGroup
    cam = YSortCameraGroup.__new__(YSortCameraGroup)
    cam.backend = backend
    cam.offset = pygame.math.Vector2()
    return cam


def _mesh_sprite():
    img = pygame.Surface((64, 63), pygame.SRCALPHA)
    img.fill((255, 0, 0, 255))
    s = SimpleNamespace(image=img, rect=img.get_rect(), mask=pygame.mask.from_surface(img),
                        hitbox=img.get_rect(), mesh_skin=PlayerMesh("barb", figure_px=56))
    weapon = SimpleNamespace(image=img, sprite_type="weapon", owner=s)
    return s, weapon


def test_camera_draws_mesh_and_hides_its_weapon_picture():
    be = _Backend(draws=True)
    cam = _camera(be)
    player, weapon = _mesh_sprite()
    cam._draw_sorted_sprite(player, (0, 0))
    cam._draw_sorted_sprite(weapon, (0, 0))
    assert be.meshes == 1 and be.blits == []


def test_camera_falls_back_to_the_sprite_without_gpu():
    be = _Backend(draws=False)
    cam = _camera(be)
    player, weapon = _mesh_sprite()
    cam._draw_sorted_sprite(player, (0, 0))
    cam._draw_sorted_sprite(weapon, (0, 0))
    assert be.blits == [player.image, weapon.image]
