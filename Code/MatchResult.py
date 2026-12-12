import pygame

import legion_ui as L
from game_session import MODE_NAMES
from level_layouts import LEVEL_NAMES
from match_rules import OUTCOME_NAMES, REASON_NAMES

PLAY_AGAIN, CHOOSE_LEVEL, MAIN_MENU = "Play again", "Choose level", "Main menu"


def lines(result, best, new_best):
    """The result's rows: (label, value)."""
    t = int(round(result.get("time_s", 0)))
    rows = [("Score", str(result.get("score", 0))), ("Kills", str(result.get("kills", 0)))]
    if result.get("waves") is not None:
        total = result.get("waves_total")
        rows.append(("Waves", f"{result['waves']}" + (f" of {total}" if total else " held")))
    rows.append(("Time", f"{t // 60:02}:{t % 60:02}"))
    rows.append(("Best", (f"{best}  new best" if new_best else str(best)) if best is not None else "-"))
    return rows


class MatchResult:
    """The end of a Single map mode (docs/game_modes/PLAN_step6_modes.md 7), in the death menu's look: Won /
    Lost / Time up, why it was lost, score, kills, waves, time, best score (marked when new). Play again, Choose level, Main menu.
    Main2 fills it (show) and acts on the choice."""

    def __init__(self, game, input_manager):
        self.game = game
        self.input_manager = input_manager
        self.options = [PLAY_AGAIN, CHOOSE_LEVEL, MAIN_MENU]
        self.selected_option = 0
        self.result = {}
        self.best = None
        self.new_best = False
        self._kit = None

    def show(self, result, best, new_best):
        self.result, self.best, self.new_best = dict(result), best, bool(new_best)
        self.selected_option = 0

    def draw(self):
        backend = self.game.backend
        if self._kit is None:
            self._kit = L.kit_for(backend)
            self._scene = L.Scene(self._kit, "hall-sharp.jpg", rain=True, torches=L.GATE_TORCHES)
        kit = self._kit
        self._scene.draw(backend)
        L.draw(backend, kit.shade("death" if self.result.get("outcome") == "lost" else "dim"), (0, 0))
        L.draw(backend, kit.shade("vignette"), (0, 0))
        bar_h, gap, pad = kit.px(46), kit.px(12), kit.px(30)
        mode = MODE_NAMES.get(self.result.get("mode"), "")
        place = LEVEL_NAMES.get(self.result.get("level"), "")
        kicker = kit.label(f"{mode} · {place}", "body", 13, L.GOLD, spacing=0.22, upper=True)
        title = kit.label(OUTCOME_NAMES.get(self.result.get("outcome"), ""), "display", 40, L.GOLD)
        why_text = REASON_NAMES.get(self.result.get("reason"))
        why = kit.label(why_text, "body", 16, L.RED) if why_text else None
        why_h = why.get_height() + kit.px(4) if why is not None else 0
        rows =[(kit.label(k, "body", 16, L.TEXT), kit.label(v, "display", 16, L.GOLD if k == "Best" and self.new_best
                                                                 else L.TEXT))
                for k, v in lines(self.result, self.best, self.new_best)]
        row_h = max(a.get_height() for a, _ in rows) + kit.px(6)
        width = max(kit.px(420), kicker.get_width() + 2 * pad)
        height = (2 * pad + kicker.get_height() + title.get_height() + why_h + kit.px(14) + len(rows) * row_h + kit.px(16)
                  + len(self.options) * (bar_h + gap) - gap)
        x, y = (kit.width - width) // 2, (kit.height - height) // 2
        L.draw(backend, kit.panel(width, height), (x, y))
        cx, cy = x + pad, y + pad
        L.draw(backend, kicker, (cx, cy))
        cy += kicker.get_height()
        L.draw(backend, title, (cx, cy))
        cy += title.get_height()
        if why is not None:
            L.draw(backend, why, (cx, cy))
            cy += why_h
        cy += kit.px(14)
        for label, value in rows:
            L.draw(backend, label, (cx, cy))
            L.draw(backend, value, (x + width - pad - value.get_width(), cy))
            cy += row_h
        cy += kit.px(16)
        pressed = self.input_manager.is_key_pressed(pygame.K_RETURN)
        for i, option in enumerate(self.options):
            selected = i == self.selected_option
            label = kit.label(option, "display", 16, L.TEXT_ON if selected else L.TEXT, spacing=0.14, upper=True)
            kit.draw_bar(backend, pygame.Rect(cx, cy, width - 2 * pad, bar_h), label, selected,
                         pressed=selected and pressed)
            cy += bar_h + gap

    def handle_events(self):
        if self.input_manager.is_key_just_pressed(pygame.K_UP):
            self.selected_option = max(0, self.selected_option - 1)
        elif self.input_manager.is_key_just_pressed(pygame.K_DOWN):
            self.selected_option = min(len(self.options) - 1, self.selected_option + 1)
        elif self.input_manager.is_key_just_pressed(pygame.K_RETURN):
            return self.options[self.selected_option]
        return None
