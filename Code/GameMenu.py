import pygame

import journey
import legion_ui as L


class GameMenu:
    """The in-game menu (Esc in a level; docs/game_modes/PLAN_step5_world_map.md 1): a framed panel over
    the paused level, its rows from journey.game_menu_rows (Resume, Settings, Exit to menu). Up/Down
    select, Enter chooses, Esc resumes. Main2 draws the level still beneath and acts on the choice."""

    def __init__(self, game, input_manager):
        self.game = game
        self.input_manager = input_manager
        self.options = journey.game_menu_rows()
        self.selected_option = 0
        self.title = ""   # where he is: the level's name

    def open(self, title=""):
        self.selected_option = 0
        self.title = title

    def handle_events(self):
        """The row chosen (one of journey.GAME_MENU_ROWS), RESUME on Esc, else None."""
        im = self.input_manager
        if im.is_key_just_pressed(pygame.K_ESCAPE):
            return journey.RESUME
        if im.is_key_just_pressed(pygame.K_UP):
            self.selected_option = max(0, self.selected_option - 1)
        elif im.is_key_just_pressed(pygame.K_DOWN):
            self.selected_option = min(len(self.options) - 1, self.selected_option + 1)
        elif im.is_key_just_pressed(pygame.K_RETURN):
            return self.options[self.selected_option]
        return None

    def draw(self):
        backend = self.game.backend
        kit = L.kit_for(backend)
        L.draw(backend, kit.shade("dim"), (0, 0))
        bar_h, gap, pad = kit.px(46), kit.px(12), kit.px(30)
        kicker = kit.label("Paused", "body", 13, L.GOLD, spacing=0.22, upper=True)
        title = kit.label(self.title or "Menu", "display", 32, L.GOLD)
        hint = kit.label("Esc resumes", "body", 13, L.GOLD, spacing=0.1)
        width = max(kit.px(380), title.get_width() + 2 * pad)
        height = (2 * pad + kicker.get_height() + title.get_height() + kit.px(14)
                  + len(self.options) * (bar_h + gap) + hint.get_height())
        x, y = (kit.width - width) // 2, (kit.height - height) // 2
        L.draw(backend, kit.panel(width, height), (x, y))
        cx, cy = x + pad, y + pad
        L.draw(backend, kicker, (cx, cy))
        cy += kicker.get_height()
        L.draw(backend, title, (cx, cy))
        cy += title.get_height() + kit.px(14)
        pressed = self.input_manager.is_key_pressed(pygame.K_RETURN)
        for i, option in enumerate(self.options):
            selected = i == self.selected_option
            label = kit.label(option, "display", 16, L.TEXT_ON if selected else L.TEXT, spacing=0.14, upper=True)
            kit.draw_bar(backend, pygame.Rect(cx, cy, width - 2 * pad, bar_h), label, selected,
                         pressed=selected and pressed)
            cy += bar_h + gap
        L.draw(backend, hint, (cx, cy))
