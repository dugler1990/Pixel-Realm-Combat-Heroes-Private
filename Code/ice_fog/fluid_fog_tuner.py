"""GPU fog look tuner using the project's settings-menu look (legion_ui bars).

From Code/:

    python -m ice_fog.fluid_fog_tuner

M opens and closes the options menu (hint on screen when closed).
Up/Down select, Left/Right change. Space refills, Backspace clears smoke.
P prints. Esc quits.
"""

from __future__ import annotations

import os
import sys

import pygame

_CODE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _CODE not in sys.path:
    sys.path.insert(0, _CODE)

import legion_ui as L
from gpu_fluid_smoke import GpuFluidSmoke
from ice_fog.fluid_fog import FogFluidDrip
from ice_fog.geometry import FogCircle
from render_backend import create_backend


class _FakeWeather:
    wind_direction = 180.0
    wind_intensity = 4.0

    def calculate_wind_force(self):
        return (-4.0, 0.0)


class FogSmokeSettings:
    """Row list + step_left/step_right, same shape SettingsMenu expects from GameSettings."""

    # Volume first — that is what actually fills the screen.
    MENU_ROWS = (
        "volume",
        "splat_size",
        "splat_count",
        "drip_rate",
        "thickness",
        "rise_thickness",
        "alpha_cap",
        "linger",
        "curl",
        "buoyancy",
        "wind",
        "cool_r",
        "cool_g",
        "cool_b",
        "warm_r",
        "warm_g",
        "warm_b",
    )

    def __init__(self, fluid: GpuFluidSmoke, drip: FogFluidDrip):
        self.fluid = fluid
        self.drip = drip

    def _rgb(self, attr, i):
        return float(getattr(self.fluid, attr)[i])

    def _set_rgb(self, attr, i, value):
        vals = list(getattr(self.fluid, attr))
        vals[i] = max(0.0, min(1.0, value))
        setattr(self.fluid, attr, tuple(vals))
        self.fluid.rise_cool_rgb = self.fluid.cool_rgb
        self.fluid.rise_warm_rgb = self.fluid.warm_rgb

    def row_label(self, key):
        return {
            "volume": "Smoke volume",
            "splat_size": "Splat size",
            "splat_count": "Splats per drip",
            "drip_rate": "Drip interval ms",
            "thickness": "Draw gain",
            "rise_thickness": "Rise gain",
            "alpha_cap": "Alpha cap",
            "linger": "Linger",
            "curl": "Curl",
            "buoyancy": "Buoyancy",
            "wind": "Wind push",
            "cool_r": "Cool R",
            "cool_g": "Cool G",
            "cool_b": "Cool B",
            "warm_r": "Dense R",
            "warm_g": "Dense G",
            "warm_b": "Dense B",
        }[key]

    def row_value(self, key):
        f, d = self.fluid, self.drip
        if key == "volume":
            return f"{d.amount:.2f}"
        if key == "splat_size":
            return f"{d.radius_px:.0f}"
        if key == "splat_count":
            return f"{d.splats_per_drip}"
        if key == "drip_rate":
            return f"{d.interval_ms}"
        if key == "cool_r":
            return f"{self._rgb('cool_rgb', 0):.2f}"
        if key == "cool_g":
            return f"{self._rgb('cool_rgb', 1):.2f}"
        if key == "cool_b":
            return f"{self._rgb('cool_rgb', 2):.2f}"
        if key == "warm_r":
            return f"{self._rgb('warm_rgb', 0):.2f}"
        if key == "warm_g":
            return f"{self._rgb('warm_rgb', 1):.2f}"
        if key == "warm_b":
            return f"{self._rgb('warm_rgb', 2):.2f}"
        if key == "curl":
            return f"{f.curl_strength:.1f}"
        if key == "buoyancy":
            return f"{f.buoyancy:.2f}"
        if key == "thickness":
            return f"{f.ground_gain:.2f}"
        if key == "rise_thickness":
            return f"{f.rise_gain:.2f}"
        if key == "wind":
            return f"{f.wind_scale:.3f}"
        if key == "linger":
            return f"{f.den_dissipation:.3f}"
        if key == "alpha_cap":
            return f"{f.ground_alpha_cap:.2f}"
        return ""

    def step_left(self, key):
        self._step(key, -1)

    def step_right(self, key):
        self._step(key, 1)

    def activate_row(self, key):
        pass

    def _step(self, key, direction):
        f, d = self.fluid, self.drip
        if key == "volume":
            d.amount = max(0.0, min(1.5, d.amount + direction * 0.05))
        elif key == "splat_size":
            d.radius_px = max(10.0, min(220.0, d.radius_px + direction * 10.0))
        elif key == "splat_count":
            d.splats_per_drip = max(0, min(16, d.splats_per_drip + direction))
        elif key == "drip_rate":
            # Higher ms = less often = less smoke. Left lowers the number.
            d.interval_ms = max(20, min(500, d.interval_ms + direction * 20))
        elif key.startswith("cool_"):
            i = "rgb".index(key[-1])
            self._set_rgb("cool_rgb", i, self._rgb("cool_rgb", i) + direction * 0.03)
        elif key.startswith("warm_"):
            i = "rgb".index(key[-1])
            self._set_rgb("warm_rgb", i, self._rgb("warm_rgb", i) + direction * 0.03)
        elif key == "curl":
            f.curl_strength = max(0.0, min(40.0, f.curl_strength + direction * 1.0))
        elif key == "buoyancy":
            f.buoyancy = max(0.0, min(3.0, f.buoyancy + direction * 0.05))
        elif key == "thickness":
            f.ground_gain = max(0.0, min(4.0, f.ground_gain + direction * 0.1))
        elif key == "rise_thickness":
            f.rise_gain = max(0.0, min(4.0, f.rise_gain + direction * 0.1))
        elif key == "wind":
            f.wind_scale = max(0.0, min(0.4, f.wind_scale + direction * 0.01))
        elif key == "linger":
            f.den_dissipation = max(0.90, min(0.999, f.den_dissipation + direction * 0.002))
        elif key == "alpha_cap":
            f.ground_alpha_cap = max(0.0, min(1.0, f.ground_alpha_cap + direction * 0.02))
            f.rise_alpha_cap = f.ground_alpha_cap * 0.75


class FogSmokeMenu:
    """Same control and draw pattern as SettingsMenu — framed panel, steel bars."""

    TOGGLE_KEY = pygame.K_m
    TOGGLE_LABEL = "M"

    def __init__(self, settings: FogSmokeSettings):
        self.settings = settings
        self.visible = True
        self.selected_row = 0

    def toggle(self):
        self.visible = not self.visible

    def handle_events(self, events):
        if not self.visible:
            return
        for event in events:
            if event.type != pygame.KEYDOWN:
                continue
            rows = self.settings.MENU_ROWS
            if event.key == pygame.K_UP:
                self.selected_row = max(0, self.selected_row - 1)
            elif event.key == pygame.K_DOWN:
                self.selected_row = min(len(rows) - 1, self.selected_row + 1)
            elif event.key == pygame.K_LEFT:
                self.settings.step_left(rows[self.selected_row])
            elif event.key == pygame.K_RIGHT:
                self.settings.step_right(rows[self.selected_row])

    def draw(self, backend):
        kit = L.kit_for(backend)
        if not self.visible:
            hint = kit.label(
                f"{self.TOGGLE_LABEL} opens the fog options",
                "body",
                16,
                L.GOLD,
                spacing=0.1,
            )
            L.draw(backend, hint, (kit.px(24), kit.px(24)))
            return

        rows = [(self.settings.row_label(k), self.settings.row_value(k)) for k in self.settings.MENU_ROWS]
        bar_h, gap = kit.px(40), kit.px(8)
        pad = kit.px(34)
        kicker = kit.label("Fog smoke", "body", 13, L.GOLD, spacing=0.22, upper=True)
        title = kit.label("Look", "display", 40, L.GOLD)
        hint = kit.label(
            f"{self.TOGGLE_LABEL} closes · Left/Right change · Space refill · Backspace clear · Esc quits",
            "body",
            13,
            L.GOLD,
            spacing=0.1,
        )
        width = min(kit.px(640), kit.width - kit.px(64))
        height = (
            2 * pad
            + kicker.get_height()
            + title.get_height()
            + kit.px(12)
            + len(rows) * (bar_h + gap)
            + kit.px(10)
            + hint.get_height()
        )
        # Keep the panel on the right so the fog bank stays visible on the left.
        x = kit.width - width - kit.px(32)
        y = (kit.height - height) // 2
        L.draw(backend, kit.panel(width, height), (x, y))
        cx, cy = x + pad, y + pad
        L.draw(backend, kicker, (cx, cy))
        cy += kicker.get_height()
        L.draw(backend, title, (cx, cy))
        cy += title.get_height() + kit.px(12)
        for i, (name, value) in enumerate(rows):
            selected = i == self.selected_row
            colour = L.TEXT_ON if selected else L.TEXT
            label = kit.label(name, "display", 15, colour, spacing=0.12, upper=True)
            shown = kit.label(value, "medium", 15, L.GOLD)
            kit.draw_bar(
                backend,
                pygame.Rect(cx, cy, width - 2 * pad, bar_h),
                label,
                selected,
                value=shown,
            )
            cy += bar_h + gap
        L.draw(backend, hint, (cx, cy + kit.px(10) - gap))


def main():
    for key in ("SDL_VIDEODRIVER", "SDL_AUDIODRIVER"):
        os.environ.pop(key, None)
    os.environ.setdefault("RENDER_BACKEND", "gpu")

    pygame.init()
    w, h = 1100, 720
    backend = create_backend(w, h)
    pygame.display.set_caption("Ice fog fluid tuner")
    clock = pygame.time.Clock()

    fluid = GpuFluidSmoke(backend)
    drip = FogFluidDrip()
    drip.attach(fluid)
    # Fog on the left half; menu panel sits on the right. No opening burst —
    # dial Smoke volume up, or Space to refill.
    circle = FogCircle(w * 0.32, h * 0.55, 240.0)
    weather = _FakeWeather()
    offset = (0.0, 0.0)
    menu = FogSmokeMenu(FogSmokeSettings(fluid, drip))

    running = True
    while running:
        dt_ms = clock.tick(60)
        dt = dt_ms / 1000.0
        now = pygame.time.get_ticks()
        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == FogSmokeMenu.TOGGLE_KEY:
                    menu.toggle()
                elif event.key == pygame.K_SPACE:
                    drip.burst(fluid, circle)
                elif event.key == pygame.K_BACKSPACE:
                    fluid.clear_smoke()
                elif event.key == pygame.K_p:
                    f, d = fluid, drip
                    print(
                        "amount=", d.amount,
                        "radius_px=", d.radius_px,
                        "splats_per_drip=", d.splats_per_drip,
                        "interval_ms=", d.interval_ms,
                        "cool_rgb=", f.cool_rgb,
                        "warm_rgb=", f.warm_rgb,
                        "curl=", f.curl_strength,
                        "buoyancy=", f.buoyancy,
                        "ground_gain=", f.ground_gain,
                        "rise_gain=", f.rise_gain,
                        "wind_scale=", f.wind_scale,
                        "den_dissipation=", f.den_dissipation,
                        "ground_alpha_cap=", f.ground_alpha_cap,
                    )
        menu.handle_events(events)

        drip.tick(fluid, circle, now)
        fluid.step(dt, weather, offset, (w, h))

        backend.fill((16, 18, 24))
        fluid.draw_ground()
        fluid.draw_rise()
        menu.draw(backend)
        backend.present()

    drip.detach(fluid)
    pygame.quit()


if __name__ == "__main__":
    main()
