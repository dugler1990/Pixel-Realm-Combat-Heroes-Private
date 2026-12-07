"""A player drawn as a skinned 3D mesh (Graphics/Meshes/<pack>), draw-only.

The sprite body stays the gameplay body: image, mask, hitbox, hits, feet placement, sitting, collision
and the server's footprint are all the sprite player's, unchanged. This only picks a clip, advances it
and gives the camera a facing. It is NOT `.mesh_boss` (that switches collision to posed capsules and
drops the shadow); the camera draws it from `player.mesh_skin` and blits the sprite if the draw fails
(CPU backend).

Pack clips (tools/boss_sprite_pipeline/player_clips.py): `idle`, `move` and `run` (one stride each, in place),
`attack` (weapon) and `cast` (magic), `jump` (the leap); swimming (PLAN_swimming.md): `tread`, `swim`, `swim_fast`,
`dive`, `climb_out`. A pack without one plays the clip it stands in for.

Those names are his roles: what his state asks for (choose_clip). The pack clip that plays a role is the role's
own, or, while he holds a weapon whose grip names a style, the one that style's clip set gives it (clips.json
"sets": {style: {role: pack clip}}, tools/boss_sprite_pipeline/clip_sets.py; a role the set lacks keeps its own
clip). How a clip plays is read from that pack clip's entry in clips.json: `travel_per_frame` (a stride, phased on
the ground covered), `timing` (the leap's parts), `speed` (its pace x this), `loop`, `stretch` (played once over
the attack's time).

A switch of clip is a crossfade (docs/PLAN_mesh_pose_step6.md): his pose eases from the one shown, held still,
into the new clip. How long comes from the game's transition table (transitions.py, docs/PLAN_transitions.md):
from the animation he leaves to the one that starts, divided by his attack speed when either is a timed action
(an attack, a cast). No table, or a body without a skeleton file: he switches at once as before.
"""
from __future__ import annotations

import json
import logging
import math
import os

from Settings import FPS, VIEW_ELEVATION_DEG

# Screen degrees (y down) the 4-way attack statuses point at; the weapon is placed from the same status.
CARDINAL_DEG = {"right": 0.0, "down": 90.0, "left": 180.0, "up": 270.0}
# Model-space heading the rig faces at rest (degrees from +X, Blender Z-up). UniRig / TRELLIS rigs face -Y.
MODEL_FORWARD_DEG = -90.0


# A clip a pack may lack (an older pack, a piece not re-exported yet) plays the one it stands in for.
CLIP_FALLBACK = {"cast": "attack", "run": "move", "jump": "idle",
                 "tread": "idle", "swim": "move", "swim_fast": "run", "dive": "jump", "climb_out": "idle"}


def clip_in(ranges, clip):
    """`clip`, else what it falls back to, the first one `ranges` has; None if none."""
    while clip is not None and clip not in ranges:
        clip = CLIP_FALLBACK.get(clip)
    return clip


def choose_clip(attacking, moving, attack_kind="attack", running=False, jumping=False, swimming=False,
                diving=False, climbing_out=False):
    """The clip his state plays: the leap (charge or air), the dive, the climb out of the water, swimming (fast,
    slow, treading), then the attack's kind (attack or cast), then run or move, then idle."""
    if jumping:
        return "jump"
    if diving:
        return "dive"
    if climbing_out:
        return "climb_out"
    if swimming:
        if moving:
            return "swim_fast" if running else "swim"
        return "tread"
    if attacking:
        return attack_kind
    if moving:
        return "run" if running else "move"
    return "idle"


def next_facing(last_deg, dx, dy, attacking, status):
    """Screen heading (degrees, y down). Attacks snap to their 4-way direction so the swing faces the hit;
    standing still (and dash / leap, which zero the direction) keeps the last heading."""
    if attacking:
        base = str(status).split("_")[0]
        if base in CARDINAL_DEG:
            return CARDINAL_DEG[base]
    if dx == 0 and dy == 0:
        return float(last_deg)
    return math.degrees(math.atan2(dy, dx)) % 360.0


def yaw_for_heading(heading_deg, forward_deg=MODEL_FORWARD_DEG):
    """The draw's yaw that turns the model to face `heading_deg` on the ground.

    model_to_ground maps a model direction at angle a, turned by yaw t, to ground angle -(a + t)
    (model +Y is screen up, ground y is screen down). Solving -(a + t) = heading gives t."""
    return (-heading_deg - forward_deg) % 360.0


class PlayerMesh:
    def __init__(self, pack_name, figure_px):
        from mesh_boss import MeshBoss
        import numpy as np

        self.skin = MeshBoss(pack_name, "idle")
        pack = self.skin.pack
        self.forward_deg = float(pack.meta.get("forward_deg", MODEL_FORWARD_DEG))
        clips = {}
        clips_path = os.path.join(pack.root, "clips.json")
        if os.path.isfile(clips_path):
            with open(clips_path, encoding="utf-8") as fh:
                clips = json.load(fh)
        # Size: his rest pose, facing the camera, as tall on screen as the sprite figure (the
        # projection, so the depth of his feet counts as it does in the draw).
        from mesh_boss import project_model_points
        rest = getattr(pack, "rest_pos", None)
        if rest is None:
            rest = np.array([pack.bbox_lo, pack.bbox_hi], dtype=np.float64)
        screen = project_model_points(rest, pack.pivot, yaw_for_heading(90.0, self.forward_deg), 1.0)
        scale = float(figure_px) / max(float(np.ptp(screen[:, 1])), 1e-6)   # screen px per model unit
        self.height_px = scale * pack.height_units               # what MeshBoss.draw takes
        # What clips.json says of each pack clip (travel_per_frame, timing, speed, loop, stretch).
        self.clip_data = {name: data for name, data in clips.items() if name in pack.ranges and isinstance(data, dict)}
        # Clip sets by style: {style: {role: pack clip}}. A clip the pack does not hold is left out, with a warning.
        self.sets = {}
        for style, roles in (clips.get("sets") or {}).items():
            lost = sorted(c for c in roles.values() if c not in pack.ranges)
            if lost:
                logging.getLogger(__name__).warning("%s clip set %r: not in the pack: %s", pack_name, style, lost)
            self.sets[style] = {role: c for role, c in roles.items() if c in pack.ranges}
        # Ground px covered per frame of each stride clip: the stride matches the ground covered.
        self.stride_px = {name: float(data.get("travel_per_frame", 0.0)) * scale
                          for name, data in self.clip_data.items()}
        self.px_per_frame = self.stride_px.get("move", 0.0)
        # The jump clip's timed parts (clip_timing): crouch, spring, air, land; None in an older pack (played once).
        self.jump_timing = (self.clip_data.get("jump") or {}).get("timing")
        import transitions
        self.transitions = transitions.load()   # the game's transition table; None: every switch at once
        # A look's own time over the table (the test suite's keys): None: the table; {}: no blend;
        # {"ms": n}: n ms for every switch, not scaled.
        self.blend = None
        self.last_transition = None      # the last switch: (from, to, frames, row, speed, ticks)
        self._blend = None               # the blend running now: {"from": locals, "t": s, "len": s, "n": its number}
        self._blends = 0                 # blends started so far (names a blend in the pose's cache key)
        self._plays = "idle"             # what the clip shown plays as (update)
        self._state = ("idle", False, 1.0)   # the animation shown: (family, a timed action, its speed)
        self._switch = 0                 # ticks the switch of this tick would blend (_advance)
        self._restarted = False          # this tick started the same clip again (a new swing)
        self._leg_places = {}            # stride clip -> its frames' leg bone places (_stride_start)
        self._landing = False            # the leap just ended: the jump's land part plays out while he stands
        self._spring_from = None         # the crouch frame shown at launch: the spring starts there
        self.facing_deg = 90.0
        self._attack_time = None
        self.pieces = {}                 # worn pieces drawn now: pack name -> MeshBoss
        self.held = set()                # those that are held weapons (not part of his body for hits)
        self._piece_cache = {}           # every piece loaded so far (None: failed to load)
        self._grips = {}                 # held rigid piece -> his grip for it (grips.py)
        self._hides = {}                 # piece pack name -> body triangles it hides (body_hides.py)
        self.body_hide = None            # (worn set, the body's triangles left to draw), None: draw the whole body
        self._pose = None                # his pose now (mesh_pose.Pose) and what it was made for
        self._pose_for = None
        self.broken = ()                 # his broken limbs (wounds.py), read in update; the pose hangs or locks them
        self._clear_box = None           # (pose key, pieces, box): the box his depth is cleared in

    def update(self, player, dt=None):
        """His clip and frame for this tick (_advance); a switch of clip starts a crossfade from the pose shown."""
        if dt is None or dt <= 0:
            dt = 1.0 / float(FPS)
        skin = self.skin
        shown = (skin.action, skin.frame_index, self.blend_now())
        self._restarted = False
        self._advance(player, dt)
        if skin.action != shown[0] or self._restarted:
            self._blend = None
            if self._switch > 0 and skin.pack.skeleton is not None:
                from mesh_pose import base_local
                self._blends += 1
                self._blend = {"from": base_local(skin.pack, shown[1], shown[2]), "t": 0.0,
                               "len": self._switch / float(FPS), "n": self._blends}
        if self._blend is not None:
            self._blend["t"] += dt
            # a tick is 33.3 ms: half a ms short of the length is over (dt sums are not exact)
            if self._blend["t"] >= self._blend["len"] - 0.0005:
                self._blend = None

    def transition_ticks(self, left, entered):
        """Whole ticks a switch from the animation `left` into `entered` blends ((family, a timed action, its
        speed) each); 0: at once. From the table's row for the pair, divided by the timed action's speed
        (transitions.py); a look's own time (`blend`) goes over the table. Kept in `last_transition`."""
        import transitions
        if self.blend is not None:                               # a look's time: every switch, not scaled
            ticks = int(float(self.blend.get("ms", 0.0)) * FPS / 1000.0 + 0.5)
            self.last_transition = (left[0], entered[0], ticks, "look", 1.0, ticks)
            return ticks
        if self.transitions is None:
            self.last_transition = (left[0], entered[0], 0, "no table", 1.0, 0)
            return 0
        frames, row = self.transitions.frames(left[0], entered[0])
        speed = transitions.speed_for(left[1:], entered[1:])
        ticks = transitions.scaled(frames, speed)
        self.last_transition = (left[0], entered[0], frames, row, speed, ticks)
        return ticks

    def blend_now(self):
        """(the locals blended from, the weight of his clip's frame) while a crossfade runs, else None. The weight
        rises from 0 to 1 over the blend, slow at both ends (smoothstep)."""
        b = self._blend
        if b is None:
            return None
        x = min(1.0, max(0.0, b["t"] / b["len"]))
        return b["from"], x * x * (3.0 - 2.0 * x)

    def _stride_start(self, clip):
        """The frame of stride `clip` (a float, from its first) whose legs are nearest the legs shown now (each
        leg bone's place from the root bone): walk to run and back, the stride goes on in step (the same foot
        stays forward). The clips are not in step frame for frame (measured 2026-12-06: walk and run about 0.3
        of a stride apart). 0.0 for a body without roles."""
        import numpy as np
        pack = self.skin.pack
        sk, roles = pack.skeleton, pack.roles
        if sk is None or roles is None:
            return 0.0
        legs = sorted(set(roles.limb_bones("leg_l")) | set(roles.limb_bones("leg_r")))
        if not legs:
            return 0.0

        def places(skin):                                        # [frames, legs, 3] from skin matrices [frames, ...]
            at = (np.asarray(skin, dtype=np.float64)[:, :sk.count] @ sk.bind)[..., :3, 3]
            return at[:, legs] - at[:, [sk.root]]

        if clip not in self._leg_places:
            lo, hi = pack.ranges[clip]
            self._leg_places[clip] = places(pack.skin_mats[lo:hi + 1])
        from mesh_pose import base_local
        now = places(sk.from_local(base_local(pack, self.skin.frame_index, self.blend_now()))[None])[0]
        apart = np.linalg.norm(self._leg_places[clip] - now, axis=2).sum(axis=1)
        return float(np.argmin(apart))

    def _advance(self, player, dt):
        attacking = bool(getattr(player, "attacking", False))
        moved = float(getattr(player, "distance_moved", 0.0) or 0.0)
        direction = player.direction
        self.facing_deg = next_facing(self.facing_deg, direction.x, direction.y, attacking, player.status)
        wounds = getattr(player, "wounds", None)
        self.broken = tuple(sorted(wounds.broken)) if wounds is not None and wounds.broken else ()
        skin = self.skin
        charge = getattr(player, "_charge_runtime", None)
        leap = getattr(player, "_leap_runtime", None)
        jumping = charge is not None or leap is not None
        role = choose_clip(attacking, moved > 0.0, getattr(player, "attack_kind", "attack"),
                           bool(getattr(player, "running", False)), jumping, bool(getattr(player, "swimming", False)),
                           getattr(player, "_dive_runtime", None) is not None,
                           getattr(player, "_climb_out_runtime", None) is not None)
        clip = self.clip_for(role)
        # What the role plays as: its own clip's name, or the one it stands in for (a pack without swim clips
        # treads as it idles, dives as it jumps). The rules below go by this; the frames come from `clip`.
        plays = self._plays = clip_in(skin.pack.ranges, role)
        data = self.clip_data.get(clip) or {}
        # The animation that starts, and what a switch into it from the one shown would blend.
        import transitions
        from attack_speed import attack_speed_of
        timed = plays in ("attack", "cast") and bool(data.get("stretch", True))
        left = self._state
        self._state = (transitions.family_of(role), timed, attack_speed_of(player) if timed else 1.0)
        self._switch = self.transition_ticks(left, self._state)
        if plays == "jump" and data.get("timing") and jumping:
            self._jump_pose(charge, leap, clip, data["timing"])
            return
        self._spring_from = None
        if self._landing and plays == "idle":                      # standing after the leap: land, then idle
            self._state = left                                     # the leap's landing is still what is shown
            skin.advance(dt, loop=False)
            self._landing = not skin.clip_finished
            return
        self._landing = False
        if plays in ("attack", "cast"):
            if player.attack_time != self._attack_time:          # a new swing: from its first frame
                self._attack_time = player.attack_time
                self._restarted = True
                skin.set_action(clip)
                skin.frame = 0.0
            fps = None                                           # "stretch": false: at its own pace
            if data.get("stretch", True):                        # once over the attack's time
                lo, hi = skin.pack.ranges[skin.action]
                from attack_speed import attack_time_ms
                ms = attack_time_ms(player)                      # the weapon's time / his attack speed
                fps = (hi - lo + 1) / max(ms / 1000.0, 1e-3)
            skin.advance(dt, fps=fps, loop=False)
            return
        stride = self.stride_px.get(clip, 0.0)
        if (stride > 0 and clip != skin.action and clip in skin.pack.ranges
                and self.stride_px.get(skin.action, 0.0) > 0 and self._switch > 0):
            start = self._stride_start(clip)                     # walk <-> run: the stride goes on in step
            skin.set_action(clip)
            skin.frame = start
        else:
            skin.set_action(clip)
        if stride > 0:
            skin.advance_frames(moved / stride)                  # the stride matches the ground covered
        else:
            # A clip with no "speed" keeps the pack's pace for it (MeshBoss: the idle at half speed); a jump
            # without timed parts plays once and holds its last pose.
            speed = data.get("speed")
            skin.advance(dt, fps=None if speed is None else skin.pack.fps * float(speed),
                         loop=bool(data.get("loop", plays != "jump")))

    def style(self):
        """The style of the weapon he holds (his grip's "style": "sword_1h"), or None: empty hands, a weapon he has
        no grip for, a grip without one."""
        grip = self.grip()
        return grip.get("style") if grip else None

    def clip_for(self, role):
        """The pack clip that plays `role` (choose_clip) now: his held weapon's style's clip for it, else the
        role's own clip, else the one that stands in for it (CLIP_FALLBACK)."""
        clip = (self.sets.get(self.style()) or {}).get(role)
        return clip if clip is not None else clip_in(self.skin.pack.ranges, role)

    def timing_of(self, role):
        """The timed parts (clip_timing) of the clip that plays `role` now, or None."""
        return (self.clip_data.get(self.clip_for(role)) or {}).get("timing")

    def _jump_pose(self, charge, leap, clip="jump", parts=None):
        """The jump clip set by the leap (clip_timing parts): the crouch eases down with the charge, bottom at a full
        bar; on launch the spring plays from the crouch shown, faster the stronger the leap; the air part holds for
        the rest of the flight; at the impact the land part starts, and plays out at its own pace (update)."""
        import pygame
        from clip_timing import part_frame
        from Settings import ability_data
        parts, skin = parts or self.jump_timing, self.skin
        skin.set_action(clip)
        if charge is not None:
            frame = part_frame(parts["crouch"], charge.get("charge_ratio", 0.0))
            self._spring_from = frame
        else:
            self._landing = True
            now = pygame.time.get_ticks()
            spring = parts["spring"]
            low = float(ability_data["leap_slam"].get("min_charge_ratio", 0.0))   # the weakest leap
            power = (float(leap.get("charge_ratio", 1.0)) - low) / max(1.0 - low, 1e-6)
            weakest, strongest = spring["ms"]
            ms = weakest + (strongest - weakest) * min(1.0, max(0.0, power))
            t = (now - leap["start_time"]) / max(float(ms), 1.0)
            if now >= leap["end_time"]:
                frame = int(parts["land"]["frames"][0])
            elif t < 1.0:
                start = None if self._spring_from is None else min(self._spring_from, int(spring["frames"][0]))
                frame = part_frame(spring, t, start=start)
            else:
                frame = part_frame(parts["air"], 0.0)
        skin.frame = float(frame - 1)

    def yaw_deg(self):
        return yaw_for_heading(self.facing_deg, self.forward_deg)

    def pose(self):
        """His pose now (mesh_pose.Pose): the body's frame, blended from the pose shown before while a crossfade
        runs, his broken limbs hanging or locked, the fingers closed on a held weapon. One per tick: kept until his
        frame, the blend, his broken limbs or the weapon he holds change (docs/ARCHITECTURE_mesh_pose.md R4)."""
        from mesh_pose import hero_pose
        body = self.skin.pack
        grip = self.grip()
        blend = self.blend_now()
        made_for = (body.name, self.skin.frame_index, grip["id"] if grip else None, self.broken,
                    None if blend is None else (self._blend["n"], blend[1]))
        if made_for != self._pose_for:
            self._pose = hero_pose(body, self.skin.frame_index, grip, self.broken, blend=blend)
            self._pose_for = made_for
        return self._pose

    def grip(self):
        """His grip for the weapon he holds (grips.py: closed fingers, the socket), or None. One weapon: the
        first held piece that has one."""
        return next((self._grips[name] for name in self.pieces if name in self._grips), None)

    def weapon_arm(self):
        """The arm (roles.py limb) whose hand holds his weapon, or None: no weapon held, or a body without roles."""
        roles = self.skin.pack.roles
        grip = self.grip()
        if roles is None or grip is None:
            return None
        return next((arm for arm in (roles.hand_limb(h["hand"]) for h in grip["hands"]) if arm), None)

    def clear_box(self):
        """(lo, hi) in model space holding his body and everything he wears or holds in his pose now
        (mesh_pose.pose_box), for the draw's depth clear; None for a body without a skeleton (the pack's stored
        box is used). Kept until his pose or his pieces change."""
        body = self.skin.pack
        if body.skeleton is None:
            return None
        pose = self.pose()
        made_for = (pose.key, tuple(self.pieces))
        if self._clear_box is None or self._clear_box[0] != made_for:
            from mesh_pose import pose_box
            packs = [body] + [piece.pack for piece in self.pieces.values()]
            self._clear_box = (made_for, pose_box(packs, body.skeleton, pose))
        return self._clear_box[1]

    # --- worn pieces -------------------------------------------------------------------------
    # A piece (armour slot, loincloth: Graphics/Meshes/<outfit>/<slot>) is a skinned pack on the same skeleton
    # as the body, in the same model space; each pack has its own pivot (its bottom centre). So a piece is drawn
    # about the BODY's pivot, at the body's scale, with the body's pose (pose(): a held weapon closes its fingers).
    # A weapon (Graphics/Meshes/weapons/<weapon>) is a rigid pack, one shape in its own grip space: the pose has
    # one slot for it, the hand's matrix x his grip's socket, and it is drawn with that slot alone.
    PIECE_CLEAR_PAD = 0.15        # the body clears depth this much wider: pauldrons stick out of his outline

    def set_pieces(self, names):
        """The worn pieces, by pack name; packs are loaded once and kept. A piece is posed with the body's bones,
        so one that does not carry the body's skeleton stamp (pack.json "skeleton", stamp_packs.py) is not worn.
        A rigid piece (a weapon) is held only when this body has a grip for it (grips.py)."""
        import grips
        from mesh_boss import MeshBoss
        cache = self._piece_cache
        body = self.skin.pack
        stamp = body.skeleton.stamp if body.skeleton is not None else body.meta.get("skeleton")
        for name in names:
            if name not in cache:
                try:
                    made = MeshBoss(name, self.skin.action)
                    if made.pack.rigid:
                        grip = grips.grip_for(body, name)
                        if grip is None:
                            raise ValueError(f"{body.name} has no grip for it ({grips.path_of(body, name)})")
                        self._grips[name] = grip
                    elif made.pack.meta.get("skeleton") != stamp:
                        raise ValueError(f"its skeleton stamp is {made.pack.meta.get('skeleton')!r}, "
                                         f"{body.name}'s is {stamp!r}")
                    cache[name] = made
                except Exception as exc:                     # a missing pack, or one on other bones: draw the rest
                    logging.getLogger(__name__).warning("piece %r not loaded: %s", name, exc)
                    cache[name] = None
        self.pieces = {name: cache[name] for name in names if cache[name] is not None}
        self._update_body_hide()

    def _update_body_hide(self):
        """The body's triangles left to draw under the worn pieces (each piece's hides.npz)."""
        import numpy as np
        from body_hides import load_hides, visible_indices
        body = self.skin.pack
        for name, piece in self.pieces.items():
            if name not in self._hides:
                self._hides[name] = load_hides(piece.pack, body)
        worn = tuple(sorted(name for name in self.pieces if len(self._hides[name])))
        if not worn:
            self.body_hide = None
        elif self.body_hide is None or self.body_hide[0] != worn:
            hidden = np.unique(np.concatenate([self._hides[name] for name in worn]))
            self.body_hide = (worn, visible_indices(body, hidden))

    def draw(self, backend, feet, light_dir=(-0.4, -0.5, 0.75), ambient=0.35, wearer=None):
        """The body, then each worn piece, all with his one pose. Skin tint on the body; each piece gets its own
        heat tint. False when the backend has no mesh pass."""
        draw = getattr(backend, "draw_mesh_boss", None)
        if draw is None:
            return False
        from hit_resolve import piece_tint, skin_tint
        body_tint = skin_tint(wearer)
        body = self.skin.pack
        yaw = self.yaw_deg()
        scale = self.height_px / max(body.height_units, 1e-6)
        frame, pose = self.skin.frame_index, self.pose()
        box = self.clear_box()
        if not self.pieces:
            amb = os.environ.get("PRCH_MESH_AMBIENT", "")          # as MeshBoss.draw
            return draw(body, frame, feet, yaw, scale, VIEW_ELEVATION_DEG, light_dir,
                        float(amb) if amb != "" else ambient, tint=body_tint, pose=pose, clear_box=box)
        if not draw(body, frame, feet, yaw, scale, VIEW_ELEVATION_DEG, light_dir, ambient,
                    tint=body_tint, clear_pad=self.PIECE_CLEAR_PAD, triangles=self.body_hide, pose=pose,
                    clear_box=box):
            return False
        for name, piece in self.pieces.items():
            slot = 0
            if piece.pack.rigid:
                slot = pose.attach.get(name)
                if slot is None:                      # held, but this pose places only the first weapon
                    continue
            draw(piece.pack, frame, feet, yaw, scale, VIEW_ELEVATION_DEG, light_dir, ambient,
                 tint=piece_tint(wearer, name), pivot=body.pivot, clear_depth=False, pose=pose, slot=slot)
        return True
