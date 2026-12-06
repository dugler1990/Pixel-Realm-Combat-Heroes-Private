"""Game packs from an outfit run: the last step of the outfit pipeline (outfit.py runs it; PROCESS_outfit.md).

    python -m tools.boss_sprite_pipeline.export_outfit <character> <outfit> [--bend c]

body    the painted body into the clips blend (swap_body.py), exported as Graphics/Meshes/<pack> (skinned,
        40k tris, 1024 texture, the clips of the "clips_from" pack), body capsules baked, clips.json copied from the pack the
        character file names ("clips_from"). Prints the PlayerSelectionDict.json entry to add (from the character
        file's "roster"; not written: paste it).
armour  one pack per slot (explode2/slot_packs.py: rigid on the clips' skeleton) in <run>/packs/<slot>/;
cut     the game cannot draw slot packs yet, so they stay out of Graphics/. Check: every pack loads as a
        PlayerMesh, frames and size printed.
        Plates bend with the skin up to the outfit's "plate_bend" (slot_packs.py --bend; none: rigid).
weapon  the grip step's weapon.blend (rigid on the hand bone) as a rigid attachment (weapon_attach.py):
        <run>/packs/<weapon>/ = its shape in grip space (WEAPON_TRIS, TEX; no bones, no clips, for any character),
        <run>/packs/grips/<weapon>.json = the holder's grip for it (socket, closed fingers, his skeleton's
        stamp); <run>/packs/<weapon>.blend for its icon (PLAN_weapons.md, docs/PLAN_mesh_pose_step4.md).
--bend c: a trial at another bend: packs go to <run>/packs_bend<c>/ (the run's packs kept).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from tools.boss_sprite_pipeline import outfit as of
from tools.boss_sprite_pipeline import stamp_packs, weapon_attach

REPO = Path(__file__).resolve().parents[2]
TRIS, TEX, TRIS_MIN = 40000, 1024, 3000
WEAPON_TRIS = 3500             # a held weapon's pack: as the armour pieces (PLAN_weapons.md D7)


def clip_names(clips_from: str) -> str:
    """The clips every pack of the character carries: those of its clips pack (character file "clips_from"), so a
    worn piece has every clip the body plays."""
    ranges = json.loads((REPO / "Graphics" / "Meshes" / clips_from / "pack.json").read_text(encoding="utf-8"))["ranges"]
    return ",".join(sorted(ranges))


def run(cmd: list, ok: str | None = None) -> str:
    print("  $ " + " ".join(str(c) for c in cmd), flush=True)
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=REPO)
    out = r.stdout + r.stderr
    if r.returncode or (ok and ok not in out):
        print(out[-3000:])
        sys.exit(f"STOPPED: {Path(str(cmd[3] if str(cmd[1]) == '-m' else cmd[1])).name} (exit {r.returncode}{', no ' + ok if ok else ''})")
    return out


def clips_json(dst: Path, made_by: str, clips_from: str) -> None:
    """clips.json of a new body pack: the one of the pack its clips came from (character file "clips_from")."""
    src = REPO / "Graphics" / "Meshes" / clips_from / "clips.json"
    c = json.loads(src.read_text(encoding="utf-8"))
    c["made_by"] = made_by
    (dst / "clips.json").write_text(json.dumps(c, indent=2), encoding="utf-8")


def stamp(dst: Path, clips_from: str) -> None:
    """Mark a new pack as made on the skeleton of the pack its clips came from (stamp_packs.py: checked, then
    written to pack.json). Nothing when that pack has no skeleton.json yet."""
    stamp_packs.stamp_new(dst, REPO / "Graphics" / "Meshes" / clips_from)


def hero_entry(o: dict, ctx: of.Ctx) -> dict:
    """The body's PlayerSelectionDict.json entry, from the character file's "roster" (+ the outfit's display_name)."""
    r = o["roster"]
    need = [k for k in ("display_name", "painting", "roster_stats", "player_info_dir", "evasion_loadout", "base_stats")
            if k not in r]
    if need:
        sys.exit(f"outfits/{ctx.character}/character.json roster has no {', '.join(need)}")
    return {"selection_position": {"x": 0, "y": 1}, "name": f"{o['pack']}_mesh",
            "display_name": o.get("display_name", f"{r['display_name']} ({ctx.outfit}, mesh)"),
            "painting": r["painting"], "roster_stats": r["roster_stats"], "player_info_dir": r["player_info_dir"],
            "mesh_pack": o["pack"], "evasion_loadout": r["evasion_loadout"], "base_stats": r["base_stats"]}


def export_body(o: dict, ctx: of.Ctx) -> dict:
    painted = ctx.painted()
    blend = ctx.work / "pack" / "player_body.blend"
    blend.parent.mkdir(parents=True, exist_ok=True)
    run([ctx.bpy, of.TOOLS / "swap_body.py", ctx.data(o["clips_blend"]), painted, blend], ok="SWAP_BODY_OK")
    pack = REPO / "Graphics" / "Meshes" / o["pack"]
    out = run([ctx.bpy, of.TOOLS / "export_mesh_runtime.py", blend, pack, TRIS, TEX, "--skin", "--only",
               clip_names(o["clips_from"])])
    run([sys.executable, "-m", "tools.boss_sprite_pipeline.bake_body_capsules", o["pack"]], ok="baked")
    clips_json(pack, f"export_outfit.py {ctx.character}/{ctx.outfit}: {painted} in {o['clips_blend']}", o["clips_from"])
    stamp(pack, o["clips_from"])
    entry = hero_entry(o, ctx)
    if o.get("start_equipment"):          # what the hero starts wearing / carrying (equipment.start_equipment)
        entry["start_equipment"] = o["start_equipment"]
    print("\nAdd to Graphics/PlayerSelectionDict.json (players list; pick a free selection_position):")
    print(json.dumps(entry, indent=1))
    check = load_check(str(pack))
    return {"pack": str(pack), "selection_entry": entry, "load": check,
            "max_err": next((l.split("max_err")[1].strip() for l in out.splitlines() if "wrote skin.npz" in l), None)}


def export_slots(o: dict, ctx: of.Ctx, trial_bend: float | None = None) -> dict:
    slots = ctx.out("slots", "slots")
    packs = ctx.work / ("packs" if trial_bend is None else f"packs_bend{trial_bend:g}")
    bend = o.get("plate_bend", 0) if trial_bend is None else trial_bend
    run([ctx.bpy, of.TOOLS / "explode2" / "slot_packs.py", ctx.data(o["clips_blend"]), ctx.data(o["rig_game"]),
         ctx.data(o["roles"]), slots, packs, "--bend", bend], ok="SLOT_PACKS_OK")
    info = json.loads((packs / "slot_packs.json").read_text(encoding="utf-8"))
    total = sum(v["faces"] for v in info.values())
    result = {}
    for slot, v in sorted(info.items()):
        tris = max(TRIS_MIN, round(TRIS * v["faces"] / total))
        dst = packs / slot
        if dst.exists():
            shutil.rmtree(dst)
        run([ctx.bpy, of.TOOLS / "export_mesh_runtime.py", packs / f"{slot}.blend", dst, tris, TEX, "--skin",
             "--only", clip_names(o["clips_from"])])
        run([sys.executable, "-m", "tools.boss_sprite_pipeline.bake_body_capsules", slot, "--mesh-root", packs],
            ok="baked")
        clips_json(dst, f"export_outfit.py {ctx.character}/{ctx.outfit} slot {slot}", o["clips_from"])
        stamp(dst, o["clips_from"])
        result[slot] = {"pack": str(dst), "tris": tris, "load": load_check(str(dst))}
    return {"packs": result}


def shortest_clip(clips_from: str) -> str:
    ranges = json.loads((REPO / "Graphics" / "Meshes" / clips_from / "pack.json").read_text(encoding="utf-8"))["ranges"]
    return min(sorted(ranges), key=lambda name: ranges[name][1] - ranges[name][0])


def export_weapon(o: dict, ctx: of.Ctx) -> dict:
    """A weapon is a rigid attachment (weapon_attach.py): packs/<weapon>/ holds its shape in grip space, with no
    bones and no clips; packs/grips/<weapon>.json is the holder's grip for it (socket, closed fingers). The mesh
    exporter still wants the weapon skinned to the hand and one clip to bake: its shortest, thrown away."""
    grip, packs, slot = ctx.work / "grip", ctx.work / "packs", o["weapon"]
    dst, skinned = packs / slot, packs / "_skinned" / slot
    for old in (dst, packs / "_skinned"):
        if old.exists():
            shutil.rmtree(old)
    skinned.parent.mkdir(parents=True, exist_ok=True)
    out = run([ctx.bpy, of.TOOLS / "export_mesh_runtime.py", grip / "weapon.blend", skinned, WEAPON_TRIS, TEX, "--skin",
               "--only", shortest_clip(o["clips_from"])])
    run([sys.executable, "-m", "tools.boss_sprite_pipeline.bake_body_capsules", slot, "--mesh-root", skinned.parent],
        ok="baked")
    made, hand_grip = weapon_attach.read_run(grip)
    made_by = f"export_outfit.py {ctx.character}/{ctx.outfit} weapon {slot} + {hand_grip.get('made_by', 'grip run')}"
    weapon_attach.write_shape(skinned, weapon_attach.socket_of(made), made["hand_bone"], dst, made_by,
                              made.get("handle_radius"))
    weapon_attach.write_grip(made, hand_grip, REPO / "Graphics" / "Meshes" / o["clips_from"],
                             f"{weapon_attach.SHAPES}/{slot}", made_by,
                             out=packs / weapon_attach.GRIPS / f"{slot}.json", style=o.get("style"))
    shutil.rmtree(packs / "_skinned")
    shutil.copy(grip / "weapon.blend", packs / f"{slot}.blend")
    tris = json.loads((dst / "pack.json").read_text(encoding="utf-8"))["tris"]
    (packs / "slot_packs.json").write_text(json.dumps({slot: {"tris": tris}}, indent=1), encoding="utf-8")
    return {"packs": {slot: {"pack": str(dst), "tris": tris, "load": rigid_check(str(dst)),
                             "grip": str(packs / weapon_attach.GRIPS / f"{slot}.json"),
                             "max_err": next((l.split("max_err")[1].strip() for l in out.splitlines()
                                              if "wrote skin.npz" in l), None)}}}


def rigid_check(pack: str) -> dict:
    """The weapon's pack loads as the game loads it: a rigid shape, its length."""
    code = ("import os,sys,json; os.environ.setdefault('SDL_VIDEODRIVER','dummy'); sys.path.insert(0,'Code'); "
            "os.chdir('Code'); import pygame; pygame.init(); pygame.display.set_mode((8,8)); "
            "from mesh_boss import MeshBossPack; p=MeshBossPack.get(sys.argv[1]); assert p.rigid; "
            "print('LOAD_OK', json.dumps({'verts': len(p.rest_pos), 'length': round(float(p.meta['length']), 4)}))")
    out = run([sys.executable, "-c", code, pack], ok="LOAD_OK")
    got = json.loads(out.split("LOAD_OK", 1)[1].strip().splitlines()[0])
    print(f"  loads: {pack} {got}", flush=True)
    return got


def load_check(pack: str) -> dict:
    """The pack loads as the game loads a mesh player: frames per clip, height on screen for a 56 px figure."""
    code = ("import os,sys,json; os.environ.setdefault('SDL_VIDEODRIVER','dummy'); sys.path.insert(0,'Code'); "
            "os.chdir('Code'); import pygame; pygame.init(); pygame.display.set_mode((8,8)); "
            "from player_mesh import PlayerMesh; m=PlayerMesh(sys.argv[1], 56); "
            "print('LOAD_OK', json.dumps({'ranges': m.skin.pack.ranges, 'height_px': round(m.height_px, 1)}))")
    out = run([sys.executable, "-c", code, pack], ok="LOAD_OK")
    got = json.loads(out.split("LOAD_OK", 1)[1].strip().splitlines()[0])
    print(f"  loads: {pack} {got}", flush=True)
    return got


def main(argv=None) -> None:
    args = list(argv or sys.argv[1:])
    bend = None
    if "--bend" in args:
        i = args.index("--bend")
        bend = float(args[i + 1])
        del args[i:i + 2]
    character, outfit = args[:2]
    ctx = of.Ctx(character, outfit)
    o = ctx.o
    result = (export_body(o, ctx) if o["kind"] == "body" else export_weapon(o, ctx) if o["kind"] == "weapon"
              else export_slots(o, ctx, bend))
    print("EXPORT_OK", json.dumps(result)[:400])


if __name__ == "__main__":
    main()
