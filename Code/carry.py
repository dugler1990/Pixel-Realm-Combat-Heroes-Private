"""Carry and throw: a liftable cube. Space picks up and throws; begin_hurl lifts from range."""
import math
import pygame

SIZE = 24
COLOR = (255, 140, 0)
MARGIN = 48             # same meaning as a chest's interaction_margin
HEAD_GAP = 4            # px between the top of the hero's box and the cube's bottom
SPEED = 220.0           # px/s, throw and hurl
DISTANCE = 140.0        # px of floor travel per throw
HURL_RANGE = 240.0      # px, hero hitbox centre to cube centre, on the floor
HOLD_SECONDS = 0.4
HOLD_LERP_SECONDS = 0.25   # cube reaches the hold point at 0.25 s, then waits until 0.4 s
HOLD_AHEAD = 28         # px in front of the head point, along facing

DIRS = {"right": (1, 0), "left": (-1, 0), "up": (0, -1), "down": (0, 1)}


def facing(hero):
    d = hero.get_direction_as_string()          # falls back to status, then "right"
    return DIRS.get(d, (1, 0))


def head_point(hero):
    """Where the cube's midbottom sits when carried. The ONLY head formula. Follow and tests use it."""
    box = getattr(hero, "hit_rect", None) or hero.rect
    return (box.centerx, box.top - HEAD_GAP)


def hold_point(hero):
    hx, hy = head_point(hero)
    dx, dy = facing(hero)
    return (hx + dx * HOLD_AHEAD, hy + dy * HOLD_AHEAD)


class Cube(pygame.sprite.Sprite):
    kind = "liftable"
    interaction_margin = MARGIN
    prompt_text = "[Space] Pick up"
    opened = False                     # nearest_focus skips opened objects; a cube never is

    def __init__(self, level, midbottom):
        lm = level.layout_manager
        super().__init__(lm.visible_sprites)
        self.level = level
        self.image = pygame.Surface((SIZE, SIZE))
        self.image.fill(COLOR)
        self.rect = self.image.get_rect()
        self.x, self.ground_y, self.height = float(midbottom[0]), float(midbottom[1]), 0.0
        self.state = "ground"
        self.draws_above_y_sort = False
        self.carrier = None
        self.dir = (1, 0)
        self.travelled = 0.0
        self.launch_height = 0.0
        self.hold_t = 0.0
        self.hold_from = (0.0, 0.0)
        self.hold_err = None          # px from hold_point once the lerp has finished, before launch
        self._place()
        lm.environment_interactables.append(self)

    def _place(self):
        self.rect.midbottom = (round(self.x), round(self.ground_y - self.height))

    def _env(self):
        return self.level.layout_manager.environment_interactables

    def update(self, dt=None, *args, **kwargs):
        # Seconds, with the same hitch rule as TestSuiteDriver.tick: a value over 1 is milliseconds.
        dt = 1.0 / 60.0 if dt is None else float(dt)
        if dt > 1.0:
            dt /= 1000.0
        # Scene ticks run before sprite updates. A scene may call update(dt) first so a
        # measurement includes this frame; the later sprite update must not apply it again.
        stamp = (getattr(self.level, "_frame_number", None), round(dt, 5))
        if stamp == getattr(self, "_update_stamp", None):
            return
        self._update_stamp = stamp
        if self.state == "carried":
            self._follow_head()
        elif self.state == "held":
            self._step_hold(dt)
        elif self.state == "flying":
            self._step_flight(dt)

    def _follow_head(self):
        hx, hy = head_point(self.carrier)
        self.x = hx
        self.ground_y = self.carrier.hitbox.bottom
        self.height = self.ground_y - hy
        self._place()

    def _step_hold(self, dt):
        self.hold_t += dt
        tx, ty = hold_point(self.carrier)              # target is a drawn point (midbottom)
        k = min(1.0, self.hold_t / HOLD_LERP_SECONDS)
        fx, fy = self.hold_from
        draw_x, draw_y = fx + (tx - fx) * k, fy + (ty - fy) * k
        self.ground_y = self.carrier.hitbox.bottom
        self.x = draw_x
        self.height = self.ground_y - draw_y
        self._place()
        if self.hold_err is None and self.hold_t >= HOLD_LERP_SECONDS:
            px, py = hold_point(self.carrier)
            cx, cy = self.rect.midbottom
            self.hold_err = math.hypot(cx - px, cy - py)
        if self.hold_t >= HOLD_SECONDS:
            caster = self.carrier
            _launch(caster, self)

    def _step_flight(self, dt):
        step = SPEED * dt
        old = (self.x, self.ground_y)
        self.x += self.dir[0] * step
        self.ground_y += self.dir[1] * step
        self.travelled += step
        if self._hits_wall():
            self.x, self.ground_y = old
            self._land()
            return
        self.height = self.launch_height * max(0.0, 1.0 - self.travelled / DISTANCE)
        self._place()
        if self.travelled >= DISTANCE:
            self._land()

    def _hits_wall(self):
        foot = pygame.Rect(0, 0, SIZE, SIZE // 2)
        foot.midbottom = (round(self.x), round(self.ground_y))
        for wall in self.level.layout_manager.obstacle_sprites:
            box = getattr(wall, "hitbox", None) or wall.rect
            if foot.colliderect(box):
                return True
        return False

    def _land(self):
        self.state = "ground"
        self.height = 0.0
        self.carrier = None
        self.draws_above_y_sort = False
        self._place()
        if self not in self._env():
            self._env().append(self)


def spawn_cube(level, midbottom):
    return Cube(level, midbottom)


def carried_by(hero):
    """The cube this hero is carrying overhead, else None."""
    cube = getattr(hero, "_carry_cube", None)
    return cube if cube is not None and cube.state == "carried" else None


def is_busy(hero):
    """Carrying or holding (hurl). Blocks weapon and magic."""
    cube = getattr(hero, "_carry_cube", None)
    return cube is not None and cube.state in ("carried", "held")


def blocks_weapon(hero, input_manager):
    """True while busy, and after a pickup or throw until Space has been let go once."""
    if is_busy(hero):
        return True
    if getattr(hero, "_carry_space_latch", False):
        if input_manager.is_key_pressed(pygame.K_SPACE):
            return True
        hero._carry_space_latch = False
    return False


def pickup(hero, cube):
    """No range check here: the Space hook only offers cubes nearest_focus found in range."""
    if cube.state != "ground" or is_busy(hero):
        return False
    if cube in cube._env():
        cube._env().remove(cube)
    cube.state = "carried"
    cube.carrier = hero
    cube.draws_above_y_sort = True
    hero._carry_cube = cube
    hero._carry_space_latch = True
    cube._follow_head()
    return True


def throw(hero):
    cube = carried_by(hero)
    if cube is None:
        return False
    hero._carry_space_latch = True
    _launch(hero, cube)
    return True


def begin_hurl(caster, cube):
    if cube.state != "ground" or is_busy(caster):
        return False
    cx, cy = caster.hitbox.center
    if math.hypot(cube.x - cx, cube.ground_y - cy) > HURL_RANGE:
        return False
    if cube in cube._env():
        cube._env().remove(cube)
    cube.state = "held"
    cube.carrier = caster
    cube.draws_above_y_sort = True
    cube.hold_t = 0.0
    cube.hold_err = None
    cube.hold_from = cube.rect.midbottom
    caster._carry_cube = cube
    return True


def _launch(hero, cube):
    """Shared by throw and hurl. Direction = hero facing at launch."""
    cube.state = "flying"
    cube.dir = facing(hero)
    cube.travelled = 0.0
    cube.launch_height = cube.height
    cube.carrier = None
    hero._carry_cube = None


def forget(level, hero, cube):
    """Scene teardown."""
    if cube in cube._env():
        cube._env().remove(cube)
    cube.kill()
    hero._carry_cube = None
    hero._carry_space_latch = False
