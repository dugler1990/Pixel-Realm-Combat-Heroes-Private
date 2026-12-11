"""Generated takes on the barb with a weapon, drawn by the game's renderer, for the pose pick (PLAN_armed_clips.md step 4).
The sheets at the foot of this file are pass 1's (kimodo/cells_armed.json). Needs bake_clip_frames.py's npz.
argv: repo, skin npz (bake_clip_frames.py), cells json, out dir, mode:
  probe   heading and root of each take against the game idle
  sheets  pass 1 (kimodo/cells_armed.json): pick sheets for the carry, the guard, two hands; strips of walk and run
  moves   pass 2 (kimodo/cells_armed_moves.json): strips of every pinned take, first to last frame"""
import glob, json, os, sys
import numpy as np
import pygame
repo, skin_npz, cells_json, out, mode = sys.argv[1:6]
CODE = os.path.join(repo, "Code"); os.chdir(CODE); sys.path.insert(0, CODE)
from mesh_boss import MeshBossPack, _pose_capsule_ends

z = np.load(skin_npz)
mats_all = np.array(z["skin_mats"], np.float32); ranges = json.loads(str(z["ranges"]))
pack = MeshBossPack.get("barb"); sk = pack.skeleton
assert list(z["bone_names"]) == list(pack.bone_names), "other bones"
old_idle = np.array(pack.skin_mats[pack.ranges["idle"][0]], np.float64)
root = int(sk.root); bind = np.asarray(sk.bind, np.float64)
L, R = pack.bone_names.index("bone_20"), pack.bone_names.index("bone_24")

def joint(m, b):
    return (np.asarray(m, np.float64)[..., b, :, :] @ bind[b, :, 3])[..., :3]

def side_angle(m):
    v = joint(m, L) - joint(m, R)
    return np.degrees(np.arctan2(v[..., 1], v[..., 0]))

if mode == "probe":
    print("game idle: left hip - right hip angle %.1f deg, root %s" % (side_angle(old_idle), np.round(joint(old_idle, root), 3)))
    for name, (lo, hi) in sorted(ranges.items()):
        if name.endswith("_00"):
            print(f"{name:26s} frames {hi - lo + 1:3d} angle first {side_angle(mats_all[lo]):7.1f} last {side_angle(mats_all[hi]):7.1f}"
                  f" root first {np.round(joint(mats_all[lo], root), 2)} last {np.round(joint(mats_all[hi], root), 2)}")
    sys.exit()

# keep him over his feet spot: the root's x, y of every frame put back on the rest pose's (travel taken out)
shift = bind[root, :2, 3] - joint(mats_all, root)[:, :2]
T = np.tile(np.eye(4, dtype=np.float32), (len(mats_all), 1, 1)); T[:, :2, 3] = shift
mats_all = np.einsum("fij,fbjk->fbik", T, mats_all); mats_all[:, -1] = np.eye(4)
lo0, hi0 = pack.ranges["idle"]; ranges["game_idle"] = [len(mats_all), len(mats_all) + hi0 - lo0]
mats_all = np.concatenate([mats_all, np.asarray(pack.skin_mats, np.float32)[lo0:hi0 + 1]])
pack.skin_mats = mats_all; pack.ranges = ranges

from OpenGL.GL import GL_RGBA, GL_UNSIGNED_BYTE, glFinish, glReadPixels
from PIL import Image, ImageDraw, ImageFont
from player_mesh import PlayerMesh
from render_backend import create_backend
from Settings import VIEW_ELEVATION_DEG

px = 190
cw, ch = int(px * 1.5), int(px * 1.6)
FEET = (cw * 0.5, ch * 0.74)
pygame.init(); backend = create_backend(cw, ch)
BG = (40, 44, 52)
plate = sorted(os.path.relpath(p, "../Graphics/Meshes").replace("\\", "/")
               for p in glob.glob("../Graphics/Meshes/barb_fullplate/*") if os.path.isdir(p))
cells = {c["name"]: c for c in json.load(open(cells_json))}
font = ImageFont.truetype("arial.ttf", 24); small = ImageFont.truetype("arial.ttf", 16); big = ImageFont.truetype("arialbd.ttf", 30)
arm_r = set(int(b) for b in pack.roles.limb_bones("arm_r"))
keep = np.array([int(c["bone"]) not in arm_r for c in pack.capsules]); radii = np.array([c["radius"] for c in pack.capsules])
ts = np.linspace(0.25, 1.0, 40)

def grab():
    glFinish()
    return np.flipud(np.frombuffer(glReadPixels(0, 0, cw, ch, GL_RGBA, GL_UNSIGNED_BYTE), np.uint8).reshape(ch, cw, 4)).copy()[..., :3]

class Fig:
    def __init__(self, weapon):
        self.m = PlayerMesh("barb", px); self.name = f"weapons/{weapon}"; self.m.set_pieces(plate + [self.name])
        wc = self.m.pieces[self.name].pack.capsules[0]; a, b = np.array(wc["a"]), np.array(wc["b"])
        self.axis = np.c_[a + (b - a) * ts[:, None], np.ones(len(ts))]

    def at(self, clip, k, heading):
        m = self.m; m.skin.set_action(clip); m.skin.frame = float(k); m.facing_deg = heading

    def draw(self, clip, k, heading):
        self.at(clip, k, heading)
        m = self.m
        backend.begin_frame(BG); m.draw(backend, FEET); img = grab(); backend.present()
        pose = m.pose(); scale = m.height_px / max(pack.height_units, 1e-6)
        backend.begin_frame(BG)
        backend.draw_mesh_boss(m.pieces[self.name].pack, m.skin.frame_index, FEET, m.yaw_deg(), scale, VIEW_ELEVATION_DEG, (-0.4, -0.5, 0.75), 0.35,
                               pivot=pack.pivot, pose=pose, clear_box=m.clear_box(), slot=pose.attach[self.name])
        alone = grab(); backend.present()
        there = np.abs(alone.astype(int) - np.array(BG)).max(-1) > 4
        seen = there & (np.abs(alone.astype(int) - img.astype(int)).max(-1) <= 4)
        img = img.copy(); img[there & ~seen] = (255, 0, 255); img[seen] = (255, 230, 0)
        return img

    def inside(self, clip, step=4):
        """Share of the weapon's centre line (past the hand, to the tip) inside his body capsules, sword arm not counted."""
        lo, hi = ranges[clip]; got = []
        for k in range(0, hi - lo + 1, step):
            self.at(clip, k, 90.0); pose = self.m.pose(); mats = np.asarray(pose.mats, np.float64)
            pts = (mats[pose.attach[self.name]] @ self.axis.T).T[:, :3]
            ends = _pose_capsule_ends(pack, mats[:len(pack.bone_names)]).reshape(-1, 2, 3)
            A, B = ends[:, 0], ends[:, 1]; AB = B - A
            t = np.clip(((pts[:, None] - A) * AB).sum(-1) / np.maximum((AB * AB).sum(-1), 1e-12), 0, 1)
            d = np.linalg.norm(pts[:, None] - (A + AB * t[..., None]), axis=-1)
            got.append(((d < radii) & keep).any(1).mean())
        return float(np.mean(got)), float(np.max(got))

report = []

def pick_sheet(path, title, fig, groups, takes, ref=True, views=((90.0, "front"), (0.0, "right side"))):
    """One numbered cell per take: the clip's middle frame from each view."""
    left, top, gap = 20, 96, 14
    cellw = cw * len(views) + gap; rowh = ch + 62
    o = Image.new("RGB", (left + cellw * takes + 10, top + rowh * len(groups) + (96 if ref else 0)), (28, 28, 30)); d = ImageDraw.Draw(o)
    d.text((left, 10), title, fill="white", font=big)
    d.text((left, 52), "each numbered box is one take at its middle frame, seen from: " + ", ".join(v[1] for v in views)
           + ".   yellow = the weapon, pink = weapon hidden behind or inside him.   'in body' = share of the weapon inside his body over the whole take (0 % is clean)", fill=(200, 200, 200), font=small)
    n = 0
    for r, g in enumerate(groups):
        y = top + r * rowh
        d.text((left, y), f"{g}:  \"{cells[g]['prompt']}\"", fill=(255, 220, 120), font=small)
        for t in range(takes):
            clip = f"{g}_{t:02d}"; n += 1; lo, hi = ranges[clip]; k = (hi - lo) // 2
            x = left + t * cellw
            for v, (h, _) in enumerate(views):
                o.paste(Image.fromarray(fig.draw(clip, k, h)), (x + v * cw, y + 24))
            mean, worst = fig.inside(clip)
            d.rectangle([x, y + 24, x + cw * len(views) - 1, y + 24 + ch - 1], outline=(90, 90, 100))
            d.text((x + 8, y + 28), str(n), fill=(255, 255, 255), font=big)
            d.text((x + 60, y + 34), f"take {t}, frame {k}   in body {round(100 * mean)} %", fill=(255, 255, 255), font=small)
            report.append((os.path.basename(path), n, clip, k, round(100 * mean), round(100 * worst)))
    if ref:
        x, y = left, top + rowh * len(groups) + 6
        small_ref = Image.fromarray(np.hstack([fig.draw("game_idle", 0, h) for h, _ in views])).resize((cw * len(views) * 80 // ch, 80))
        o.paste(small_ref, (x, y)); mean, _ = fig.inside("game_idle")
        d.text((x + small_ref.size[0] + 10, y + 30), f"<- today's idle, for comparison: in body {round(100 * mean)} %", fill=(200, 200, 200), font=small)
    o.save(path); print("WROTE", path, o.size)

def strip_sheet(path, title, fig, groups, takes, heading=45.0, cols=6):
    """One row per take: frames spread over the clip, one view."""
    left, top = 300, 70
    count = (lambda g: takes[g]) if isinstance(takes, dict) else (lambda g: takes)
    o = Image.new("RGB", (left + cw * cols + 10, top + ch * sum(count(g) for g in groups)), (28, 28, 30)); d = ImageDraw.Draw(o)
    d.text((20, 10), title, fill="white", font=big)
    n = 0
    for g in groups:
        for t in range(count(g)):
            clip = f"{g}_{t:02d}"; lo, hi = ranges[clip]; y = top + n * ch; n += 1
            for c, k in enumerate(np.linspace(0, hi - lo, cols).astype(int)):
                o.paste(Image.fromarray(fig.draw(clip, int(k), heading)), (left + c * cw, y))
                d.text((left + c * cw + 6, y + 4), f"f{k}", fill=(180, 180, 180), font=small)
            mean, worst = fig.inside(clip)
            d.text((16, y + 20), str(n), fill="white", font=big)
            d.text((70, y + 26), f"{g}", fill=(255, 220, 120), font=small)
            d.text((70, y + 48), f"take {t}", fill=(220, 220, 220), font=small)
            d.text((70, y + 70), f"in body {round(100 * mean)} % (worst frame {round(100 * worst)} %)", fill=(220, 220, 220), font=small)
            report.append((os.path.basename(path), n, clip, -1, round(100 * mean), round(100 * worst)))
    o.save(path); print("WROTE", path, o.size)

os.makedirs(out, exist_ok=True)
sword = Fig("sword")
if mode == "moves":
    n = {c + "_pin": cells[c]["samples"] for c in cells}
    steps = [g for g in n if "step" in g]; rest = [g for g in n if g not in steps]
    note = "pinned takes, first to last frame (front-right view; travel taken out; yellow = the sword, pink = hidden)"
    strip_sheet(os.path.join(out, "MOVES_steps.png"), "Armed steps, guard to guard: " + note, sword, steps, n, cols=7)
    strip_sheet(os.path.join(out, "MOVES_others.png"), "Armed jump, draw, sheathe, cast, hit: " + note, sword, rest, n, cols=7)
    with open(os.path.join(out, "inside_body_moves.txt"), "w") as f:
        f.write("sheet, number, take, -, weapon inside his body % (mean over the take), worst frame %\n")
        for row in report:
            f.write(", ".join(str(x) for x in row) + "\n")
    print("REPORT", len(report)); sys.exit()
pick_sheet(os.path.join(out, "PICK_1_carry.png"), "Pick the CARRY pose (his armed idle): sword, full plate", sword,
           ["armed_idle_low", "armed_idle_ready", "armed_idle_shoulder"], 5)
pick_sheet(os.path.join(out, "PICK_2_guard.png"), "Pick the SWORD GUARD (fighting stance): sword, full plate", sword,
           ["armed_guard_point", "armed_guard_high", "armed_guard_low"], 5)
strip_sheet(os.path.join(out, "LOOK_walk.png"), "Armed walk takes, six frames each (front-right view; yellow = the sword, pink = hidden)", sword,
            ["armed_walk_low", "armed_walk_ready", "armed_walk_shoulder"], 5)
strip_sheet(os.path.join(out, "LOOK_run.png"), "Armed run takes, six frames each (front-right view; yellow = the sword, pink = hidden)", sword,
            ["armed_run_low", "armed_run_ready", "armed_run_up"], 5)
great = Fig("greatsword_a")
pick_sheet(os.path.join(out, "PICK_3_twohand.png"), "Pick the TWO-HANDED guard: greatsword (it sits in the right hand only; the left hand is not fitted yet)",
           great, ["twohand_idle", "twohand_idle_rest"], 3)
strip_sheet(os.path.join(out, "LOOK_twohand_moves.png"), "Two-handed walk and run takes, six frames each (front-right view; yellow = the greatsword, pink = hidden)", great,
            ["twohand_walk", "twohand_run"], 3)
with open(os.path.join(out, "inside_body.txt"), "w") as f:
    f.write("sheet, number, take, frame shown, weapon inside his body % (mean over the take), worst frame %\n")
    for row in report:
        f.write(", ".join(str(x) for x in row) + "\n")
print("REPORT", len(report))
