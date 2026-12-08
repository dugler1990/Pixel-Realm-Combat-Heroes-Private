import os
import time

import pygame
from game_logging import get_debug_logger
import legion_ui as L
from world_file import piece_name

_game_flow_log = get_debug_logger("game_flow")

# Shown on a bar that leads nowhere yet.
GREYED = (128, 121, 108)

# (name, built). An entry that is not built is shown greyed and the arrows step over it.
MAIN = [
    ("Adventure", True),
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

# When a save was last played, on its Load line.
PLAYED_AT_FORMAT = "%Y-%m-%d %H:%M"


def _count(n, word):
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def counter_parts(counters):
    """A hero's counters (hero_rules.COUNTERS) on his Load line: kills, deaths, levels, time played.
    None for a save written before the hero had counters."""
    if not counters:
        return []
    minutes = int(counters.get("played_s", 0) // 60)
    return [_count(int(counters.get("kills", 0)), "kill"), _count(int(counters.get("deaths", 0)), "death"),
            _count(int(counters.get("levels_visited", 0)), "level"),
            f"{minutes // 60} h {minutes % 60:02d} min played"]


class StartMenu:
    """The title screen: the fortress gate in the rain, the logo, and the options as steel bars.
    Lists: the main one, Single map's (alone or online), Adventure's (Continue, New, Load) and Load's
    (the save slots, from `game.saves`)."""

    def __init__(self, game, input_manager):
        self.game = game
        self.input_manager = input_manager
        self.single_map = list(SINGLE_MAP)
        if os.getenv("PRCH_DEV_MENU") == "1":
            self.single_map.insert(-1, LOCAL_COOP)
        self.notice = ""  # one line under the options (e.g. online play not set up)
        self.class_names = {}  # a hero record's class -> the name shown (Main2 fills it)
        self.slots = []        # save_store.SlotInfo, most recently played first
        self._kit = None
        self.reset()

    def reset(self, on=None):
        """The main list, on entry `on` (the list just left), else its first entry that leads somewhere."""
        self._show("main", MAIN)
        if on in self.options:
            self.selected_option = self.options.index(on)

    def _back_to_main(self):
        self.reset(on={"single_map": "Single map", "adventure": "Adventure"}.get(self.view))

    def _show(self, view, entries, details=None, slot_ids=None):
        self.view = view
        self.entries = entries
        self.options = [name for name, _ in entries]
        self.details = details or [None] * len(entries)   # a second line on the bar, or None
        self.slot_ids = slot_ids or [None] * len(entries)
        self.selected_option = next(i for i, (_, built) in enumerate(entries) if built)

    # -- Adventure ------------------------------------------------------------------------------------

    def _list_slots(self):
        saves = getattr(self.game, "saves", None)
        self.slots = saves.list_slots() if saves is not None else []

    def _readable(self):
        return [s for s in self.slots if s.error is None]

    def _open_adventure(self, on=None):
        self._list_slots()
        self._show("adventure", [("Continue", bool(self._readable())), ("New", True),
                                 ("Load", bool(self.slots)), ("Back", True)])
        if on in self.options and self.entries[self.options.index(on)][1]:
            self.selected_option = self.options.index(on)

    def _open_load(self):
        entries, details = [], []
        for info in self.slots:
            entries.append((info.name or info.slot, info.error is None))
            details.append(self.slot_line(info))
        self._show("load", entries + [("Back", True)], details + [None],
                   [s.slot for s in self.slots] + [None])

    def slot_line(self, info):
        """A save's second line: class, hero level, the level he stands in, when last played."""
        if info.error is not None:
            return "Made by a newer game: cannot be loaded" if info.too_new else "Damaged: cannot be loaded"
        hero_class = self.class_names.get(info.hero_class) or os.path.basename(
            os.path.normpath(str(info.hero_class or "?")))
        parts = [hero_class, f"Level {info.hero_level}"]
        if info.piece:
            parts.append(piece_name(info.piece))
        parts.extend(counter_parts(info.counters))
        if info.saved_at:
            parts.append(time.strftime(PLAYED_AT_FORMAT, time.localtime(info.saved_at)))
        return " · ".join(parts)

    # -- drawing --------------------------------------------------------------------------------------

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
        tall = kit.px(64)   # a save's bar: its name and a second line, as the hero roster's bars
        pressed = self.input_manager.is_key_pressed(pygame.K_RETURN)
        for i, (option, built) in enumerate(self.entries):
            selected = i == self.selected_option
            colour = GREYED if not built else L.TEXT_ON if selected else L.TEXT
            detail = self.details[i]
            if detail is None:
                label = kit.label(option, "display", 16, colour, spacing=0.14, upper=True)
                kit.draw_bar(backend, pygame.Rect(x, y, width, height), label, selected,
                             pressed=selected and pressed)
                y += height + gap
                continue
            name = kit.label(option, "display", 14, colour, spacing=0.08, upper=True)
            inside = width - 2 * (kit.bar_cap(tall, selected) + kit.px(10))
            lines = kit.lines(detail, "body", 12, GREYED if not built else L.MUTED, inside)
            text_h = name.get_height() + sum(row.get_height() for row in lines)
            bar_h = max(tall, text_h + kit.px(12))
            top = (bar_h - text_h) // 2
            extra = [(name, (0, top))]
            row_y = top + name.get_height()
            for row in lines:
                extra.append((row, (0, row_y)))
                row_y += row.get_height()
            kit.draw_bar(backend, pygame.Rect(x, y, width, bar_h), None, selected, pressed=selected and pressed,
                         extra=extra)
            y += bar_h + gap
        hint = kit.label("Arrows move · Enter confirms", "body", 13, L.GOLD, spacing=0.12)
        L.draw(backend, hint, (x, y + kit.px(6)))
        if self.notice:
            self._notice.draw(self.notice, (x, y + kit.px(14) + hint.get_height()))

    # -- input ----------------------------------------------------------------------------------------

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
            if self.view == "load":
                self._open_adventure(on="Load")
            elif self.view != "main":
                self._back_to_main()
        elif self.input_manager.is_key_just_pressed(pygame.K_RETURN):
            if not self.entries[self.selected_option][1]:
                return
            selected = self.options[self.selected_option]
            if self.view == "load":
                self._choose_slot()
            elif self.view == "adventure":
                self._choose_adventure(selected)
            elif selected == "Adventure":
                self.notice = ""
                self._open_adventure()
            elif selected == "Single map":
                self.notice = ""
                self._show("single_map", self.single_map)
            elif selected == "Back":
                self._back_to_main()
            elif selected == "Play alone":
                # Hero, attributes, level cards, level (Main2's states).
                self.game.adventure_pending = False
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

    def _choose_adventure(self, selected):
        if selected == "Continue":
            self.game.open_slot(self._readable()[0].slot)    # the most recently played
        elif selected == "New":
            # Hero, attributes, then the journey starts in the world's starting level (Main2).
            self.game.adventure_pending = True
            self.game.in_start_menu = False
        elif selected == "Load":
            self._open_load()
        elif selected == "Back":
            self._back_to_main()

    def _choose_slot(self):
        slot = self.slot_ids[self.selected_option]
        if slot is None:                                     # Back
            self._open_adventure(on="Load")
        else:
            self.game.open_slot(slot)
