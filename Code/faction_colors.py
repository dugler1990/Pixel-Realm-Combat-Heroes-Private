"""One color per faction or team id.

The camera's debug outlines and the minimap's building dots both call
`faction_outline_color`, so a faction is not given a second palette.
"""

import hashlib

KNOWN_FACTION_OUTLINE_COLORS = {
    "player": (72, 220, 120),
    "enemy": (255, 72, 72),
    "friendly": (90, 170, 255),
    "neutral": (220, 200, 90),
}


def faction_outline_color(team_id):
    if team_id is None:
        return (160, 160, 160)
    sid = str(team_id)
    known = KNOWN_FACTION_OUTLINE_COLORS.get(sid)
    if known is not None:
        return known
    digest = hashlib.md5(sid.encode("utf-8")).digest()
    red, green, blue = digest[0], digest[1], digest[2]
    return (max(72, red), max(72, green), max(72, blue))
