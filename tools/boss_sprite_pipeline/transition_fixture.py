"""The comparison file for transitions (docs/PLAN_transitions.md T7, docs/RULE_transitions.md): what the game shows
on every tick of five transitions, for another player of the same animations (the animation reviewer) to match.

    Code/sprite_venv python -m tools.boss_sprite_pipeline.transition_fixture            writes the file
    Code/sprite_venv python -m tools.boss_sprite_pipeline.transition_fixture --check    compares, writes nothing

Writes tests/fixtures/transition_fixture.json. The hero is the barb with the sword's clips, run by
Code/player_mesh.PlayerMesh.update itself on a stand-in for the player's state. The times come from the table
in this file (TABLE), not from Code/config/animation.json, so tuning the game's table does not change the file.
Each tick holds: the clip and its frame (a float, from the clip's first), the weight of that frame in the blend
(null: no blend on this tick), and each bone's place in his pose before grip and wounds, from his root bone, in
shares of his height. tests/test_transition_fixture.py keeps the file equal to what the game computes.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "tests" / "fixtures" / "transition_fixture.json"
TABLE = {"crossfade_frames": 4, "transitions": {"attack>idle": 8, "cast>idle": 8, "*>attack": 2, "*>cast": 2}}
TICK = 1.0 / 30.0
WALK_PX, RUN_PX = 2.5, 5.0          # ground px a tick at the figure's size below (the barb's walk and run)
FIGURE_PX = 56
PER_AGILITY = 0.01                  # attack speed = 1 + agility x this, in this file
SAME = 1e-6                         # --check: the file against the game now, shares of his height


def _game():
    """The game's modules, imported as its tests do (from Code, no window)."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    code = str(REPO / "Code")
    if code not in sys.path:
        sys.path.insert(0, code)
    os.chdir(code)
    import pygame
    pygame.init()
    if not pygame.display.get_surface():
        pygame.display.set_mode((64, 64))
    import Settings
    import transitions
    from mesh_pose import base_local
    from player_mesh import PlayerMesh
    return pygame, Settings, transitions, base_local, PlayerMesh


def build() -> dict:
    import numpy as np
    pygame, Settings, transitions, base_local, PlayerMesh = _game()
    shipped = Settings.ATTACK_SPEED_PER_AGILITY
    Settings.ATTACK_SPEED_PER_AGILITY = PER_AGILITY
    try:
        def player(**kw):
            p = SimpleNamespace(attacking=False, distance_moved=0.0, direction=pygame.math.Vector2(),
                                status="down_idle", attack_time=None, attack_cooldown=400, weapon="sword",
                                stats={"agility": 0})
            p.__dict__.update(kw)
            return p

        stand = lambda **kw: player(**kw)                                           # noqa: E731
        walk = lambda: player(distance_moved=WALK_PX, direction=pygame.math.Vector2(1, 0), status="right")  # noqa: E731
        run = lambda: player(distance_moved=RUN_PX, direction=pygame.math.Vector2(1, 0), status="right",   # noqa: E731
                             running=True)
        swing = lambda at, **kw: player(attacking=True, attack_time=at, status="down_attack", **kw)        # noqa: E731

        def hero():
            mesh = PlayerMesh("barb", figure_px=FIGURE_PX)
            mesh.transitions = transitions.Transitions(TABLE, source="transition_fixture.TABLE")
            mesh.set_pieces(["weapons/sword"])
            for _ in range(20):
                mesh.update(stand(), TICK)
            return mesh

        def shot(mesh):
            pack = mesh.skin.pack
            sk = pack.skeleton
            blend = mesh.blend_now()
            local = base_local(pack, mesh.skin.frame_index, blend)
            at = (sk.from_local(local) @ sk.bind)[:, :3, 3]
            lo = pack.ranges[mesh.skin.action][0]
            return {"clip": mesh.skin.action, "frame": round(float(mesh.skin.frame), 6),
                    "frame_shown": int(mesh.skin.frame_index - lo),
                    "weight": None if blend is None else round(float(blend[1]), 9),
                    "joints": np.round((at - at[sk.root]) / sk.height, 7).tolist()}

        def case(name, lead_in, steps):
            """`lead_in`: states played before the switch; `steps`: the states of the recorded ticks."""
            mesh = hero()
            for state in lead_in:
                mesh.update(state, TICK)
            before, ticks, switches = shot(mesh), [], []
            for state in steps:
                was = mesh.last_transition
                mesh.update(state, TICK)
                if mesh.last_transition is not was and mesh.last_transition[5] and mesh._blend is not None \
                        and abs(mesh._blend["t"] - TICK) < 1e-9:
                    a, b, frames, row, speed, n = mesh.last_transition
                    switches.append({"at_tick": len(ticks) + 1, "from": a, "to": b, "frames": frames, "row": row,
                                     "speed": speed, "ticks": n})
                ticks.append(shot(mesh))
            return {"name": name, "shown_before": before, "switches": switches, "ticks": ticks}

        fast = {"stats": {"agility": 60}}                                       # attack speed 1.6
        cases = [
            case("attack > idle", [swing(1000)] * 20, [stand()] * 9),
            case("idle > attack", [], [swing(1000)] * 3),
            case("walk > run (the stride goes on in step)", [walk()] * 17, [run()] * 5),
            case("a switch during a transition: idle > walk, then > attack after two ticks", [],
                 [walk(), walk()] + [swing(1000)] * 3),
            case("attack > idle at attack speed 1.6: 8 frames are 5 ticks", [swing(1000, **fast)] * 14,
                 [stand(**fast)] * 6),
        ]
        mesh = hero()
        pack = mesh.skin.pack
        sk = pack.skeleton
        used = sorted({t["clip"] for c in cases for t in [c["shown_before"]] + c["ticks"]})
        clips = {}
        for clip in used:
            lo, hi = pack.ranges[clip]
            data = mesh.clip_data.get(clip) or {}
            clips[clip] = {"frames": hi - lo + 1, "source_action": data.get("source_action"),
                           "source_frames": data.get("source_frames"),
                           "travel_per_frame": data.get("travel_per_frame"), "speed": data.get("speed")}
        return {
            "about": "What the game shows on every tick of five transitions (docs/RULE_transitions.md). Made by "
                     "tools/boss_sprite_pipeline/transition_fixture.py; do not edit by hand.",
            "tick_s": TICK, "table": TABLE, "attack_speed_per_agility": PER_AGILITY,
            "hero": {"pack": pack.name, "skeleton_stamp": sk.stamp, "height": sk.height, "figure_px": FIGURE_PX,
                     "walk_px_a_tick": WALK_PX, "run_px_a_tick": RUN_PX, "root_bone": sk.names[sk.root],
                     "bones": list(sk.names), "parents": [int(p) for p in sk.parent]},
            "joints": "per bone, in `bones` order: its place from the root bone, x y z, shares of his height, in "
                      "his pose before the closed hand and wounds",
            "clips": clips, "cases": cases,
        }
    finally:
        Settings.ATTACK_SPEED_PER_AGILITY = shipped


def differences(stored: dict, now: dict) -> list[str]:
    """What differs between a stored file and what the game computes now (joints within SAME)."""
    out = []
    for key in ("tick_s", "table", "attack_speed_per_agility", "hero", "clips"):
        if stored.get(key) != now.get(key):
            out.append(f"{key} differs")
    if [c["name"] for c in stored.get("cases", [])] != [c["name"] for c in now["cases"]]:
        return out + ["the cases differ"]
    for a, b in zip(stored["cases"], now["cases"]):
        if a["switches"] != b["switches"]:
            out.append(f"{a['name']}: switches differ")
        rows = [("before", a["shown_before"], b["shown_before"])] + [
            (f"tick {i + 1}", x, y) for i, (x, y) in enumerate(zip(a["ticks"], b["ticks"]))]
        if len(a["ticks"]) != len(b["ticks"]):
            out.append(f"{a['name']}: {len(a['ticks'])} ticks stored, {len(b['ticks'])} now")
        for label, x, y in rows:
            if (x["clip"], x["frame_shown"], x["weight"] is None) != (y["clip"], y["frame_shown"], y["weight"] is None):
                out.append(f"{a['name']} {label}: clip / frame / blend differ")
                continue
            worst = max(abs(p - q) for u, v in zip(x["joints"], y["joints"]) for p, q in zip(u, v))
            if worst > SAME or abs((x["weight"] or 0) - (y["weight"] or 0)) > SAME:
                out.append(f"{a['name']} {label}: joints differ by {worst:.2e}")
    return out


def main(argv=None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    now = build()
    if "--check" in args:
        bad = differences(json.loads(OUT.read_text(encoding="utf-8")), now)
        print("\n".join(bad) if bad else f"OK {OUT}: {len(now['cases'])} cases as the game computes them")
        raise SystemExit(1 if bad else 0)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(now, indent=1) + "\n", encoding="utf-8")
    for c in now["cases"]:
        print(f"{c['name']}: {len(c['ticks'])} ticks; " + "; ".join(
            f"tick {s['at_tick']} {s['from']} > {s['to']} {s['frames']:g} frames ({s['row']}), speed {s['speed']:g}: "
            f"{s['ticks']} ticks" for s in c["switches"]))
        print("   weights " + ", ".join("-" if t["weight"] is None else f"{t['weight']:.3f}" for t in c["ticks"])
              + " | clip frames " + ", ".join(f"{t['clip'].replace('sword_1h_', '')} {t['frame']:.2f}" for t in c["ticks"]))
    print(f"WROTE {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
