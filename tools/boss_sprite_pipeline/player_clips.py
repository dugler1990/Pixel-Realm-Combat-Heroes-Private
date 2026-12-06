"""Turn a character's mapped clips into the ones a mesh player needs: idle, move, run, attack, cast, jump.

    .venv-bpy/Scripts/python.exe player_clips.py <out.blend> --character <c> [--more] [--dry-run]
    (picks and paths from outfits/<c>/character.json "clips", no defaults; --dry-run prints them and stops)
    --more: build the clips of "clips.more" instead of the six (PLAN_armed_in_game.md): a list of
            {name, clip, view, source, rule: as_is | stride | frames[, frames][, timing][, start_near][, cycle]},
            cycle = the stride's length in frames [shortest, longest], measured from the take's feet; each naming
            its own folders. Writes <out.blend> and <out>.json beside it (add_clip_frames.py puts them in the pack).
            One source take feeds one clip (the rules edit the take's action). start_near: a stride starts on its
            frame nearest that clip's first frame.

The input is the rigging library's mapping of each clip onto his rig (anim web, 8768): <clips.view>/base.glb
(his mesh on his rig) and <clips.view>/clips/<clip>.glb (one action each). Loaded as the library loads them
(rigging/blender/read_write.load_target): an empty scene, base.glb, then each clip, its action kept and its own
armature and bone shape deleted. Same bones and rest poses, so the action plays on the base armature unchanged.
A clip glb keys one source frame per scene frame; the scene runs at the source BVH's rate
(<clips.source>/<clip>.bvh "Frame Time"). Paths: relative to OUTFIT_DATA_ROOT (the Boss folder), else this repo.

Writes <out.blend> with exactly the actions idle, move, run, attack, cast, jump (the names PlayerMesh picks) and
<out folder>/clips.json, the pack's clips.json (what was done per clip).

idle, jump    the clip as is (jump: its timed parts, jump_timing, written to clips.json for the leap)
move, run     one stride cycle of the locomotion clip: the window (start, length) whose last pose best
              matches its first, the root's horizontal travel removed (the game moves him; the clip
              steps in place). travel_per_frame (model units) is recorded so the player can phase
              the cycle on distance covered, like the sprite walk.
attack, cast  the clip cut to attack_frames / cast_frames: inclusive source frame ranges, spliced in order
"""
import json
import os
import sys
from pathlib import Path

import bpy
import numpy as np

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
if "--character" not in ARGS:
    sys.exit("player_clips.py: give --character <c> (outfits/<c>/character.json \"clips\")")
_i = ARGS.index("--character")
CHARACTER = ARGS[_i + 1]
del ARGS[_i:_i + 2]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import characters  # noqa: E402

MORE = "--more" in ARGS
if MORE:
    ARGS.remove("--more")
CHOICE = characters.clip_choice(CHARACTER)
RULES = {"idle": "as_is", "jump": "as_is", "move": "stride", "run": "stride", "attack": "frames", "cast": "frames"}
if MORE:        # each entry names its own folders
    ENTRIES = characters.clip_more(CHARACTER)
    if len({e["clip"] for e in ENTRIES}) != len(ENTRIES) or len({e["name"] for e in ENTRIES}) != len(ENTRIES):
        sys.exit("player_clips.py: clips.more: a name or a source take is listed twice")
else:           # the six: one view, one source folder
    ENTRIES = [{"name": g, "clip": CHOICE[g], "view": CHOICE["view"], "source": CHOICE["source"], "rule": RULES[g],
                **({"frames": CHOICE[f"{g}_frames"]} if RULES[g] == "frames" else {}),
                **({"timing": CHOICE["jump_timing"]} if g == "jump" else {})} for g in RULES]
if "--dry-run" in ARGS:
    print("PLAYER_CLIPS_CHOICE", json.dumps(ENTRIES if MORE else CHOICE))
    sys.exit(0)
ROOT_DIR = Path(os.environ.get("OUTFIT_DATA_ROOT") or Path(__file__).resolve().parents[2])
VIEW = ROOT_DIR / ENTRIES[0]["view"]                       # base.glb: his mesh on his rig, the same in every view
GAME = tuple(e["name"] for e in ENTRIES) if MORE else ("idle", "move", "run", "attack", "cast", "jump")
BY_NAME = {e["name"]: e for e in ENTRIES}
OUT = os.path.abspath(ARGS[0])
CYCLE_MIN, CYCLE_MAX = 12, 48      # frames
ROOT = "bone_0"


def source_fps(entry):
    """Frames per second of the clip's source BVH (its Frame Time)."""
    bvh = ROOT_DIR / entry["source"] / f"{entry['clip']}.bvh"
    with open(bvh, encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("Frame Time:"):
                return round(1.0 / float(line.split(":", 1)[1]))
    sys.exit(f"player_clips.py: no Frame Time in {bvh}")


def drop_not_exported():
    for coll in [c for c in bpy.data.collections if c.name.startswith("glTF_not_exported")]:
        for o in list(coll.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(coll)


# --- load: base.glb, then each pick's action ---------------------------------------------------------
rates = {e["clip"]: source_fps(e) for e in ENTRIES}
if len(set(rates.values())) != 1:
    sys.exit(f"player_clips.py: the picks' source rates differ: {rates}")
bpy.ops.wm.read_factory_settings(use_empty=True)   # factory 24 fps: one key per whole frame on import
bpy.ops.import_scene.gltf(filepath=str(VIEW / "base.glb"))
drop_not_exported()
arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
for clip, view in sorted({(e["clip"], e["view"]) for e in ENTRIES}):
    objs, acts_before = set(bpy.data.objects), set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=str(ROOT_DIR / view / "clips" / f"{clip}.glb"))
    new = [a for a in bpy.data.actions if a not in acts_before]
    if len(new) != 1:
        sys.exit(f"player_clips.py: {clip}.glb gave {len(new)} actions")
    new[0].name = clip
    new[0].use_fake_user = True
    for o in [o for o in bpy.data.objects if o not in objs]:
        bpy.data.objects.remove(o, do_unlink=True)
    drop_not_exported()
scene = bpy.context.scene
scene.render.fps = next(iter(rates.values()))
for o in bpy.data.objects:                       # analysis needs bones only: skip the 700k-vert mesh
    if o.type == "MESH":
        for m in o.modifiers:
            m.show_viewport = False
ad = arm.animation_data or arm.animation_data_create()
for t in list(ad.nla_tracks):
    ad.nla_tracks.remove(t)


def use(action):
    ad.action = action
    if hasattr(ad, "action_slot") and len(getattr(action, "slots", ())):
        ad.action_slot = action.slots[0]


def bone_heads(action):
    """[frames, bones, 3] armature-space bone heads, relative to the root head (pose shape only)."""
    use(action)
    f0, f1 = (int(round(v)) for v in action.frame_range)
    out = []
    for f in range(f0, f1 + 1):
        scene.frame_set(f)
        H = np.array([list(pb.head) for pb in arm.pose.bones])
        out.append(H - H[0])
    return np.array(out), f0


def root_world(action):
    use(action)
    f0, f1 = (int(round(v)) for v in action.frame_range)
    pts = []
    for f in range(f0, f1 + 1):
        scene.frame_set(f)
        pts.append(list(arm.matrix_world @ arm.pose.bones[ROOT].head))
    return np.array(pts)


def trim(action, first, last):
    """Keep source frames first..last, shifted to start at frame 1."""
    for fc in action.fcurves:
        kps = fc.keyframe_points
        for i in reversed(range(len(kps))):
            if not (first - 1e-3 <= kps[i].co[0] <= last + 1e-3):
                kps.remove(kps[i])
        for kp in kps:
            kp.co[0] -= first - 1
            kp.handle_left[0] -= first - 1
            kp.handle_right[0] -= first - 1
        fc.update()
    action.use_frame_range = True
    action.frame_start, action.frame_end = 1, last - first + 1


def splice(action, ranges):
    """Source frame ranges, in order, resampled one key per frame from frame 1."""
    frames = [f for a, b in ranges for f in range(a, b + 1)]
    for fc in action.fcurves:
        vals = [fc.evaluate(f) for f in frames]
        fc.keyframe_points.clear()
        fc.keyframe_points.add(len(vals))
        for i, v in enumerate(vals):
            kp = fc.keyframe_points[i]
            kp.co = (i + 1, v)
            kp.interpolation = "LINEAR"
        fc.update()
    action.use_frame_range = True
    action.frame_start, action.frame_end = 1, len(frames)


def stride(name, action, cycle=None):
    """One stride cycle in place: the best loop window, then the root's horizontal travel flattened.
    cycle: [shortest, longest] window in frames, when the take's stride length is known (measured from its feet):
    without it a short window that happens to close can win over the real stride."""
    H, f0 = bone_heads(action)
    R = root_world(action)
    n = len(H)
    best = None
    lo, hi = cycle or (CYCLE_MIN, CYCLE_MAX)
    for length in range(lo, min(hi, n - 1) + 1):
        for start in range(0, n - length):
            err = float(np.abs(H[start + length] - H[start]).mean())
            if best is None or err < best[0]:
                best = (err, start, length)
    err, start, length = best
    first, last = f0 + start, f0 + start + length     # last pose == first pose: drop the duplicate when looping
    travel = R[start + length] - R[start]
    horiz = float(np.hypot(travel[0], travel[1]))
    print(f"{name}: frames {first}..{last - 1} ({length} frames), loop error {err:.4f}, "
          f"travel {horiz:.3f} units = {horiz / length:.4f} per frame", flush=True)
    rest = arm.data.bones[ROOT].matrix_local.to_3x3()
    drift = {}                                   # root channel -> (offset at the window start, per-frame drift)
    for fc in action.fcurves:
        if fc.data_path != f'pose.bones["{ROOT}"].location':
            continue
        if abs(rest.col[fc.array_index][2]) > 0.7:   # this channel moves him up/down: keep the bob
            continue
        drift[fc.array_index] = (fc.evaluate(first) - fc.evaluate(f0),
                                 (fc.evaluate(last) - fc.evaluate(first)) / length)
    trim(action, first, last - 1)
    for fc in action.fcurves:
        if fc.data_path != f'pose.bones["{ROOT}"].location' or fc.array_index not in drift:
            continue
        offset, slope = drift[fc.array_index]   # back over his start spot, and no travel
        for kp in fc.keyframe_points:
            d = offset + slope * (kp.co[0] - 1)
            kp.co[1] -= d
            kp.handle_left[1] -= d
            kp.handle_right[1] -= d
        fc.update()
    R2 = root_world(action)
    left = round(float(np.ptp(R2[:, :2], axis=0).max()), 4)
    print(f"{name}: root horizontal range after flattening {left}", flush=True)
    return {"source_frames": [first, last - 1], "loop_err": round(err, 5),
            "travel_per_frame": round(horiz / length, 5), "root_horizontal_left": left,
            "note": "one stride, root travel removed; the player phases it on distance covered"}


def as_is(action):
    action.use_frame_range = True
    action.frame_start, action.frame_end = (int(round(v)) for v in action.frame_range)
    return {"source_frames": [int(action.frame_start), int(action.frame_end)]}


def start_near(name, action, other):
    """Turn a stride so it starts on its frame whose pose is nearest `other`'s first frame (bone heads about the
    root): the switch from that clip into this loop then jumps least."""
    H, f0 = bone_heads(action)
    target = bone_heads(other)[0][0]
    d = np.abs(H - target).mean(axis=(1, 2))
    k, n = int(d.argmin()), len(H)
    print(f"{name}: starts on its frame {f0 + k} (pose {d[k]:.4f} from the other clip's first frame; "
          f"frame {f0} was {d[0]:.4f})", flush=True)
    if k:
        splice(action, [[f0 + k, f0 + n - 1], [f0, f0 + k - 1]])
    return {"start_frame_was": f0 + k, "start_pose_gap": round(float(d[k]), 5)}


acts = bpy.data.actions
clips = {}
for game in GAME:
    entry = BY_NAME[game]
    clip, rule = entry["clip"], entry["rule"]
    if rule == "stride":
        if not MORE and game == "run" and CHOICE["run"] == CHOICE["move"]:
            sys.exit("player_clips.py: move and run are the same clip")
        info = stride(game, acts[clip], entry.get("cycle"))
    elif rule == "frames":
        splice(acts[clip], entry["frames"])
        info = {"source_frames": entry["frames"],
                "note": "window spliced; played once over the attack's duration"}
    else:
        info = as_is(acts[clip])
    if entry.get("timing"):
        timing = entry["timing"]                         # clip_timing parts, clip frames from 1 (player_mesh)
        if timing["spring"]["frames"][1] != timing["air"]["hold"]:
            sys.exit("jump_timing: the air hold must be the spring's last frame (else his pose jumps)")
        info["timing"] = timing
    clips[game] = {"source_action": clip, **info}
for game in GAME:                                        # after every rule: the other clip is in its final shape
    if BY_NAME[game].get("start_near"):
        other = BY_NAME[BY_NAME[game]["start_near"]]["clip"]
        clips[game].update(start_near(game, acts[BY_NAME[game]["clip"]], acts[other]))
for game in GAME:
    act = acts[BY_NAME[game]["clip"]]
    act.name = game
for a in list(acts):
    if a.name not in GAME:
        acts.remove(a)
ad.action = None
for o in bpy.data.objects:
    if o.type == "MESH":
        for m in o.modifiers:
            m.show_viewport = True
for game in GAME:
    clips[game]["frames"] = [int(acts[game].frame_start), int(acts[game].frame_end)]
clips["fps"] = scene.render.fps
if MORE:
    for game in GAME:
        clips[game]["view"] = BY_NAME[game]["view"]
    clips["made_by"] = f"tools/boss_sprite_pipeline/player_clips.py --character {CHARACTER} --more"
else:
    clips["made_by"] = (f"tools/boss_sprite_pipeline/player_clips.py --character {CHARACTER}: "
                        f"{CHOICE['view']} (rigging library mapping), source {CHOICE['source']}")
bpy.ops.wm.save_as_mainfile(filepath=OUT)
JSON_OUT = os.path.splitext(OUT)[0] + ".json" if MORE else os.path.join(os.path.dirname(OUT), "clips.json")
with open(JSON_OUT, "w", encoding="utf-8") as fh:
    json.dump(clips, fh, indent=2)
print("PLAYER_CLIPS_OK", OUT, {g: clips[g]["frames"] for g in GAME}, "fps", clips["fps"], flush=True)
