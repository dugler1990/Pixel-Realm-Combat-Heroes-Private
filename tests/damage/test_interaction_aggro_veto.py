"""InteractionResolver.can_aggro: a veto refuses what the faction policy allows, never the reverse."""
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[2] / "Code"
if str(CODE) not in sys.path:
    sys.path.insert(0, str(CODE))

from Interaction import InteractionResolver


class _Policy:
    def __init__(self, allow):
        self.allow = allow

    def should_aggro(self, source, target, now_ms):
        return self.allow


def test_no_veto_leaves_the_policy_alone():
    assert InteractionResolver(faction_policy=_Policy(True)).can_aggro("a", "b", 0)
    assert not InteractionResolver(faction_policy=_Policy(False)).can_aggro("a", "b", 0)


def test_a_veto_refuses_and_cannot_allow():
    resolver = InteractionResolver(faction_policy=_Policy(True))
    resolver.aggro_vetoes.append(lambda source, target: target == "hidden")
    assert not resolver.can_aggro("a", "hidden", 0)
    assert resolver.can_aggro("a", "seen", 0)
    refusing = InteractionResolver(faction_policy=_Policy(False))
    refusing.aggro_vetoes.append(lambda source, target: False)
    assert not refusing.can_aggro("a", "seen", 0)
