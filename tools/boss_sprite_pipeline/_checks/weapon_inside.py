"""How much of the held weapon is inside his body, per clip of a body pack (PROCESS_weapons.md Known errors: the
measure of 2026-12-05). The weapon's centre line past the hand (25 % of its length) to the tip, 40 points, against
his posed body capsules; the weapon arm's capsules are not counted. Every `step`-th frame of each clip.

    sprite_venv python _checks/weapon_inside.py <repo> <weapon, e.g. sword> [clip ...]     (no clip: every clip)

Prints per clip: frames, the mean share inside over the clip, the worst frame's share."""
import glob, os, sys
import numpy as np
import pygame
repo, weapon, want = sys.argv[1], sys.argv[2], sys.argv[3:]
CODE = os.path.join(repo, "Code"); os.chdir(CODE); sys.path.insert(0, CODE)
from mesh_boss import _pose_capsule_ends
from player_mesh import PlayerMesh
from render_backend import create_backend

pygame.init(); create_backend(64, 64)
plate = sorted(os.path.relpath(p, "../Graphics/Meshes").replace("\\", "/")
               for p in glob.glob("../Graphics/Meshes/barb_fullplate/*") if os.path.isdir(p))
m = PlayerMesh("barb", 200); name = f"weapons/{weapon}"; m.set_pieces(plate + [name])
pack = m.skin.pack
arm = set(int(b) for b in pack.roles.limb_bones(m.weapon_arm() or "arm_r"))
keep = np.array([int(c["bone"]) not in arm for c in pack.capsules]); radii = np.array([c["radius"] for c in pack.capsules])
wc = m.pieces[name].pack.capsules[0]; a, b = np.array(wc["a"]), np.array(wc["b"])
axis = np.c_[a + (b - a) * np.linspace(0.25, 1.0, 40)[:, None], np.ones(40)]
step = 2
for clip in want or sorted(pack.ranges, key=lambda c: pack.ranges[c][0]):
    lo, hi = pack.ranges[clip]; got = []
    for k in range(0, hi - lo + 1, step):
        m.skin.set_action(clip); m.skin.frame = float(k)
        pose = m.pose(); mats = np.asarray(pose.mats, np.float64)
        pts = (mats[pose.attach[name]] @ axis.T).T[:, :3]
        ends = _pose_capsule_ends(pack, mats[:len(pack.bone_names)]).reshape(-1, 2, 3)
        A, B = ends[:, 0], ends[:, 1]; AB = B - A
        t = np.clip(((pts[:, None] - A) * AB).sum(-1) / np.maximum((AB * AB).sum(-1), 1e-12), 0, 1)
        d = np.linalg.norm(pts[:, None] - (A + AB * t[..., None]), axis=-1)
        got.append(((d < radii) & keep).any(1).mean())
    print(f"{clip:22s} {hi - lo + 1:4d} frames   inside: mean {100 * np.mean(got):5.1f} %   worst frame {100 * np.max(got):5.1f} %")
