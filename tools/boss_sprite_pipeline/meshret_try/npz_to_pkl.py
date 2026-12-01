"""On the pod, with MeshRet's own python (its numpy): our npz (to_meshret.py, source.py) -> their <name>_motion.pkl, the
file run.preprocess_fbx writes. Motions in the npz as motion_poses__<id> (T, 65, 3, 3) and motion_translations__<id>
(T, 1, 3); a target needs none.

    python npz_to_pkl.py <in.npz> <out_dir>/<name>_motion.pkl
"""
import pickle
import sys

import numpy as np

z = np.load(sys.argv[1])
d = {"verts": z["verts"], "faces": z["faces"], "vgrp_label": [str(x) for x in z["vgrp_label"]],
     "vgrp_cors": z["vgrp_cors"], "vgrp_parents": z["vgrp_parents"], "lbs_weights": z["lbs_weights"],
     "motion_poses": {k.split("__", 1)[1]: z[k] for k in z.files if k.startswith("motion_poses__")},
     "motion_translations": {k.split("__", 1)[1]: z[k] for k in z.files if k.startswith("motion_translations__")}}
with open(sys.argv[2], "wb") as f:
    pickle.dump(d, f)
print("PKL", sys.argv[2], len(d["verts"]), "verts", list(d["motion_poses"]), flush=True)
