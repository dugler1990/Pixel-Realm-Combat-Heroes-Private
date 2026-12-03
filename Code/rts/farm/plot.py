"""One chinampa rectangle. The clock runs with no worker present."""

SUNK = "sunk"
MUD = "mud"
SOWN = "sown"
STANDING = "standing"
RIPE = "ripe"
SPOILED = "spoiled"

FULL = "full"
THIN = "thin"
FAILED = "failed"


class Plot:
    def __init__(self, config):
        self.config = config
        self.state = SUNK
        self.roll = None
        self._timer = 0.0

    def update(self, dt):
        """Advance one transition at most. `dt` is already clock-scaled."""
        dt = float(dt or 0)
        if dt <= 0 or self.state == SUNK:
            return False
        self._timer -= dt
        if self._timer > 0:
            return False
        return self._expire()

    def _expire(self):
        if self.state == MUD:
            self.state = SUNK
            self.roll = None
            self._timer = 0.0
            return True
        if self.state == SOWN:
            self._begin_standing()
            return True
        if self.state == STANDING:
            if self.roll == FAILED:
                self.state = SPOILED
                self._timer = self.config.spoil_sec
            else:
                self.state = RIPE
                self._timer = self.config.ripe_sec
            return True
        if self.state == RIPE:
            self.state = SPOILED
            self._timer = self.config.spoil_sec
            return True
        if self.state == SPOILED:
            self.state = SUNK
            self.roll = None
            self._timer = 0.0
            return True
        return False

    def _begin_standing(self):
        self.roll = self.config.pick_roll()
        self.state = STANDING
        if self.roll == FAILED:
            self._timer = self.config.failed_standing_sec
        else:
            self._timer = self.config.standing_sec

    def _to_mud(self):
        self.state = MUD
        self.roll = None
        self._timer = self.config.mud_sink_sec

    def dredge(self):
        if self.state != SUNK:
            return False
        self._to_mud()
        return True

    def sow(self):
        if self.state != MUD:
            return False
        self.state = SOWN
        self.roll = None
        self._timer = self.config.sown_sec
        return True

    def cut(self):
        """Harvest a ripe full or thin plot. Returns food, or 0 if it is not a cut."""
        if self.state != RIPE or self.roll not in (FULL, THIN):
            return 0
        amount = self.config.yield_for(self.roll)
        self._to_mud()
        return amount

    def clear(self):
        """Short clear of blight. Cheaper than a cut, and cheaper than a later dredge."""
        if self.state != STANDING or self.roll != FAILED:
            return False
        self._to_mud()
        return True
