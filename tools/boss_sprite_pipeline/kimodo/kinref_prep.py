"""Kinematic Refinement inputs for the move-library clips, by NOTES_retarget_options.md Method steps 1 and 3
(source.build and to_bvh.write unchanged; clips read from files instead of index.json). Target barb from 20261129_kinref_all.
Run from the anim-suite worktree with PYTHONPATH=<anim-suite>, ANIM_DATA_ROOT=<Boss>, sprite_venv python.
2026-12-03 run: the 66 clips below; edit `files` and OUT for the next set."""
import glob, os, shutil, sys
import numpy as np
from tools.boss_sprite_pipeline.meshret_try import source, to_bvh

G = "C:/Users/Douglas/Pixel-Realm-Combat-Heroes-Boss/generated"
OUT = G + "/pod_sync/20261203_kinref_moves/in"
os.makedirs(OUT, exist_ok=True)
files = (glob.glob(G + "/bosses/anim_library/snap_tests/20261203_b/*.bvh")
         + glob.glob(G + "/bosses/anim_library/snap_tests/20261203/n6/*.bvh")
         + glob.glob(G + "/pod_sync/20261203_move_session_b/runs/r3a_*/*.bvh")
         + glob.glob(G + "/pod_sync/20261203_move_session_a/runs/guard_muaythai/*.bvh"))
clips = {os.path.basename(f)[:-4].replace("_snap", ""): open(f, encoding="utf-8").read() for f in files}
assert len(clips) == len(files) == 66, (len(clips), len(files))
d, checks = source.build(clips)
np.savez(OUT + "/soma_moves.npz", **d)
for cid, c in checks.items():
    print("CHECK", cid, c)
z = dict(np.load(OUT + "/soma_moves.npz"))
lines = []
for cid in sorted(clips):
    to_bvh.write(z, OUT + "/src_%s.bvh" % cid, cid)
    lines.append("/workspace/ours_kr/src_%s.bvh,/workspace/ours_kr/tgt_barb.bvh,barb__%s" % (cid, cid))
shutil.copy(G + "/pod_sync/20261129_kinref_all/in/tgt_barb.bvh", OUT + "/tgt_barb.bvh")
open(OUT + "/pairs.txt", "w", newline="\n").write("\n".join(lines) + "\n")
print("PREP", len(lines), "pairs ->", OUT)
