"""Shared carry and dropoff delivery for gather and tend."""


class Carry:
    """One load on a worker's back."""

    def __init__(self, category, amount=0, pieces=0):
        self.category = str(category or "")
        self.amount = int(amount or 0)
        self.pieces = int(pieces or 0)

    def add(self, amount):
        self.amount += int(amount)
        self.pieces += 1


def pick_dropoff(registry, worker, dropoff_kind, category):
    if registry is None or worker is None:
        return None
    dropoffs = registry.dropoffs_for_kind(worker.faction_id, dropoff_kind)
    kept = []
    for dropoff in dropoffs:
        accepts = getattr(dropoff, "accepts", None)
        if accepts is not None and not dropoff.accepts(category):
            continue
        kept.append(dropoff)
    if not kept:
        return None
    fx, fy = worker.rect.center

    def _drop_pos(building):
        point = getattr(building, "dropoff_point", None)
        if point is not None:
            return point
        return building.rect.center

    return min(
        kept,
        key=lambda b: (_drop_pos(b)[0] - fx) ** 2 + (_drop_pos(b)[1] - fy) ** 2,
    )


def dropoff_still_there(registry, worker, dropoff, dropoff_kind) -> bool:
    if registry is None or worker is None or dropoff is None:
        return False
    return dropoff in registry.dropoffs_for_kind(worker.faction_id, dropoff_kind)


def deliver(worker, wallet) -> int:
    carry = getattr(worker, "carry", None)
    if carry is None:
        return 0
    amount = int(carry.amount or 0)
    if wallet is None:
        return 0
    if amount and carry.category:
        wallet.add(carry.category, amount)
    worker.carry = None
    return amount
