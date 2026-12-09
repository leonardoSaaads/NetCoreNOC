"""A scope policy installed straight into the store, for the tests that read through one.

Shared by `tests/api/core/test_declaration.py` and `tests/api/network/test_elements.py`; it lived in
the first until S4 put the two in different folders, and a test module is not a helper library.
"""

from __future__ import annotations

import json
from typing import Any

from netcorenoc.store import Store

#: The policy every scoped test narrows to: viewers and editors see 10.0.0.0/8 and nothing else.
NARROW = {"version": 1, "roles": {"viewer": ["10.0.0.0/8"], "editor": ["10.0.0.0/8"]}}

#: The instant the policy is recorded at; the suite's clock never reaches it.
AT = 1_700_000_000.0


async def activate_scope(store: Store, document: dict[str, Any] | None) -> None:
    """Install (or clear) a scope policy directly, bypassing the API."""
    async with store.lock:
        if document is None:
            await store.clear_active_governance_policy("scope")
        else:
            text = json.dumps(document, sort_keys=True, separators=(",", ":"))
            policy_id = await store.insert_governance_policy("scope", text, "z" * 64, None, AT, "")
            await store.set_active_governance_policy("scope", policy_id, None, AT)
        await store.commit()
