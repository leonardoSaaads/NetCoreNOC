"""A case named in a request body is checked against the caller's scope, like one in the path.

ADR #531. The lab found `POST /api/noc/agents/{id}/invoke` answering 200 to a person limited to
Vivo who named a **Claro** case in its body: every route with ``{sid}`` in its path resolved it
through a scope check, and the one route that took the case from its body did not. The check is
written in each route module (15 of them), so a guard has to be structural: every route whose body
model carries a situation id must call one of the scope checks, or be listed below with the reason
it does not need to.
"""

from __future__ import annotations

import inspect
from typing import Any

from fastapi import FastAPI
from fastapi.routing import APIRoute
from pydantic import BaseModel

from netcorenoc.store import Store

import authutil

# The body fields that name a case (situation).
CASE_FIELDS = frozenset({"situation_id", "from_situation_id", "to_situation_id"})

# What a route calls to check a case against the caller's scope.
SCOPE_CHECKS = ("situation_in_scope", "in_scope(", "visible_case(", "case_facts(")

# Routes that take a case from their body and need no person's scope, with the reason.
EXEMPT = {
    # An agent's own act on a device: the lease it holds was granted for that device, and its
    # token's reach is decided by the customers it serves (ADR #515); a person cannot call it.
    "/api/noc/exec": "agent-only, bounded by its lease",
}


def _case_fields(model: Any) -> frozenset[str]:
    if inspect.isclass(model) and issubclass(model, BaseModel):
        return CASE_FIELDS & set(model.model_fields)
    return frozenset()


async def test_every_route_taking_a_case_from_its_body_checks_the_callers_scope(
    store: Store,
) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    assert isinstance(app, FastAPI)
    checked: list[str] = []
    unchecked: list[str] = []
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        models = [param.field_info.annotation for param in route.dependant.body_params]
        if not any(_case_fields(model) for model in models):
            continue
        source = inspect.getsource(route.endpoint)
        if route.path in EXEMPT:
            continue
        (checked if any(c in source for c in SCOPE_CHECKS) else unchecked).append(route.path)
    seen = checked + unchecked
    assert "/api/noc/agents/{agent_id}/invoke" in seen, "the route the lab found is not seen"
    assert unchecked == [], f"a case named in the body is not checked against scope: {unchecked}"
