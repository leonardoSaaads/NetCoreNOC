"""What the appliance learns and decides with: the scorer, its models, the decider and autonomy,
promotion, and the league.

Its route modules are imported here, so `app.py` registers each as `<package>.<module>`, and
the line that registers a route module also says which domain it belongs to.
"""

from netcorenoc.api.learning import (
    decider,
    models,
    promotion,
    scorer,
)

__all__ = [
    "decider",
    "models",
    "promotion",
    "scorer",
]
