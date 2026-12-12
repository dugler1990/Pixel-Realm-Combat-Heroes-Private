"""Dense fog volume via GpuFluidSmoke splats (same API as meteor linger drips).

Reusable: any caller with a FogCircle and level.fluid_smoke can drip mist inside
the region. No-ops when fluid is missing (CPU / headless).

Volume knobs live on FogFluidDrip (amount, radius, interval, splat count).
Display/motion knobs are applied via attach() on the fluid object.
"""

from __future__ import annotations

import math
import random
from typing import Optional, Protocol

from ice_fog.geometry import FogCircle

# Defaults for the combat scene (tuner can dial these down).
DRIP_INTERVAL_MS = 50
SPLATS_PER_DRIP = 8
AMOUNT = 0.55
RADIUS_PX = 120.0
RISE = 0.35
RADIUS_INSET = 0.95

# Display / motion while fog is active (saved/restored on the fluid object).
FOG_GROUND_GAIN = 2.2
FOG_RISE_GAIN = 1.8
FOG_DEN_DISSIPATION = 0.988
FOG_CURL_STRENGTH = 6.0
FOG_BUOYANCY = 0.35
FOG_WIND_SCALE = 0.04
FOG_RISE_UV = 0.06
FOG_COOL_RGB = (0.42, 0.48, 0.58)
FOG_WARM_RGB = (0.55, 0.60, 0.68)
FOG_RISE_COOL_RGB = (0.48, 0.52, 0.60)
FOG_RISE_WARM_RGB = (0.58, 0.62, 0.70)
FOG_GROUND_ALPHA_CAP = 0.72
FOG_RISE_ALPHA_CAP = 0.55

_FLUID_KEYS = (
    "ground_gain",
    "rise_gain",
    "den_dissipation",
    "curl_strength",
    "buoyancy",
    "wind_scale",
    "rise_uv",
    "cool_rgb",
    "warm_rgb",
    "rise_cool_rgb",
    "rise_warm_rgb",
    "ground_alpha_cap",
    "rise_alpha_cap",
)


class _FluidSmoke(Protocol):
    def queue_splat(self, world_pos, *, amount=1.0, radius_px=48.0, rise=0.35) -> None: ...


def random_point_in_circle(circle: FogCircle, *, inset: float = RADIUS_INSET):
    """Uniform-ish sample inside the circle (sqrt radius for area uniformity)."""
    ang = random.uniform(0.0, 2.0 * math.pi)
    rad = circle.r * inset * math.sqrt(random.uniform(0.0, 1.0))
    return (circle.cx + math.cos(ang) * rad, circle.cy + math.sin(ang) * rad)


def random_point_in_view(circle: FogCircle, view, *, tries: int = 8):
    """A point inside both the circle and the view rect (x, y, w, h). None: none found."""
    x, y, w, h = view
    for _ in range(tries):
        px = random.uniform(x, x + w)
        py = random.uniform(y, y + h)
        if circle.distance(px, py) < circle.r * RADIUS_INSET:
            return (px, py)
    return None


class FogFluidDrip:
    """Periodically queue fluid-smoke splats inside a fog circle.

    Volume (how much smoke is injected) is on this object:
    amount, radius_px, interval_ms, splats_per_drip, rise.
    """

    def __init__(
        self,
        *,
        interval_ms: int = DRIP_INTERVAL_MS,
        splats_per_drip: int = SPLATS_PER_DRIP,
        amount: float = AMOUNT,
        radius_px: float = RADIUS_PX,
        rise: float = RISE,
        wind_scale: Optional[float] = None,
        rgb=None,
        alpha_cap: Optional[float] = None,
        gain: Optional[float] = None,
    ):
        self.interval_ms = int(interval_ms)
        self.splats_per_drip = int(splats_per_drip)
        self.amount = float(amount)
        self.radius_px = float(radius_px)
        self.rise = float(rise)
        # How hard the wind pushes the fog. None: FOG_WIND_SCALE (calm).
        self.wind_scale = FOG_WIND_SCALE if wind_scale is None else float(wind_scale)
        # The look. None: the defaults above (cool grey-blue, cap 0.72, gain 2.2).
        self.rgb = None if rgb is None else tuple(float(c) for c in rgb)
        self.alpha_cap = None if alpha_cap is None else float(alpha_cap)
        self.gain = None if gain is None else float(gain)
        self._last_ms = -10**9
        self._saved = None

    def attach(self, fluid: Optional[_FluidSmoke]) -> None:
        """Cool calm fog look + thick occlusion; call once when the fog starts."""
        if fluid is None or self._saved is not None:
            return
        self._saved = {key: getattr(fluid, key, None) for key in _FLUID_KEYS}
        fluid.ground_gain = FOG_GROUND_GAIN if self.gain is None else self.gain
        fluid.rise_gain = FOG_RISE_GAIN if self.gain is None else self.gain * FOG_RISE_GAIN / FOG_GROUND_GAIN
        fluid.den_dissipation = FOG_DEN_DISSIPATION
        fluid.curl_strength = FOG_CURL_STRENGTH
        fluid.buoyancy = FOG_BUOYANCY
        fluid.wind_scale = self.wind_scale
        fluid.rise_uv = FOG_RISE_UV
        if self.rgb is None:
            fluid.cool_rgb = FOG_COOL_RGB
            fluid.warm_rgb = FOG_WARM_RGB
            fluid.rise_cool_rgb = FOG_RISE_COOL_RGB
            fluid.rise_warm_rgb = FOG_RISE_WARM_RGB
        else:
            fluid.cool_rgb = fluid.warm_rgb = self.rgb
            fluid.rise_cool_rgb = fluid.rise_warm_rgb = self.rgb
        cap = FOG_GROUND_ALPHA_CAP if self.alpha_cap is None else self.alpha_cap
        fluid.ground_alpha_cap = cap
        fluid.rise_alpha_cap = FOG_RISE_ALPHA_CAP if self.alpha_cap is None else cap * FOG_RISE_ALPHA_CAP / FOG_GROUND_ALPHA_CAP

    def detach(self, fluid: Optional[_FluidSmoke]) -> None:
        """Restore fluid tunables after the fog scene/region ends."""
        if fluid is None or self._saved is None:
            self._saved = None
            return
        for key, value in self._saved.items():
            if value is not None and hasattr(fluid, key):
                setattr(fluid, key, value)
        self._saved = None

    def tick(
        self,
        fluid: Optional[_FluidSmoke],
        circle: FogCircle,
        now_ms: int,
        view=None,
    ) -> None:
        """view (x, y, w, h), world px: splat only where the camera looks, so a region bigger than
        the screen is as thick on screen as a small one (the fluid drops splats off screen)."""
        if fluid is None or circle is None or circle.r <= 0:
            return
        if self.amount <= 0.0 or self.splats_per_drip <= 0:
            return
        if now_ms - self._last_ms < self.interval_ms:
            return
        self._last_ms = now_ms
        for _ in range(self.splats_per_drip):
            pos = random_point_in_view(circle, view) if view is not None else None
            if pos is None:
                pos = random_point_in_circle(circle)
            fluid.queue_splat(
                pos,
                amount=self.amount,
                radius_px=self.radius_px,
                rise=self.rise,
            )

    def burst(self, fluid: Optional[_FluidSmoke], circle: FogCircle, count: int = 24) -> None:
        """Immediate fill so the fog is thick before the first drip interval."""
        if fluid is None or circle is None or circle.r <= 0:
            return
        if self.amount <= 0.0:
            return
        for _ in range(count):
            pos = random_point_in_circle(circle)
            fluid.queue_splat(
                pos,
                amount=self.amount,
                radius_px=self.radius_px,
                rise=self.rise,
            )

    def reset(self) -> None:
        self._last_ms = -10**9
