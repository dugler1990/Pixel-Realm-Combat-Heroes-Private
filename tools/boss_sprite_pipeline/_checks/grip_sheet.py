"""One sheet of several weapons' grips (explode2/weapon_grip.py GRIP_CHECK.png), to accept them together.

    python tools/boss_sprite_pipeline/_checks/grip_sheet.py <out.png> <grip_dir> [<grip_dir> ...]

Per weapon one row: front and both hand close-ups at rest, front and the fingertips close-up in the cut pose, and its
numbers from grip.json (length, offset, curl, each finger bone's gap to the handle in handle radii; negative = inside).
A grip_dir is an outfit run's grip/ folder; its name in the row is the outfit (the folder above).
"""
import json
import os
import sys

from PIL import Image, ImageDraw

RES, LABEL = 640, 22            # weapon_grip.py's sheet: tile size, label strip per row
TILE = 256
CELLS = ((0, 0), (0, 3), (0, 4), (1, 0), (1, 4))   # (row, column) of GRIP_CHECK.png: rest front / hand back /
                                                    # fingertips, cut front / fingertips


def row(grip_dir):
    im = Image.open(os.path.join(grip_dir, "GRIP_CHECK.png")).convert("RGB")
    g = json.load(open(os.path.join(grip_dir, "grip.json")))
    m = g.get("measures") or {}
    r = m.get("handle_radius") or g.get("handle_radius") or 1.0
    gaps = " ".join(f"{k} {v / r:+.1f}" for k, v in (m.get("finger_gap") or {}).items())
    curl = sorted(set((g.get("bend_deg") or {}).values()))
    name = os.path.basename(os.path.dirname(os.path.abspath(grip_dir)))
    text = (f"{name} | length {g['length_share']} offset {g['offset']} {g['handle']} | bend {curl} deg | "
            f"gap to handle (radii): {gaps or '-'}" + (f" palm {m['palm_gap'] / r:+.1f}" if "palm_gap" in m else ""))
    out = Image.new("RGB", (TILE * len(CELLS), TILE + LABEL), (25, 25, 28))
    for i, (pr, pc) in enumerate(CELLS):
        y = pr * (RES + LABEL) + LABEL
        out.paste(im.crop((pc * RES, y, (pc + 1) * RES, y + RES)).resize((TILE, TILE)), (i * TILE, LABEL))
    ImageDraw.Draw(out).text((6, 4), text, fill=(230, 230, 230))
    return out


def main(argv):
    if len(argv) < 3:
        sys.exit(__doc__)
    rows = [row(d) for d in argv[2:]]
    sheet = Image.new("RGB", (rows[0].width, sum(r.height for r in rows)), (25, 25, 28))
    y = 0
    for r in rows:
        sheet.paste(r, (0, y))
        y += r.height
    sheet.save(argv[1])
    print("GRIP_SHEET", argv[1], len(rows), "weapons")


if __name__ == "__main__":
    main(sys.argv)
