"""The body types."""
from .demon import DEMON
from .gargoyle import GARGOYLE
from .human import HUMAN

TYPES = {t.name: t for t in (HUMAN, DEMON, GARGOYLE)}
