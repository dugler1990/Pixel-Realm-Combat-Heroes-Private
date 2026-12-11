import pygame

import legion_ui as L
from game_session import MODE_NAMES
from level_layouts import LEVEL_NAMES


class ModeList:
    """The mode list (docs/game_modes/PLAN_step6_modes.md 1): after a level card, when the level offers more
    than Skirmish (match_rules.modes_for). A framed panel over the level cards: the level's name, one bar per
    mode. Up/Down select, Enter plays, Esc goes back to the cards. Main2 draws the cards beneath and acts."""

    def __init__(self, game, input_manager):
        self.game = game
        self.input_manager = input_manager
        self.level = None
        self.modes = []
        self.selected_option = 0

    def open(self, level, modes):
        self.level, self.modes, self.selected_option = level, list(modes), 0

    def handle_events(self):
        """("play", mode), ("back",) or None."""
        im = self.input_manager
        if im.is_key_just_pressed(pygame.K_ESCAPE):
            return ("back",)
        if im.is_key_just_pressed(pygame.K_UP):
            self.selected_option = max(0, self.selected_option - 1)
        elif im.is_key_just_pressed(pygame.K_DOWN):
            self.selected_option = min(len(self.modes) - 1, self.selected_option + 1)
        elif im.is_key_just_pressed(pygame.K_RETURN) and self.modes:
            return ("play", self.modes[self.selected_option])
        return None

    def draw(self):
        backend = self.game.backend
        kit = L.kit_for(backend)
        L.draw(backend, kit.shade("dim"), (0, 0))
        bar_h, gap, pad = kit.px(46), kit.px(12), kit.px(30)
        kicker = kit.label(f"Level {self.level} · mode", "body", 13, L.GOLD, spacing=0.22, upper=True)
        title = kit.label(LEVEL_NAMES.get(self.level, ""), "display", 32, L.GOLD)
        hint = kit.label("Enter plays · Esc back to the levels", "body", 13, L.GOLD, spacing=0.1)
        width = max(kit.px(380), title.get_width() + 2 * pad, hint.get_width() + 2 * pad)
        height = (2 * pad + kicker.get_height() + title.get_height() + kit.px(14)
                  + len(self.modes) * (bar_h + gap) + hint.get_height())
        x, y = (kit.width - width) // 2, (kit.height - height) // 2
        L.draw(backend, kit.panel(width, height), (x, y))
        cx, cy = x + pad, y + pad
        L.draw(backend, kicker, (cx, cy))
        cy += kicker.get_height()
        L.draw(backend, title, (cx, cy))
        cy += title.get_height() + kit.px(14)
        pressed = self.input_manager.is_key_pressed(pygame.K_RETURN)
        for i, mode in enumerate(self.modes):
            selected = i == self.selected_option
            label = kit.label(MODE_NAMES.get(mode, mode), "display", 16, L.TEXT_ON if selected else L.TEXT,
                              spacing=0.14, upper=True)
            kit.draw_bar(backend, pygame.Rect(cx, cy, width - 2 * pad, bar_h), label, selected,
                         pressed=selected and pressed)
            cy += bar_h + gap
        L.draw(backend, hint, (cx, cy))
