"""Load fog ordeal JSON configs.

One config is one fog region. Every rule a region can vary on is a field here, so the same code
serves a hazard, a guarded place or a boss arena. Fields and what they change: see
Code/NOTES_ice_fog_test_plan.md, "Region config".
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from ice_fog.geometry import FogCircle
from ice_fog.path_state import EscapeRoute, PadSpec

STEP_BY = ("heading", "side")


@dataclass
class HintSpec:
    """A whisper line said when the wrap count reaches `wraps`."""

    wraps: int
    line: str


@dataclass
class GhostSpec:
    """Enemies that belong to the fog: `count` of `type`, spawned inside when he is trapped."""

    type: str
    count: int = 1


@dataclass
class FogOrdealConfig:
    circle: FogCircle
    inset: float = 8.0
    cooldown_ms: int = 250
    # He is trapped when he comes this close to the centre. None: anywhere inside the circle.
    trap_radius: Optional[float] = None
    # After an escape: False, the fog never traps him again. True, it re-arms once he is out.
    retrap: bool = False
    # A sequence step is the way he walked when he crossed ("heading") or the side of the circle
    # he left by ("side").
    step_by: str = "heading"
    # Free him after this many wraps, puzzle solved or not. None: never.
    release_after_wraps: Optional[int] = None
    whisper_on_enter: Optional[str] = "fog_enter"
    whisper_on_step: Optional[str] = None
    whisper_on_reset: Optional[str] = None
    whisper_on_escape: Optional[str] = None
    hints: List[HintSpec] = field(default_factory=list)
    routes: List[EscapeRoute] = field(default_factory=list)
    pads: List[PadSpec] = field(default_factory=list)
    pad_order: List[str] = field(default_factory=list)
    track_sequence_on_wrap: bool = True
    # Fluid fog stays after an escape that does not re-arm. False: the fog clears for good.
    fog_after_escape: bool = False
    # The clue: while he is trapped the wind blows the way of the next right step.
    wind_clue: bool = False
    # Wind strength held while the clue is on. None: the weather's own.
    wind_clue_intensity: Optional[float] = None
    # The route the clue follows. None: the first one.
    clue_route: Optional[str] = None
    # How hard the wind pushes the fog. None: FogFluidDrip's own (calm fog).
    fog_wind_scale: Optional[float] = None
    # The white-out that hides the jump, while he is trapped: none at this fraction of r from
    # the centre, full white from the landing ring (r - inset) outward. None: no white-out.
    whiteout_from_frac: Optional[float] = None
    # Once he is free the white clears over this time. 0: at once.
    whiteout_fade_ms: int = 0
    # Each right step takes this fraction off the fog's thickness (0.25: four steps, gone). A
    # reset brings it back. None: the fog stays as thick.
    fog_thin_per_step: Optional[float] = None
    # The fog's own enemies: spawned inside when he is trapped, held inside the ring, gone when he is
    # free. While he is trapped, enemies outside the ring lose track of him.
    ghosts: List[GhostSpec] = field(default_factory=list)
    # The fog's look. None: the built-in cool grey-blue (ice_fog.fluid_fog).
    fog_rgb: Optional[List[float]] = None       # colour, 0..1 each
    fog_alpha_cap: Optional[float] = None       # how opaque the thickest fog gets, 0..1
    fog_gain: Optional[float] = None            # how fast density turns opaque


def load_ordeal_config(path, circle: Optional[FogCircle] = None) -> FogOrdealConfig:
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    return ordeal_config_from_dict(data, circle=circle)


def _circle_from(data: Dict) -> FogCircle:
    c = data.get("circle")
    if not isinstance(c, dict) or any(key not in c for key in ("cx", "cy", "r")):
        raise ValueError("fog ordeal config: no circle (cx, cy, r) and none passed in")
    return FogCircle(float(c["cx"]), float(c["cy"]), float(c["r"]))


def _optional_number(data: Dict, key: str, kind):
    value = data.get(key)
    return None if value is None else kind(value)


def ordeal_config_from_dict(data: Dict, circle: Optional[FogCircle] = None) -> FogOrdealConfig:
    """Build a config. `circle` (e.g. from a Tiled object) wins over the file's own circle."""
    if circle is None:
        circle = _circle_from(data)
    step_by = str(data.get("step_by", "heading"))
    if step_by not in STEP_BY:
        raise ValueError(f"fog ordeal config: step_by {step_by!r} is not one of {STEP_BY}")
    routes: List[EscapeRoute] = []
    for name, seq in (data.get("escape_sequences") or {}).items():
        dest = (data.get("escape_destinations") or {}).get(name) or {}
        tile = dest.get("tile") or [0, 0]
        routes.append(
            EscapeRoute(
                name=str(name),
                sequence=list(seq),
                layout=str(dest.get("layout") or ""),
                tile=(int(tile[0]), int(tile[1])),
            )
        )
    pads: List[PadSpec] = []
    for p in data.get("pads") or []:
        pads.append(
            PadSpec(
                pad_id=str(p["id"]),
                angle_deg=float(p.get("angle_deg", 0)),
                half_width_deg=float(p.get("half_width_deg", 25)),
            )
        )
    order = list(data.get("pad_order") or [p.pad_id for p in pads])
    hints = [
        HintSpec(wraps=int(h["wraps"]), line=str(h["line"])) for h in data.get("hints") or []
    ]
    return FogOrdealConfig(
        circle=circle,
        inset=float(data.get("inset", 8)),
        cooldown_ms=int(data.get("cooldown_ms", 250)),
        trap_radius=_optional_number(data, "trap_radius", float),
        retrap=bool(data.get("retrap", False)),
        step_by=step_by,
        release_after_wraps=_optional_number(data, "release_after_wraps", int),
        whisper_on_enter=data.get("whisper_on_enter", "fog_enter"),
        whisper_on_step=data.get("whisper_on_step"),
        whisper_on_reset=data.get("whisper_on_reset"),
        whisper_on_escape=data.get("whisper_on_escape"),
        hints=hints,
        routes=routes,
        pads=pads,
        pad_order=order,
        track_sequence_on_wrap=bool(data.get("track_sequence_on_wrap", True)),
        fog_after_escape=bool(data.get("fog_after_escape", False)),
        wind_clue=bool(data.get("wind_clue", False)),
        wind_clue_intensity=_optional_number(data, "wind_clue_intensity", float),
        clue_route=data.get("clue_route"),
        fog_wind_scale=_optional_number(data, "fog_wind_scale", float),
        whiteout_from_frac=_optional_number(data, "whiteout_from_frac", float),
        whiteout_fade_ms=int(data.get("whiteout_fade_ms", 0)),
        fog_thin_per_step=_optional_number(data, "fog_thin_per_step", float),
        fog_rgb=[float(c) for c in data["fog_rgb"]] if data.get("fog_rgb") is not None else None,
        fog_alpha_cap=_optional_number(data, "fog_alpha_cap", float),
        fog_gain=_optional_number(data, "fog_gain", float),
        ghosts=[GhostSpec(type=str(g["type"]), count=int(g.get("count", 1))) for g in data.get("ghosts") or []],
    )
