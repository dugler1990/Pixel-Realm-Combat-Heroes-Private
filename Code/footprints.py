"""Footprints: the prints bodies leave in the ground (docs/footprints/PLAN_footprints.md).

The contact pass, the ground model, craters, the overlay, and the test reads. Which material is where and
the settings: surfaces.py. Sinking, slowing, burial: sinking.py.
"""
from __future__ import annotations

import pygame

import sinking
import surfaces


# --- contact (plan: 1. Contact) --------------------------------------------------------------------
debug_contact = False       # draw the contact texture over the ground (red)
debug_layer = None          # (pygame surface, world top-left): drawn over the ground, for test scenes


class _Contact:
    target = None           # backend print target, or None
    origin = (0, 0)         # world px of texel (0, 0)
    texel = 2
    bodies = []             # (sprite, feet world) drawn this frame
    backend = None
    last_feet = {}          # id(sprite) -> feet world last frame (sub-steps, sprite strides)
    ticks = None            # pygame ticks of the last pass
    walked = {}             # id(sprite body) -> [px walked since its last foot, side +1 / -1]


contact = _Contact()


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
    mx, my = feet[0] - prev[0], (feet[1] - prev[1]) / surfaces.sin_elev()     # ground px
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
        wx, wy = feet[0] + gx, feet[1] + gy * surfaces.sin_elev()
        out.append((((wx - origin[0]) / texel, (wy - origin[1]) / texel), (ux, uy),
                    sc["foot_len"] * body_h * shape / 2 / texel, sc["foot_wid"] * body_h * shape / 2 / texel,
                    sc["depth"]))
        state[1] = -state[1]
    return out


def before_ground(group, focus):
    """The contact pass: every mesh body near the ground, seen from below, into a camera-local texture.
    Runs once per frame before the ground draw (YsortCameraGroup.custom_draw)."""
    backend = group.backend
    contact.target = None
    contact.bodies = []
    if not surfaces.enabled or not getattr(backend, "supports_prints", False):
        return
    from Support import mesh_ground_feet

    cfg = surfaces.config()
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
    sin_elev = surfaces.sin_elev()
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
            if not reach.collidepoint(feet) or not surfaces.takes_prints(surfaces.material_at(*feet)):
                continue
            if fogged and group._in_fog(sprite, focus, fogged):
                continue
            if skin is None:
                feet_stamps += _sprite_feet(sprite, prev, feet, dt, cfg, (ox, oy), texel)
                contact.bodies.append((sprite, feet))
                continue
            press = cfg["press_height_frac"] * skin.height_px
            if cfg["sink_trench"]:              # option (PLAN_deep_snow.md 2): the sunk shins cut a trench
                press += sinking.sink_px(sprite)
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


def _material_map(backend, cfg, ox, oy, w_px, h_px):
    """Camera-local material indices at mask_px per texel, uploaded; the uniforms the passes need."""
    mask = int(cfg["mask_px"])
    mox, moy = ox // mask * mask, oy // mask * mask
    mw, mh = -(-(ox + w_px - mox) // mask), -(-(oy + h_px - moy) // mask)
    order = surfaces.material_order()
    limit = backend.PRINT_MAX_MATERIALS
    if len(order) > limit:
        raise ValueError(f"{len(order) - 1} materials in footprints.json: the shaders take {limit - 1}")
    arr = surfaces.material_grid((mox, moy), (mw, mh), mask)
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
    if not surfaces.enabled:
        return
    radius = float(blast_radius) * surfaces.config()["crater"]["radius_frac"]
    _impacts.append(((float(pos[0]), float(pos[1])), radius, max(0.0, min(1.0, float(strength))), 0.0))


def hole(feet, radius, depth):
    """A hole `depth` px deep, `radius` px wide, at world `feet` (a buried landing, sinking.land): a second
    stamp over the landing's crater, no ring. Stamped on the next frame, as impact's."""
    if not surfaces.enabled:
        return
    _impacts.append(((float(feet[0]), float(feet[1])), radius, 1.0, depth))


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
        backend.print_craters(mt, list(_impacts), texel, surfaces.sin_elev(), crater["ring_height_frac"],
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

        cfg = surfaces.config()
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
    """No prints, nothing drawn; the model is cleared on its next use. The ground: surfaces.reset()."""
    global debug_contact, debug_layer, capture_request, capture_result
    global capture_bodies_request, capture_bodies_result, _bodies_before
    debug_contact = False
    debug_layer = None
    contact.target = None
    contact.bodies = []
    contact.last_feet, contact.walked, contact.ticks = {}, {}, None
    _impacts.clear()
    model.window = None
    capture_request = capture_result = None
    capture_bodies_request = capture_bodies_result = _bodies_before = None
