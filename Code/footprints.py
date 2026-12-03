"""Footprints: which ground takes prints, and the settings (docs/footprints/PLAN_footprints.md).

No GL here. Every number comes from config/footprints.json.
"""
from __future__ import annotations

import json
import os

import pygame

_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "footprints.json")
_config = None

# (rect, material), later entries win where they overlap.
_surfaces: list[tuple[pygame.Rect, str]] = []


def config() -> dict:
    global _config
    if _config is None:
        with open(_CONFIG_PATH, encoding="utf-8") as f:
            _config = json.load(f)
    return _config


def set_surface(rect, material):
    """World rect `rect` is `material` (a key of config()['materials'])."""
    if material not in config()["materials"]:
        raise KeyError(f"no material {material!r} in footprints.json")
    _surfaces.append((pygame.Rect(rect), material))


# Painted masks (PLAN_deep_snow 1): (x0, y0 world px of cell (0, 0), cell px, uint8 material indices into
# material_order()). Under the rects: a rect wins where both say something.
_masks: list = []


def set_surface_mask(rect, classes, names, cell_px):
    """World rect `rect` is covered by `classes` (rows, cols; 0 = nothing, k = names[k - 1]), one per
    `cell_px` px from the rect's top-left. Resampled onto the world grid at `mask_px` so the GPU map and
    material_at agree cell for cell."""
    import numpy as np

    order = material_order()
    for name in names:
        if name not in config()["materials"]:
            raise KeyError(f"no material {name!r} in footprints.json")
    lut = np.array([0] + [order.index(n) for n in names], dtype=np.uint8)
    rect = pygame.Rect(rect)
    grid = int(config()["mask_px"])
    x0, y0 = rect.left // grid * grid, rect.top // grid * grid
    xs = np.arange(x0, rect.right, grid) + grid / 2          # world cell centres
    ys = np.arange(y0, rect.bottom, grid) + grid / 2
    cx = np.clip(((xs - rect.left) // cell_px).astype(int), 0, classes.shape[1] - 1)
    cy = np.clip(((ys - rect.top) // cell_px).astype(int), 0, classes.shape[0] - 1)
    mat = lut[classes[np.ix_(cy, cx)]]
    outside = ((xs < rect.left) | (xs >= rect.right))[None, :] | ((ys < rect.top) | (ys >= rect.bottom))[:, None]
    mat[outside] = 0
    _masks.append((x0, y0, grid, mat))


def clear_surfaces():
    _surfaces.clear()
    _masks.clear()


def material_at(x, y):
    """The material at world (x, y), or None where nothing was set."""
    for rect, material in reversed(_surfaces):
        if rect.collidepoint(x, y):
            return material
    for x0, y0, grid, mat in reversed(_masks):
        col, row = int((x - x0) // grid), int((y - y0) // grid)
        if 0 <= row < mat.shape[0] and 0 <= col < mat.shape[1] and mat[row, col]:
            return material_order()[mat[row, col]]
    return None


def takes_prints(material):
    return material is not None and config()["materials"][material].get("thickness_px", 0) > 0


# --- contact (plan: 1. Contact) --------------------------------------------------------------------
# On when something set surfaces (a test scene now; a level's surface.json later).
enabled = False
debug_contact = False       # draw the contact texture over the ground (red)
debug_layer = None          # (pygame surface, world top-left): drawn over the ground, for test scenes


class _Contact:
    target = None           # backend print target, or None
    origin = (0, 0)         # world px of texel (0, 0)
    texel = 2
    bodies = []             # (sprite, feet world) drawn this frame
    backend = None
    group = None            # the camera's y-sort group, from the last before_ground
    last_feet = {}          # id(sprite) -> feet world last frame (sub-steps, sprite strides)
    ticks = None            # pygame ticks of the last pass
    walked = {}             # id(sprite body) -> [px walked since its last foot, side +1 / -1]


contact = _Contact()


def _sin_elev():
    import math

    from Settings import VIEW_ELEVATION_DEG

    return math.sin(math.radians(VIEW_ELEVATION_DEG))


def _substeps(prev, feet, cfg):
    """Where to draw a body this frame: its feet, plus points back along the move when it went more than
    `substep_above_px` (and not over `teleport_px`, a jump in place: no groove)."""
    import math

    if prev is None:
        return [feet]
    dist = math.hypot(feet[0] - prev[0], feet[1] - prev[1])
    if dist <= cfg["substep_above_px"] or dist > cfg["teleport_px"]:
        return [feet]
    n = min(int(cfg["max_substeps"]), math.ceil(dist / cfg["substep_spacing_px"]))
    return [(prev[0] + (feet[0] - prev[0]) * i / n, prev[1] + (feet[1] - prev[1]) * i / n)
            for i in range(1, n + 1)]


# --- sinking (PLAN_deep_snow.md 2) -------------------------------------------------------------------
def _foot_materials(body, skin, cfg):
    """The material (or None) of each ground cell (mask_px) under his feet now: the posed points within the
    press height (press_height_frac) of his lowest point, put on the ground where the camera draws them. From
    the lowest point, not the ground: the run clip's feet never come that close to it."""
    import math

    import numpy as np

    import mesh_points
    from Support import mesh_ground_feet

    pack = skin.skin.pack
    scale = skin.height_px / max(pack.height_units, 1e-6)
    p = mesh_points.cloud(pack).posed(skin.skin.frame_index)
    z = p[:, 2] * scale
    q = p[z <= z.min() + cfg["press_height_frac"] * skin.height_px]
    yaw = math.radians(skin.yaw_deg())
    c, s = math.cos(yaw), math.sin(yaw)
    fx, fy = mesh_ground_feet(body)
    wx = fx + (q[:, 0] * c - q[:, 1] * s) * scale
    wy = fy - (q[:, 0] * s + q[:, 1] * c) * scale * _sin_elev()
    grid = int(cfg["mask_px"])
    cells = np.unique(np.stack([wx // grid, wy // grid], axis=1).astype(np.int64), axis=0)
    return [material_at((cx + 0.5) * grid, (cy + 0.5) * grid) for cx, cy in cells]


def _mean(names, key, default, cfg):
    """The mean of materials.<name>.<key> over `names` (None, or a material without it: `default`)."""
    mats = cfg["materials"]
    return sum(mats[n].get(key, default) if n is not None else default for n in names) / len(names)


def update_sink(body, dt):
    """Advance body.sink_px toward the ground under his feet: eased at sink_rate_px_s; airborne 0; the
    first frame down and a teleport (> teleport_px) snap. Also body.ground_speed_mul, the mean speed_mul
    under his feet (PLAN_deep_snow.md 3; conditions.speed_of reads it). Mesh bodies; sprite bodies: step 5."""
    import math

    from Support import mesh_ground_feet

    skin = getattr(body, "mesh_skin", None)
    if not enabled or skin is None:
        body.sink_px = 0.0
        body.ground_speed_mul = 1.0
        body._sink_feet = body._climb = None
        return
    cfg = config()
    if body.airborne:
        body.sink_px = 0.0
        body._sink_feet = body._climb = None   # the first frame down snaps, or land() sets the depth
        return
    feet = mesh_ground_feet(body)
    names = _foot_materials(body, skin, cfg)
    body._sink_goal = _mean(names, "sink_frac", 0.0, cfg) * skin.height_px
    body.ground_speed_mul = _mean(names, "speed_mul", 1.0, cfg)
    goal = getattr(body, "_sink_goal", 0.0)
    prev = getattr(body, "_sink_feet", None)
    climb = body._climb
    if climb is not None:                      # climbing out of a landing: by time, eased; slower
        if not climb.pop("fresh", False):      # the landing frame keeps the landing sink
            climb["t"] += dt if dt and dt > 0 else 0.0
        k = min(climb["t"] / climb["dur"], 1.0) if climb["dur"] > 0 else 1.0
        body.sink_px = goal + (climb["from"] - goal) * 0.5 * (1.0 + math.cos(math.pi * k))
        body.ground_speed_mul *= cfg["climb_speed_mul"]
        if k >= 1.0:
            body._climb = None
    elif prev is None or math.hypot(feet[0] - prev[0], feet[1] - prev[1]) > cfg["teleport_px"]:
        body.sink_px = goal
    else:
        step = cfg["sink_rate_px_s"] * (dt if dt and dt > 0 else 0.0)
        body.sink_px += max(-step, min(step, goal - body.sink_px))
    body._sink_feet = feet
    name = material_at(*feet)
    tint = cfg["materials"][name].get("shadow") if name is not None else None
    body.sink_tint = tuple(tint) if tint else (1.0, 1.0, 1.0)


def _sprite_body(sprite):
    """A body drawn as a sprite (no mesh) that walks: an Entity with a hitbox, not a flat ground piece."""
    from Entity import Entity

    return isinstance(sprite, Entity) and hasattr(sprite, "hitbox")


def _sprite_feet(sprite, prev, feet, dt, cfg, origin, texel):
    """Sprite bodies: one foot every `sprite.stride` × body height walked, alternating sides, along the
    move. Returns the feet for backend.print_feet (contact texels)."""
    import math

    sc = cfg["sprite"]
    state = contact.walked.setdefault(id(sprite), [0.0, 1])
    if prev is None:
        return []
    mx, my = feet[0] - prev[0], (feet[1] - prev[1]) / _sin_elev()     # ground px
    dist = math.hypot(mx, my)
    if dist > cfg["teleport_px"] or dt <= 0 or dist / dt < sc["min_speed_px_s"]:
        state[0] = 0.0
        return []
    image = getattr(sprite, "image", None)             # the figure, not the padded frame (as Player.py:824)
    body_h = float(image.get_bounding_rect().height if image is not None else sprite.rect.height)
    shape = sc["shape_scale"].get(getattr(sprite, "foot", None) or "boot", 1.0)
    stride = sc["stride"] * body_h
    ux, uy = mx / dist, my / dist
    out = []
    state[0] += dist
    while state[0] >= stride:
        state[0] -= stride
        back = state[0]                                   # this foot fell `back` px behind the feet now
        side = sc["side_offset"] * body_h * state[1]
        gx = -ux * back - uy * side                       # ground offset from the feet
        gy = -uy * back + ux * side
        wx, wy = feet[0] + gx, feet[1] + gy * _sin_elev()
        out.append((((wx - origin[0]) / texel, (wy - origin[1]) / texel), (ux, uy),
                    sc["foot_len"] * body_h * shape / 2 / texel, sc["foot_wid"] * body_h * shape / 2 / texel,
                    sc["depth"]))
        state[1] = -state[1]
    return out


def before_ground(group, focus):
    """The contact pass: every mesh body near the ground, seen from below, into a camera-local texture.
    Runs once per frame before the ground draw (YsortCameraGroup.custom_draw)."""
    backend = group.backend
    contact.group = group                       # the y-sort group (spray goes in it)
    contact.target = None
    contact.bodies = []
    if not enabled or not getattr(backend, "supports_prints", False):
        return
    from Support import mesh_ground_feet

    cfg = config()
    texel = int(cfg["texel_px"])
    margin = int(cfg["view_margin_px"])
    view_w, view_h = backend.get_size()
    ox = (int(group.offset.x) - margin) // texel * texel
    oy = (int(group.offset.y) - margin) // texel * texel
    w = -(-(view_w + 2 * margin) // texel)
    h = -(-(view_h + 2 * margin) // texel)
    target = backend.print_target("contact", w, h)
    if target is None:
        return
    reach = pygame.Rect(ox, oy, w * texel, h * texel)
    fogged = group._fogged_buildings()
    now = pygame.time.get_ticks()
    dt = (now - contact.ticks) / 1000.0 if contact.ticks is not None else 0.0
    contact.ticks = now
    last, contact.last_feet = contact.last_feet, {}
    sin_elev = _sin_elev()
    feet_stamps = []
    backend.begin_print(target)
    try:
        for sprite in group.sprites():
            skin = getattr(sprite, "mesh_skin", None)
            if skin is None and not _sprite_body(sprite):
                continue
            feet = mesh_ground_feet(sprite) if skin is not None else sprite.hitbox.midbottom
            prev = last.get(id(sprite))
            if getattr(sprite, "airborne", False):
                continue                    # not kept: landing starts fresh (no groove from the air down)
            contact.last_feet[id(sprite)] = feet
            if not reach.collidepoint(feet) or not takes_prints(material_at(*feet)):
                continue
            if fogged and group._in_fog(sprite, focus, fogged):
                continue
            if skin is None:
                feet_stamps += _sprite_feet(sprite, prev, feet, dt, cfg, (ox, oy), texel)
                contact.bodies.append((sprite, feet))
                continue
            press = cfg["press_height_frac"] * skin.height_px
            if cfg["sink_trench"]:              # option (PLAN_deep_snow.md 2): the sunk shins cut a trench
                press += getattr(sprite, "sink_px", 0.0)
            backend.set_print_press(press, cfg["press_curve"], texel)
            for x, y in _substeps(prev, feet, cfg):
                skin.draw(backend, (x - ox, y - oy), wearer=sprite)
            contact.bodies.append((sprite, feet))
        backend.print_feet(feet_stamps, sin_elev)
    finally:
        backend.end_print()
    contact.target, contact.origin, contact.texel, contact.backend = target, (ox, oy), texel, backend
    _model_step(group, backend, cfg, target, (ox, oy), texel)


# --- ground model (plan: 2. Ground model) ----------------------------------------------------------
# A map that follows the camera: N x N texels, world texel (x, y) at (x mod N, y mod N). Texels that scroll
# into the window are cleared. Method A (first version): depth = max(depth, contact * thickness), no fill.

class _Model:
    target = None
    window = None           # (x0, y0) world texel of the window's top-left, or None: clear all first
    mat = None              # material map uniforms for the backend


model = _Model()


def material_order():
    """Index 0 is no material; then the materials in footprints.json order (the backend's
    PRINT_MAX_MATERIALS - 1 at most)."""
    return [None] + list(config()["materials"])


def _material_map(backend, cfg, ox, oy, w_px, h_px):
    """Camera-local material indices at mask_px per texel, uploaded; the uniforms the passes need."""
    import numpy as np

    mask = int(cfg["mask_px"])
    mox, moy = ox // mask * mask, oy // mask * mask
    mw, mh = -(-(ox + w_px - mox) // mask), -(-(oy + h_px - moy) // mask)
    arr = np.zeros((mh, mw), dtype=np.uint8)
    order = material_order()
    limit = backend.PRINT_MAX_MATERIALS
    if len(order) > limit:
        raise ValueError(f"{len(order) - 1} materials in footprints.json: the shaders take {limit - 1}")
    for x0, y0, grid, mat in _masks:                     # masks first, rects over them
        if grid != mask:
            raise ValueError("a mask made at another mask_px")
        c0, r0 = (mox - x0) // mask, (moy - y0) // mask     # mask cell under arr[0, 0]
        a0, b0 = max(0, -c0), max(0, -r0)
        a1, b1 = min(mw, mat.shape[1] - c0), min(mh, mat.shape[0] - r0)
        if a1 > a0 and b1 > b0:
            part = mat[b0 + r0:b1 + r0, a0 + c0:a1 + c0]
            view = arr[b0:b1, a0:a1]
            np.copyto(view, part, where=part > 0)
    for rect, name in _surfaces:
        x0, y0 = max(0, (rect.left - mox) // mask), max(0, (rect.top - moy) // mask)
        x1, y1 = min(mw, -(-(rect.right - mox) // mask)), min(mh, -(-(rect.bottom - moy) // mask))
        if x1 > x0 and y1 > y0:
            arr[y0:y1, x0:x1] = order.index(name)
    backend.print_material_texture(arr)
    mats = cfg["materials"]
    pad = [0.0] * (limit - len(order))
    white = [(1.0, 1.0, 1.0)] * (limit - len(order))

    def col(name, key):
        return tuple(mats[name].get(key, (1.0, 1.0, 1.0))) if name else (1.0, 1.0, 1.0)

    return {
        "tex": backend._print_mat_tex, "origin": (mox, moy), "mask_px": mask, "size": (mw, mh),
        "thick": [float(mats[n].get("thickness_px", 0)) if n else 0.0 for n in order] + pad,
        "rim": [float(mats[n].get("rim_amount", 0.0)) if n else 0.0 for n in order] + pad,
        "shadow": [col(n, "shadow") for n in order] + white,
        "rimtint": [col(n, "rim") for n in order] + white,
    }


def _wrap(a, n, size):
    """[a, a + n) modulo size as at most two (start, length) intervals."""
    a %= size
    n = min(n, size)
    if a + n <= size:
        return [(a, n)]
    return [(a, size - a), (0, n - (size - a))]


def _scroll_clears(old, new, size):
    """Model rects (x, y, w, h) to clear when the window's top-left moves from `old` to `new` (texels)."""
    if old is None or abs(new[0] - old[0]) >= size or abs(new[1] - old[1]) >= size:
        return [(0, 0, size, size)]
    rects = []
    dx, dy = new[0] - old[0], new[1] - old[1]
    if dx:
        start = old[0] + size if dx > 0 else new[0]
        rects += [(x, 0, n, size) for x, n in _wrap(start, abs(dx), size)]
    if dy:
        start = old[1] + size if dy > 0 else new[1]
        rects += [(0, y, size, n) for y, n in _wrap(start, abs(dy), size)]
    return rects


# --- impacts (plan: addendum 2026-12-03) ------------------------------------------------------------
_impacts = []               # (world pos, crater radius px, strength 0..1) for the next model step


def impact(pos, blast_radius, strength):
    """A landing or blast at world `pos` (leap slam, meteor): a crater of blast_radius x crater.radius_frac,
    depth thickness x strength, with a raised ring. Stamped on the next frame, where the ground takes prints."""
    if not enabled:
        return
    radius = float(blast_radius) * config()["crater"]["radius_frac"]
    _impacts.append(((float(pos[0]), float(pos[1])), radius, max(0.0, min(1.0, float(strength))), 0.0))


def land(body, blast_radius, charge):
    """A leap slam lands (PLAN_deep_snow.md 4): where the ground under his feet has a landing_sink_frac he
    is buried to max(walking sink, landing_sink_frac x height x charge), a hole that deep is stamped at his
    feet, and he climbs back to the walking sink over climb_out_s x charge (update_sink). The material's
    spray flies up from the crater rim (5., spray.py)."""
    from Support import mesh_ground_feet

    skin = getattr(body, "mesh_skin", None)
    if not enabled or skin is None or charge <= 0:
        return
    cfg = config()
    feet = mesh_ground_feet(body)
    name = material_at(*feet)
    frac = cfg["materials"][name].get("landing_sink_frac", 0.0) if name is not None else 0.0
    if frac <= 0:
        return
    h = skin.height_px
    walking = _mean(_foot_materials(body, skin, cfg), "sink_frac", 0.0, cfg) * h
    sink = max(walking, frac * h * charge)
    body.sink_px, body._sink_goal, body._sink_feet = sink, walking, feet
    body._climb = {"from": sink, "t": 0.0, "dur": cfg["climb_out_s"] * charge, "fresh": True}
    _impacts.append(((float(feet[0]), float(feet[1])), cfg["hole_radius_frac"] * h, 1.0, sink))
    colour = cfg["materials"][name].get("spray")
    if colour is not None and contact.group is not None:
        import spray

        spray.burst(contact.group, feet, float(blast_radius) * cfg["crater"]["radius_frac"], charge, colour, cfg,
                    _sin_elev())


def _model_step(group, backend, cfg, target, origin, texel):
    n = int(cfg["map_texels"])
    mt = backend.print_float_target("model_a", n, channels=2)       # R dent, G raised ring
    if mt is None:
        model.target = None
        return
    view_w, view_h = backend.get_size()
    window = (int((group.offset.x + view_w / 2) // texel) - n // 2,
              int((group.offset.y + view_h / 2) // texel) - n // 2)
    if mt is not model.target:
        model.window = None
    backend.print_clear_rects(mt, _scroll_clears(model.window, window, n))
    model.target, model.window = mt, window
    ox, oy = origin
    model.mat = _material_map(backend, cfg, ox, oy, target["w"] * texel, target["h"] * texel)
    bx, by = (ox // texel) % n, (oy // texel) % n
    copies = [(bx, by), (bx - n, by), (bx, by - n), (bx - n, by - n)]
    backend.print_model_write_a(mt, target, copies, origin, texel, model.mat)
    if _impacts:
        crater = cfg["crater"]
        backend.print_craters(mt, list(_impacts), texel, _sin_elev(), crater["ring_height_frac"],
                              crater["ring_width_frac"], model.mat)
        _impacts.clear()


# --- draw (plan: 3. Draw) -----------------------------------------------------------------------------
capture_request = None      # screen rect: after_ground reads the screen before and after the overlay
capture_result = None       # (before, after, offset) for that rect
capture_bodies_request = None   # screen rect: read just before and just after the y-sorted bodies
capture_bodies_result = None    # (before, after, offset) for that rect: the difference is the bodies
_bodies_before = None


def _light_world():
    """The mesh light (PlayerMesh.draw's default light_dir: model space, +y up-screen) in world px axes
    (+y down-screen), normalised."""
    import inspect
    import math

    from player_mesh import PlayerMesh

    lx, ly, lz = inspect.signature(PlayerMesh.draw).parameters["light_dir"].default
    norm = math.sqrt(lx * lx + ly * ly + lz * lz)
    return lx / norm, -ly / norm, lz / norm


def after_ground(group):
    """Right after the ground chunks: the prints (overlay), then the contact debug view."""
    global capture_request, capture_result
    backend = group.backend
    if model.target is not None and contact.target is not None:
        import math

        from Settings import VIEW_ELEVATION_DEG

        cfg = config()
        before = backend.read_screen(capture_request) if capture_request else None
        if cfg["draw"] == "overlay":
            backend.print_overlay(model.target, (group.offset.x, group.offset.y), contact.texel,
                                  math.sin(math.radians(VIEW_ELEVATION_DEG)), _light_world(),
                                  cfg["relief_gain"], cfg["rim_blur_px"] / contact.texel, model.mat)
        if capture_request:
            capture_result = (before, backend.read_screen(capture_request), (group.offset.x, group.offset.y))
            capture_request = None
    if debug_layer is not None:                      # a test scene's picture over the ground (world px)
        surface, (wx, wy) = debug_layer
        backend.blit(surface, (wx - group.offset.x, wy - group.offset.y), cache_key=("footprints_debug", id(surface)))
    if contact.target is None or not debug_contact:
        return
    ox, oy = contact.origin
    t = contact.target
    backend.draw_print_debug(
        t, (ox - group.offset.x, oy - group.offset.y, t["w"] * contact.texel, t["h"] * contact.texel))


def before_bodies(group):
    """Right before the y-sorted bodies (shadows already down): a test scene's screen read."""
    global _bodies_before
    _bodies_before = group.backend.read_screen(capture_bodies_request) if capture_bodies_request else None


def after_bodies(group):
    """Right after the y-sorted bodies: the second read; with before_bodies's, capture_bodies_result."""
    global capture_bodies_request, capture_bodies_result, _bodies_before
    if capture_bodies_request and _bodies_before is not None:
        capture_bodies_result = (_bodies_before, group.backend.read_screen(capture_bodies_request),
                                 (group.offset.x, group.offset.y))
        capture_bodies_request = _bodies_before = None


def read_contact():
    """(array (h, w), origin world px, texel px) of the last contact pass, or None. Tests only: a GPU stall."""
    if contact.target is None:
        return None
    return contact.backend.read_print_target(contact.target), contact.origin, contact.texel


def read_model(ring=False):
    """(array (N, N), texel px): world texel (x, y) is at [y mod N, x mod N]; dent depth, or with `ring` the
    raised ring height. Tests only: a GPU stall."""
    if model.target is None:
        return None
    return contact.backend.read_print_target(model.target, channel=1 if ring else 0), contact.texel


def reset():
    """Off, no surfaces, nothing drawn; the model is cleared on its next use."""
    global enabled, debug_contact, debug_layer, capture_request, capture_result
    global capture_bodies_request, capture_bodies_result, _bodies_before
    enabled = False
    debug_contact = False
    debug_layer = None
    clear_surfaces()
    contact.target = None
    contact.bodies = []
    contact.last_feet, contact.walked, contact.ticks = {}, {}, None
    _impacts.clear()
    model.window = None
    capture_request = capture_result = None
    capture_bodies_request = capture_bodies_result = _bodies_before = None
