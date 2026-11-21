"""Limb wounds for the mesh player. Pure rules: no pygame, no numpy."""

LIMBS = ("arm_r", "arm_l", "leg_r", "leg_l")
# in Code/wounds.py, keyed by limb; order = root to tip.
# _r = +x is a guess. regions.json says +X is his left, so these labels may be swapped.
LIMB_CHAINS = {
    "arm_r": (7, 8, 9, 10, 11, 12),    # upper arm, forearm, hand, fingers
    "arm_l": (14, 15, 16, 17, 18, 19),
    "leg_r": (20, 21, 22, 23),          # thigh, shin, foot, toe
    "leg_l": (24, 25, 26, 27),
}
WEAPON_ARM = "arm_r"

LIMB_HP = 40.0              # limb damage taken before it breaks (player max health is 300)
BLEED_HP_PER_S = {"arm_r": 1.0, "arm_l": 1.0, "leg_r": 2.0, "leg_l": 2.0}
BLEED_MS = 20000            # a break bleeds this long, then stops by itself
SPEED_ONE_LEG = 0.6
SPEED_TWO_LEGS = 0.35

_LEGS = ("leg_r", "leg_l")
_BONE_LIMB = {bone: limb for limb, chain in LIMB_CHAINS.items() for bone in chain}


def limb_of_bone(bone):
    """The limb that owns `bone`, or None for torso, head, shoulders, and the identity slot."""
    return _BONE_LIMB.get(int(bone))


class WoundState:
    def __init__(self):
        self.limb_hp = {limb: LIMB_HP for limb in LIMBS}
        self.broken = set()
        self.bleeds = {}          # limb -> end_ms

    def hit(self, limb, amount, now_ms) -> bool:
        """Subtract limb hp. At <= 0 the limb breaks and starts bleeding. True only on that hit.
        A limb that is already broken is left alone."""
        if limb in self.broken:
            return False
        self.limb_hp[limb] -= amount
        if self.limb_hp[limb] > 0.0:
            return False
        self.limb_hp[limb] = 0.0
        self.broken.add(limb)
        self.bleeds[limb] = now_ms + BLEED_MS
        return True

    def is_broken(self, limb) -> bool:
        return limb in self.broken

    def speed_factor(self) -> float:
        """1.0, SPEED_ONE_LEG, or SPEED_TWO_LEGS from how many legs are broken. Arms do not count."""
        n = sum(1 for limb in _LEGS if limb in self.broken)
        if n >= 2:
            return SPEED_TWO_LEGS
        if n == 1:
            return SPEED_ONE_LEG
        return 1.0

    def can_swing(self) -> bool:
        """False only when the weapon arm is broken."""
        return WEAPON_ARM not in self.broken

    def bleed(self, now_ms, last_ms) -> float:
        """Hp lost between last_ms and now_ms, summed over bleeding limbs.

        Counts only the overlap of [last_ms, now_ms] with each [break_ms, end_ms], so a long frame
        cannot bleed past the end. Drops bleeds whose end has passed."""
        if now_ms <= last_ms:
            return 0.0
        total = 0.0
        finished = []
        for limb, end_ms in self.bleeds.items():
            break_ms = end_ms - BLEED_MS
            lo = last_ms if last_ms > break_ms else break_ms
            hi = now_ms if now_ms < end_ms else end_ms
            if hi > lo:
                total += BLEED_HP_PER_S[limb] * (hi - lo) / 1000.0
            if now_ms >= end_ms:
                finished.append(limb)
        for limb in finished:
            del self.bleeds[limb]
        return total

    def heal_all(self):
        """Every limb back to its starting hp, none broken, none bleeding."""
        self.__init__()
