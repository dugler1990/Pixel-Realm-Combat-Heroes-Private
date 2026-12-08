import pygame

import journey
import legion_ui as L
import world_file
from ImageCache import ImageCache

# The world map's marks, drawn in code over the region's painting.
AREA_OUTLINE = (240, 212, 138, 150)     # every area of the area plan
VISITED_FILL = (240, 212, 138, 90)      # a level he has been in: lit
VISITED_EDGE = (240, 212, 138, 255)
UNVISITED_FILL = (0, 0, 0, 170)         # built, not visited: dark
UNVISITED_EDGE = (110, 100, 84, 255)
SELECTED_EDGE = (255, 248, 220, 255)
HERO_DOT = (232, 96, 84, 255)           # where he stands, in his current level


class WorldMap:
    """The world map (docs/game_modes/PLAN_step5_world_map.md 5), after picking a save slot: the region's
    painting, the area plan's areas outlined, the journey's built levels drawn in their area. Levels he
    has been in are lit and can be picked; built levels he has not been in are dark; an area with no
    built level is its outline only. Arrows move between the lit levels (journey.step), Enter starts
    the one selected, Esc goes back. Opens on his current level."""

    def __init__(self, game, input_manager):
        self.game = game
        self.input_manager = input_manager
        self._kit = None
        self.world = None
        self.selectable = []
        self.selected = None
        self._base = None        # (key, surface): areas and levels, at the map's size on screen
        self._marks = None       # (key, surface): the selected level's edge and the hero's dot

    def open(self, world, progress, is_built):
        """Show `world` for a journey's `progress`; `is_built(piece)` says which levels are in the game."""
        self.world = world
        self.progress = dict(progress or {})
        self.built = [p for p in world.levels if is_built(p)]
        self.selectable = journey.unlocked(world, self.progress, is_built)
        if not self.selectable:
            start = world.start()
            if start is not None and is_built(start[0]):
                self.selectable = [start[0]]
        current = self.progress.get("piece")
        self.selected = current if current in self.selectable else (self.selectable[0] if self.selectable else None)
        files = world.world_map_files()
        self.picture_path = files[0] if files else None
        self.areas = world_file.load_areas(files[1]) if files else []
        self._drop(self._base)
        self._drop(self._marks)
        self._base = self._marks = None

    # -- input ----------------------------------------------------------------------------------------

    def handle_events(self):
        """("start", piece) on Enter, ("back",) on Esc, else None."""
        im = self.input_manager
        if im.is_key_just_pressed(pygame.K_ESCAPE):
            return ("back",)
        if im.is_key_just_pressed(pygame.K_RETURN) and self.selected is not None:
            return ("start", self.selected)
        moves = {pygame.K_LEFT: (-1, 0), pygame.K_RIGHT: (1, 0), pygame.K_UP: (0, -1), pygame.K_DOWN: (0, 1)}
        for key, direction in moves.items():
            if im.is_key_just_pressed(key) and self.selected is not None:
                self.selected = journey.step(self.centres(), self.selected, direction)
                return None
        return None

    def centres(self):
        """Each selectable level's centre in world-map px (the middle of its plan outline)."""
        out = {}
        for piece in self.selectable:
            points = self.world.plan_outline_world_px(piece)
            if points:
                xs, ys = [p[0] for p in points], [p[1] for p in points]
                out[piece] = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
        return out

    # -- drawing --------------------------------------------------------------------------------------

    def _layout(self):
        kit = self._kit
        x0, y0 = kit.px(36), kit.px(28)
        top = y0 + kit.font("body", 13).get_height() + kit.font("display", 40).get_height() + kit.px(12)
        bottom = kit.height - kit.px(18) - kit.font("body", 13).get_height() - kit.px(10)
        pw, ph = ImageCache.load_image(self.picture_path).get_size() if self.picture_path else (3, 2)
        s = min((kit.width - 2 * x0) / pw, (bottom - top) / ph)
        w, h = int(pw * s), int(ph * s)
        return (x0, y0), pygame.Rect((kit.width - w) // 2, top, w, h), s

    def draw(self):
        backend = self.game.backend
        if self._kit is None:
            self._kit = L.kit_for(backend)
            self._scene = L.Scene(self._kit, "hall-sharp.jpg")
            self._heading = L.TextSlot(backend, self._kit, "display", 40, L.GOLD)
            self._kicker = L.TextSlot(backend, self._kit, "body", 13, L.GOLD, spacing=0.22, upper=True)
        kit = self._kit
        self._scene.draw(backend)
        L.draw(backend, kit.shade("vignette"), (0, 0))
        (x, y), rect, s = self._layout()
        area = self._area_of(self.selected)
        kicker = self._kicker.draw(area.name if area else "World map", (x, y))
        self._heading.draw(world_file.piece_name(self.selected) if self.selected else "No level to enter",
                           (x, kicker.bottom))
        if self.picture_path:
            L.draw(backend, ImageCache.load_smooth(self.picture_path, rect.size), rect.topleft)
        L.draw(backend, self._base_layer(rect.size, s), rect.topleft)
        L.draw(backend, self._marks_layer(rect.size, s), rect.topleft)
        L.draw(backend, kit.frame_over(rect.w, rect.h), rect.topleft)
        hint = kit.label("Arrows move · Enter begins · Esc goes back", "body", 13, L.GOLD, spacing=0.12)
        L.draw(backend, hint, (x, kit.height - kit.px(18) - hint.get_height()))

    def _area_of(self, piece):
        if piece is None:
            return None
        area_id = piece.split("/")[1] if piece.count("/") >= 2 else None
        return next((a for a in self.areas if a.id == area_id), None)

    def _base_layer(self, size, s):
        key = (size, tuple(self.selectable), tuple(self.built))
        if self._base is None or self._base[0] != key:
            self._drop(self._base)
            layer = pygame.Surface(size, pygame.SRCALPHA)
            for area in self.areas:
                pygame.draw.lines(layer, AREA_OUTLINE, True, [(px * s, py * s) for px, py in area.points], 1)
            for piece in self.built:
                points = [(px * s, py * s) for px, py in self.world.plan_outline_world_px(piece)]
                if len(points) < 3:
                    continue
                lit = piece in self.selectable
                pygame.draw.polygon(layer, VISITED_FILL if lit else UNVISITED_FILL, points)
                pygame.draw.lines(layer, VISITED_EDGE if lit else UNVISITED_EDGE, True, points, 2 if lit else 1)
            self._base = (key, layer)
        return self._base[1]

    def _marks_layer(self, size, s):
        key = (size, self.selected)
        if self._marks is None or self._marks[0] != key:
            self._drop(self._marks)
            layer = pygame.Surface(size, pygame.SRCALPHA)
            if self.selected is not None:
                points = [(px * s, py * s) for px, py in self.world.plan_outline_world_px(self.selected)]
                if len(points) >= 3:
                    pygame.draw.lines(layer, SELECTED_EDGE, True, points, 3)
            here, at = self.progress.get("piece"), self.progress.get("position")
            if here in self.world.levels and at is not None:
                wx, wy = self.world.to_world_px(here, at)
                pygame.draw.circle(layer, HERO_DOT, (round(wx * s), round(wy * s)), max(3, self._kit.px(5)))
            self._marks = (key, layer)
        return self._marks[1]

    def _drop(self, kept):
        if kept is not None:
            self.game.backend.invalidate_texture(kept[1])
