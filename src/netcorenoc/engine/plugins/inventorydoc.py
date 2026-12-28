"""The part of a document that reads the customer's own inventory, checked (ADR #608).

``inventory`` names up to four lists of the other side, each asked for page by page: its
``devices``, the ``links`` between them, the ``circuits`` and where these end (``ends``). ``take``
says where each thing stands in an item, by the names in :data:`TAKES`. Pure.
"""

from __future__ import annotations

from netcorenoc.engine.plugins import actiondoc
from netcorenoc.engine.plugins.actiondoc import READING, Usual
from netcorenoc.engine.plugins.model import INVENTORY, Inventory, Listing
from netcorenoc.engine.plugins.parts import At, Names

__all__ = ["inventory"]


def _listing(name: str, at: At, names: Names, usual: Usual) -> Listing:
    found = at.keys({"request", "items", "next", "take"} | READING, {"request", "items", "take"})
    known = INVENTORY[name]
    take = found["take"].keys(known, [key for key, (needed, _about) in known.items() if needed])
    asked = actiondoc.request(found["request"], names, usual)
    if asked.method != "GET":
        found["request"].fail("a list is read: its method is GET")
    return Listing(
        request=asked,
        items=found["items"].path_in_answer(),
        take={key: path.path_in_answer() for key, path in take.items()},
        next=found["next"].path_in_answer() if "next" in found else (),
        reading=actiondoc.reading(found, usual),
    )


def inventory(at: At, names: Names, usual: Usual) -> Inventory:
    found = at.keys({*INVENTORY, "every"}, {"devices"})
    if "ends" in found and "circuits" not in found:
        found["ends"].fail("where circuits end goes with circuits")
    return Inventory(
        lists={
            name: _listing(name, found[name], names, usual) for name in INVENTORY if name in found
        },
        every=found["every"].seconds(300, 86_400) if "every" in found else 3600.0,
    )
