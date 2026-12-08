import ctypes
import math
import os

import numpy as np
import pygame
from OpenGL.GL import *
from OpenGL.GL.shaders import compileProgram, compileShader

from Settings import DISPLAY_FLAGS, RENDER_BACKEND
from benchmark_runtime import BENCHMARK_RUNTIME
from ImageCache import ImageCache
from mesh_boss import project_model_points


def _line_corners(start, end, width):
    """The four corners (along one side, then back the other) of a line `width` wide from `start`
    to `end`, both ends pushed out by half the width; None for a line of no length."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    if length == 0 or width <= 0:
        return None
    ux, uy = dx / length, dy / length
    h = width / 2.0
    nx, ny = -uy * h, ux * h
    ax, ay = start[0] - ux * h, start[1] - uy * h
    bx, by = end[0] + ux * h, end[1] + uy * h
    return ((ax + nx, ay + ny), (bx + nx, by + ny), (bx - nx, by - ny), (ax - nx, ay - ny))


class RenderBackend:
    def get_size(self) -> tuple[int, int]:
        raise NotImplementedError

    def begin_frame(self, clear_color=(0, 0, 0)):
        raise NotImplementedError

    def blit(self, surface, dest, *, flags=0, area=None, cache_key=None):
        raise NotImplementedError

    def fill(self, color, rect=None, flags=0):
        raise NotImplementedError

    def present(self):
        raise NotImplementedError

    @property
    def raw_surface(self) -> pygame.Surface | None:
        raise NotImplementedError

    def invalidate_texture(self, surface):
        """Drop any cached GPU texture for `surface`. No-op on backends without a cache."""
        pass

    def shutdown(self):
        """Release backend GPU resources. No-op on backends without any."""
        pass

    def resident_keys(self):
        """The keys of the textures kept resident for large surfaces (none without a GPU cache)."""
        return frozenset()

    def drop_resident_textures(self, keep=()):
        """Delete every resident texture whose key is not in `keep`. No-op without a GPU cache."""
        pass

    # Footprints print mode (GPUBackend only). Callers check this before using print_target & co.
    supports_prints = False

    def set_mesh_clip(self, height_px=0.0, line_px=0.0, tint=(1.0, 1.0, 1.0)):
        """A sunk mesh is cut at the ground (GPUBackend). No-op on backends that draw no meshes."""
        pass

    def blit_top(self, surface, dest, rows, *, cache_key=None):
        """The top `rows` rows of `surface` at `dest` (a sprite body sunk in deep ground,
        sinking.sprite_cut). The GPU backend crops its resident texture instead."""
        width, height = surface.get_size()
        rows = min(int(rows), height)
        if width > 0 and rows > 0:
            self.blit(surface, dest, area=(0, 0, width, rows))

    def draw_rect(self, color, rect, width=0):
        rect = pygame.Rect(rect)
        tmp = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(tmp, color, tmp.get_rect(), width)
        self.blit(tmp, rect.topleft)

    def draw_line(self, color, start, end, width=1):
        """A straight line `width` px wide from `start` to `end` (screen px), square ends reaching
        half its width past both, so lines meeting at an angle leave no notch."""
        corners = _line_corners(start, end, width)
        if corners is None:
            return
        xs, ys = [c[0] for c in corners], [c[1] for c in corners]
        left, top = math.floor(min(xs)), math.floor(min(ys))
        tmp = pygame.Surface((math.ceil(max(xs)) - left + 1, math.ceil(max(ys)) - top + 1), pygame.SRCALPHA)
        pygame.draw.polygon(tmp, color, [(x - left, y - top) for x, y in corners])
        self.blit(tmp, (left, top))

    def draw_circle(self, color, center, radius, width=0):
        size = (radius * 2, radius * 2)
        tmp = pygame.Surface(size, pygame.SRCALPHA)
        pygame.draw.circle(tmp, color, (radius, radius), radius, width)
        self.blit(tmp, (center[0] - radius, center[1] - radius))

    def blit_scaled(self, surface, dest_rect, *, cache_key=None):
        """Blit `surface` stretched smoothly over `dest_rect` (screen px).

        Generic version: smooth-scale just the part that lands on screen, on the CPU, and
        blit that. The GPU backend stretches the resident texture instead.
        """
        dest = pygame.Rect(dest_rect)
        src_w, src_h = surface.get_size()
        if dest.width <= 0 or dest.height <= 0 or src_w == 0 or src_h == 0:
            return
        shown = dest.clip(pygame.Rect((0, 0), self.get_size()))
        if shown.width <= 0 or shown.height <= 0:
            return
        kx, ky = src_w / dest.width, src_h / dest.height
        # The source pixels under the part on screen, one wider each side to smooth from.
        left = max(0, int((shown.left - dest.left) * kx) - 1)
        top = max(0, int((shown.top - dest.top) * ky) - 1)
        right = min(src_w, math.ceil((shown.right - dest.left) * kx) + 1)
        bottom = min(src_h, math.ceil((shown.bottom - dest.top) * ky) + 1)
        piece = surface.subsurface((left, top, right - left, bottom - top))
        size = (round((right - left) / kx), round((bottom - top) / ky))
        at = (dest.left + round(left / kx), dest.top + round(top / ky))
        self.blit(pygame.transform.smoothscale(piece, size), at)

    def compose(self, size=None):
        """Offscreen SRCALPHA surface sized to `size` (default: full backend size).

        Caller draws onto it, then `backend.blit(surface, dest)` to composite.
        """
        return pygame.Surface(size or self.get_size(), pygame.SRCALPHA)


class CPUBackend(RenderBackend):
    def __init__(self, surface: pygame.Surface):
        self._surface = surface

    def get_size(self) -> tuple[int, int]:
        return self._surface.get_size()

    def begin_frame(self, clear_color=(0, 0, 0)):
        self._surface.fill(clear_color)

    def blit(self, surface, dest, *, flags=0, area=None, cache_key=None):
        if area is not None:
            self._surface.blit(surface, dest, area=area, special_flags=flags)
        else:
            self._surface.blit(surface, dest, special_flags=flags)

    def fill(self, color, rect=None, flags=0):
        if rect is not None:
            self._surface.fill(color, rect, special_flags=flags)
        else:
            self._surface.fill(color, special_flags=flags)

    def present(self):
        pygame.display.update()

    @property
    def raw_surface(self) -> pygame.Surface:
        return self._surface

    def draw_shadow(self, *args, **kwargs):
        pass

    def draw_light(self, *args, **kwargs):
        pass

    def begin_light_pass(self, *args, **kwargs):
        pass

    def end_light_pass(self, *args, **kwargs):
        pass

    def composite_lights(self, *args, **kwargs):
        pass

    def draw_grass_instances(self, *args, **kwargs):
        pass

    def build_grass_atlas(self, *args, **kwargs):
        pass

    @property
    def grass_atlas_ready(self) -> bool:
        return False

    def draw_smoke_instances(self, *args, **kwargs):
        pass

    def build_smoke_atlas(self, *args, **kwargs):
        return None, None

    @property
    def smoke_atlas_ready(self) -> bool:
        return False


# Batch vertex shader — per-vertex position (pixel coords), texcoord (atlas UV), tint.
# Only u_screen_size is a per-frame uniform; no per-sprite uniforms needed.
_VERTEX_SHADER = """
#version 330 core
layout(location = 0) in vec2 a_position;
layout(location = 1) in vec2 a_texcoord;
layout(location = 2) in vec4 a_tint;

uniform vec2 u_screen_size;

out vec2 v_texcoord;
out vec4 v_tint;

void main()
{
    vec2 ndc = vec2(
        a_position.x / u_screen_size.x * 2.0 - 1.0,
        1.0 - a_position.y / u_screen_size.y * 2.0
    );
    gl_Position = vec4(ndc, 0.0, 1.0);
    v_texcoord = a_texcoord;
    v_tint = a_tint;
}
"""

_FRAGMENT_SHADER = """
#version 330 core
in vec2 v_texcoord;
in vec4 v_tint;

uniform sampler2D u_tex;

out vec4 frag_color;

void main()
{
    frag_color = texture(u_tex, v_texcoord) * v_tint;
}
"""

# --- Instanced grass blade pipeline (Phase A proof) -------------------------
# Each blade is one instanced quad. The vertex shader rotates the quad around
# its center by a per-instance angle — this is the whole point: per-blade
# rotation happens on the GPU instead of CPU pygame.transform.rotate.
# Per-vertex: a_corner (unit quad in [-0.5, +0.5], divisor 0).
# Per-instance (divisor 1): center px, halfsize px, angle rad, uv rect, tint.
_GRASS_VERTEX_SHADER = """
#version 330 core
layout(location = 3) in vec2  a_corner;    // unit quad [-0.5, +0.5]
layout(location = 4) in vec2  a_center;    // blade center, screen px
layout(location = 5) in vec2  a_halfsize;  // half blade size, px
layout(location = 6) in float a_angle;     // radians
layout(location = 7) in vec4  a_uvrect;    // (u0, v0, u1, v1)
layout(location = 8) in vec4  a_tint;

uniform vec2 u_screen_size;

out vec2 v_texcoord;
out vec4 v_tint;

void main()
{
    vec2 local = a_corner * (a_halfsize * 2.0);
    float c = cos(a_angle);
    float s = sin(a_angle);
    // CCW in screen space (y-down) to match pygame.transform.rotate sign.
    vec2 rot = vec2(c * local.x + s * local.y, -s * local.x + c * local.y);
    vec2 px = a_center + rot;
    vec2 ndc = vec2(
        px.x / u_screen_size.x * 2.0 - 1.0,
        1.0 - px.y / u_screen_size.y * 2.0
    );
    gl_Position = vec4(ndc, 0.0, 1.0);
    vec2 t = a_corner + 0.5;                       // [-0.5,0.5] -> [0,1]
    v_texcoord = mix(a_uvrect.xy, a_uvrect.zw, t); // top corner -> v0
    v_tint = a_tint;
}
"""

_GRASS_FRAGMENT_SHADER = _FRAGMENT_SHADER  # identical: texture(u_tex, uv) * tint

_GRASS_INST_FLOATS = 13  # center(2) + halfsize(2) + angle(1) + uvrect(4) + tint(4)

_DEFAULT_BLEND_FUNC = (GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
_BLEND_FUNC_OVERRIDES = {
    pygame.BLEND_RGBA_ADD: (GL_ONE, GL_ONE),
    pygame.BLEND_RGB_MULT: (GL_DST_COLOR, GL_ZERO),
}

# Vertex layout: (x, y, u, v, r, g, b, a) — 8 floats × 4 bytes = 32 bytes stride.
# Two triangles per quad = 6 vertices × 8 floats = 48 floats per sprite.
_FLOATS_PER_VERT = 8
_VERTS_PER_QUAD = 6
_FLOATS_PER_QUAD = _FLOATS_PER_VERT * _VERTS_PER_QUAD  # 48
_MAX_BATCH_SIZE = 2048
_BATCH_BUF_FLOATS = _MAX_BATCH_SIZE * _FLOATS_PER_QUAD
_BATCH_BUF_BYTES = _BATCH_BUF_FLOATS * ctypes.sizeof(GLfloat)

# The sprite atlas (GPUBackend._atlas_pack). Sprites over _ATLAS_MAX_SPRITE px on a side
# (ground chunks, roofs, screen overlays) draw from their own texture instead.
_ATLAS_MAX_SIZE = 4096
_ATLAS_MAX_SPRITE = 512
_ATLAS_PAD = 1
_ATLAS_SHELF_STEP = 16


# Mesh boss: orthographic 3D pass composited into the sprite stream.
_MESH_VERTEX_SHADER = """
#version 330 core
layout(location = 0) in vec3 a_position;
layout(location = 1) in vec3 a_normal;
layout(location = 2) in vec2 a_texcoord;

uniform vec2  u_screen_size;
uniform vec2  u_origin;
uniform vec3  u_pivot;
uniform float u_scale;
uniform float u_yaw;
uniform float u_elev;

out vec2 v_texcoord;
out vec3 v_normal;
out float v_h;          // true px above the ground (the sink clip)

void main()
{
    float cy = cos(u_yaw), sy = sin(u_yaw);
    vec3 p = a_position - u_pivot;
    p = vec3(p.x * cy - p.y * sy, p.x * sy + p.y * cy, p.z);
    vec3 n = a_normal;
    n = vec3(n.x * cy - n.y * sy, n.x * sy + n.y * cy, n.z);

    float ce = cos(u_elev), se = sin(u_elev);
    float sx = p.x * u_scale;
    float sy_ = -(p.z * ce + p.y * se) * u_scale;
    float depth = (p.y * ce - p.z * se);

    vec2 pix = u_origin + vec2(sx, sy_);
    vec2 ndc = vec2(pix.x / u_screen_size.x * 2.0 - 1.0,
                    1.0 - pix.y / u_screen_size.y * 2.0);
    gl_Position = vec4(ndc, clamp(depth * 0.25, -0.99, 0.99), 1.0);
    v_texcoord = a_texcoord;
    v_normal = n;
    v_h = p.z * u_scale;
}
"""

_MESH_FRAGMENT_SHADER = """
#version 330 core
in vec2 v_texcoord;
in vec3 v_normal;
in float v_h;

uniform sampler2D u_tex;
uniform vec3  u_light_dir;
uniform float u_ambient;
uniform vec4  u_tint;
// Sunk in snow (PLAN_deep_snow 2): nothing below u_clip_h true px is drawn; a band u_clip_line px above
// the cut takes u_clip_tint (the snow's shadow), so it reads as snow, not a stencil. 0 = off.
uniform float u_clip_h;
uniform float u_clip_line;
uniform vec3  u_clip_tint;

out vec4 frag_color;

void main()
{
    if (u_clip_h > 0.0 && v_h < u_clip_h) discard;
    vec4 base = texture(u_tex, v_texcoord);
    if (base.a < 0.01) discard;
    float lam = max(dot(normalize(v_normal), normalize(u_light_dir)), 0.0);
    float lit = u_ambient + (1.0 - u_ambient) * lam;
    frag_color = vec4(base.rgb * lit, base.a) * u_tint;
    if (u_clip_h > 0.0 && v_h < u_clip_h + u_clip_line) frag_color.rgb *= u_clip_tint;
}
"""

_MESH_SKIN_VERTEX_SHADER = """
#version 330 core
layout(location = 0) in vec3 a_position;
layout(location = 1) in vec3 a_normal;
layout(location = 2) in vec2 a_texcoord;
layout(location = 3) in vec4 a_weights;
layout(location = 4) in uvec4 a_joints;

uniform vec2  u_screen_size;
uniform vec2  u_origin;
uniform vec3  u_pivot;
uniform float u_scale;
uniform float u_yaw;
uniform float u_elev;
uniform sampler2D u_bones;
uniform int u_frame;
uniform int u_slot;     // added to every joint: 0 for a body or a worn piece; a rigid pack's slot in the pose

out vec2 v_texcoord;
out vec3 v_normal;
out float v_h;          // true px above the ground (the sink clip)

mat4 bone_at(int id) {
    int x = id * 4;
    return mat4(
        texelFetch(u_bones, ivec2(x,     u_frame), 0),
        texelFetch(u_bones, ivec2(x + 1, u_frame), 0),
        texelFetch(u_bones, ivec2(x + 2, u_frame), 0),
        texelFetch(u_bones, ivec2(x + 3, u_frame), 0)
    );
}

void main()
{
    mat4 skin = bone_at(int(a_joints.x) + u_slot) * a_weights.x
              + bone_at(int(a_joints.y) + u_slot) * a_weights.y
              + bone_at(int(a_joints.z) + u_slot) * a_weights.z
              + bone_at(int(a_joints.w) + u_slot) * a_weights.w;
    vec3 skinned = (skin * vec4(a_position, 1.0)).xyz;
    vec3 sn = mat3(skin) * a_normal;

    float cy = cos(u_yaw), sy = sin(u_yaw);
    vec3 p = skinned - u_pivot;
    p = vec3(p.x * cy - p.y * sy, p.x * sy + p.y * cy, p.z);
    vec3 n = sn;
    n = vec3(n.x * cy - n.y * sy, n.x * sy + n.y * cy, n.z);

    float ce = cos(u_elev), se = sin(u_elev);
    float sx = p.x * u_scale;
    float sy_ = -(p.z * ce + p.y * se) * u_scale;
    float depth = (p.y * ce - p.z * se);

    vec2 pix = u_origin + vec2(sx, sy_);
    vec2 ndc = vec2(pix.x / u_screen_size.x * 2.0 - 1.0,
                    1.0 - pix.y / u_screen_size.y * 2.0);
    gl_Position = vec4(ndc, clamp(depth * 0.25, -0.99, 0.99), 1.0);
    v_texcoord = a_texcoord;
    v_normal = n;
    v_h = p.z * u_scale;
}
"""


# Footprints print mode (docs/footprints/PLAN_footprints.md, Contact): the skinned mesh seen from straight
# below into a contact texture. Same skinning as _MESH_SKIN_VERTEX_SHADER; position is the body's ground
# footprint in world px (world y = ground y * sin(elev)), divided by the texel size; h is the true height.
# No y flip: texel row = world y, so a readback and the draws index it the same way.
_PRINT_SKIN_VERTEX_SHADER = """
#version 330 core
layout(location = 0) in vec3 a_position;
layout(location = 3) in vec4 a_weights;
layout(location = 4) in uvec4 a_joints;

uniform vec2  u_target_size;
uniform vec2  u_origin;
uniform float u_texel;
uniform vec3  u_pivot;
uniform float u_scale;
uniform float u_yaw;
uniform float u_elev;
uniform sampler2D u_bones;
uniform int u_frame;
uniform int u_slot;     // added to every joint: 0 for a body or a worn piece; a rigid pack's slot in the pose

out float v_h;

mat4 bone_at(int id) {
    int x = id * 4;
    return mat4(
        texelFetch(u_bones, ivec2(x,     u_frame), 0),
        texelFetch(u_bones, ivec2(x + 1, u_frame), 0),
        texelFetch(u_bones, ivec2(x + 2, u_frame), 0),
        texelFetch(u_bones, ivec2(x + 3, u_frame), 0)
    );
}

void main()
{
    mat4 skin = bone_at(int(a_joints.x) + u_slot) * a_weights.x
              + bone_at(int(a_joints.y) + u_slot) * a_weights.y
              + bone_at(int(a_joints.z) + u_slot) * a_weights.z
              + bone_at(int(a_joints.w) + u_slot) * a_weights.w;
    vec3 skinned = (skin * vec4(a_position, 1.0)).xyz;
    float cy = cos(u_yaw), sy = sin(u_yaw);
    vec3 p = skinned - u_pivot;
    p = vec3(p.x * cy - p.y * sy, p.x * sy + p.y * cy, p.z);
    vec2 pix = (u_origin + vec2(p.x, -p.y * sin(u_elev)) * u_scale) / u_texel;
    gl_Position = vec4(pix / u_target_size * 2.0 - 1.0, 0.0, 1.0);
    v_h = p.z * u_scale;
}
"""

_PRINT_FRAGMENT_SHADER = """
#version 330 core
in float v_h;
uniform float u_press;
uniform float u_curve;
out vec4 frag_color;

void main()
{
    if (v_h > u_press) discard;
    float c = pow(clamp(1.0 - v_h / u_press, 0.0, 1.0), u_curve);
    frag_color = vec4(c, 0.0, 0.0, 1.0);
}
"""


# Footprints: material arrays in the print shaders (index 0 = none); footprints.py reads it off the backend.
PRINT_MAX_MATERIALS = 16

# Footprints quad passes: one vertex shader that places a unit quad over `u_rect` (target px, y = row).
_PRINT_QUAD_VERTEX_SHADER = """
#version 330 core
layout(location = 0) in vec2 a_corner;
uniform vec4 u_rect;
uniform vec2 u_target_size;
void main()
{
    vec2 pix = u_rect.xy + a_corner * u_rect.zw;
    gl_Position = vec4(pix / u_target_size * 2.0 - 1.0, 0.0, 1.0);
}
"""

# Shared by the model write and the overlay: the material (index into the u_ arrays) at a world position.
_PRINT_MATERIAL_GLSL = """
uniform sampler2D u_mat;
uniform vec2  u_mat_origin;
uniform float u_mask_px;
uniform ivec2 u_mat_size;
uniform float u_thick[""" + str(PRINT_MAX_MATERIALS) + """];
int material_at(vec2 world)
{
    ivec2 t = ivec2(floor((world - u_mat_origin) / u_mask_px));
    if (any(lessThan(t, ivec2(0))) || any(greaterThanEqual(t, u_mat_size))) return 0;
    return int(texelFetch(u_mat, t, 0).r * 255.0 + 0.5);
}
"""

# Sprite bodies: one foot (ellipse on the ground, squashed by sin elev on screen) into the contact map.
# Centre and sizes in contact texels; closeness = depth * sqrt(1 - r^2), a rounded sole. Blend MAX.
_PRINT_FOOT_FRAGMENT_SHADER = """
#version 330 core
uniform vec2  u_centre;
uniform vec2  u_dir;
uniform vec2  u_half;      // half length (along u_dir), half width, ground texels
uniform float u_sin_elev;
uniform float u_depth;
out vec4 frag_color;
void main()
{
    vec2 d = gl_FragCoord.xy - u_centre;
    d.y /= u_sin_elev;
    vec2 q = vec2(dot(d, u_dir), dot(d, vec2(-u_dir.y, u_dir.x))) / u_half;
    float r2 = dot(q, q);
    if (r2 >= 1.0) discard;
    frag_color = vec4(u_depth * sqrt(1.0 - r2), 0.0, 0.0, 1.0);
}
"""

# Impact crater (plan addendum): a ground disc of radius R (ellipse on screen). R channel: depth
# thickness * strength * cosine bowl; G channel: a raised ring past the rim, thickness * ring_h, ring_w * R
# wide. Centre in model texels (one wrap copy per draw), sizes in world px. Blend MAX.
_PRINT_CRATER_FRAGMENT_SHADER = """
#version 330 core
uniform vec2  u_centre;        // model texels, this copy
uniform vec2  u_centre_world;  // world px
uniform float u_texel;
uniform float u_sin_elev;
uniform float u_radius;        // ground px
uniform float u_strength;
uniform float u_depth_px;      // > 0: a hole this deep (true px), no ring; 0: the centre's thickness x strength
uniform float u_ring_h;
uniform float u_ring_w;
""" + _PRINT_MATERIAL_GLSL + """
out vec4 frag_color;
void main()
{
    vec2 d = (gl_FragCoord.xy - u_centre) * u_texel;           // world px from the centre
    // each pixel says only whether it takes a crater; how deep comes from the centre's material
    if (u_thick[material_at(u_centre_world + d)] <= 0.0) discard;
    float th = u_thick[material_at(u_centre_world)];
    float full = u_depth_px > 0.0 ? u_depth_px : th * u_strength;
    float ring_h = u_depth_px > 0.0 ? 0.0 : th * u_ring_h;
    float r = length(vec2(d.x, d.y / u_sin_elev)) / u_radius;
    float depth = r < 1.0 ? full * 0.5 * (1.0 + cos(3.14159265 * r)) : 0.0;
    float ring = (r >= 1.0 && r < 1.0 + u_ring_w) ? ring_h * sin(3.14159265 * (r - 1.0) / u_ring_w) : 0.0;
    if (depth <= 0.0 && ring <= 0.0) discard;
    frag_color = vec4(depth, ring, 0.0, 1.0);
}
"""

# Method A write: model = max(model, contact * thickness). Drawn as the contact rect placed in the model
# map (several copies at -N offsets so the wrap is handled by clipping). Blend MAX.
_PRINT_MODEL_A_FRAGMENT_SHADER = """
#version 330 core
uniform sampler2D u_contact;
uniform vec2  u_copy;
uniform vec2  u_contact_origin;
uniform float u_texel;
""" + _PRINT_MATERIAL_GLSL + """
out vec4 frag_color;
void main()
{
    ivec2 c = ivec2(floor(gl_FragCoord.xy - u_copy));
    float k = texelFetch(u_contact, c, 0).r;
    if (k <= 0.0) discard;
    float th = u_thick[material_at(u_contact_origin + (vec2(c) + 0.5) * u_texel)];
    if (th <= 0.0) discard;
    frag_color = vec4(k * th, 0.0, 0.0, 1.0);
}
"""

# Overlay: one quad over the screen after the ground, blend 2x multiply (0.5 = unchanged; pixels with
# no print are discarded, so they stay exactly as drawn).
# Depth d (true px, dent) from the model map; light from its slope; shadow tint by d / thickness; a rim
# from a ring average of d around the pixel. World y px are ground y * sin(elev): slopes in y * sin(elev).
_PRINT_OVERLAY_FRAGMENT_SHADER = """
#version 330 core
uniform sampler2D u_model;
uniform int   u_N;
uniform vec2  u_offset;
uniform float u_win_h;
uniform float u_texel;
uniform float u_sin_elev;
uniform vec3  u_light;
uniform float u_relief;
uniform float u_rim_r;
uniform vec3  u_shadow[""" + str(PRINT_MAX_MATERIALS) + """];
uniform vec3  u_rimtint[""" + str(PRINT_MAX_MATERIALS) + """];
uniform float u_rim[""" + str(PRINT_MAX_MATERIALS) + """];
""" + _PRINT_MATERIAL_GLSL + """
out vec4 frag_color;
float depth_at(ivec2 w)
{
    // R: dent depth; G: raised ring (impacts), counted only where nothing is dented: depth < 0 = above.
    ivec2 m = ivec2(((w.x % u_N) + u_N) % u_N, ((w.y % u_N) + u_N) % u_N);
    vec2 rg = texelFetch(u_model, m, 0).rg;
    return rg.r > 0.0 ? rg.r : -rg.g;
}
void main()
{
    // Untouched pixels are not written at all: 0.5 in an 8-bit target is 128/255, which brightens by 1.
    vec2 world = u_offset + vec2(gl_FragCoord.x, u_win_h - gl_FragCoord.y);
    int mat = material_at(world);
    float th = u_thick[mat];
    if (th <= 0.0) discard;
    ivec2 w = ivec2(floor(world / u_texel));
    float d = depth_at(w);
    float ring = 0.0;
    for (int i = 0; i < 8; i++) {
        float a = float(i) * 0.785398;
        ring += depth_at(w + ivec2(round(vec2(cos(a), sin(a)) * u_rim_r)));
    }
    ring /= 8.0;
    if (d == 0.0 && ring == 0.0) discard;
    float gx = (depth_at(w + ivec2(1, 0)) - depth_at(w - ivec2(1, 0))) / (2.0 * u_texel);
    float gy = (depth_at(w + ivec2(0, 1)) - depth_at(w - ivec2(0, 1))) / (2.0 * u_texel) * u_sin_elev;
    vec3 n = normalize(vec3(gx, gy, 1.0));
    float lit = mix(1.0, max(dot(n, u_light), 0.0) / u_light.z, u_relief);
    vec3 f = vec3(lit);
    f *= mix(vec3(1.0), u_shadow[mat], clamp(d / th, 0.0, 1.0));
    f *= mix(vec3(1.0), u_rimtint[mat], clamp(u_rim[mat] * (max(ring - d, 0.0) + max(-d, 0.0)) / th, 0.0, 1.0));
    frag_color = vec4(clamp(f * 0.5, 0.0, 1.0), 1.0);
}
"""


class GPUBackend(RenderBackend):
    """PyOpenGL batched sprite renderer. raw_surface is None by design."""

    def __init__(self, width, height):
        self._width = width
        self._height = height

        self._shader = compileProgram(
            compileShader(_VERTEX_SHADER, GL_VERTEX_SHADER),
            compileShader(_FRAGMENT_SHADER, GL_FRAGMENT_SHADER),
        )
        self._u_screen_size = glGetUniformLocation(self._shader, "u_screen_size")
        self._u_tex = glGetUniformLocation(self._shader, "u_tex")

        # VAO/VBO — dynamic batch buffer, pre-allocated for _MAX_BATCH_SIZE quads.
        # Stride: 8 floats (pos×2, uv×2, tint×4).
        self._vao = glGenVertexArrays(1)
        self._vbo = glGenBuffers(1)
        glBindVertexArray(self._vao)
        glBindBuffer(GL_ARRAY_BUFFER, self._vbo)
        glBufferData(GL_ARRAY_BUFFER, _BATCH_BUF_BYTES, None, GL_DYNAMIC_DRAW)
        stride = _FLOATS_PER_VERT * ctypes.sizeof(GLfloat)
        glEnableVertexAttribArray(0)
        glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, stride, ctypes.c_void_p(0))
        glEnableVertexAttribArray(1)
        glVertexAttribPointer(1, 2, GL_FLOAT, GL_FALSE, stride,
                              ctypes.c_void_p(2 * ctypes.sizeof(GLfloat)))
        glEnableVertexAttribArray(2)
        glVertexAttribPointer(2, 4, GL_FLOAT, GL_FALSE, stride,
                              ctypes.c_void_p(4 * ctypes.sizeof(GLfloat)))
        glBindBuffer(GL_ARRAY_BUFFER, 0)
        glBindVertexArray(0)

        self._texture = self._make_texture()
        # The sprite atlas: every ImageCache surface is copied in the first time it is drawn
        # (_atlas_uv_for), so sprites batch into a few draw calls a frame.
        self._atlas_size = min(_ATLAS_MAX_SIZE, int(glGetIntegerv(GL_MAX_TEXTURE_SIZE)))
        self._atlas_texture = self._make_texture(
            np.zeros((self._atlas_size, self._atlas_size, 4), dtype=np.uint8),
            self._atlas_size, self._atlas_size,
        )
        self._atlas_uv = {}        # id(ImageCache surface) -> (u0, v0, u1, v1)
        self._atlas_shelves = {}   # shelf height -> [next free x, shelf y]
        self._atlas_top = _ATLAS_PAD
        self._atlas_full_logged = False
        white = pygame.Surface((1, 1), pygame.SRCALPHA)
        white.fill((255, 255, 255, 255))
        u0, v0, u1, v1 = self._atlas_pack(white)
        # fill() draws this texel tinted, sampled at its centre so nearest filtering never
        # reaches the padding beside it: fills batch with the sprites.
        self._white_uv = ((u0 + u1) / 2, (v0 + v1) / 2) * 2
        self._large_cache: dict[int, int] = {}  # id(surface) → GL texture handle

        # Batch state
        self._batch_verts = np.zeros(_BATCH_BUF_FLOATS, dtype=np.float32)
        self._batch_count = 0
        self._batch_texture = None

        # Per-frame blit batching diagnostics. A blit only batches (no draw call of its own)
        # when it draws from the atlas; the other two paths each force a flush. Reset each present().
        self._blit_atlas = 0          # ImageCache surface -> atlas, batched
        self._blit_flush_keyed = 0    # cache_key but not ImageCache (large or changing surfaces)
        self._blit_flush_nokey = 0    # no cache_key -> re-uploaded on every draw
        self.last_blit_stats = (0, 0, 0)

        self._init_grass_pipeline()
        self._init_smoke_pipeline()
        self._init_light_pipeline()

        glEnable(GL_BLEND)
        glBlendFunc(*_DEFAULT_BLEND_FUNC)
        glViewport(0, 0, width, height)
        self._mesh_shader = None
        self._mesh_skin_shader = None
        self._print_shader = None
        self._print_targets = {}      # name -> {"fbo", "tex", "w", "h"}
        self._printing = None         # the target bound between begin_print and end_print
        self._print_press = (1.0, 1.0, 1.0)
        renderer = glGetString(GL_RENDERER)
        vendor = glGetString(GL_VENDOR)
        if isinstance(renderer, bytes):
            renderer = renderer.decode("utf-8", "replace")
        if isinstance(vendor, bytes):
            vendor = vendor.decode("utf-8", "replace")
        print(f"[GL] VENDOR={vendor} RENDERER={renderer}", flush=True)

    @staticmethod
    def _make_texture(pixels=None, width=1, height=1):
        texture = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, texture)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
        if pixels is not None:
            glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, width, height, 0, GL_RGBA, GL_UNSIGNED_BYTE, pixels)
        glBindTexture(GL_TEXTURE_2D, 0)
        return texture

    def get_size(self) -> tuple[int, int]:
        return (self._width, self._height)

    def _push_batch(self, texture, dest_rect, tex_rect, tint=(1.0, 1.0, 1.0, 1.0)):
        if texture != self._batch_texture or self._batch_count >= _MAX_BATCH_SIZE:
            self._flush_batch()
            self._batch_texture = texture
        x, y, w, h = dest_rect
        u0, v0, u1, v1 = tex_rect
        r, g, b, a = tint
        i = self._batch_count * _FLOATS_PER_QUAD
        self._batch_verts[i:i + _FLOATS_PER_QUAD] = [
            x,     y,     u0, v0, r, g, b, a,
            x + w, y,     u1, v0, r, g, b, a,
            x + w, y + h, u1, v1, r, g, b, a,
            x,     y,     u0, v0, r, g, b, a,
            x + w, y + h, u1, v1, r, g, b, a,
            x,     y + h, u0, v1, r, g, b, a,
        ]
        self._batch_count += 1

    def _push_quad(self, texture, corners, uv_rect, tint=(1.0, 1.0, 1.0, 1.0)):
        """Like _push_batch but with 4 explicit corner (x,y) points (TL, TR, BR, BL),
        so the quad can be a sheared parallelogram (used for directional shadows)."""
        if texture != self._batch_texture or self._batch_count >= _MAX_BATCH_SIZE:
            self._flush_batch()
            self._batch_texture = texture
        tl, tr, br, bl = corners
        u0, v0, u1, v1 = uv_rect
        r, g, b, a = tint
        i = self._batch_count * _FLOATS_PER_QUAD
        self._batch_verts[i:i + _FLOATS_PER_QUAD] = [
            tl[0], tl[1], u0, v0, r, g, b, a,
            tr[0], tr[1], u1, v0, r, g, b, a,
            br[0], br[1], u1, v1, r, g, b, a,
            tl[0], tl[1], u0, v0, r, g, b, a,
            br[0], br[1], u1, v1, r, g, b, a,
            bl[0], bl[1], u0, v1, r, g, b, a,
        ]
        self._batch_count += 1

    def _flush_batch(self):
        if self._batch_count == 0:
            return
        n = self._batch_count
        data = self._batch_verts[:n * _FLOATS_PER_QUAD]

        glUseProgram(self._shader)
        glUniform2f(self._u_screen_size, float(self._width), float(self._height))
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, self._batch_texture)
        glUniform1i(self._u_tex, 0)
        glBindBuffer(GL_ARRAY_BUFFER, self._vbo)
        # Orphan the buffer before writing — avoids stalling on driver waiting for
        # the previous draw to finish reading it when there are multiple flushes/frame.
        glBufferData(GL_ARRAY_BUFFER, _BATCH_BUF_BYTES, None, GL_DYNAMIC_DRAW)
        glBufferSubData(GL_ARRAY_BUFFER, 0, data.nbytes, data)
        glBindVertexArray(self._vao)
        glDrawArrays(GL_TRIANGLES, 0, n * _VERTS_PER_QUAD)
        if BENCHMARK_RUNTIME.enabled and BENCHMARK_RUNTIME.metrics_enabled:
            BENCHMARK_RUNTIME.metrics.record_gpu_draw_call()
        glBindVertexArray(0)
        glBindTexture(GL_TEXTURE_2D, 0)
        glUseProgram(0)

        self._batch_count = 0
        self._batch_texture = None

    def begin_frame(self, clear_color=(0, 0, 0)):
        self._flush_batch()  # safety — should be 0 at frame start
        r, g, b = clear_color[:3]
        glClearColor(r / 255.0, g / 255.0, b / 255.0, 1.0)
        glClear(GL_COLOR_BUFFER_BIT)

    @staticmethod
    def _dest_topleft(dest):
        if hasattr(dest, "topleft"):
            return dest.topleft
        return (dest[0], dest[1])

    def _atlas_uv_for(self, surface):
        """Where `surface` sits in the atlas, or None. An ImageCache surface is packed the
        first time it is drawn; anything else draws from its own texture."""
        key = id(surface)
        uv = self._atlas_uv.get(key)
        if uv is None and ImageCache.holds(surface):
            uv = self._atlas_pack(surface)
            if uv is not None:
                self._atlas_uv[key] = uv
        return uv

    def _atlas_pack(self, surface):
        """Copy `surface` into the atlas's free space and return its uv; None when it is over
        _ATLAS_MAX_SPRITE on a side or the atlas is full.

        Shelf packing: a shelf holds sprites up to its height, in _ATLAS_SHELF_STEP steps, so
        the frames of one animation share shelves. Nothing is ever removed: ImageCache
        surfaces live for the whole run.
        """
        w, h = surface.get_size()
        if w > _ATLAS_MAX_SPRITE or h > _ATLAS_MAX_SPRITE:
            return None
        size = self._atlas_size
        shelf_h = -(-(h + _ATLAS_PAD) // _ATLAS_SHELF_STEP) * _ATLAS_SHELF_STEP
        shelf = self._atlas_shelves.get(shelf_h)
        if shelf is None or shelf[0] + w + _ATLAS_PAD > size:
            if self._atlas_top + shelf_h > size:
                if not self._atlas_full_logged:
                    self._atlas_full_logged = True
                    print(f"[ATLAS] full at {len(self._atlas_uv)} sprites; "
                          f"later ones draw one call each", flush=True)
                return None
            shelf = [_ATLAS_PAD, self._atlas_top]
            self._atlas_shelves[shelf_h] = shelf
            self._atlas_top += shelf_h
        x, y = shelf
        shelf[0] = x + w + _ATLAS_PAD
        pixels = pygame.image.tostring(surface.convert_alpha(), "RGBA", False)
        glBindTexture(GL_TEXTURE_2D, self._atlas_texture)
        glTexSubImage2D(GL_TEXTURE_2D, 0, x, y, w, h, GL_RGBA, GL_UNSIGNED_BYTE, pixels)
        glBindTexture(GL_TEXTURE_2D, 0)
        return (x / size, y / size, (x + w) / size, (y + h) / size)

    # --- instanced grass blade pipeline (Phase A proof) ---------------------

    def _init_grass_pipeline(self):
        self._grass_shader = compileProgram(
            compileShader(_GRASS_VERTEX_SHADER, GL_VERTEX_SHADER),
            compileShader(_GRASS_FRAGMENT_SHADER, GL_FRAGMENT_SHADER),
        )
        self._u_grass_screen = glGetUniformLocation(self._grass_shader, "u_screen_size")
        self._u_grass_tex = glGetUniformLocation(self._grass_shader, "u_tex")
        self._grass_atlas_texture = None
        self._grass_blade_uv_arr = None     # (n_blades, 4) float32
        self._grass_blade_half_arr = None   # (n_blades, 2) float32
        self._grass_inst_capacity = 0       # bytes currently allocated in instance VBO

        f = ctypes.sizeof(GLfloat)
        self._grass_vao = glGenVertexArrays(1)
        glBindVertexArray(self._grass_vao)

        # Static unit-corner quad (two triangles), centered pivot. Divisor 0.
        corners = np.array([
            -0.5, -0.5,  0.5, -0.5,  0.5, 0.5,
            -0.5, -0.5,  0.5,  0.5, -0.5, 0.5,
        ], dtype=np.float32)
        self._grass_corner_vbo = glGenBuffers(1)
        glBindBuffer(GL_ARRAY_BUFFER, self._grass_corner_vbo)
        glBufferData(GL_ARRAY_BUFFER, corners.nbytes, corners, GL_STATIC_DRAW)
        glEnableVertexAttribArray(3)
        glVertexAttribPointer(3, 2, GL_FLOAT, GL_FALSE, 2 * f, ctypes.c_void_p(0))
        glVertexAttribDivisor(3, 0)

        # Per-instance VBO (divisor 1). Layout matches _GRASS_INST_FLOATS.
        self._grass_inst_vbo = glGenBuffers(1)
        glBindBuffer(GL_ARRAY_BUFFER, self._grass_inst_vbo)
        istride = _GRASS_INST_FLOATS * f
        glEnableVertexAttribArray(4)  # a_center  @ 0
        glVertexAttribPointer(4, 2, GL_FLOAT, GL_FALSE, istride, ctypes.c_void_p(0))
        glVertexAttribDivisor(4, 1)
        glEnableVertexAttribArray(5)  # a_halfsize @ 2
        glVertexAttribPointer(5, 2, GL_FLOAT, GL_FALSE, istride, ctypes.c_void_p(2 * f))
        glVertexAttribDivisor(5, 1)
        glEnableVertexAttribArray(6)  # a_angle @ 4
        glVertexAttribPointer(6, 1, GL_FLOAT, GL_FALSE, istride, ctypes.c_void_p(4 * f))
        glVertexAttribDivisor(6, 1)
        glEnableVertexAttribArray(7)  # a_uvrect @ 5
        glVertexAttribPointer(7, 4, GL_FLOAT, GL_FALSE, istride, ctypes.c_void_p(5 * f))
        glVertexAttribDivisor(7, 1)
        glEnableVertexAttribArray(8)  # a_tint @ 9
        glVertexAttribPointer(8, 4, GL_FLOAT, GL_FALSE, istride, ctypes.c_void_p(9 * f))
        glVertexAttribDivisor(8, 1)

        glBindBuffer(GL_ARRAY_BUFFER, 0)
        glBindVertexArray(0)

    @property
    def grass_atlas_ready(self):
        return self._grass_atlas_texture is not None

    def build_grass_atlas(self, blade_surfaces):
        """Pack the (few, tiny) blade images into one dedicated GL texture once.
        Records per-blade UV rects and half-sizes for instance expansion."""
        if self._grass_atlas_texture is not None or not blade_surfaces:
            return
        PAD = 1
        sizes = [s.get_size() for s in blade_surfaces]
        atlas_w = sum(w + PAD for w, _ in sizes) + PAD
        atlas_h = max(h for _, h in sizes) + PAD * 2

        canvas = pygame.Surface((atlas_w, atlas_h), pygame.SRCALPHA)
        canvas.fill((0, 0, 0, 0))
        uvs, halves = [], []
        x = PAD
        for s, (w, h) in zip(blade_surfaces, sizes):
            canvas.blit(s, (x, PAD))  # colorkey'd black -> transparent on SRCALPHA
            uvs.append((x / atlas_w, PAD / atlas_h, (x + w) / atlas_w, (PAD + h) / atlas_h))
            halves.append((w / 2.0, h / 2.0))
            x += w + PAD

        pixels = pygame.image.tostring(canvas.convert_alpha(), "RGBA", False)
        self._grass_atlas_texture = self._make_texture()
        glBindTexture(GL_TEXTURE_2D, self._grass_atlas_texture)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, atlas_w, atlas_h, 0,
                     GL_RGBA, GL_UNSIGNED_BYTE, pixels)
        glBindTexture(GL_TEXTURE_2D, 0)
        self._grass_blade_uv_arr = np.asarray(uvs, dtype=np.float32)
        self._grass_blade_half_arr = np.asarray(halves, dtype=np.float32)

    def draw_grass_instances(self, raw, count, shade_amount):
        """raw: (count, 4) float array of [center_x, center_y, blade_id, angle_deg].
        Expands to the full instance layout (vectorized) and issues ONE
        glDrawArraysInstanced for the whole visible field."""
        if count == 0 or self._grass_atlas_texture is None:
            return
        raw = np.asarray(raw, dtype=np.float32)
        bid = raw[:, 2].astype(np.intp)
        deg = raw[:, 3]

        inst = np.empty((count, _GRASS_INST_FLOATS), dtype=np.float32)
        inst[:, 0:2] = raw[:, 0:2]                       # center
        inst[:, 2:4] = self._grass_blade_half_arr[bid]   # halfsize
        inst[:, 4] = np.deg2rad(deg)                     # angle
        inst[:, 5:9] = self._grass_blade_uv_arr[bid]     # uv rect
        c = np.clip(1.0 - (float(shade_amount) / 255.0) * (np.abs(deg) / 90.0), 0.0, 1.0)
        inst[:, 9] = c; inst[:, 10] = c; inst[:, 11] = c  # shade tint rgb
        inst[:, 12] = 1.0                                 # tint alpha
        data = inst.reshape(-1)

        self._flush_batch()  # keep grass behind sprites pushed later this frame
        glUseProgram(self._grass_shader)
        glUniform2f(self._u_grass_screen, float(self._width), float(self._height))
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, self._grass_atlas_texture)
        glUniform1i(self._u_grass_tex, 0)
        glBindVertexArray(self._grass_vao)
        glBindBuffer(GL_ARRAY_BUFFER, self._grass_inst_vbo)
        nbytes = data.nbytes
        if nbytes > self._grass_inst_capacity:
            self._grass_inst_capacity = nbytes
        glBufferData(GL_ARRAY_BUFFER, self._grass_inst_capacity, None, GL_DYNAMIC_DRAW)
        glBufferSubData(GL_ARRAY_BUFFER, 0, nbytes, data)
        glDrawArraysInstanced(GL_TRIANGLES, 0, _VERTS_PER_QUAD, count)
        glBindVertexArray(0)
        glBindBuffer(GL_ARRAY_BUFFER, 0)

    def _init_smoke_pipeline(self):
        """Reuse grass instanced shader; separate atlas + instance VBO for smoke puffs."""
        self._smoke_atlas_texture = None
        self._smoke_frame_uv_arr = None
        self._smoke_frame_half_arr = None
        self._smoke_inst_capacity = 0

        f = ctypes.sizeof(GLfloat)
        self._smoke_vao = glGenVertexArrays(1)
        glBindVertexArray(self._smoke_vao)

        corners = np.array([
            -0.5, -0.5,  0.5, -0.5,  0.5, 0.5,
            -0.5, -0.5,  0.5,  0.5, -0.5, 0.5,
        ], dtype=np.float32)
        self._smoke_corner_vbo = glGenBuffers(1)
        glBindBuffer(GL_ARRAY_BUFFER, self._smoke_corner_vbo)
        glBufferData(GL_ARRAY_BUFFER, corners.nbytes, corners, GL_STATIC_DRAW)
        glEnableVertexAttribArray(3)
        glVertexAttribPointer(3, 2, GL_FLOAT, GL_FALSE, 2 * f, ctypes.c_void_p(0))
        glVertexAttribDivisor(3, 0)

        self._smoke_inst_vbo = glGenBuffers(1)
        glBindBuffer(GL_ARRAY_BUFFER, self._smoke_inst_vbo)
        istride = _GRASS_INST_FLOATS * f
        glEnableVertexAttribArray(4)
        glVertexAttribPointer(4, 2, GL_FLOAT, GL_FALSE, istride, ctypes.c_void_p(0))
        glVertexAttribDivisor(4, 1)
        glEnableVertexAttribArray(5)
        glVertexAttribPointer(5, 2, GL_FLOAT, GL_FALSE, istride, ctypes.c_void_p(2 * f))
        glVertexAttribDivisor(5, 1)
        glEnableVertexAttribArray(6)
        glVertexAttribPointer(6, 1, GL_FLOAT, GL_FALSE, istride, ctypes.c_void_p(4 * f))
        glVertexAttribDivisor(6, 1)
        glEnableVertexAttribArray(7)
        glVertexAttribPointer(7, 4, GL_FLOAT, GL_FALSE, istride, ctypes.c_void_p(5 * f))
        glVertexAttribDivisor(7, 1)
        glEnableVertexAttribArray(8)
        glVertexAttribPointer(8, 4, GL_FLOAT, GL_FALSE, istride, ctypes.c_void_p(9 * f))
        glVertexAttribDivisor(8, 1)

        glBindBuffer(GL_ARRAY_BUFFER, 0)
        glBindVertexArray(0)

    @property
    def smoke_atlas_ready(self):
        return self._smoke_atlas_texture is not None

    def build_smoke_atlas(self, frame_surfaces):
        """Pack smoke frames into one GL texture; return (uvs, halves) for SmokeSystem."""
        if self._smoke_atlas_texture is not None or not frame_surfaces:
            if self._smoke_frame_uv_arr is not None:
                return self._smoke_frame_uv_arr, self._smoke_frame_half_arr
            return None, None
        PAD = 1
        sizes = [s.get_size() for s in frame_surfaces]
        atlas_w = sum(w + PAD for w, _ in sizes) + PAD
        atlas_h = max(h for _, h in sizes) + PAD * 2

        canvas = pygame.Surface((atlas_w, atlas_h), pygame.SRCALPHA)
        canvas.fill((0, 0, 0, 0))
        uvs, halves = [], []
        x = PAD
        for s, (w, h) in zip(frame_surfaces, sizes):
            canvas.blit(s, (x, PAD))
            uvs.append((x / atlas_w, PAD / atlas_h, (x + w) / atlas_w, (PAD + h) / atlas_h))
            halves.append((w / 2.0, h / 2.0))
            x += w + PAD

        pixels = pygame.image.tostring(canvas.convert_alpha(), "RGBA", False)
        self._smoke_atlas_texture = self._make_texture()
        glBindTexture(GL_TEXTURE_2D, self._smoke_atlas_texture)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, atlas_w, atlas_h, 0,
                     GL_RGBA, GL_UNSIGNED_BYTE, pixels)
        glBindTexture(GL_TEXTURE_2D, 0)
        self._smoke_frame_uv_arr = np.asarray(uvs, dtype=np.float32)
        self._smoke_frame_half_arr = np.asarray(halves, dtype=np.float32)
        return self._smoke_frame_uv_arr, self._smoke_frame_half_arr

    def draw_smoke_instances(self, instances, count):
        """instances: (count, 13) float32 — center, halfsize, angle(rad), uvrect, tint."""
        if count == 0 or self._smoke_atlas_texture is None:
            return
        data = np.asarray(instances[:count], dtype=np.float32).reshape(-1)

        self._flush_batch()
        glUseProgram(self._grass_shader)
        glUniform2f(self._u_grass_screen, float(self._width), float(self._height))
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, self._smoke_atlas_texture)
        glUniform1i(self._u_grass_tex, 0)
        glBindVertexArray(self._smoke_vao)
        glBindBuffer(GL_ARRAY_BUFFER, self._smoke_inst_vbo)
        nbytes = int(data.nbytes)
        if nbytes > self._smoke_inst_capacity:
            self._smoke_inst_capacity = nbytes
            glBufferData(GL_ARRAY_BUFFER, self._smoke_inst_capacity, None, GL_DYNAMIC_DRAW)
        glBufferSubData(GL_ARRAY_BUFFER, 0, nbytes, data)
        glDrawArraysInstanced(GL_TRIANGLES, 0, _VERTS_PER_QUAD, int(count))
        glBindVertexArray(0)
        glBindBuffer(GL_ARRAY_BUFFER, 0)
        glUseProgram(0)

    # --- day/night light-map (Phase L) -------------------------------------
    # An offscreen FBO is cleared to a time-of-day ambient, lights are drawn into
    # it additively (radial brush), then the whole scene is multiplied by it.

    def _init_light_pipeline(self):
        # Screen-sized color texture, linear-filtered for a smooth light-map.
        self._light_tex = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, self._light_tex)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, self._width, self._height, 0,
                     GL_RGBA, GL_UNSIGNED_BYTE, None)
        glBindTexture(GL_TEXTURE_2D, 0)

        self._light_fbo = glGenFramebuffers(1)
        glBindFramebuffer(GL_FRAMEBUFFER, self._light_fbo)
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0,
                               GL_TEXTURE_2D, self._light_tex, 0)
        status = glCheckFramebufferStatus(GL_FRAMEBUFFER)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        if status != GL_FRAMEBUFFER_COMPLETE:
            raise RuntimeError(f"light FBO incomplete: {status}")

        self._light_brush_tex = self._make_radial_brush()

    @staticmethod
    def _make_radial_brush(size=128, falloff=2.2):
        """Soft radial gradient (white center -> black edge), linear-filtered. The
        reusable light 'shape'; per-light color/intensity come from the draw tint."""
        coords = np.linspace(-1.0, 1.0, size, dtype=np.float32)
        xx, yy = np.meshgrid(coords, coords)
        d = np.sqrt(xx * xx + yy * yy)
        b = (np.clip(1.0 - d, 0.0, 1.0) ** falloff * 255.0).astype(np.uint8)
        rgba = np.ascontiguousarray(np.dstack([b, b, b, b]))
        tex = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, tex)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, size, size, 0, GL_RGBA, GL_UNSIGNED_BYTE, rgba)
        glBindTexture(GL_TEXTURE_2D, 0)
        return tex

    def begin_light_pass(self, ambient):
        """Bind the light FBO and clear it to the ambient darkness floor [0,1]."""
        self._flush_batch()  # commit any pending world draws to the default framebuffer
        glBindFramebuffer(GL_FRAMEBUFFER, self._light_fbo)
        glViewport(0, 0, self._width, self._height)
        a = max(0.0, min(1.0, float(ambient)))
        glClearColor(a, a, a, 1.0)
        glClear(GL_COLOR_BUFFER_BIT)
        glBlendFunc(GL_ONE, GL_ONE)  # additive accumulation of lights

    def draw_light(self, center, radius, color):
        """Add one radial light into the light-map. color is (r,g,b) with intensity
        already folded in (values may exceed 1; the RGBA8 target clamps)."""
        if radius <= 0:
            return
        cx, cy = center
        r = float(radius)
        dest_rect = (cx - r, cy - r, 2.0 * r, 2.0 * r)
        tint = (color[0], color[1], color[2], 1.0)
        self._push_batch(self._light_brush_tex, dest_rect, (0.0, 0.0, 1.0, 1.0), tint)

    def end_light_pass(self):
        self._flush_batch()  # flush accumulated light quads into the FBO
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        glViewport(0, 0, self._width, self._height)
        glBlendFunc(*_DEFAULT_BLEND_FUNC)

    def composite_lights(self):
        """Multiply the default framebuffer (the drawn world) by the light-map.
        tex_rect V is flipped because the FBO stores screen-top at v=1."""
        self._flush_batch()
        glBlendFunc(GL_DST_COLOR, GL_ZERO)
        self._push_batch(self._light_tex, (0, 0, self._width, self._height), (0.0, 1.0, 1.0, 0.0))
        self._flush_batch()
        glBlendFunc(*_DEFAULT_BLEND_FUNC)

    def draw_shadow(self, image, corners, cache_key, strength, rows=None):
        """Draw a dark, sheared silhouette of `image` (a directional shadow) at the
        4 given screen corners (TL, TR, BR, BL). Reuses the sprite's already-resident
        atlas / large-cache texture (no re-upload); scratch-uploads only as a fallback.
        tint=(0,0,0,strength) under default alpha blend -> darkens the ground by the
        sprite's alpha silhouette. `rows`: only the image's top rows (a body sunk in deep ground)."""
        if strength <= 0:
            return
        atlas_uv = self._atlas_uv_for(image)
        if atlas_uv is not None:
            texture, uv = self._atlas_texture, atlas_uv
        elif cache_key is not None and cache_key in self._large_cache:
            texture, uv = self._large_cache[cache_key], (0.0, 0.0, 1.0, 1.0)
        else:
            w, h = image.get_size()
            if w == 0 or h == 0:
                return
            pixels = pygame.image.tostring(image.convert_alpha(), "RGBA", False)
            texture, uv = self._texture, (0.0, 0.0, 1.0, 1.0)
            glBindTexture(GL_TEXTURE_2D, texture)
            glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, pixels)
            glBindTexture(GL_TEXTURE_2D, 0)

        if rows is not None and rows < image.get_height():
            u0, v0, u1, v1 = uv
            uv = (u0, v0, u1, v0 + (v1 - v0) * max(rows, 0) / image.get_height())
        self._push_quad(texture, corners, uv, (0.0, 0.0, 0.0, float(strength)))
        if texture != self._atlas_texture:
            # non-atlas (large-cache / scratch) can't batch with atlas draws — flush now
            self._flush_batch()

    def blit(self, surface, dest, *, flags=0, area=None, cache_key=None):
        src = surface.subsurface(area) if area is not None else surface
        width, height = src.get_size()
        if width == 0 or height == 0:
            return

        # area= draws a sub-rect, which an atlas uv (the whole surface) can't express.
        atlas_uv = self._atlas_uv_for(src) if area is None else None

        if atlas_uv is not None:
            self._blit_atlas += 1
            texture = self._atlas_texture
            tex_rect = atlas_uv
        elif cache_key is not None and area is None:
            self._blit_flush_keyed += 1
            texture = self._resident_texture(src, cache_key)
            tex_rect = (0.0, 0.0, 1.0, 1.0)
        else:
            # True scratch — no cache_key or area= (health bars, debug rects, etc.)
            # convert_alpha() normalizes both opaque and SRCALPHA surfaces to RGBA layout.
            self._blit_flush_nokey += 1
            texture = self._texture
            tex_rect = (0.0, 0.0, 1.0, 1.0)
            pixels = pygame.image.tostring(src.convert_alpha(), "RGBA", False)
            glBindTexture(GL_TEXTURE_2D, texture)
            glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, width, height, 0, GL_RGBA, GL_UNSIGNED_BYTE, pixels)
            glBindTexture(GL_TEXTURE_2D, 0)
            if BENCHMARK_RUNTIME.enabled and BENCHMARK_RUNTIME.metrics_enabled:
                BENCHMARK_RUNTIME.metrics.record_gpu_texture_upload(0.0)

        dest_x, dest_y = self._dest_topleft(dest)
        dest_rect = (dest_x, dest_y, width, height)
        blend_func = _BLEND_FUNC_OVERRIDES.get(flags)

        if blend_func is not None:
            # Fullscreen overlay — flush sprite batch first to preserve Z-order,
            # draw as singleton with override blend, restore default.
            self._flush_batch()
            glBlendFunc(*blend_func)
            self._push_batch(texture, dest_rect, tex_rect)
            self._flush_batch()
            glBlendFunc(*_DEFAULT_BLEND_FUNC)
        elif texture != self._atlas_texture:
            # Scratch draw — flush atlas batch first to preserve Z-order, draw immediately.
            self._push_batch(texture, dest_rect, tex_rect)
            self._flush_batch()
        else:
            self._push_batch(texture, dest_rect, tex_rect)

    def blit_top(self, surface, dest, rows, *, cache_key=None):
        """The top `rows` rows of `surface` at `dest`, from its atlas / large-cache texture (no re-upload),
        as draw_shadow(rows=) crops it."""
        width, height = surface.get_size()
        rows = min(int(rows), height)
        if width == 0 or rows <= 0:
            return
        atlas_uv = self._atlas_uv_for(surface)
        if atlas_uv is not None:
            texture, (u0, v0, u1, v1) = self._atlas_texture, atlas_uv
        elif cache_key is not None:
            texture, (u0, v0, u1, v1) = self._resident_texture(surface, cache_key), (0.0, 0.0, 1.0, 1.0)
        else:
            super().blit_top(surface, dest, rows)
            return
        dest_x, dest_y = self._dest_topleft(dest)
        self._push_batch(texture, (dest_x, dest_y, width, rows), (u0, v0, u1, v0 + (v1 - v0) * rows / height))
        if texture != self._atlas_texture:
            self._flush_batch()

    def _resident_texture(self, surface, cache_key, smooth=False):
        """The large-cache texture for `surface`, uploaded the first time `cache_key` is seen.

        For large surfaces (ground, weather frames, interiors) that have stable ids but
        exceed the atlas size cap. Upload once, reuse every frame. `smooth` filters it
        linearly, for a texture drawn stretched.
        """
        gl_tex = self._large_cache.get(cache_key)
        if gl_tex is None:
            width, height = surface.get_size()
            pixels = pygame.image.tostring(surface.convert_alpha(), "RGBA", False)
            gl_tex = self._make_texture()
            glBindTexture(GL_TEXTURE_2D, gl_tex)
            if smooth:
                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
            glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, width, height, 0,
                         GL_RGBA, GL_UNSIGNED_BYTE, pixels)
            glBindTexture(GL_TEXTURE_2D, 0)
            self._large_cache[cache_key] = gl_tex
            if BENCHMARK_RUNTIME.enabled and BENCHMARK_RUNTIME.metrics_enabled:
                BENCHMARK_RUNTIME.metrics.record_gpu_texture_upload(0.0)
        return gl_tex

    def blit_scaled(self, surface, dest_rect, *, cache_key=None):
        """`surface` stretched over `dest_rect` from a resident, linearly filtered texture:
        the stretch itself smooths it, and nothing is uploaded until the surface changes."""
        if cache_key is None:
            super().blit_scaled(surface, dest_rect)
            return
        width, height = surface.get_size()
        x, y, w, h = pygame.Rect(dest_rect)
        if width == 0 or height == 0 or w <= 0 or h <= 0:
            return
        texture = self._resident_texture(surface, cache_key, smooth=True)
        self._push_batch(texture, (x, y, w, h), (0.0, 0.0, 1.0, 1.0))
        self._flush_batch()

    def fill(self, color, rect=None, flags=0):
        if rect is None:
            dest_rect = (0, 0, self._width, self._height)
        else:
            r = pygame.Rect(rect)
            dest_rect = (r.x, r.y, r.width, r.height)
        c = pygame.Color(color)
        tint = (c.r / 255.0, c.g / 255.0, c.b / 255.0, c.a / 255.0)
        blend_func = _BLEND_FUNC_OVERRIDES.get(flags)
        if blend_func is not None:
            self._flush_batch()
            glBlendFunc(*blend_func)
            self._push_batch(self._atlas_texture, dest_rect, self._white_uv, tint)
            self._flush_batch()
            glBlendFunc(*_DEFAULT_BLEND_FUNC)
        else:
            self._push_batch(self._atlas_texture, dest_rect, self._white_uv, tint)

    def draw_line(self, color, start, end, width=1):
        """As RenderBackend.draw_line, as one quad of the white texel tinted: batches with sprites."""
        corners = _line_corners(start, end, width)
        if corners is None:
            return
        c = pygame.Color(color)
        self._push_quad(self._atlas_texture, corners, self._white_uv,
                        (c.r / 255.0, c.g / 255.0, c.b / 255.0, c.a / 255.0))

    def draw_rect(self, color, rect, width=0):
        r = pygame.Rect(rect)
        if width == 0:
            self.fill(color, r)
        else:
            self.fill(color, pygame.Rect(r.x,             r.y,              r.width, width))
            self.fill(color, pygame.Rect(r.x,             r.bottom - width, r.width, width))
            self.fill(color, pygame.Rect(r.x,             r.y,              width,   r.height))
            self.fill(color, pygame.Rect(r.right - width, r.y,              width,   r.height))

    def present(self):
        self._flush_batch()
        pygame.display.flip()
        # snapshot per-frame batching stats for the debug overlay, then reset
        self.last_blit_stats = (self._blit_atlas, self._blit_flush_keyed, self._blit_flush_nokey)
        self._blit_atlas = self._blit_flush_keyed = self._blit_flush_nokey = 0

    @property
    def raw_surface(self):
        return None

    def invalidate_texture(self, surface):
        key = id(surface)
        gl_tex = self._large_cache.pop(key, None)
        if gl_tex is not None:
            glDeleteTextures([gl_tex])

    def resident_keys(self):
        return frozenset(self._large_cache)

    def drop_resident_textures(self, keep=()):
        """Delete every resident texture whose key is not in `keep`: a level's, when the level goes. Its
        surfaces die with it, and a new surface given a dead one's id would otherwise draw the old texture.
        A surface still alive is uploaded again the next time it is drawn."""
        gone = [key for key in self._large_cache if key not in keep]
        if gone:
            glDeleteTextures([self._large_cache.pop(key) for key in gone])

    def shutdown(self):
        for t in getattr(self, "_print_targets", {}).values():
            glDeleteFramebuffers(1, [t["fbo"]])
            glDeleteTextures([t["tex"]])
        self._print_targets = {}
        texture_ids = [self._texture, self._atlas_texture]
        texture_ids.extend(st["tex"] for st in getattr(self, "_mesh_state", {}).values())
        for st in getattr(self, "_skin_state", {}).values():
            texture_ids.extend(t for t in (st["tex"], st["bones"]) if t is not None)
        texture_ids.extend(row[0] for row in getattr(self, "_pose_rows", {}).values())
        self._pose_rows = {}
        if getattr(self, "_grass_atlas_texture", None) is not None:
            texture_ids.append(self._grass_atlas_texture)
        if getattr(self, "_smoke_atlas_texture", None) is not None:
            texture_ids.append(self._smoke_atlas_texture)
        if getattr(self, "_light_tex", None) is not None:
            texture_ids.append(self._light_tex)
        if getattr(self, "_light_brush_tex", None) is not None:
            texture_ids.append(self._light_brush_tex)
        texture_ids.extend(self._large_cache.values())
        glDeleteTextures(texture_ids)
        self._large_cache.clear()
        glDeleteVertexArrays(1, [self._vao])
        glDeleteBuffers(1, [self._vbo])
        if getattr(self, "_grass_vao", None) is not None:
            glDeleteVertexArrays(1, [self._grass_vao])
            glDeleteBuffers(1, [self._grass_corner_vbo])
            glDeleteBuffers(1, [self._grass_inst_vbo])
        if getattr(self, "_smoke_vao", None) is not None:
            glDeleteVertexArrays(1, [self._smoke_vao])
            glDeleteBuffers(1, [self._smoke_corner_vbo])
            glDeleteBuffers(1, [self._smoke_inst_vbo])
        if getattr(self, "_light_fbo", None) is not None:
            glDeleteFramebuffers(1, [self._light_fbo])

    def _init_mesh_pipeline(self):
        self._mesh_shader = compileProgram(
            compileShader(_MESH_VERTEX_SHADER, GL_VERTEX_SHADER),
            compileShader(_MESH_FRAGMENT_SHADER, GL_FRAGMENT_SHADER),
        )
        u = lambda n: glGetUniformLocation(self._mesh_shader, n)  # noqa: E731
        self._u_mesh = {n: u("u_" + n) for n in
                        ("screen_size", "origin", "pivot", "scale", "yaw", "elev",
                         "tex", "light_dir", "ambient", "tint", "clip_h", "clip_line", "clip_tint")}
        self._mesh_vao = glGenVertexArrays(1)
        self._mesh_vbo = glGenBuffers(1)
        self._mesh_ebo = glGenBuffers(1)
        self._mesh_state = {}

    def _mesh_pack_state(self, pack):
        st = self._mesh_state.get(pack.name)
        if st is not None:
            return st
        tex = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, tex)
        surf = pygame.image.load(pack.albedo_path).convert_alpha()
        w, h = surf.get_size()
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE,
                     pygame.image.tobytes(surf, "RGBA", True))
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
        glBindTexture(GL_TEXTURE_2D, 0)
        idx = np.ascontiguousarray(pack.indices, dtype=np.uint32)
        glBindVertexArray(self._mesh_vao)
        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, self._mesh_ebo)
        glBufferData(GL_ELEMENT_ARRAY_BUFFER, idx.nbytes, idx, GL_STATIC_DRAW)
        glBindVertexArray(0)
        st = self._mesh_state[pack.name] = {"tex": tex, "n_idx": idx.size, "frame": -1, "cap": 0}
        return st

    def _init_skin_pipeline(self):
        self._mesh_skin_shader = compileProgram(
            compileShader(_MESH_SKIN_VERTEX_SHADER, GL_VERTEX_SHADER),
            compileShader(_MESH_FRAGMENT_SHADER, GL_FRAGMENT_SHADER),
        )
        u = lambda n: glGetUniformLocation(self._mesh_skin_shader, n)  # noqa: E731
        self._u_skin = {n: u("u_" + n) for n in
                        ("screen_size", "origin", "pivot", "scale", "yaw", "elev",
                         "tex", "light_dir", "ambient", "tint", "bones", "frame", "slot", "clip_h", "clip_line",
                                 "clip_tint")}
        self._skin_state = {}

    def _skin_pack_state(self, pack):
        st = self._skin_state.get(pack.name)
        if st is not None:
            return st
        if self._mesh_skin_shader is None:
            self._init_skin_pipeline()
        tex = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, tex)
        surf = pygame.image.load(pack.albedo_path).convert_alpha()
        w, h = surf.get_size()
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE,
                     pygame.image.tobytes(surf, "RGBA", True))
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)

        pos = np.asarray(pack.rest_pos, dtype=np.float32)
        nrm = np.asarray(pack.rest_nrm, dtype=np.float32) / 127.0
        uv = np.asarray(pack.uv, dtype=np.float32)
        wts = np.asarray(pack.weights, dtype=np.float32)
        interleaved = np.ascontiguousarray(np.concatenate([pos, nrm, uv, wts], axis=1))
        joints = np.ascontiguousarray(np.asarray(pack.joints, dtype=np.uint32))
        idx = np.ascontiguousarray(pack.indices, dtype=np.uint32)

        # Buffers per pack: a figure draws its body and every worn piece each frame, and co-op draws
        # several players; one shared buffer would hold only the last pack uploaded.
        vao, vbo, jbo, ebo = glGenVertexArrays(1), glGenBuffers(1), glGenBuffers(1), glGenBuffers(1)
        glBindVertexArray(vao)
        glBindBuffer(GL_ARRAY_BUFFER, vbo)
        glBufferData(GL_ARRAY_BUFFER, interleaved.nbytes, interleaved, GL_STATIC_DRAW)
        stride = 12 * 4
        for loc, size, off in ((0, 3, 0), (1, 3, 12), (2, 2, 24), (3, 4, 32)):
            glEnableVertexAttribArray(loc)
            glVertexAttribPointer(loc, size, GL_FLOAT, GL_FALSE, stride, ctypes.c_void_p(off))
        glBindBuffer(GL_ARRAY_BUFFER, jbo)
        glBufferData(GL_ARRAY_BUFFER, joints.nbytes, joints, GL_STATIC_DRAW)
        glEnableVertexAttribArray(4)
        glVertexAttribIPointer(4, 4, GL_UNSIGNED_INT, 16, ctypes.c_void_p(0))
        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, ebo)
        glBufferData(GL_ELEMENT_ARRAY_BUFFER, idx.nbytes, idx, GL_STATIC_DRAW)
        glBindVertexArray(0)
        glBindBuffer(GL_ARRAY_BUFFER, 0)

        st = self._skin_state[pack.name] = {
            "tex": tex, "bones": None, "n_idx": int(idx.size), "vao": vao, "ebo": ebo,
        }
        return st

    def _bones_texture(self, pack, st, pose):
        """The bone texture a skinned draw reads. With a pose (mesh_pose.Pose: a hero's body and what he wears):
        the one-row texture holding it (row 0). Without (a boss): the pack's stored frames, one row per frame,
        uploaded the first time the pack is drawn from them."""
        if pose is not None:
            return self._pose_row(pose)
        if st["bones"] is None:
            st["bones"] = self._skin_bones_texture(pack.skin_mats)
        return st["bones"]

    def _pose_row(self, pose):
        """A one-row bone texture holding `pose`, 4 texels (columns) per bone slot: uploaded when the pose drawn is
        not the one already in it (pose.key names the matrices), so a body and its pieces share one upload."""
        mats = np.asarray(pose.mats, dtype=np.float32)
        slots = int(mats.shape[0])
        rows = self.__dict__.setdefault("_pose_rows", {})
        row = rows.get(slots)
        if row is None:
            tex = glGenTextures(1)
            glBindTexture(GL_TEXTURE_2D, tex)
            glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA32F, slots * 4, 1, 0, GL_RGBA, GL_FLOAT, None)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
            row = rows[slots] = [tex, None]
        if row[1] != pose.key:
            image = np.ascontiguousarray(np.transpose(mats, (0, 2, 1)).reshape(1, slots * 4, 4))
            glBindTexture(GL_TEXTURE_2D, row[0])
            glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, slots * 4, 1, GL_RGBA, GL_FLOAT, image)
            row[1] = pose.key
        glBindTexture(GL_TEXTURE_2D, 0)
        return row[0]

    @staticmethod
    def _skin_bones_texture(skin_mats):
        """The per-frame bone matrices as a float texture: row = frame, 4 texels (columns) per bone."""
        mats = np.asarray(skin_mats, dtype=np.float32)
        cols = np.transpose(mats, (0, 1, 3, 2))
        frames, bones = cols.shape[0], cols.shape[1]
        image = np.ascontiguousarray(cols.reshape(frames, bones * 4, 4))
        bones_tex = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, bones_tex)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA32F, bones * 4, frames, 0,
                     GL_RGBA, GL_FLOAT, image)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
        glBindTexture(GL_TEXTURE_2D, 0)
        return bones_tex

    def _mesh_projected_bounds(self, pack, screen_pos, facing_deg, scale, elevation_deg, box=None):
        """Unclamped screen box of the mesh, and whether that box leaves the window. `box`: (lo, hi) in model
        space to use instead of the pack's stored box (a hero's pose: mesh_pose.pose_box)."""
        lo = np.asarray(pack.bbox_lo if box is None else box[0], dtype=np.float64)
        hi = np.asarray(pack.bbox_hi if box is None else box[1], dtype=np.float64)
        corners = np.array(
            [[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])],
            dtype=np.float64,
        )
        offsets = project_model_points(corners, pack.pivot, facing_deg, scale, elevation_deg)
        sx = float(screen_pos[0]) + offsets[:, 0]
        sy = float(screen_pos[1]) + offsets[:, 1]
        pad = 2
        x0 = int(math.floor(float(sx.min()))) - pad
        y0 = int(math.floor(float(sy.min()))) - pad
        x1 = int(math.ceil(float(sx.max()))) + pad
        y1 = int(math.ceil(float(sy.max()))) + pad
        clipped = x0 < 0 or y0 < 0 or x1 > self._width or y1 > self._height
        return x0, y0, x1, y1, clipped

    def _mesh_screen_rect(self, pack, screen_pos, facing_deg, scale, elevation_deg, box=None):
        x0, y0, x1, y1, _clipped = self._mesh_projected_bounds(
            pack, screen_pos, facing_deg, scale, elevation_deg, box)
        x0 = max(0, x0)
        y0 = max(0, y0)
        x1 = min(self._width, x1)
        y1 = min(self._height, y1)
        return x0, y0, max(0, x1 - x0), max(0, y1 - y0)

    def _scissor_depth_clear(self, pack, screen_pos, facing_deg, scale, elevation_deg, pad=0.0, box=None):
        """Clear the depth under the mesh's screen box (`box`: see _mesh_projected_bounds). `pad` grows the box
        by that share of its size on every side: a figure that wears pieces clears once, wide enough for what
        sticks out of the body."""
        x, y_top, w, h = self._mesh_screen_rect(pack, screen_pos, facing_deg, scale, elevation_deg, box)
        if w <= 0 or h <= 0:
            return
        if pad > 0:
            px, py = round(w * pad), round(h * pad)
            x0, y0 = max(0, x - px), max(0, y_top - py)
            x1, y1 = min(self._width, x + w + px), min(self._height, y_top + h + py)
            x, y_top, w, h = x0, y0, x1 - x0, y1 - y0
        glEnable(GL_SCISSOR_TEST)
        glScissor(x, self._height - (y_top + h), w, h)
        glClear(GL_DEPTH_BUFFER_BIT)
        glDisable(GL_SCISSOR_TEST)

    # --- footprints print mode -------------------------------------------------------------------
    supports_prints = True
    PRINT_MAX_MATERIALS = PRINT_MAX_MATERIALS

    def print_target(self, name, w, h):
        """An R16F texture + framebuffer `name`, w x h texels; made or resized on demand."""
        t = self._print_targets.get(name)
        if t is not None and (t["w"], t["h"]) == (w, h):
            return t
        if t is not None:
            glDeleteFramebuffers(1, [t["fbo"]])
            glDeleteTextures([t["tex"]])
        tex = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, tex)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_R16F, w, h, 0, GL_RED, GL_FLOAT, None)
        for p, v in ((GL_TEXTURE_MIN_FILTER, GL_NEAREST), (GL_TEXTURE_MAG_FILTER, GL_NEAREST),
                     (GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE), (GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)):
            glTexParameteri(GL_TEXTURE_2D, p, v)
        glBindTexture(GL_TEXTURE_2D, 0)
        fbo = glGenFramebuffers(1)
        glBindFramebuffer(GL_FRAMEBUFFER, fbo)
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, tex, 0)
        complete = glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        if not complete:
            glDeleteFramebuffers(1, [fbo])
            glDeleteTextures([tex])
            self._print_targets.pop(name, None)
            return None
        t = self._print_targets[name] = {"fbo": fbo, "tex": tex, "w": w, "h": h}
        return t

    def begin_print(self, target):
        """Clear `target` and draw meshes into it (draw_mesh_boss) until end_print: closeness to the
        ground, max-blended. The sprite batch is flushed first so nothing queued lands in it."""
        self._flush_batch()
        glBindFramebuffer(GL_FRAMEBUFFER, target["fbo"])
        glViewport(0, 0, target["w"], target["h"])
        glClearColor(0.0, 0.0, 0.0, 0.0)
        glClear(GL_COLOR_BUFFER_BIT)
        glDisable(GL_DEPTH_TEST)
        glBlendEquation(GL_MAX)
        glBlendFunc(GL_ONE, GL_ONE)
        self._printing = target

    def set_print_press(self, press_px, curve, texel_px):
        """For the next body: touching = within press_px of the ground; falloff exponent; world px per texel."""
        self._print_press = (float(press_px), float(curve), float(texel_px))

    def print_feet(self, feet, sin_elev):
        """Between begin_print and end_print: sprite feet, each (centre, dir, half_len, half_wid, depth),
        centre and halves in target texels (ground), dir a unit ground vector."""
        if not feet or self._printing is None:
            return
        target = self._printing
        prog = self._print_quad_program("foot", _PRINT_FOOT_FRAGMENT_SHADER)
        glUseProgram(prog)
        u = lambda n: glGetUniformLocation(prog, n)  # noqa: E731
        glUniform2f(u("u_target_size"), float(target["w"]), float(target["h"]))
        glUniform1f(u("u_sin_elev"), float(sin_elev))
        glBindVertexArray(self._print_quad_vao)
        for (cx, cy), (dx, dy), hl, hw, depth in feet:
            r = max(hl, hw)
            glUniform4f(u("u_rect"), float(cx - r), float(cy - r * sin_elev), float(2 * r), float(2 * r * sin_elev))
            glUniform2f(u("u_centre"), float(cx), float(cy))
            glUniform2f(u("u_dir"), float(dx), float(dy))
            glUniform2f(u("u_half"), float(hl), float(hw))
            glUniform1f(u("u_depth"), float(depth))
            glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)
        glBindVertexArray(0)
        glUseProgram(0)

    def end_print(self):
        glBlendEquation(GL_FUNC_ADD)
        glBlendFunc(*_DEFAULT_BLEND_FUNC)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        glViewport(0, 0, self._width, self._height)
        self._printing = None

    def read_print_target(self, target, channel=0):
        """One channel (0 red, 1 green) of the texture as a (h, w) float32 array, row = world y (no flip)."""
        channel = (GL_RED, GL_GREEN)[channel]
        out = np.empty((target["h"], target["w"]), dtype=np.float32)
        glBindFramebuffer(GL_FRAMEBUFFER, target["fbo"])
        glPixelStorei(GL_PACK_ALIGNMENT, 1)
        glReadPixels(0, 0, target["w"], target["h"], channel, GL_FLOAT, out)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        return out

    def draw_print_debug(self, target, dest_rect):
        """Add the texture's red over `dest_rect` (screen px): a debug view, 0 adds nothing."""
        self._flush_batch()
        glBlendFunc(GL_ONE, GL_ONE)
        self._push_batch(target["tex"], dest_rect, (0.0, 0.0, 1.0, 1.0))
        self._flush_batch()
        glBlendFunc(*_DEFAULT_BLEND_FUNC)

    def print_float_target(self, name, n, channels=1):
        """An n x n float target (R32F, or RG32F with 2 channels) with framebuffer; cleared to 0 when made."""
        internal = GL_RG32F if channels == 2 else GL_R32F
        t = self._print_targets.get(name)
        if t is not None and t["w"] == n:
            return t
        if t is not None:
            glDeleteFramebuffers(1, [t["fbo"]])
            glDeleteTextures([t["tex"]])
        tex = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, tex)
        glTexImage2D(GL_TEXTURE_2D, 0, internal, n, n, 0, GL_RG if channels == 2 else GL_RED, GL_FLOAT, None)
        for p, v in ((GL_TEXTURE_MIN_FILTER, GL_NEAREST), (GL_TEXTURE_MAG_FILTER, GL_NEAREST),
                     (GL_TEXTURE_WRAP_S, GL_REPEAT), (GL_TEXTURE_WRAP_T, GL_REPEAT)):
            glTexParameteri(GL_TEXTURE_2D, p, v)
        glBindTexture(GL_TEXTURE_2D, 0)
        fbo = glGenFramebuffers(1)
        glBindFramebuffer(GL_FRAMEBUFFER, fbo)
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, tex, 0)
        complete = glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE
        if complete:
            glClearColor(0.0, 0.0, 0.0, 0.0)
            glClear(GL_COLOR_BUFFER_BIT)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        if not complete:
            glDeleteFramebuffers(1, [fbo])
            glDeleteTextures([tex])
            self._print_targets.pop(name, None)
            return None
        t = self._print_targets[name] = {"fbo": fbo, "tex": tex, "w": n, "h": n}
        return t

    def print_clear_rects(self, target, rects):
        """Clear (x, y, w, h) rects of `target` (texels, y = row) to 0."""
        if not rects:
            return
        self._flush_batch()
        glBindFramebuffer(GL_FRAMEBUFFER, target["fbo"])
        glViewport(0, 0, target["w"], target["h"])
        glClearColor(0.0, 0.0, 0.0, 0.0)
        glEnable(GL_SCISSOR_TEST)
        for x, y, w, h in rects:
            glScissor(int(x), int(y), int(w), int(h))
            glClear(GL_COLOR_BUFFER_BIT)
        glDisable(GL_SCISSOR_TEST)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        glViewport(0, 0, self._width, self._height)

    def print_material_texture(self, array):
        """Upload a (h, w) uint8 array of material indices; returns the texture's size."""
        h, w = array.shape
        tex = getattr(self, "_print_mat_tex", None)
        if tex is None:
            tex = self._print_mat_tex = glGenTextures(1)
            self._print_mat_size = None
        glBindTexture(GL_TEXTURE_2D, tex)
        glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
        data = np.ascontiguousarray(array, dtype=np.uint8)
        if self._print_mat_size != (w, h):
            glTexImage2D(GL_TEXTURE_2D, 0, GL_R8, w, h, 0, GL_RED, GL_UNSIGNED_BYTE, data)
            for p, v in ((GL_TEXTURE_MIN_FILTER, GL_NEAREST), (GL_TEXTURE_MAG_FILTER, GL_NEAREST),
                         (GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE), (GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)):
                glTexParameteri(GL_TEXTURE_2D, p, v)
            self._print_mat_size = (w, h)
        else:
            glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, w, h, GL_RED, GL_UNSIGNED_BYTE, data)
        glPixelStorei(GL_UNPACK_ALIGNMENT, 4)
        glBindTexture(GL_TEXTURE_2D, 0)

    def _print_quad_program(self, key, fragment_src):
        progs = self.__dict__.setdefault("_print_quad_programs", {})
        prog = progs.get(key)
        if prog is None:
            prog = progs[key] = compileProgram(
                compileShader(_PRINT_QUAD_VERTEX_SHADER, GL_VERTEX_SHADER),
                compileShader(fragment_src, GL_FRAGMENT_SHADER),
            )
        if getattr(self, "_print_quad_vao", None) is None:
            corners = np.array([0, 0, 1, 0, 0, 1, 1, 1], dtype=np.float32)
            self._print_quad_vao = glGenVertexArrays(1)
            self._print_quad_vbo = glGenBuffers(1)
            glBindVertexArray(self._print_quad_vao)
            glBindBuffer(GL_ARRAY_BUFFER, self._print_quad_vbo)
            glBufferData(GL_ARRAY_BUFFER, corners.nbytes, corners, GL_STATIC_DRAW)
            glEnableVertexAttribArray(0)
            glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 8, ctypes.c_void_p(0))
            glBindVertexArray(0)
            glBindBuffer(GL_ARRAY_BUFFER, 0)
        return prog

    @staticmethod
    def _print_material_uniforms(prog, mat):
        """mat: {"origin", "mask_px", "size", "thick": [PRINT_MAX_MATERIALS]} plus, for the overlay, shadow/rimtint/rim."""
        u = lambda n: glGetUniformLocation(prog, n)  # noqa: E731
        glActiveTexture(GL_TEXTURE1)
        glBindTexture(GL_TEXTURE_2D, mat["tex"])
        glUniform1i(u("u_mat"), 1)
        glUniform2f(u("u_mat_origin"), *[float(v) for v in mat["origin"]])
        glUniform1f(u("u_mask_px"), float(mat["mask_px"]))
        glUniform2i(u("u_mat_size"), *[int(v) for v in mat["size"]])
        glUniform1fv(u("u_thick"), PRINT_MAX_MATERIALS, np.asarray(mat["thick"], dtype=np.float32))

    def print_model_write_a(self, model, contact, copies, contact_origin, texel, mat):
        """Method A: max the contact (x material thickness) into `model` at each copy position (texels)."""
        prog = self._print_quad_program("model_a", _PRINT_MODEL_A_FRAGMENT_SHADER)
        self._flush_batch()
        glBindFramebuffer(GL_FRAMEBUFFER, model["fbo"])
        glViewport(0, 0, model["w"], model["h"])
        glDisable(GL_DEPTH_TEST)
        glBlendEquation(GL_MAX)
        glBlendFunc(GL_ONE, GL_ONE)
        glUseProgram(prog)
        u = lambda n: glGetUniformLocation(prog, n)  # noqa: E731
        glUniform2f(u("u_target_size"), float(model["w"]), float(model["h"]))
        glUniform2f(u("u_contact_origin"), float(contact_origin[0]), float(contact_origin[1]))
        glUniform1f(u("u_texel"), float(texel))
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, contact["tex"])
        glUniform1i(u("u_contact"), 0)
        self._print_material_uniforms(prog, mat)
        glActiveTexture(GL_TEXTURE0)
        glBindVertexArray(self._print_quad_vao)
        for cx, cy in copies:
            glUniform4f(u("u_rect"), float(cx), float(cy), float(contact["w"]), float(contact["h"]))
            glUniform2f(u("u_copy"), float(cx), float(cy))
            glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)
        glBindVertexArray(0)
        glUseProgram(0)
        glActiveTexture(GL_TEXTURE1)
        glBindTexture(GL_TEXTURE_2D, 0)
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, 0)
        glBlendEquation(GL_FUNC_ADD)
        glBlendFunc(*_DEFAULT_BLEND_FUNC)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        glViewport(0, 0, self._width, self._height)

    def print_craters(self, model, craters, texel, sin_elev, ring_h, ring_w, mat):
        """Impacts into `model` (blend MAX): each (centre world px, radius ground px, strength, depth px), drawn
        at its wrap copies. depth px > 0: a hole that deep, no ring (a buried landing)."""
        if not craters:
            return
        prog = self._print_quad_program("crater", _PRINT_CRATER_FRAGMENT_SHADER)
        self._flush_batch()
        n = model["w"]
        glBindFramebuffer(GL_FRAMEBUFFER, model["fbo"])
        glViewport(0, 0, n, model["h"])
        glDisable(GL_DEPTH_TEST)
        glBlendEquation(GL_MAX)
        glBlendFunc(GL_ONE, GL_ONE)
        glUseProgram(prog)
        u = lambda name: glGetUniformLocation(prog, name)  # noqa: E731
        glUniform2f(u("u_target_size"), float(n), float(model["h"]))
        glUniform1f(u("u_texel"), float(texel))
        glUniform1f(u("u_sin_elev"), float(sin_elev))
        glUniform1f(u("u_ring_h"), float(ring_h))
        glUniform1f(u("u_ring_w"), float(ring_w))
        self._print_material_uniforms(prog, mat)
        glActiveTexture(GL_TEXTURE0)
        glBindVertexArray(self._print_quad_vao)
        for (wx, wy), radius, strength, depth_px in craters:
            reach = radius * (1.0 + ring_w) / texel + 1.0           # model texels, ground; y squashed
            cx, cy = (wx / texel) % n, (wy / texel) % n
            glUniform2f(u("u_centre_world"), float(wx), float(wy))
            glUniform1f(u("u_radius"), float(radius))
            glUniform1f(u("u_strength"), float(strength))
            glUniform1f(u("u_depth_px"), float(depth_px))
            for ox in (-n, 0, n):                                    # a crater over the wrap edge
                for oy in (-n, 0, n):
                    glUniform2f(u("u_centre"), float(cx + ox), float(cy + oy))
                    glUniform4f(u("u_rect"), float(cx + ox - reach), float(cy + oy - reach * sin_elev),
                                float(2 * reach), float(2 * reach * sin_elev))
                    glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)
        glBindVertexArray(0)
        glUseProgram(0)
        glActiveTexture(GL_TEXTURE1)
        glBindTexture(GL_TEXTURE_2D, 0)
        glActiveTexture(GL_TEXTURE0)
        glBlendEquation(GL_FUNC_ADD)
        glBlendFunc(*_DEFAULT_BLEND_FUNC)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        glViewport(0, 0, self._width, self._height)

    def print_overlay(self, model, offset, texel, sin_elev, light, relief, rim_r, mat):
        """The prints over the drawn ground: 2x multiply (0.5 = unchanged) over the whole window."""
        prog = self._print_quad_program("overlay", _PRINT_OVERLAY_FRAGMENT_SHADER)
        self._flush_batch()
        glBlendFuncSeparate(GL_DST_COLOR, GL_SRC_COLOR, GL_ZERO, GL_ONE)
        glUseProgram(prog)
        u = lambda n: glGetUniformLocation(prog, n)  # noqa: E731
        glUniform2f(u("u_target_size"), float(self._width), float(self._height))
        glUniform4f(u("u_rect"), 0.0, 0.0, float(self._width), float(self._height))
        glUniform1i(u("u_N"), int(model["w"]))
        glUniform2f(u("u_offset"), float(offset[0]), float(offset[1]))
        glUniform1f(u("u_win_h"), float(self._height))
        glUniform1f(u("u_texel"), float(texel))
        glUniform1f(u("u_sin_elev"), float(sin_elev))
        glUniform3f(u("u_light"), *[float(v) for v in light])
        glUniform1f(u("u_relief"), float(relief))
        glUniform1f(u("u_rim_r"), float(rim_r))
        glUniform3fv(u("u_shadow"), self.PRINT_MAX_MATERIALS, np.asarray(mat["shadow"], dtype=np.float32))
        glUniform3fv(u("u_rimtint"), self.PRINT_MAX_MATERIALS, np.asarray(mat["rimtint"], dtype=np.float32))
        glUniform1fv(u("u_rim"), self.PRINT_MAX_MATERIALS, np.asarray(mat["rim"], dtype=np.float32))
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, model["tex"])
        glUniform1i(u("u_model"), 0)
        self._print_material_uniforms(prog, mat)
        glActiveTexture(GL_TEXTURE0)
        glBindVertexArray(self._print_quad_vao)
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)
        glBindVertexArray(0)
        glUseProgram(0)
        glActiveTexture(GL_TEXTURE1)
        glBindTexture(GL_TEXTURE_2D, 0)
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, 0)
        glBlendFunc(*_DEFAULT_BLEND_FUNC)

    def read_screen(self, rect):
        """(h, w, 4) uint8 of the default framebuffer over screen rect (x, y, w, h), top row first."""
        self._flush_batch()
        x, y, w, h = (int(v) for v in rect)
        glPixelStorei(GL_PACK_ALIGNMENT, 1)
        raw = glReadPixels(x, self._height - (y + h), w, h, GL_RGBA, GL_UNSIGNED_BYTE)
        return np.flipud(np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 4)).copy()

    def _print_mesh(self, pack, frame_index, feet, facing_deg, scale, elevation_deg, pivot, pose=None, slot=0):
        """Print mode body: `feet` in world px from the target's origin. Skinned packs only for now (the
        packed path shares one VBO/EBO across packs; bosses come later in the plan)."""
        if not getattr(pack, "skinned", False):
            return False
        if self._print_shader is None:
            self._print_shader = compileProgram(
                compileShader(_PRINT_SKIN_VERTEX_SHADER, GL_VERTEX_SHADER),
                compileShader(_PRINT_FRAGMENT_SHADER, GL_FRAGMENT_SHADER),
            )
            u = lambda n: glGetUniformLocation(self._print_shader, n)  # noqa: E731
            self._u_print = {n: u("u_" + n) for n in
                             ("target_size", "origin", "texel", "pivot", "scale", "yaw", "elev",
                              "bones", "frame", "slot", "press", "curve")}
        if self._mesh_skin_shader is None:     # the print pass can run before the first colour draw
            self._init_skin_pipeline()
        st = self._skin_pack_state(pack)
        bones = self._bones_texture(pack, st, pose)
        target = self._printing
        press, curve, texel = self._print_press
        glUseProgram(self._print_shader)
        glBindVertexArray(st["vao"])
        glUniform2f(self._u_print["target_size"], float(target["w"]), float(target["h"]))
        glUniform2f(self._u_print["origin"], float(feet[0]), float(feet[1]))
        glUniform1f(self._u_print["texel"], texel)
        glUniform3f(self._u_print["pivot"], *[float(v) for v in (pack.pivot if pivot is None else pivot)])
        glUniform1f(self._u_print["scale"], float(scale))
        glUniform1f(self._u_print["yaw"], math.radians(float(facing_deg)))
        glUniform1f(self._u_print["elev"], math.radians(float(elevation_deg)))
        glUniform1i(self._u_print["frame"], 0 if pose is not None else int(frame_index))
        glUniform1i(self._u_print["slot"], int(slot))
        glUniform1f(self._u_print["press"], press)
        glUniform1f(self._u_print["curve"], curve)
        glActiveTexture(GL_TEXTURE1)
        glBindTexture(GL_TEXTURE_2D, bones)
        glUniform1i(self._u_print["bones"], 1)
        glActiveTexture(GL_TEXTURE0)
        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, st["ebo"])
        glDrawElements(GL_TRIANGLES, st["n_idx"], GL_UNSIGNED_INT, None)
        glBindVertexArray(0)
        glBindTexture(GL_TEXTURE_2D, 0)
        glUseProgram(0)
        return True

    def draw_mesh_boss(self, pack, frame_index, screen_pos, facing_deg, scale,
                       elevation_deg, light_dir, ambient, tint=(1.0, 1.0, 1.0, 1.0),
                       pivot=None, clear_depth=True, clear_pad=0.0, triangles=None, pose=None, clear_box=None,
                       slot=0):
        """`pose` (mesh_pose.Pose): the bones of a skinned pack come from it and `frame_index` is not read (a
        hero's body and everything he wears, one pose); without, from the pack's stored frame (bosses).
        `slot`: for a rigid pack (a held weapon), the slot of `pose` that places it (pose.attach).
        `pivot`: draw about another pack's pivot (a worn piece about its wearer's: the packs share model
        space, each has its own pivot). `clear_depth=False`: keep the depth already drawn (the wearer's), so
        body and pieces hide each other; the wearer clears once with `clear_pad`. `triangles`: (key, indices) to
        draw instead of all of a skinned pack's (the body without what its worn pieces hide, body_hides.py).
        `clear_box`: (lo, hi) in model space the depth is cleared in, instead of the pack's stored box."""
        if self._printing is not None:
            return self._print_mesh(pack, frame_index, screen_pos, facing_deg, scale, elevation_deg, pivot, pose,
                                    slot)
        if getattr(pack, "skinned", False):
            return self._draw_skinned_boss(
                pack, frame_index, screen_pos, facing_deg, scale,
                elevation_deg, light_dir, ambient, tint, pivot, clear_depth, clear_pad, triangles, pose, clear_box,
                slot)
        if getattr(self, "_mesh_shader", None) is None:
            self._init_mesh_pipeline()
        st = self._mesh_pack_state(pack)
        self._flush_batch()
        glUseProgram(self._mesh_shader)
        glBindVertexArray(self._mesh_vao)
        if st["frame"] != frame_index:
            pos = pack.positions[frame_index].astype(np.float32)
            nrm = pack.normals[frame_index].astype(np.float32) / 127.0
            data = np.concatenate([pos, nrm, pack.uv], axis=1).astype(np.float32).reshape(-1)
            glBindBuffer(GL_ARRAY_BUFFER, self._mesh_vbo)
            if data.nbytes > st["cap"]:
                glBufferData(GL_ARRAY_BUFFER, data.nbytes, None, GL_DYNAMIC_DRAW)
                st["cap"] = data.nbytes
            glBufferSubData(GL_ARRAY_BUFFER, 0, data.nbytes, data)
            stride = 8 * 4
            for loc, size, off in ((0, 3, 0), (1, 3, 12), (2, 2, 24)):
                glEnableVertexAttribArray(loc)
                glVertexAttribPointer(loc, size, GL_FLOAT, GL_FALSE, stride, ctypes.c_void_p(off))
            st["frame"] = frame_index
        else:
            glBindBuffer(GL_ARRAY_BUFFER, self._mesh_vbo)
        glUniform2f(self._u_mesh["screen_size"], float(self._width), float(self._height))
        glUniform2f(self._u_mesh["origin"], float(screen_pos[0]), float(screen_pos[1]))
        glUniform3f(self._u_mesh["pivot"], *[float(v) for v in pack.pivot])
        glUniform1f(self._u_mesh["scale"], float(scale))
        glUniform1f(self._u_mesh["yaw"], math.radians(float(facing_deg)))
        glUniform1f(self._u_mesh["elev"], math.radians(float(elevation_deg)))
        glUniform3f(self._u_mesh["light_dir"], *[float(v) for v in light_dir])
        glUniform1f(self._u_mesh["ambient"], float(ambient))
        glUniform4f(self._u_mesh["tint"], *[float(v) for v in tint])
        self._set_clip_uniforms(self._u_mesh)
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, st["tex"])
        glUniform1i(self._u_mesh["tex"], 0)
        glEnable(GL_DEPTH_TEST)
        glDepthFunc(GL_LEQUAL)
        self._scissor_depth_clear(pack, screen_pos, facing_deg, scale, elevation_deg)
        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, self._mesh_ebo)
        if os.environ.get("PRCH_MESH_SKIP_DRAW", "0") == "0":
            glDrawElements(GL_TRIANGLES, st["n_idx"], GL_UNSIGNED_INT, None)
        glDisable(GL_DEPTH_TEST)
        glBindVertexArray(0)
        glBindBuffer(GL_ARRAY_BUFFER, 0)
        glBindTexture(GL_TEXTURE_2D, 0)
        glUseProgram(0)
        if BENCHMARK_RUNTIME.enabled and BENCHMARK_RUNTIME.metrics_enabled:
            BENCHMARK_RUNTIME.metrics.record_gpu_draw_call()
        return True

    def set_mesh_clip(self, height_px=0.0, line_px=0.0, tint=(1.0, 1.0, 1.0)):
        """Mesh draws after this: nothing below `height_px` true px above the ground (a body sunk in snow), a
        `line_px` band above the cut tinted `tint`. 0 = off; the caller resets it after its draws."""
        self._mesh_clip = (float(height_px), float(line_px), tuple(float(v) for v in tint))

    def _set_clip_uniforms(self, u):
        h, line, tint = getattr(self, "_mesh_clip", None) or (0.0, 0.0, (1.0, 1.0, 1.0))
        glUniform1f(u["clip_h"], h)
        glUniform1f(u["clip_line"], line)
        glUniform3f(u["clip_tint"], *tint)

    _SUBSET_EBOS = 8           # index buffers kept for drawn subsets (worn sets); the oldest is freed

    def _subset_ebo(self, pack, key, indices):
        """An index buffer for part of a pack's triangles, made once per (pack, key)."""
        cache = self.__dict__.setdefault("_skin_subsets", {})
        k = (pack.name, key)
        if k not in cache:
            if len(cache) >= self._SUBSET_EBOS:
                old = next(iter(cache))
                glDeleteBuffers(1, [cache.pop(old)[0]])
            idx = np.ascontiguousarray(indices, dtype=np.uint32).reshape(-1)
            ebo = glGenBuffers(1)
            glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, ebo)
            glBufferData(GL_ELEMENT_ARRAY_BUFFER, idx.nbytes, idx, GL_STATIC_DRAW)
            cache[k] = (ebo, int(idx.size))
        return cache[k]

    def _draw_skinned_boss(self, pack, frame_index, screen_pos, facing_deg, scale,
                           elevation_deg, light_dir, ambient, tint, pivot=None, clear_depth=True, clear_pad=0.0,
                           triangles=None, pose=None, clear_box=None, slot=0):
        if self._mesh_skin_shader is None:
            self._init_skin_pipeline()
        st = self._skin_pack_state(pack)
        self._flush_batch()
        bones = self._bones_texture(pack, st, pose)
        glUseProgram(self._mesh_skin_shader)
        glBindVertexArray(st["vao"])
        glUniform2f(self._u_skin["screen_size"], float(self._width), float(self._height))
        glUniform2f(self._u_skin["origin"], float(screen_pos[0]), float(screen_pos[1]))
        glUniform3f(self._u_skin["pivot"], *[float(v) for v in (pack.pivot if pivot is None else pivot)])
        glUniform1f(self._u_skin["scale"], float(scale))
        glUniform1f(self._u_skin["yaw"], math.radians(float(facing_deg)))
        glUniform1f(self._u_skin["elev"], math.radians(float(elevation_deg)))
        glUniform3f(self._u_skin["light_dir"], *[float(v) for v in light_dir])
        glUniform1f(self._u_skin["ambient"], float(ambient))
        glUniform4f(self._u_skin["tint"], *[float(v) for v in tint])
        glUniform1i(self._u_skin["frame"], 0 if pose is not None else int(frame_index))
        glUniform1i(self._u_skin["slot"], int(slot))
        self._set_clip_uniforms(self._u_skin)
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, st["tex"])
        glUniform1i(self._u_skin["tex"], 0)
        glActiveTexture(GL_TEXTURE1)
        glBindTexture(GL_TEXTURE_2D, bones)
        glUniform1i(self._u_skin["bones"], 1)
        glActiveTexture(GL_TEXTURE0)
        glEnable(GL_DEPTH_TEST)
        glDepthFunc(GL_LEQUAL)
        if clear_depth:
            self._scissor_depth_clear(pack, screen_pos, facing_deg, scale, elevation_deg, clear_pad, clear_box)
        ebo, n_idx = (st["ebo"], st["n_idx"]) if triangles is None else self._subset_ebo(pack, *triangles)
        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, ebo)
        if os.environ.get("PRCH_MESH_SKIP_DRAW", "0") == "0":
            glDrawElements(GL_TRIANGLES, n_idx, GL_UNSIGNED_INT, None)
        glDisable(GL_DEPTH_TEST)
        glBindVertexArray(0)
        glBindTexture(GL_TEXTURE_2D, 0)
        glUseProgram(0)
        if BENCHMARK_RUNTIME.enabled and BENCHMARK_RUNTIME.metrics_enabled:
            BENCHMARK_RUNTIME.metrics.record_gpu_draw_call()
        return True

    def __del__(self):
        try:
            self.shutdown()
        except Exception:
            pass


class StubBackend(RenderBackend):
    """A no-op render backend for the headless authoritative server.

    The server runs the REAL Level4 simulation but renders NOTHING, so every
    draw call here is a no-op and nothing ever opens a window or an OpenGL
    context (unlike CPUBackend/GPUBackend, which both call
    pygame.display.set_mode()). A small offscreen software surface backs
    raw_surface/compose so any code that reads a surface still gets a valid
    (never-presented) target instead of crashing.

    It implements the union of the RenderBackend + GPUBackend draw surface the
    game's draw half touches (lighting passes, grass instancing, shadows) so the
    full Level4.run() draw path can execute headless without a GPU. The server
    proper will call a sim-only path and never these, but keeping StubBackend
    fully draw-safe lets the characterization tests run real run() headless.
    """

    def __init__(self, width: int, height: int):
        self._size = (int(width), int(height))
        self._surface = pygame.Surface(self._size)

    def get_size(self) -> tuple[int, int]:
        return self._size

    def begin_frame(self, clear_color=(0, 0, 0)):
        pass

    def blit(self, surface, dest, *, flags=0, area=None, cache_key=None):
        pass

    def fill(self, color, rect=None, flags=0):
        pass

    def present(self):
        pass

    @property
    def raw_surface(self) -> pygame.Surface:
        return self._surface

    # --- GPU-only draw helpers some draw paths call directly (all no-ops) ---
    def blit_scaled(self, *args, **kwargs):
        pass

    def draw_shadow(self, *args, **kwargs):
        pass

    def draw_light(self, *args, **kwargs):
        pass

    def draw_grass_instances(self, *args, **kwargs):
        pass

    def build_grass_atlas(self, *args, **kwargs):
        pass

    @property
    def grass_atlas_ready(self) -> bool:
        # Report "ready" so the draw path skips build_grass_atlas entirely.
        return True

    def draw_smoke_instances(self, *args, **kwargs):
        pass

    def build_smoke_atlas(self, *args, **kwargs):
        return None, None

    @property
    def smoke_atlas_ready(self) -> bool:
        return True

    def begin_light_pass(self, *args, **kwargs):
        pass

    def end_light_pass(self, *args, **kwargs):
        pass

    def composite_lights(self, *args, **kwargs):
        pass

    def draw_mesh_boss(self, *args, **kwargs):
        return False


def create_backend(width: int, height: int) -> RenderBackend:
    if RENDER_BACKEND == "cpu":
        surface = pygame.display.set_mode((width, height), DISPLAY_FLAGS)
        return CPUBackend(surface)
    if RENDER_BACKEND == "gpu":
        pygame.display.gl_set_attribute(pygame.GL_DEPTH_SIZE, 24)
        pygame.display.set_mode((width, height), pygame.OPENGL | pygame.DOUBLEBUF)
        return GPUBackend(width, height)
    raise ValueError(f"unknown RENDER_BACKEND {RENDER_BACKEND!r}")
