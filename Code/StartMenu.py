import os

import pygame
from game_logging import get_debug_logger
import legion_ui as L

_game_flow_log = get_debug_logger("game_flow")

# Shown on a bar that leads nowhere yet.
GREYED = (128, 121, 108)

# (name, built). An entry that is not built is shown greyed and the arrows step over it.
MAIN = [
    ("Adventure", False),
    ("Single map", True),
    ("Worlds", False),
    ("Social", False),
    ("Settings", True),
]
SINGLE_MAP = [
    ("Play alone", True),
    ("Play online", True),
    ("Back", True),
]
# Dev convenience, only with PRCH_DEV_MENU=1: two clients on this computer, no account.
LOCAL_COOP = ("Local co-op (dev)", True)


class StartMenu:
    """The title screen: the fortress gate in the rain, the logo, and the options as steel bars.
    Two lists: the main one, and Single map's (alone or online)."""

    def __init__(self, game, input_manager):
        self.game = game
        self.input_manager = input_manager
        self.single_map = list(SINGLE_MAP)
        if os.getenv("PRCH_DEV_MENU") == "1":
            self.single_map.insert(-1, LOCAL_COOP)
        self.notice = ""  # one line under the options (e.g. online play not set up)
        self._kit = None
        self.reset()

    def reset(self):
        """The main list, on its first entry that leads somewhere."""
        self._show(MAIN)

    def _show(self, entries):
        self.entries = entries
        self.options = [name for name, _ in entries]
        self.selected_option = next(i for i, (_, built) in enumerate(entries) if built)

    def _look(self):
        if self._kit is None:
            backend = self.game.backend
            self._kit = L.kit_for(backend)
            self._scene = L.Scene(self._kit, "hall-sharp.jpg", rain=True, torches=L.GATE_TORCHES)
            self._notice = L.TextSlot(backend, self._kit, "body", 15, L.RED)
        return self._kit

    def draw(self):
        kit, backend = self._look(), self.game.backend
        self._scene.draw(backend)
        L.draw(backend, kit.shade("left"), (0, 0))
        L.draw(backend, kit.shade("vignette"), (0, 0))
        x, y = round(kit.width * 0.08), round(kit.height * 0.05)
        kicker = kit.label("Pixel Realm", "body", 13, L.GOLD, spacing=0.28, upper=True)
        L.draw(backend, kicker, (x, y))
        y += kicker.get_height() + kit.px(6)
        logo = kit.picture("logo.png", width=min(kit.px(500), round(kit.width * 0.38)))
        L.draw(backend, logo, (x - kit.px(10), y))
        y += logo.get_height() + kit.px(18)
        width, height, gap = kit.px(440), kit.px(46), kit.px(12)
        pressed = self.input_manager.is_key_pressed(pygame.K_RETURN)
        for i, (option, built) in enumerate(self.entries):
            selected = i == self.selected_option
            colour = GREYED if not built else L.TEXT_ON if selected else L.TEXT
            label = kit.label(option, "display", 16, colour, spacing=0.14, upper=True)
            kit.draw_bar(backend, pygame.Rect(x, y, width, height), label, selected, pressed=selected and pressed)
            y += height + gap
        hint = kit.label("Arrows move · Enter confirms", "body", 13, L.GOLD, spacing=0.12)
        L.draw(backend, hint, (x, y + kit.px(6)))
        if self.notice:
            self._notice.draw(self.notice, (x, y + kit.px(14) + hint.get_height()))

    def _step(self, direction):
        """The next entry that leads somewhere, in that direction; stays put at the end."""
        i = self.selected_option + direction
        while 0 <= i < len(self.entries):
            if self.entries[i][1]:
                self.selected_option = i
                return
            i += direction

    def handle_events(self):
        if self.input_manager.is_key_just_pressed(pygame.K_UP):
            self._step(-1)
        elif self.input_manager.is_key_just_pressed(pygame.K_DOWN):
            self._step(1)
        elif self.input_manager.is_key_just_pressed(pygame.K_ESCAPE):
            if self.entries is not MAIN:
                self.reset()
        elif self.input_manager.is_key_just_pressed(pygame.K_RETURN):
            selected = self.options[self.selected_option]
            if selected == "Single map":
                self._show(self.single_map)
            elif selected == "Back":
                self.reset()
            elif selected == "Play alone":
                # Hero, attributes, level cards, level (Main2's states).
                self.game.in_start_menu = False
            elif selected == "Play online":
                # Online play has its own screens (Main2 online_* states); no player
                # selection first -- the character is picked in the lobby.
                self.game.open_online()
            elif selected == "Local co-op (dev)":
                # Proceed through the normal player-selection screen, then Main2
                # short-circuits straight to level 6 + connect. See Game._state_player_selection.
                self.game.multiplayer_pending = True
                self.game.in_start_menu = False
            elif selected == "Settings":
                _game_flow_log.debug("Settings selected")
                self.game.settings_menu.toggle()
