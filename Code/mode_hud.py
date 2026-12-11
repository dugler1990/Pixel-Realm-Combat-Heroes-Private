"""The top bar in a mode (docs/game_modes/PLAN_step6_modes.md 6): under the top timer, one line from the rules'
view(): the mode, what the timer counts, the wave, the heart's health with a bar, the hero's score, revives
left, and while he is down how long until he is back. Drawn in code, text surfaces cached by their text."""
import pygame

from game_session import MODE_NAMES

BAR_TOP_PX = 46            # below the timer (drawn at y 10)
PAD_PX = 8
GAP_PX = 18                # between the parts of the line
HEART_BAR_W, HEART_BAR_H = 120, 10
BACK = (10, 12, 18, 170)
TEXT = (235, 235, 235)
GOLD = (240, 212, 138)
HEART_FULL, HEART_LOW = (90, 220, 110), (230, 60, 50)


def clock(seconds):
    s = int(max(0, round(seconds)))
    return f"{s // 60:02}:{s % 60:02}"


def parts(view, hero_id):
    """The bar's parts, left to right: (text, colour) and ("heart", fraction) for the heart's bar."""
    out = [(MODE_NAMES.get(view.get("mode"), str(view.get("mode"))).upper(), GOLD)]
    out.append((view.get("timer_label", "Time"), TEXT))
    total = view.get("waves_total")
    if view.get("wave") is not None:
        out.append((f"Wave {view['wave']}" + (f"/{total}" if total else ""), TEXT))
    if view.get("heart_max"):
        out.append((f"Heart {view['heart']:.0f}", TEXT))
        out.append(("heart", view["heart"] / view["heart_max"]))
    out.append((f"Score {view.get('scores', {}).get(hero_id, view.get('score', 0))}", GOLD))
    left = (view.get("revives_left") or {}).get(hero_id)
    if left is not None:
        out.append((f"Revives {left}", TEXT))
    back_in = (view.get("revive_in") or {}).get(hero_id)
    if back_in is not None:
        out.append((f"Back in {clock(back_in)}", HEART_LOW))
    return out


class ModeHud:
    def __init__(self):
        self.font = pygame.font.Font(None, 25)
        self._cache = {}          # (text, colour) -> surface
        self._panel = None

    def _label(self, backend, text, colour):
        key = (text, colour)
        surf = self._cache.get(key)
        if surf is None:
            if len(self._cache) > 64:          # changing numbers: drop old textures
                for old in self._cache.values():
                    backend.invalidate_texture(old)
                self._cache.clear()
            surf = self._cache[key] = self.font.render(text, True, colour)
        return surf

    def draw(self, backend, view, hero_id):
        items = []
        for text, value in parts(view, hero_id):
            if text == "heart":
                items.append(("bar", value, (HEART_BAR_W, HEART_BAR_H)))
            else:
                surf = self._label(backend, text, value)
                items.append(("text", surf, surf.get_size()))
        width = sum(size[0] for _, _, size in items) + GAP_PX * (len(items) - 1) + 2 * PAD_PX
        height = max(size[1] for _, _, size in items) + 2 * PAD_PX
        sw = backend.get_size()[0]
        rect = pygame.Rect(0, BAR_TOP_PX, width, height)
        rect.centerx = sw // 2
        if self._panel is None or self._panel.get_size() != rect.size:
            if self._panel is not None:
                backend.invalidate_texture(self._panel)
            self._panel = pygame.Surface(rect.size, pygame.SRCALPHA)
            self._panel.fill(BACK)
        backend.blit(self._panel, rect.topleft, cache_key=id(self._panel))
        x = rect.x + PAD_PX
        for kind, value, (w, h) in items:
            y = rect.centery - h // 2
            if kind == "text":
                backend.blit(value, (x, y), cache_key=id(value))
            else:
                f = max(0.0, min(1.0, value))
                backend.draw_rect((20, 20, 24), pygame.Rect(x - 2, y - 2, w + 4, h + 4), 0)
                colour = tuple(int(lo + (hi - lo) * f) for lo, hi in zip(HEART_LOW, HEART_FULL))
                if f > 0:
                    backend.draw_rect(colour, pygame.Rect(x, y, max(1, int(w * f)), h), 0)
            x += w + GAP_PX
