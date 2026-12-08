import pygame
import legion_ui as L

COLOR_LABELS = {"factions": "Factions", "enemies": "Enemies"}
CORNER_LABELS = {
    "bottom_right": "Bottom right",
    "bottom_left": "Bottom left",
    "top_left": "Top left",
    "top_right": "Top right",
}
MAP_SETTINGS = ("minimap_colors", "minimap_corner")


class SettingsMenu:
    """The settings overlay, over any screen: a framed panel of steel bars, one per setting,
    with its value on the right. Up/Down select, Left/Right change, Enter toggles, Esc closes.
    Map (the minimap's colours and corner) is a second page of the same panel."""

    def __init__(self, settings):
        self.settings = settings
        self.visible = False
        self.page = "root"
        self.selected_row = 0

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
        elif self.selected_row < len(self.settings.MENU_ROWS):
            setting_id = self.settings.MENU_ROWS[self.selected_row]
        else:
            return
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
        s = self.settings
        if self.page == "map":
            return [
                ("Colours", COLOR_LABELS[s.minimap_color_mode]),
                ("Corner", CORNER_LABELS[s.minimap_corner]),
            ]
        return [
            ("Music", f"{s.music_volume}%"),
            ("Effects", f"{s.sfx_volume}%"),
            ("Environment", f"{s.environment_speed:.2f}x"),
            ("Frame cap", f"{s.fps_cap}"),
            ("Debug", "On" if s.debug_mode else "Off"),
            ("Faction outlines", "On" if s.debug_faction_outlines else "Off"),
            ("Gold popup", "On" if s.gold_pickup_popup else "Off"),
            ("Speech bubbles", "On" if s.speech_bubbles else "Off"),
            ("Conversation text", "On" if s.conversation_text else "Off"),
            ("Voice", "On" if s.voice_enabled else "Off"),
            ("Map", ""),
        ]

    def draw(self, backend):
        """Over whatever Main2 drew beneath. Values come from a small fixed set of strings, so
        each is a kept label."""
        if not self.visible:
            return
        kit = L.kit_for(backend)
        L.draw(backend, kit.shade("dim"), (0, 0))
        rows = self._rows()
        bar_h, gap = kit.px(40), kit.px(8)
        pad = kit.px(34)
        on_map = self.page == "map"
        kicker = kit.label("Settings", "body", 13, L.GOLD, spacing=0.22, upper=True)
        title = kit.label("Map" if on_map else "Options", "display", 40, L.GOLD)
        hint_text = ("Left and right change a value · Esc goes back" if on_map
                     else "Left and right change a value · Enter opens Map · Esc closes")
        hint = kit.label(hint_text, "body", 13, L.GOLD, spacing=0.1)
        width = min(kit.px(640), kit.width - kit.px(64))
        height = (2 * pad + kicker.get_height() + title.get_height() + kit.px(12)
                  + len(rows) * (bar_h + gap) + kit.px(10) + hint.get_height())
        x, y = (kit.width - width) // 2, (kit.height - height) // 2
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
            shown = kit.label(value, "medium", 15, L.GOLD) if value else None
            kit.draw_bar(backend, pygame.Rect(cx, cy, width - 2 * pad, bar_h), label, selected, value=shown)
            cy += bar_h + gap
        L.draw(backend, hint, (cx, cy + kit.px(10) - gap))
