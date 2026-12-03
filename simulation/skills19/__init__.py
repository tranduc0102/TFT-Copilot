"""Registry of all 94 experimental S19 champion skill & passive handlers."""
from .tier12 import HANDLERS as TIER12
from .tier3 import HANDLERS as TIER3
from .tier4 import HANDLERS as TIER4
from .tier57 import HANDLERS as TIER57

HANDLERS = {**TIER12, **TIER3, **TIER4, **TIER57}
