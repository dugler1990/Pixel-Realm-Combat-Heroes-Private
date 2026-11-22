"""Human joint limits per joint (PLAN_rig_library.md order 6, joint bend check). Flagged, not enforced.

Bend = the angle between the segment into the joint and the segment out of it (0 = straight), from
joint positions, so it reads the same on any rig. Twist is not measured (plan: Open). A character
overriding a joint, and arm_cap as an entry, come when a grade needs them.
"""
BEND = {"elbow": 150.0, "wrist": 80.0, "knee": 150.0}

# joint: (into, at, out of) - names as body_check positions (roles + hand_end)
JOINTS = {"elbow": ("upper_arm", "forearm", "hand"),
          "wrist": ("forearm", "hand", "hand_end"),
          "knee": ("thigh", "shin", "ankle")}
