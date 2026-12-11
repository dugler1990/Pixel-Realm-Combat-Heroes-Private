"""The world file: where each level of a region sits, its land, its borders (PLAN_game_modes.md 5.3, 5.4).

One JSON file per area, `levels/<Region>/world_<region>_<area>.json` (`.draft.json` while it is a
draft; a file without `.draft` wins over its draft). For each level ("piece", e.g. "frostreach/07/02")
it gives, in that level's own game px: the land outline, the shift to each neighbour (a pure
translation) and every shared plan edge ("borders") as a polyline.

From that this module finds the crossing strips: the stretches of a level's land edge near a shared
border where the neighbour is built and the neighbour's land is near that border too. And where the
hero arrives in the neighbour: his position shifted, moved onto the neighbour's land, then inward.

Pure Python: no pygame, so the server and the tests can use it.
"""
import glob
import json
import math
import os

# How near the land of both levels must be to a shared border for a crossing strip (game px).
# A working figure the owner has seen but not confirmed.
CROSSING_REACH = 300.0

# The land edge is looked at every this many game px when finding strips (the outline itself is
# traced to about 10 game px and simplified at 20).
STRIP_SAMPLE_PX = 20.0

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
LEVELS_DIR = os.path.normpath(os.path.join(CODE_DIR, "..", "levels"))


# --- geometry ---------------------------------------------------------------------------------------

def _closest_on_segment(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / length2))
    return (ax + t * dx, ay + t * dy), t


def _segments(points, closed):
    n = len(points)
    last = n if closed else n - 1
    for i in range(last):
        yield i, points[i], points[(i + 1) % n]


def nearest_on_line(p, points, closed=False):
    """(distance, nearest point, segment index, t along it) from p to a polyline (a polygon when closed)."""
    best = None
    for i, a, b in _segments(points, closed):
        c, t = _closest_on_segment(p, a, b)
        d = math.hypot(p[0] - c[0], p[1] - c[1])
        if best is None or d < best[0]:
            best = (d, c, i, t)
    return best


def inside_polygon(p, points):
    """Even-odd rule."""
    x, y = p
    inside = False
    n = len(points)
    for i in range(n):
        (x1, y1), (x2, y2) = points[i], points[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            if x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
    return inside


def distance_to_land(p, polygons):
    """0 inside the land, else the distance to its edge."""
    if any(inside_polygon(p, poly) for poly in polygons):
        return 0.0
    return min(nearest_on_line(p, poly, closed=True)[0] for poly in polygons)


def _inward_normal(poly, i):
    """Unit normal of edge i of `poly`, pointing into it."""
    a, b = poly[i], poly[(i + 1) % len(poly)]
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length, dx / length
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    probe = max(1e-3, length * 1e-6)
    if not inside_polygon((mid[0] + nx * probe, mid[1] + ny * probe), poly):
        nx, ny = -nx, -ny
    return nx, ny


def onto_land(p, polygons, margin):
    """`p` if it stands on the land at least `margin` from its edge; else the nearest point of the land's
    edge moved `margin` inward (at a corner, along the two edges' normals together)."""
    best = None
    for poly in polygons:
        d, c, i, t = nearest_on_line(p, poly, closed=True)
        if best is None or d < best[0]:
            best = (d, c, i, t, poly)
    d, c, i, t, poly = best
    if d >= margin and inside_polygon(p, poly):
        return (float(p[0]), float(p[1]))
    n = len(poly)
    nx, ny = _inward_normal(poly, i)
    if t <= 0.0 or t >= 1.0:  # a corner: both edges meeting there
        j = (i - 1) % n if t <= 0.0 else (i + 1) % n
        mx, my = _inward_normal(poly, j)
        sx, sy = nx + mx, ny + my
        length = math.hypot(sx, sy)
        if length > 1e-9:
            nx, ny = sx / length, sy / length
    return (c[0] + nx * margin, c[1] + ny * margin)


# --- the world file ---------------------------------------------------------------------------------

def _piece_suffix(piece):
    return piece.rsplit("/", 1)[-1]


class Border:
    """One shared edge seen from one level: the polyline in this level's px and the neighbour."""

    def __init__(self, piece, neighbour, line):
        self.piece = piece
        self.neighbour = neighbour
        self.line = line


class Strip:
    """A stretch of a level's land edge where the hero crosses to `neighbour`: a polyline in the
    level's game px."""

    def __init__(self, neighbour, points):
        self.neighbour = neighbour
        self.points = points

    def distance(self, p):
        if len(self.points) == 1:
            q = self.points[0]
            return math.hypot(p[0] - q[0], p[1] - q[1])
        return nearest_on_line(p, self.points)[0]


class World:
    def __init__(self, data, path=None):
        self.data = data
        self.path = path
        self.id = f"{data.get('region', '')}/{data.get('area', '')}"
        self.levels = data["levels"]

    # -- lookup --

    def piece_for_folder(self, layout_folder):
        """The piece a level folder belongs to (by its folder name), or None."""
        name = os.path.basename(os.path.normpath(str(layout_folder)))
        for piece, row in self.levels.items():
            if row.get("level_folder") == name:
                return piece
        return None

    def level_number(self, piece):
        return self.levels[piece].get("level_number")

    def land(self, piece):
        """The land outline: a list of polygons, each a list of (x, y), in the level's game px."""
        return [[(float(x), float(y)) for x, y in poly["points"]]
                for poly in self.levels[piece].get("land_outline_game_px", [])]

    def neighbours(self, piece):
        return list(self.levels[piece].get("neighbours", {}))

    def shift(self, piece, neighbour):
        dx, dy = self.levels[piece]["neighbours"][neighbour]["add_game_px"]
        return float(dx), float(dy)

    def to_neighbour(self, piece, neighbour, p):
        """A position in `piece`'s game px, in `neighbour`'s."""
        dx, dy = self.shift(piece, neighbour)
        return (p[0] + dx, p[1] + dy)

    def borders(self, piece):
        out = []
        for row in self.data.get("borders", []):
            if row.get("kind", "land") != "land" or piece not in row["pair"]:
                continue
            neighbour = next(p for p in row["pair"] if p != piece)
            line = [(float(x), float(y)) for x, y in row["game_px_in_" + _piece_suffix(piece)]]
            out.append(Border(piece, neighbour, line))
        return out

    # -- crossing --

    def crossing_strips(self, piece, is_built, reach=CROSSING_REACH, step=STRIP_SAMPLE_PX):
        """The stretches of `piece`'s land edge within `reach` of a shared border whose neighbour is
        built (`is_built(neighbour)`) and whose neighbour's land is within `reach` of the border
        there. A point near two borders goes with the nearer."""
        borders = [b for b in self.borders(piece) if b.neighbour in self.levels and is_built(b.neighbour)]
        if not borders:
            return []
        their_land = {b.neighbour: self.land(b.neighbour) for b in borders}
        strips = []
        for poly in self.land(piece):
            marks = []  # (point, neighbour or None) round the polygon
            for _, a, b in _segments(poly, closed=True):
                length = math.hypot(b[0] - a[0], b[1] - a[1])
                count = max(1, int(math.ceil(length / step)))
                for k in range(count):
                    s = k / count
                    p = (a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s)
                    marks.append((p, self._strip_neighbour(p, borders, their_land, reach)))
            strips.extend(_runs(marks))
        return strips

    def _strip_neighbour(self, p, borders, their_land, reach):
        best = None
        for border in borders:
            d, q, _, _ = nearest_on_line(p, border.line)
            if d > reach or (best is not None and d >= best[0]):
                continue
            q_there = self.to_neighbour(border.piece, border.neighbour, q)
            if distance_to_land(q_there, their_land[border.neighbour]) <= reach:
                best = (d, border.neighbour)
        return None if best is None else best[1]

    def arrival(self, piece, neighbour, p, margin):
        """Where the hero standing at `p` in `piece` arrives in `neighbour`: shifted, onto the
        neighbour's land, `margin` inward from its edge."""
        return onto_land(self.to_neighbour(piece, neighbour, p), self.land(neighbour), margin)

    def display_name(self, piece):
        """"frostreach/07/02" -> "Frostreach 07/02"."""
        return piece_name(piece)

    def start(self, hero_class=None):
        """Where a new journey starts: (piece, place). Place "player_spawn" is the level's own player
        spawn. A hero class (the hero record's "class", a class folder) with a row of its own under
        "by_class" (by the folder's name) starts there. None when the world file names no start, or a
        piece it does not hold."""
        row = self.data.get("start")
        if not row:
            return None
        if hero_class:
            name = os.path.basename(os.path.normpath(str(hero_class)))
            row = (row.get("by_class") or {}).get(name) or row
        if row.get("piece") not in self.levels:
            return None
        return row["piece"], row.get("at", "player_spawn")

    # -- spawn points --

    def spawn_points(self, piece):
        """The piece's spawn points, in its game px: a list of SpawnPoint."""
        rows = (self.data.get("spawn_points") or {}).get(piece) or []
        return [SpawnPoint(piece, row["id"], row.get("name") or row["id"], row["at_game_px"]) for row in rows]

    def spawn_point(self, piece, point_id):
        """The piece's spawn point with this id, or None."""
        return next((p for p in self.spawn_points(piece) if p.id == point_id), None)

    # -- the world map --

    def to_world_px(self, piece, p):
        """A position in `piece`'s game px, in world-map px."""
        row = self.levels[piece]["game_to_world_px"]
        return (row["x"][0] * p[0] + row["x"][1], row["y"][0] * p[1] + row["y"][1])

    def plan_outline_world_px(self, piece):
        """The piece's outline from the split plan, in world-map px."""
        return [self.to_world_px(piece, p) for p in self.levels[piece].get("plan_outline_game_px", [])]

    def world_map_files(self):
        """(picture path, areas csv path) of the region's world map, or None when the file names none."""
        row = self.data.get("world_map")
        if not row or self.path is None:
            return None
        folder = os.path.dirname(self.path)
        return os.path.join(folder, row["picture"]), os.path.join(folder, row["areas"])


class SpawnPoint:
    """Where a hero on a journey comes back after death (PLAN_step5_world_map.md 3): a point in its
    level's game px, with an id lasting across saves and a name."""

    def __init__(self, piece, point_id, name, at):
        self.piece = piece
        self.id = point_id
        self.name = name
        self.at = (float(at[0]), float(at[1]))

    def __repr__(self):
        return f"SpawnPoint({self.piece!r}, {self.id!r}, {self.at})"


class Area:
    """One area of the region's area plan: its id ("07"), name and outline in world-map px."""

    def __init__(self, area_id, name, points):
        self.id = area_id
        self.name = name
        self.points = points


def load_areas(path):
    """The areas of an area plan csv (id, name, core_polygon_points_px as "x:y|x:y|...")."""
    import csv
    out = []
    with open(path, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            points = [tuple(float(v) for v in pair.split(":")) for pair in row["core_polygon_points_px"].split("|")
                      if pair]
            out.append(Area(row["id"], row["name"], points))
    return out


def piece_name(piece):
    """"frostreach/07/02" -> "Frostreach 07/02"."""
    region, _, rest = piece.partition("/")
    return f"{region.capitalize()} {rest}".strip()


def _runs(marks):
    """Consecutive marks with the same neighbour, round a closed outline, as Strips."""
    n = len(marks)
    if n == 0:
        return []
    if all(m[1] == marks[0][1] for m in marks):
        if marks[0][1] is None:
            return []
        return [Strip(marks[0][1], [m[0] for m in marks] + [marks[0][0]])]
    # Start just after a change so a run never wraps across the start.
    start = next(i for i in range(n) if marks[i][1] != marks[i - 1][1])
    out = []
    current, points = None, []
    for k in range(n + 1):
        p, who = marks[(start + k) % n] if k < n else (None, None)
        if k < n and who == current:
            points.append(p)
            continue
        if current is not None and points:
            points.append(p if p is not None else marks[start][0])  # close the run at the next mark
            out.append(Strip(current, points))
        current, points = who, ([p] if p is not None else [])
    return out


class CrossingLatch:
    """The hysteresis: a strip fires only once the hero has been out of every strip since he arrived
    (or since it last fired). Standing still in a strip never fires twice."""

    def __init__(self, armed=False):
        self.armed = armed

    def step(self, inside):
        """True when the hero has just come into a strip and may cross."""
        if not inside:
            self.armed = True
            return False
        if self.armed:
            self.armed = False
            return True
        return False


# --- finding the file -------------------------------------------------------------------------------

def world_files(levels_dir=LEVELS_DIR):
    """Every world file under `levels_dir`/<Region>/, a finished one in place of its draft."""
    found = sorted(glob.glob(os.path.join(levels_dir, "*", "world_*.json")))
    finished = {f for f in found if not f.endswith(".draft.json")}
    return [f for f in found
            if not (f.endswith(".draft.json") and f[: -len(".draft.json")] + ".json" in finished)]


def load(path):
    with open(path, encoding="utf-8") as fh:
        return World(json.load(fh), path)


def find_world(world_id, levels_dir=LEVELS_DIR):
    """The World with this id ("frostreach/07"), else None."""
    for path in world_files(levels_dir):
        world = load(path)
        if world.id == world_id:
            return world
    return None


def find_level(layout_folder, levels_dir=LEVELS_DIR):
    """(World, piece) for a level folder that is in a world file, else None."""
    for path in world_files(levels_dir):
        world = load(path)
        piece = world.piece_for_folder(layout_folder)
        if piece is not None:
            return world, piece
    return None


def level_built(world, piece):
    """The piece's level is registered (level_layouts) and its folder holds a map."""
    from level_layouts import LEVEL_TO_LAYOUT
    number = world.level_number(piece)
    layout = LEVEL_TO_LAYOUT.get(number)
    if layout is None or os.path.basename(os.path.normpath(layout)) != world.levels[piece].get("level_folder"):
        return False
    return os.path.isfile(os.path.join(CODE_DIR, layout, "map.tmx"))
