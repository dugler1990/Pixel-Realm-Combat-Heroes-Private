import pygame

ROW_H = 50
HEADER = 78
FOOTER = 40

COLOR_LABELS = {"factions": "Factions", "enemies": "Enemies"}
CORNER_LABELS = {
    "bottom_right": "Bottom right",
    "bottom_left": "Bottom left",
    "top_left": "Top left",
    "top_right": "Top right",
}
MAP_SETTINGS = ("minimap_colors", "minimap_corner")


class SettingsMenu:
    """D-pad settings overlay. Map is a second page of the same panel."""

    def __init__(self, settings):
        self.settings = settings
        self.visible = False
        self.page = "root"
        self.selected_row = 0
        self.title_font = pygame.font.Font(None, 42)
        self.row_font = pygame.font.Font(None, 34)
        self.help_font = pygame.font.Font(None, 26)

    def toggle(self):
        self.visible = not self.visible
        if not self.visible:
            self.page = "root"

    def _root_count(self):
        return len(self.settings.MENU_ROWS) + 1

    def _row_count(self):
        if self.page == "map":
            return len(MAP_SETTINGS)
        return self._root_count()

    def handle_events(self, events):
        if not self.visible:
            return
        for event in events:
            if event.type != pygame.KEYDOWN:
                continue
            if event.key == pygame.K_ESCAPE:
                self._back()
            elif event.key == pygame.K_UP:
                self.selected_row = max(0, self.selected_row - 1)
            elif event.key == pygame.K_DOWN:
                self.selected_row = min(self._row_count() - 1, self.selected_row + 1)
            elif event.key == pygame.K_LEFT:
                self._change(-1)
            elif event.key == pygame.K_RIGHT:
                self._change(1)
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                self._activate()

    def _back(self):
        if self.page == "map":
            self.page = "root"
            self.selected_row = len(self.settings.MENU_ROWS)
            return
        self.visible = False
        self.page = "root"

    def _change(self, direction):
        if self.page == "map":
            setting_id = MAP_SETTINGS[self.selected_row]
            if direction < 0:
                self.settings.step_left(setting_id)
            else:
                self.settings.step_right(setting_id)
            return
        if self.selected_row >= len(self.settings.MENU_ROWS):
            return
        setting_id = self.settings.MENU_ROWS[self.selected_row]
        if direction < 0:
            self.settings.step_left(setting_id)
        else:
            self.settings.step_right(setting_id)

    def _activate(self):
        if self.page == "root" and self.selected_row == len(self.settings.MENU_ROWS):
            self.page = "map"
            self.selected_row = 0
            return
        if self.page == "map":
            self.settings.activate_row(MAP_SETTINGS[self.selected_row])
            return
        self.settings.activate_row(self.settings.MENU_ROWS[self.selected_row])

    def _rows(self):
        if self.page == "map":
            return [
                ("Colors", COLOR_LABELS[self.settings.minimap_color_mode]),
                ("Corner", CORNER_LABELS[self.settings.minimap_corner]),
            ]
        return [
            ("Music Volume", f"{self.settings.music_volume}%"),
            ("SFX Volume", f"{self.settings.sfx_volume}%"),
            ("Environment Speed", f"{self.settings.environment_speed:.2f}x"),
            ("FPS Cap", f"{self.settings.fps_cap}"),
            ("Debug Mode", "ON" if self.settings.debug_mode else "OFF"),
            ("Faction hitbox outlines", "ON" if self.settings.debug_faction_outlines else "OFF"),
            ("Gold pickup popup", "ON" if self.settings.gold_pickup_popup else "OFF"),
            ("Map", ""),
        ]

    def draw(self, surface):
        if not self.visible:
            return
        overlay = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        surface.blit(overlay, (0, 0))

        width = min(860, surface.get_width() - 80)
        height = HEADER + self._root_count() * ROW_H + FOOTER
        x = (surface.get_width() - width) // 2
        y = (surface.get_height() - height) // 2
        panel_rect = pygame.Rect(x, y, width, height)
        pygame.draw.rect(surface, (30, 30, 30), panel_rect, border_radius=12)
        pygame.draw.rect(surface, (220, 220, 220), panel_rect, 2, border_radius=12)

        title_text = "Map" if self.page == "map" else "Settings"
        title = self.title_font.render(title_text, True, (240, 240, 240))
        surface.blit(title, (x + 24, y + 18))

        row_y = y + HEADER
        for i, (label, value) in enumerate(self._rows()):
            row_rect = pygame.Rect(x + 18, row_y + i * ROW_H, width - 36, ROW_H - 8)
            if i == self.selected_row:
                pygame.draw.rect(surface, (60, 95, 130), row_rect, border_radius=8)
                pygame.draw.rect(surface, (180, 220, 255), row_rect, 2, border_radius=8)
                color = (255, 255, 255)
            else:
                color = (210, 210, 210)
            text = self.row_font.render(label, True, color)
            surface.blit(text, (row_rect.x + 14, row_rect.y + 8))
            if value:
                val = self.row_font.render(value, True, color)
                surface.blit(val, (row_rect.right - val.get_width() - 14, row_rect.y + 8))

        if self.page == "map":
            help_text = "Up/Down select, Left/Right change, Enter change, Esc back"
        else:
            help_text = "Up/Down select, Left/Right change, Enter toggle, Esc close"
        help_surface = self.help_font.render(help_text, True, (200, 200, 200))
        surface.blit(help_surface, (x + 24, y + height - 32))
