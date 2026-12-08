"""Level number <-> layout folder: the one table the client, the server and the tools read.

Paths are relative to Code/ (the game and the server both run from there). Adding a level
is one `level_N_layout_path` line and one `LAYOUT_TO_LEVEL` entry, which
tools/painted_map_pipeline/world_levels/register_level.py writes.
"""

level_6_layout_path = '../levels/tmx'
level_7_layout_path = '../levels/Map7'
level_8_layout_path = '../levels/Map8'
level_9_layout_path = '../levels/Frostreach/ice_wall_gate'
level_10_layout_path = '../levels/Frostreach/expanse'
level_11_layout_path = '../levels/Frostreach/sunspine_dunes_01'
level_12_layout_path = '../levels/Frostreach/sunspine_7x6_play'
level_13_layout_path = '../levels/Frostreach/bitter_floe_7x6_play'
level_14_layout_path = '../levels/Frostreach/frostreach_07_02_leo'
level_15_layout_path = '../levels/Frostreach/frostreach_07_02_refined'
level_16_layout_path = '../levels/Frostreach/frostreach_07_01_pass1'
level_17_layout_path = '../levels/Frostreach/frostreach_07_03_pass1'
level_18_layout_path = '../levels/Frostreach/sunspine_7x6_refined'

LAYOUT_TO_LEVEL = {
    level_6_layout_path: 6,
    level_7_layout_path: 7,
    level_8_layout_path: 8,
    level_9_layout_path: 9,
    level_10_layout_path: 10,
    level_11_layout_path: 11,
    level_12_layout_path: 12,
    level_13_layout_path: 13,
    level_14_layout_path: 14,
    level_15_layout_path: 15,
    level_16_layout_path: 16,
    level_17_layout_path: 17,
    level_18_layout_path: 18,
}

# Inverted so a level number resolves to its folder in one lookup.
LEVEL_TO_LAYOUT = {number: path for path, number in LAYOUT_TO_LEVEL.items()}

# Where an unknown level number goes.
DEFAULT_LAYOUT = level_10_layout_path

# The co-op level the multiplayer client and server load.
MP_LEVEL_NUMBER = 6

# Maps a multiplayer match may use: level number -> name shown on the Create screen.
# The launcher, the deploy script and the lobby's map list all read this one table.
MP_MAPS = {6: "Level 6"}

# Level number -> name shown on the level screen (LevelSelection). A new level gets its name here.
LEVEL_NAMES = {
    8: "Level 8",
    7: "Level 7",
    9: "Frostreach Gate",
    10: "Frostreach Expanse",
    11: "Sunspine Dunes",
    6: "Level 6",
    12: "Sunspine",

    13: "Bitter Floe",

    14: "Frostreach 07/02 Leonardo",

    15: "Frostreach 07/02 Refined",

    16: "Frostreach 07/01",

    17: "Frostreach 07/03",

    18: "Sunspine Refined",
}
