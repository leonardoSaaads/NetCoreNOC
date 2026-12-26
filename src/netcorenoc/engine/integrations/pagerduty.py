"""PagerDuty: an incident for a case that needs somebody (ADR #580).

The Events API v2. A case is one incident, whatever happens to it: a notice triggers it,
somebody taking the case acknowledges it, and the case's end resolves it, each under the same
``dedup_key``. PagerDuty then decides whom to call and when to call the next person, which is
its own work and not this appliance's.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any

from netcorenoc.crosscutting.net import outbound
from netcorenoc.engine.integrations.model import (
    TEST,
    Connection,
    Field,
    IntegrationError,
    Kind,
    Notice,
    SendError,
    Sent,
)

__all__ = ["HOSTS", "KIND"]

HOSTS = {"us": "https://events.pagerduty.com", "eu": "https://events.eu.pagerduty.com"}
_REGIONS = (("us", "United States"), ("eu", "Europe"))
_KEY = re.compile(r"[A-Za-z0-9]{32}")
_SEVERITY = {"critical": "critical", "major": "error", "minor": "warning"}


def _event(connection: Connection, action: str, key: str, more: dict[str, Any]) -> None:
    body = {
        "routing_key": connection.secrets["key"],
        "event_action": action,
        "dedup_key": key,
        **more,
    }
    try:
        answer = outbound.request(
            "POST",
            f"{HOSTS[connection.config['region']]}/v2/enqueue",
            body=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
    except outbound.OutboundError as exc:
        raise SendError(str(exc)) from exc
    if answer.ok:
        return
    if answer.status == 429:
        raise SendError("PagerDuty asked to wait", after=answer.retry_after)
    said = answer.json() or {}
    errors = said.get("errors")
    why = "; ".join(map(str, errors)) if isinstance(errors, list) else str(said.get("message", ""))
    if answer.status == 400 and "routing" not in why.lower():
        raise SendError(f"PagerDuty refused the event: {why[:200] or 'HTTP 400'}", again=False)
    if answer.status in (400, 401, 403):
        raise SendError("PagerDuty does not know this key in that region: copy it again")
    raise SendError(f"PagerDuty answered HTTP {answer.status}")


def _trigger(notice: Notice, source: str) -> dict[str, Any]:
    details = {
        "what": notice.line,
        "status": notice.status,
        "customer": notice.customer,
        "owner": notice.owner,
    }
    more: dict[str, Any] = {
        "client": "NetCoreNOC",
        "payload": {
            "summary": f"{notice.subject} — {notice.line}"[:1024],
            "source": source,
            "severity": _SEVERITY.get(notice.priority, "warning"),
            "custom_details": {k: v for k, v in details.items() if v},
        },
    }
    if notice.url:
        more["client_url"] = notice.url
        more["links"] = [{"href": notice.url, "text": "Open the case"}]
    return more


def send(connection: Connection, notice: Notice) -> Sent:
    key = notice.thread or f"netcorenoc-{connection.ref}-{notice.case_id}"
    source = notice.customer or "NetCoreNOC"
    if notice.event == TEST:
        # An incident nobody has to answer: opened at the lowest severity and resolved at once.
        key = f"netcorenoc-{connection.ref}-test"
        payload = {"summary": notice.line, "source": "NetCoreNOC", "severity": "info"}
        _event(connection, "trigger", key, {"client": "NetCoreNOC", "payload": payload})
        _event(connection, "resolve", key, {})
        return Sent(place=dict(_REGIONS)[connection.config["region"]])
    if notice.over:
        _event(connection, "resolve", key, {})
        return Sent(key)
    if notice.loud:
        _event(connection, "trigger", key, _trigger(notice, source))
    elif notice.thread is None:
        return Sent()
    if notice.held:
        _event(connection, "acknowledge", key, {})
    return Sent(key)


def _clean(config: Mapping[str, str], secrets: Mapping[str, str]) -> None:
    if "key" in secrets and not _KEY.fullmatch(secrets["key"]):
        raise IntegrationError("an integration key is 32 letters and digits")


KIND = Kind(
    id="pagerduty",
    label="PagerDuty",
    about="Calls whoever is on duty, until someone answers.",
    fields=(
        Field(
            "key",
            "Integration key",
            secret=True,
            help="In PagerDuty: your service, Integrations, Add, Events API v2.",
            max_len=32,
        ),
        Field("region", "Region", choices=_REGIONS),
    ),
    send=send,
    events=("opened", "late", "people"),
    min_priority="critical",
    pace_s=0.5,
    follows=True,
    clean=_clean,
)
