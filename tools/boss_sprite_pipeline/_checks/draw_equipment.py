"""Draw a mesh player with worn pieces through the game's GPU backend (player_mesh.PlayerMesh.draw) and save a PNG.

    Code/sprite_venv/Scripts/python.exe tools/boss_sprite_pipeline/_checks/draw_equipment.py <out.png>
        [--body barb] [--pieces barb_fullplate/chest,...|all|none] [--px 260] [--clips idle,move,attack]
        [--strip attack] [--broken arm_r,leg_l]

Rows: the --clips (idle: first frame; the others: middle). Columns: facing down, down-left, left, up (screen
headings 90, 135, 180, 270). --strip <clip>: instead, rows are the four headings and columns every frame of that
clip (a swing, frame by frame). Same body pivot / scale / frame for every piece; each figure drawn on its own.
--broken: his broken limbs (wounds.py; roles.py names), as the pose hangs or locks them.
"""
from __future__ import annotations

import argparse
import glob
import os
import sys

import numpy as np
import pygame

CODE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "Code"))
os.chdir(CODE)
sys.path.insert(0, CODE)

from OpenGL.GL import GL_RGBA, GL_UNSIGNED_BYTE, glFinish, glReadPixels  # noqa: E402

from player_mesh import PlayerMesh  # noqa: E402
from render_backend import create_backend  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--body", default="barb")
    ap.add_argument("--pieces", default="all")
    ap.add_argument("--px", type=int, default=260)
    ap.add_argument("--clips", default="idle,move,attack")
    ap.add_argument("--strip")
    ap.add_argument("--broken", default="")
    a = ap.parse_args()
    if a.pieces == "all":
        pieces = sorted(os.path.relpath(p, "../Graphics/Meshes").replace("\\", "/")
                        for p in glob.glob("../Graphics/Meshes/barb_fullplate/*") if os.path.isdir(p))
    elif a.pieces == "none":
        pieces = []
    else:
        pieces = a.pieces.split(",")
    pygame.init()
    headings = (90.0, 135.0, 180.0, 270.0)
    cw, ch = int(a.px * 1.1), int(a.px * 1.35)
    backend = create_backend(cw, ch)              # one figure at a time: no window wider than the screen
    m = PlayerMesh(a.body, a.px)
    m.set_pieces(pieces)
    m.broken = tuple(limb for limb in a.broken.split(",") if limb)
    print("pieces", list(m.pieces), "broken", m.broken, flush=True)
    if a.strip:
        m.skin.set_action(a.strip)
        lo, hi = m.skin.pack.ranges[m.skin.action]
        cells = [[(a.strip, float(f), heading) for f in range(hi - lo + 1)] for heading in headings]
        print(f"strip {a.strip}: {hi - lo + 1} frames per row; rows facing {headings}", flush=True)
    else:
        cells = []
        for clip in a.clips.split(","):
            m.skin.set_action(clip)
            lo, hi = m.skin.pack.ranges[m.skin.action]
            frame = 0.0 if clip == "idle" else float((hi - lo) // 2)
            cells.append([(clip, frame, heading) for heading in headings])
    canvas = np.zeros((ch * len(cells), cw * len(cells[0]), 4), np.uint8)
    for r, row in enumerate(cells):
        for c, (clip, frame, heading) in enumerate(row):
            backend.begin_frame((40, 44, 52)) if hasattr(backend, "begin_frame") else backend.fill((40, 44, 52))
            m.skin.set_action(clip)
            m.skin.frame = frame
            m.facing_deg = heading
            if not m.draw(backend, (cw * 0.5, ch * 0.9)):
                raise SystemExit("the backend drew nothing (CPU backend?)")
            glFinish()
            px = np.frombuffer(glReadPixels(0, 0, cw, ch, GL_RGBA, GL_UNSIGNED_BYTE), np.uint8).reshape(ch, cw, 4)
            canvas[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw] = np.flipud(px)
            backend.present()
    h, w = canvas.shape[:2]
    pygame.image.save(pygame.image.frombytes(canvas.tobytes(), (w, h), "RGBA"), a.out)
    print("wrote", a.out, flush=True)
    pygame.quit()


if __name__ == "__main__":
    main()
