# Clip check trial on Kimodo's own body, 2026-11-24

Trial scripts were scratch, not in the repo. No renders, no bakes. It need not be run on all of them again.

- The body: Kimodo's GitHub (`nv-tlabs/kimodo`, `kimodo/assets/skeletons/somaskel77/`). `skin_standard.npz`: 18,056 points, faces, 77 joints, 8 weights a point. `standard_t_pose_global_offsets_rots.p`: one rotation per joint (read the raw floats
  from the zip, do not unpickle). The user okayed downloading it. Neither file is in the repo yet.
- All 312 clips have this body's bone lengths exactly.
- Posing it: a joint's rotation = the clip's world rotation x the joint's offset rotation transposed; its position = the clip's joint. Every joint lands on the clip's (0.00000 m on 4 clips).
- Standing: no part goes through another.
- As tubes instead: the hand comes out 7.5 cm in radius (the thumb), the chest 4 cm too deep. Not used.
- Parts whose skin meets: the skin within reach of the meeting place was left out. Depth in cm at each pair's three worst frames, on a sample of points.
- Run on the 254 clips the arm-only check passes (it flags 58 of 312). Not counted below: a bent limb pressing on itself (forearm / upper arm, shin / thigh up to 7.6 cm, upper arm / chest) and hands together (61 clips).
- Nothing goes through: 129. Something does: 125 (56 by more than 2 cm). Nobody has looked at any of them yet.

Nothing through: block_2h_v1 00/01/02, box_combo_v2 01, box_guard_v1 00/01, cast_overhead_v1 02, cast_push_v1 00/01/02, climb_vault 00/02, dash_v1 00/01/02,
dash_v2 00/01/02, dodge_roll_v1 00, front_kick_v1 00, grab_throw_v1 00/01/02, greatsword_overhead_v1 00/01/02, greatsword_overhead_v2 00/01/02, hit_react_v2 00/02,
idle_v1 00/01/02, idle_v2 00/01/02, jump_long 01/02, jump_up 00/01, kick_combo_v1 01, knee_v1 00/01/02, leap_v1 00/02, leap_v2 01/02, low_kick_v1 01,
ma_backfist 01/02, ma_headbutt 00/02, ma_shoulder_throw 00/01/02, mace_swing_v1 00, parry_v1 01, parry_v2 00/01/02, roar_v1 00/01/02, roll_side 00/01,
roundhouse_v1 02, run_v1 01, run_v2 00/01/02, shield_bash_v1 00/01/02, shield_block_v1 00/02, sidestep_v1 02, slide_v1 01/02, slide_v2 00/01/02, spear_thrust_v1 00,
staff_spin_v1 01, sword_combo_v1 01, sword_slash_v1 01/02, sword_slash_v2 02, sword_thrust_v1 02, uppercut_v1 00, victory_v1 01, w_axe_sweep 01, w_flail 02,
w_hammer_spin 00/01/02, w_shield_charge 00/01/02, w_sword_spin 00/01/02, w_sword_uppercut 00, walk_v1 00/01/02, walk_v2 01/02, wz_cast_beam 02, wz_cast_point 01,
wz_cast_shield 01/02, wz_cast_summon 00/01/02, wz_gesture 00/01/02, wz_hit 02, wz_idle 01, wz_knockdown 00/01, wz_run 02, wz_walk 00/01/02, wz_wand_flick 00/02

More than 2 cm: axe_chop_v1 02, barb_death_back 01/02, climb_vault 01, dagger_stab_v1 02, death_v1 00/02, dodge_roll_v1 02, dual_slash_v1 02, flying_knee_v1 00/01,
front_kick_v1 01, greatsword_sweep_v1 01/02, ground_pound_v1 00, hit_react_v1 02, hit_react_v2 01, hook_v1 02, jump_attack 01, jump_long 00, knockdown_v1 00/02,
leap_v1 01, low_kick_v1 00, ma_axe_kick 00, run_v1 00/02, slide_v1 00, slip_counter_v1 00, spear_sweep_v1 00/01, spear_thrust_v1 02, staff_spin_v1 00/02,
sword_slash_v2 00/01, uppercut_v1 01, victory_v1 02, w_flail 00, w_spear_throw 00/01/02, w_sword_uppercut 01, w_twin_daggers 00/01/02, wz_cast_point 00/02,
wz_cast_shield 00, wz_cast_throw 00/02, wz_hit 00, wz_idle 02, wz_knockdown 02, wz_run 01, wz_wand_flick 01

