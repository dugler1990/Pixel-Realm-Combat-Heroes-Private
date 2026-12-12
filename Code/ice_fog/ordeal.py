"""Same-map fog ordeal: wrap containment + sequence/pad/task escapes.

No pygame, no level. The caller feeds the hero's position each frame and acts on the event
dicts that come back (ice_fog.runtime.FogRegion does this for a level):

    entered         he is trapped
    teleported      a wrap: move him to "to"; counts toward wraps, hints and the release
    contained       he is outside again inside the cooldown: move him to "to"; counts for nothing
    sequence_step   a walked exit was read as a step ("direction")
    sequence_reset  that step broke the sequence
    pad_hit         he reached a rim pad
    whisper         say this line ("line_id")
    escaped         he is free ("how": sequence | pads | task | release)
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from ice_fog.config import FogOrdealConfig
from ice_fog.geometry import FogCircle, antipode_inside, pad_hit, sector_of, sector_of_vector
from ice_fog.path_state import PadSequence, PathStateMachine


class FogOrdeal:
    """Track tangled state inside a fog circle and emit plain event dicts."""

    def __init__(self, config: FogOrdealConfig):
        self.config = config
        self.circle: FogCircle = config.circle
        self.tangled = False
        # Escaped. Nothing traps him while this holds; see config.retrap.
        self.released = False
        self.wraps = 0
        self.x = config.circle.cx
        self.y = config.circle.cy
        self._last_teleport_ms = -10**9
        self.path = PathStateMachine(list(config.routes))
        self.pads = (
            PadSequence(list(config.pads), list(config.pad_order))
            if config.pads and config.pad_order
            else None
        )
        self._whisper_sent = False

    def update_position(
        self, x: float, y: float, now_ms: int = 0, walked: bool = True
    ) -> List[Dict]:
        """Feed the hero's position. `walked`: he crossed under his own input (not thrown)."""
        events: List[Dict] = []
        prev = (self.x, self.y)
        inside = self.circle.is_inside(x, y)

        if not self.tangled:
            self.x, self.y = x, y
            if self.released:
                if not inside and self.config.retrap:
                    self.released = False
                return events
            if self._in_trap(x, y):
                self.tangled = True
                self.wraps = 0
                events.append({"type": "entered", "x": x, "y": y})
                if self.config.whisper_on_enter and not self._whisper_sent:
                    self._whisper_sent = True
                    events.append(self._whisper(self.config.whisper_on_enter))
            return events

        # Tangled: apply position, then contain if outside.
        self.x, self.y = x, y
        if inside:
            if self.pads is not None:
                for pad in self.pads.pads:
                    if pad_hit(self.circle, x, y, pad.angle_deg, pad.half_width_deg):
                        if self.pads.is_last(pad.pad_id):
                            break          # still standing on it
                        events.append({"type": "pad_hit", "pad_id": pad.pad_id})
                        if self.pads.hit(pad.pad_id):
                            events.extend(self._escape("pads"))
                        break
            return events

        # Outside while tangled, inside the cooldown: put him back, count nothing.
        if now_ms - self._last_teleport_ms < self.config.cooldown_ms:
            nx, ny = antipode_inside(self.circle, x, y, self.config.inset)
            self.x, self.y = nx, ny
            events.append({"type": "contained", "from": (x, y), "to": (nx, ny)})
            return events

        # A walked exit is a sequence step. The step that completes a route lets him walk out.
        sector = self._step_sector(prev, x, y)
        stepped = bool(walked and self.config.track_sequence_on_wrap and self.path.routes)
        reset = False
        if stepped:
            events.append({"type": "sequence_step", "direction": sector})
            route = self.path.push(sector)
            if route is not None:
                events.extend(self._escape("sequence", route_name=route.name))
                return events
            reset = not self.path.steps

        nx, ny = antipode_inside(self.circle, x, y, self.config.inset)
        self._last_teleport_ms = now_ms
        self.wraps += 1
        self.x, self.y = nx, ny
        events.append({"type": "teleported", "from": (x, y), "to": (nx, ny), "sector": sector})

        if reset:
            events.append({"type": "sequence_reset"})
            if self.config.whisper_on_reset:
                events.append(self._whisper(self.config.whisper_on_reset))
        elif stepped and self.config.whisper_on_step:
            events.append(self._whisper(self.config.whisper_on_step))
        for hint in self.config.hints:
            if hint.wraps == self.wraps:
                events.append(self._whisper(hint.line))

        limit = self.config.release_after_wraps
        if limit is not None and self.wraps >= limit:
            events.extend(self._escape("release"))
        return events

    def next_step(self, route_name: Optional[str] = None) -> Optional[str]:
        """The next right direction on a route (the first route when no name). None: no routes."""
        routes = self.path.routes
        if not routes:
            return None
        route = next((r for r in routes if r.name == route_name), routes[0])
        sequence = list(route.sequence)
        done = list(self.path.steps)
        if not sequence:
            return None
        if done == sequence[: len(done)] and len(done) < len(sequence):
            return sequence[len(done)]
        return sequence[0]          # he is on another route, or nowhere: this one starts over

    def drop(self) -> List[Dict]:
        """He is gone without escaping (died, moved away by the game): not trapped, nothing solved,
        and the fog can trap him again. Emits "dropped"."""
        if not self.tangled:
            return []
        self.tangled = False
        self.wraps = 0
        self._whisper_sent = False
        self.path.reset()
        if self.pads is not None:
            self.pads.reset()
        return [{"type": "dropped"}]

    def complete_escape(self) -> List[Dict]:
        if not self.tangled:
            return []
        return self._escape("task")

    def _in_trap(self, x: float, y: float) -> bool:
        radius = self.config.trap_radius
        if radius is None:
            return self.circle.is_inside(x, y)
        return self.circle.distance(x, y) < radius

    def _step_sector(self, prev: Tuple[float, float], x: float, y: float) -> str:
        if self.config.step_by == "heading":
            dx, dy = x - prev[0], y - prev[1]
            if dx or dy:
                return sector_of_vector(dx, dy)
        return sector_of(self.circle, x, y)

    @staticmethod
    def _whisper(line_id: str) -> Dict:
        return {"type": "whisper", "line_id": line_id}

    def _escape(self, how: str, route_name: Optional[str] = None) -> List[Dict]:
        self.tangled = False
        self.released = True
        self._whisper_sent = False
        self.path.reset()
        if self.pads is not None:
            self.pads.reset()
        payload: Dict = {"type": "escaped", "how": how}
        if route_name is not None:
            payload["route"] = route_name
        events = [payload]
        if self.config.whisper_on_escape:
            events.append(self._whisper(self.config.whisper_on_escape))
        return events

    def position(self) -> Tuple[float, float]:
        return (self.x, self.y)
