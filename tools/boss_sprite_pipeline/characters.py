"""A character's shared settings: tools/boss_sprite_pipeline/outfits/<character>/character.json.

What every outfit of one character uses (its rig, roles, clips, game entry). outfit.py merges it under each outfit
file; retarget_bvh.py and player_clips.py read their parts of it. No defaults: a missing field stops with its name.
Fields: outfit_fields.py. Stdlib only (Blender's python imports it too).
"""
from __future__ import annotations

import json
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
OUTFITS = TOOLS / "outfits"
FILE = "character.json"


class Missing(SystemExit):
    """A field a step needs is not in the character file."""


def path(character: str) -> Path:
    return OUTFITS / character / FILE


def load(character: str) -> dict:
    p = path(character)
    if not p.is_file():
        raise Missing(f"no character file {p}")
    return json.loads(p.read_text(encoding="utf-8"))


def update(character: str, **fields) -> dict:
    """Write fields into a character's file (a new character's base run fills it as it goes). Keeps the others."""
    p = path(character)
    c = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    c.update(fields)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(c, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return c


def need(c: dict, character: str, dotted: str):
    """c's value at a dotted name ("clips.attack"), else stop naming the field."""
    v = c
    for part in dotted.split("."):
        if not isinstance(v, dict) or part not in v:
            raise Missing(f"outfits/{character}/{FILE} has no {dotted}")
        v = v[part]
    return v


def retarget_target(character: str) -> dict | None:
    """retarget_bvh.py's target row for a character with a file and a "retarget" block (its rig is rig_game, the
    animated game rig); None otherwise (the bosses keep their rows in retarget_bvh.TARGETS)."""
    if not path(character).is_file():
        return None
    c = load(character)
    if "retarget" not in c:
        return None
    return {**c["retarget"], "rig": need(c, character, "rig_game"), "roles": need(c, character, "roles")}


CLIP_FIELDS = ("view", "source", "idle", "move", "run", "attack", "attack_frames", "cast", "cast_frames", "jump",
               "jump_timing")


MORE_RULES = ("as_is", "stride", "frames")
ROLES = ("idle", "move", "run", "attack", "cast", "jump")     # what his state asks for (Code/player_mesh.py)
PLAY = {"speed": (int, float), "loop": bool, "stretch": bool}  # how a clip plays (clips.more "play")


def clip_more(character: str) -> list[dict]:
    """player_clips.py --more: the clips beside the six (character file "clips.more"). Each entry names its own
    folders: {name, clip, view, source, rule[, frames][, timing][, start_near][, play]}. play: how the game
    plays it ({speed: x the pack's pace, loop, stretch: once over the attack's time}), written by clip_sets.py."""
    c = load(character)
    more = need(c, character, "clips.more")
    names = [e.get("name") for e in more]
    for e in more:
        lacks = [k for k in ("name", "clip", "view", "source", "rule") if k not in e]
        if lacks or e["rule"] not in MORE_RULES or (e["rule"] == "frames" and "frames" not in e):
            raise SystemExit(f"outfits/{character}/character.json clips.more {e.get('name')}: needs name, clip, view, "
                             f"source, rule ({' / '.join(MORE_RULES)}), and frames for the frames rule")
        if e.get("start_near") not in (None, *names):
            raise SystemExit(f"outfits/{character}/character.json clips.more {e['name']}: start_near names no entry")
        bad = sorted(k for k, v in (e.get("play") or {}).items()
                     if k not in PLAY or not isinstance(v, PLAY[k]) or (k == "speed" and (v is True or v <= 0)))
        if bad:
            raise SystemExit(f"outfits/{character}/character.json clips.more {e['name']}: play {bad}: speed is a "
                             "number above 0, loop and stretch are true / false")
    return more


def clip_sets(character: str) -> dict:
    """The clips he plays while he holds a weapon of a style (character file "clips.sets"):
    {style: {role: pack clip}}; {} without the field. A role the set lacks keeps its own clip."""
    sets = (load(character).get("clips") or {}).get("sets") or {}
    for style, roles in sets.items():
        bad = sorted(set(roles) - set(ROLES))
        if bad or not all(isinstance(c, str) and c for c in roles.values()):
            raise SystemExit(f"outfits/{character}/character.json clips.sets {style}: roles are {list(ROLES)}, each "
                             f"with a pack clip's name{'; not a role: ' + str(bad) if bad else ''}")
    return sets


def clip_choice(character: str) -> dict:
    """player_clips.py's picks: the mapped clips' folder (view), the source BVH folder, a clip per game clip and the
    attack's and cast's frame ranges, the jump's timed parts (crouch, spring, air, land)."""
    c = load(character)
    return {k: need(c, character, f"clips.{k}") for k in CLIP_FIELDS}


def clip_blend(character: str) -> dict:
    """How long a switch of clip blends (character file "clips.blend"): {"ms": every switch, "to": {what the new
    clip plays as (a role's name): ms}}; {} without the field: no blend (Code/player_mesh.py)."""
    blend = (load(character).get("clips") or {}).get("blend") or {}
    ok = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0          # noqa: E731
    if blend and (set(blend) - {"ms", "to"} or not ok(blend.get("ms", 0))
                  or not all(isinstance(k, str) and ok(v) for k, v in (blend.get("to") or {}).items())):
        raise SystemExit(f"outfits/{character}/character.json clips.blend: ms and each of to's values are "
                         "milliseconds, 0 or more")
    return blend
