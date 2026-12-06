"""Every setting of a character file and an outfit file: one row each. The checks, the web page's forms and the tests
come from this table; a new setting is a new row.

Row: name; level (character: outfits/<c>/character.json, outfit: outfits/<c>/<outfit>.json; an outfit may still
override a character field); kinds (outfit kinds that need it; empty: optional); type; help; steps (the steps that
read it: it is needed when one of them runs, not before, so a new character reaches TRELLIS before it has a rig).
Types: image / glb / blend / json (a file: paths relative to the data root, repo files for looks and configs),
text, number, bool, list, dict, choice (one of `choices`), views ({view: image}: your own images, used instead of
drawing those views).
Keys starting with "_" and ending in "_note" are notes, allowed anywhere.
"""
from __future__ import annotations

from dataclasses import dataclass

ALL = ("body", "armour", "cut")              # the kinds made on a character that has its rig
TRELLIS_MODELS = ("front_only", "front_back", "front_back_sides", "eight_views")   # = outfit.MODEL_VIEWS keys
VIEWS = ("front", "back", "left", "front_left", "back_left", "right", "front_right", "back_right")
KINDS = ALL + ("character", "weapon")      # character: a new character, concept to install (its rig too);
                                            # weapon: a weapon held by the outfit's character


@dataclass(frozen=True)
class Field:
    name: str
    level: str
    kinds: tuple
    type: str
    help: str
    choices: tuple = ()
    steps: tuple = ()


FIELDS = (
    # --- character -------------------------------------------------------------------------------------------
    Field("rig_fit", "character", ALL, "glb",
          "The character's own rig (UniRig, reweighted). The skeleton step fits every new mesh onto it by height and "
          "head, and worn tests pose pieces on it: it must be this character's body, never another character's.",
          steps=('skeleton', 'worn')),
    Field("rig_game", "character", ("armour", "cut"), "glb",
          "The game rig: rig_fit with neutral-bone vertices rehomed (*_nb.glb). Slots go on it; retarget's target.",
          steps=('slots', 'export', 'install')),
    Field("roles", "character", ALL + ("weapon",), "json", "Bone roles of the rig (anun_roles.py): which bone is which.",
          steps=('paint', 'worn', 'slots', 'export', 'install', 'grip')),
    Field("clips_blend", "character", ALL + ("weapon",), "blend",
          "player_clips.py output: the rig with the game clips (idle, move, run, attack, cast, jump) every pack is skinned to.",
          steps=('export', 'grip')),
    Field("greedy_dirs", "character", ("armour", "cut"), "json", "Camera directions for the cut views.",
          steps=('views',)),
    Field("views", "character", (), "number", "How many of the greedy directions the cut renders (32).", steps=('views', 'cut')),
    Field("clips_from", "character", ("body", "weapon"), "text", "Mesh pack whose clips.json a body export copies; the body "
          "an armour piece's hidden skin is listed for (piece_hides.py).",
          steps=('export', 'install')),
    Field("roster", "character", ("body",), "dict",
          "The hero entry in PlayerSelectionDict.json: display_name, painting, player_info_dir, roster_stats, "
          "base_stats, evasion_loadout.",
          steps=('export', 'install')),
    Field("clips", "character", (), "dict",
          "player_clips.py's picks: view (the rigging library's mapped clips, base.glb + clips/), source (the clips' "
          "BVH folder), idle, move, run, attack, cast, jump (clip names), attack_frames and cast_frames "
          "([[from, to], ...]), jump_timing (the leap's timed parts, Code/clip_timing.py: crouch {frames, curve, power} "
          "with the charge, spring {frames, ms: [weakest, strongest leap]} from launch, air {hold: the spring's last "
          "frame} for the rest of the flight, land {frames} at the clip's pace). more: the clips beside the six "
          "(player_clips.py --more), each with an optional play {speed, loop, stretch}. sets: {style: {role: pack "
          "clip}}, the clips he plays while he holds a weapon of that style (clip_sets.py). blend: {ms, to: {role: "
          "ms}}, how long a switch of clip blends (docs/PLAN_mesh_pose_step6.md)."),
    Field("retarget", "character", (), "dict", "retarget_bvh.py's quirks: bind_match, arm_elev_cap, digitigrade."),
    # --- outfit ----------------------------------------------------------------------------------------------
    Field("character", "outfit", KINDS, "text", "The character folder this outfit belongs to."),
    Field("kind", "outfit", KINDS, "choice", "What the outfit is: body (a body variant), armour (an armour set), cut "
          "(pieces from a mesh), character (a new character).",
          KINDS),
    Field("pack", "outfit", KINDS, "text", "Mesh pack name in Graphics/Meshes/ (<character>_<outfit>).",
          steps=('export', 'install')),
    Field("concept_prompt", "outfit", ("character", "weapon"), "text",
          "The description of the new character or weapon: what it is and how it looks. Sent with the A-pose stick figure and any "
          "concept_refs (view_prompts' concept block). Not needed when images has a front.", steps=("concept",)),
    Field("concept_config", "outfit", ("character", "weapon"), "json",
          "The image model for the concept (an image_client config: tools/painted_map_pipeline/openai.gpt-image-2.json, "
          "a Leonardo config ...).", steps=("concept",)),
    Field("concept_refs", "outfit", (), "list", "Images of how the character should look (style, face, clothes), "
          "paths relative to the data root.", steps=("concept",)),
    Field("concept_count", "outfit", (), "number", "Concept candidates per call (4).", steps=("concept",)),
    Field("weapon_length", "outfit", ("weapon",), "number",
          "The weapon's length as a share of the holder's height: dagger 0.2, sword 0.45, greatsword 0.6, staff 1.0.",
          steps=("grip",)),
    Field("grip_offset", "outfit", (), "number", "Where the hand holds it: a share of its length from the handle end "
          "(0.12).", steps=("grip",)),
    Field("grip_handle", "outfit", (), "choice", "Which end of the drawing the handle is at (bottom, as the weapon "
          "prompt asks).", ("bottom", "top"), steps=("grip",)),
    Field("grip_hand", "outfit", (), "choice", "Which hand holds it (his right: r).", ("r", "l"), steps=("grip",)),
    Field("weapon", "outfit", ("weapon",), "text", "Its piece name in the pack (Graphics/Meshes/<pack>/<weapon>) and "
          "item (<pack>_<weapon>): sword, club, club_b ...", steps=("export", "install")),
    Field("weapon_type", "outfit", ("weapon",), "text", "Its kind of weapon: the Settings.weapon_data entry (stats, "
          "attack time) and Code/equipment.py PIECES row (hand) it uses: sword, club.", steps=("install",)),
    Field("style", "outfit", (), "text", "How he holds and moves with the weapon: the name of his clip set "
          "(character file clips.sets: sword_1h). Written into his grip file. None: he moves as with empty hands.",
          steps=("export",)),
    Field("images", "outfit", (), "views",
          "Your own images, one per view (front, back, left, front_left, ...): used instead of drawing that view, "
          "checked the same way, accepted when the check passes. Views not given are drawn from their prompt.",
          VIEWS, steps=('front', 'back', 'sides')),
    Field("concept", "outfit", ("body", "armour"), "image",
          "The image the front drawing starts from (and the front check compares with). Not needed when images "
          "has a front.", steps=('front',)),
    Field("source_mesh", "outfit", ("cut",), "glb", "The painted mesh a cut outfit is cut from.",
          steps=('views',)),
    Field("paint_look", "outfit", ("body", "armour", "character"), "json", "Paint look (repaint/looks/*.json).",
          steps=('paint',)),
    Field("front", "outfit", ("body", "armour"), "text", "Front drawing prompt (not needed for a front in images).",
          steps=('front',)),
    Field("back", "outfit", ("body", "armour"), "text", "Back drawing prompt (not needed for a back in images).",
          steps=('back',)),
    Field("view_prompts", "outfit", ("character", "weapon"), "json",
          "Prompt file for the drawn views (view_prompts/*.json): front, back, side, 3/4 and the redraw texts. The "
          "outfit's own front / back / side / quarter / retry_bigger win over it.", steps=("front", "back", "sides")),
    Field("view_checks", "outfit", (), "json",
          "Pass rules for the views (view_checks/*.json; default.json when not set).", steps=("front", "back", "sides")),
    Field("side", "outfit", (), "text", "Side view prompt.", steps=('sides',)),
    Field("quarter", "outfit", (), "text", "3/4 view prompt.", steps=('sides',)),
    Field("back_from_front", "outfit", (), "bool", "The back is the front flipped left to right, not drawn (a "
          "symmetric weapon: sword, spear, round shield).", steps=("back",)),
    Field("view_config", "outfit", (), "json", "Image model config for the front and back drawings (default: "
          "view_gate's per view).", steps=("front", "back")),
    Field("side_config", "outfit", (), "json", "Image model config for the side views.", steps=('sides',)),
    Field("mirror_right", "outfit", (), "bool", "Right-hand views mirrored from the left (true).", steps=('sides',)),
    Field("front_check", "outfit", (), "choice", "cover: armour covers the outline; match: the body matches it.",
          ("cover", "match"), steps=('front',)),
    Field("margin", "outfit", (), "number", "Outline margin for the front check.", steps=('front',)),
    Field("display_joints", "outfit", (), "bool", "Show the joints on the outline sent with the front.", steps=('front', 'back')),
    Field("retry_bigger", "outfit", (), "text", "The 'rb' redraw line (armour too tight).", steps=('front',)),
    Field("trellis_models", "outfit", (), "list", "TRELLIS models to build (each needs its drawings).",
          TRELLIS_MODELS, steps=('trellis',)),
    Field("sam", "outfit", ("armour", "cut"), "dict", "SAM3 prompts: {prompts: file or table, prompt_to_part}.",
          steps=('sam3', 'cut', 'worn')),
    Field("holopart", "outfit", (), "bool", "Run HoloPart on the cut (true).", steps=('holopart',)),
    Field("worn_on", "outfit", (), "text", "Body outfit the worn test uses once painted (else rig_fit).", steps=('worn',)),
    Field("material", "outfit", (), "text", "Item base prefix for the pieces (plate -> plate_chest).", steps=('install',)),
    Field("plate_bend", "outfit", (), "number", "Armour plates bend with the skin up to this share, 0..1 (0: rigid; "
          "explode2/slot_packs.py --bend; PLAN_armour_hide.md).", steps=('export',)),
    Field("display_name", "outfit", (), "text", "Hero name in the roster (body).", steps=('export',)),
    Field("start_equipment", "outfit", (), "dict", "What the hero starts with: {wear: [ids], pack: [ids]}.", steps=('install',)),
    Field("existing", "outfit", (), "dict", "Outputs made before the pipeline, for --backfill."),
)
BY_NAME = {f.name: f for f in FIELDS}
FILE_TYPES = ("image", "glb", "blend", "json")
# A view in "images" stands in for what drawing that view needs.
GIVEN_BY_IMAGE = {"concept": "front", "front": "front", "back": "back", "concept_prompt": "front",
                  "concept_config": "front"}
BY_PROMPT_FILE = ("front", "back")          # a view_prompts file gives these prompts
_PY = {"text": str, "number": (int, float), "bool": bool, "list": list, "dict": dict}


def is_note(key: str) -> bool:
    return key.startswith("_") or key.endswith("_note")


def value_problem(key: str, v) -> str | None:
    """What is wrong with one value (unknown key, wrong type), else None."""
    f = BY_NAME.get(key)
    if f is None:
        return f"unknown field {key!r}"
    if f.type in FILE_TYPES and not isinstance(v, str):
        return f"{key} must be a path"
    if f.type == "choice" and v not in f.choices:
        return f"{key} must be one of {list(f.choices)}"
    if f.type in _PY and (not isinstance(v, _PY[f.type]) or (f.type == "number" and isinstance(v, bool))):
        return f"{key} must be a {f.type}"
    if f.type == "list" and f.choices and not set(v) <= set(f.choices):
        return f"{key}: each one of {list(f.choices)}"
    if f.type == "views" and (not isinstance(v, dict) or not set(v) <= set(f.choices)
                              or not all(isinstance(x, str) and x for x in v.values())):
        return f"{key} must be {{view: image path}}, views from {list(f.choices)}"
    return None


def file_problems(data: dict, level: str) -> list[str]:
    """One file's own problems: unknown keys, wrong types; a character file holds only character fields."""
    out = []
    for key, v in data.items():
        if is_note(key):
            continue
        bad = value_problem(key, v)
        if bad:
            out.append(bad)
        elif level == "character" and BY_NAME[key].level != "character":
            out.append(f"{key} belongs in an outfit file")
    return out


def needed(o: dict, step: str | None = None) -> list[Field]:
    """The fields o's kind needs and does not have: those `step` reads (None: every step's)."""
    kind, images = o.get("kind"), o.get("images") or {}
    return [f for f in FIELDS if kind in f.kinds and f.name not in o
            and (step is None or not f.steps or step in f.steps)
            and GIVEN_BY_IMAGE.get(f.name) not in images
            and not (f.name in BY_PROMPT_FILE and o.get("view_prompts"))]


def missing(o: dict, step: str | None = None, where: str = "") -> list[str]:
    """`needed` as messages: the field, its file, the steps that read it, what it is."""
    return [f"{where}no {f.name} ({f.level} file{', read by ' + ', '.join(f.steps) if f.steps else ''}): {f.help}"
            for f in needed(o, step)]


def problems(o: dict, where: str = "") -> list[str]:
    """What is wrong with a merged character + outfit now: a bad kind, unknown keys, wrong types, and the fields every
    step needs (character, kind). A field one step reads is checked when that step runs (`missing`)."""
    kind = o.get("kind")
    if kind not in KINDS:
        return [f"{where}kind must be one of {list(KINDS)}, not {kind!r}"]
    out = [m for f, m in zip(needed(o), missing(o, where=where)) if not f.steps]
    return out + [f"{where}{p}" for p in file_problems(o, "outfit")]
