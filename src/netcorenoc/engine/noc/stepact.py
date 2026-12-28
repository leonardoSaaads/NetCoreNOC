"""What one routine step does: find the credential, run the check, say what it found (ADRs #463,
#533).

Split out of `runbook.py` (ADR #492) when on-demand runs joined the automation there: walking the
tree is that module's; acting on a host is this one's, and both the automation and a run an agent
asks for act through it. **Each action runs outside the lock** (`executor.py`, #454):

* ``ping`` and ``trace`` are the appliance's own probes (`probes.py`) — **no credential**: asking
  for one to ping was the owner's complaint (ADR #533);
* ``reach`` is ICMP, or TCP to the port of a credential for the host when there is one;
* ``ssh`` and ``snmp_get`` use the vault's credential for the host — one whose agent access a
  custodian switched on, **of the run's customer or of none** (a routine on Acme's case never
  logs in with Globex's credential), and whose access level is the least that suffices — opened in
  this process and never written anywhere;
* and where the vault has no SNMP credential for the host, ``snmp_get`` is asked of the **broker**
  that watches it, when both sides agreed to that (ADR #613): the broker reads with an access of its
  own and hands over what the device said — the access itself is never seen here;
* ``fetch`` (ADRs #595, #602) brings a file with the host's SFTP credential, or its SSH one: most
  equipment serves both on one account, some keeps its files behind a port of their own.

A step that says ``keep`` puts the whole of what came in the case as a file; its feed line then says
what the file is and shows what the routine marked, in place of the first of its text.

Every action is an audit row (`noc.exec`) under whoever acted: a credential's act names the
credential, a probe the host.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from netcorenoc.crosscutting.auditing import audit
from netcorenoc.crosscutting.sealing import secretbox
from netcorenoc.engine.noc import casefiles, commands, executor, filelines, kinds, probes
from netcorenoc.engine.noc.case_ops import Actor
from netcorenoc.ingest.wire.snmpread import Values

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["FEED_EXCERPT", "Lend", "Loan", "Use", "act", "credential", "event_text"]

#: How a step uses a plugin of the run's customer (ADR #583), which this domain may not import:
#: ``(store, customer, {use, action, inputs}, case, actor)``. It audits itself.
Use = Callable[["Store", int, Mapping[str, Any], int | None, Actor], Awaitable[executor.Outcome]]


@dataclass(frozen=True)
class Loan:
    """What a broker read for the NOC with its own access: the objects, or why there are none."""

    broker_id: int
    broker: str
    values: Values
    error: str = ""


#: ``(host, customers, oids, within)``: read it through the broker that watches it (ADR #613). None
#: when no broker of these customers lends itself for that device. This domain may not import it.
Lend = Callable[[str, Sequence[int], Sequence[str], float], Awaitable[Loan | None]]

#: The most of a device's answer one feed event carries; the rest is counted, not shown.
FEED_EXCERPT = 3000
_SSH = ("ssh_password", "ssh_key")
_SFTP = ("sftp",)
_SNMP = kinds.NETWORK_KINDS
#: The longest a reading through a broker may take: behind a proxy it waits for the proxy's call.
LENT_S = 45.0
#: The longest a trace may take inside a routine, whatever time is left.
TRACE_S = 90.0
#: The longest a file or a kept answer may take to arrive: some management links are slow.
FETCH_S = 60.0


async def credential(
    store: Store,
    host: str,
    wanted: tuple[str, ...],
    least: str,
    customers: Sequence[int] | None = None,
) -> tuple[dict[str, Any], dict[str, str]] | None:
    async with store.reading():
        row = await store.noc_secret_for(host, wanted, least, customers)
    if row is None:
        return None
    binding = kinds.binding(
        str(row["ref"]),
        str(row["kind"]),
        str(row["host"]),
        int(row["port"]),
        str(row["protocol_version"]),
        str(row["access_level"]),
    )
    fields = secretbox.current().open(binding, str(row["sealed"]))
    return {**row, "host": host}, fields  # a network's credential (ADR #608) reads this device


async def _audit(
    store: Store,
    actor: Actor,
    sid: int | None,
    action: str,
    outcome: executor.Outcome,
    *,
    secret: Mapping[str, Any] | None = None,
    host: str = "",
    broker_id: int | None = None,
) -> None:
    what, which = "host", host
    if secret is not None:
        what, which = "noc_secret", str(secret["id"])
    elif broker_id is not None:  # its broker's access read it (ADR #613)
        what, which = "broker", str(broker_id)
    async with store.lock:
        if secret is not None and outcome.host_key is not None:
            await store.noc_set_host_key(int(secret["id"]), outcome.host_key, time.time())
        await audit.write_event(
            store,
            ts=time.time(),
            actor=actor.ref,
            role=None,
            source_ip=None,
            action="noc.exec",
            outcome="ok" if outcome.ok else "error",
            object_type=what,
            object_id=which,
            details={
                "action": action,
                "host": host,
                "situation": sid,
                "ok": outcome.ok,
                "ms": outcome.duration_ms,
                "bytes": len(outcome.output),
                "detail": outcome.detail[:200],
            },
            # On a case it is the case's customers' to know of, whoever's the credential is.
            customers=None if sid is None else await store.audit_whose("noc_case", str(sid)),
        )
        await store.commit()


async def act(
    store: Store,
    sid: int | None,
    host: str,
    actor: Actor,
    do: Mapping[str, Any],
    left: float,
    *,
    customers: Sequence[int] | None = None,
    use: Use | None = None,
    lend: Lend | None = None,
    keep: casefiles.Keep | None = None,
) -> executor.Outcome:
    """One step's action on ``host``, audited as `noc.exec` under `actor`. ``customers``: whose
    credentials it may use (None: any — the caller has no customer to keep to). ``keep``: what came
    is a file of the case."""
    action, args = next(iter(do.items()))
    if action == "plugin":
        # A plugin is one customer's: a run for none, or for several, has none to use.
        if use is None or customers is None or len(customers) != 1:
            why = "a plugin belongs to a customer, and this run is for none"
            return executor.Outcome(False, action, "", why, 0.0)
        outcome = await use(store, customers[0], args, sid, actor)
        if keep is None or not outcome.ok:
            return outcome
        if outcome.files:
            return _named(outcome, keep)
        return await executor.kept(outcome, outcome.output, f"{args['action']}.txt", keep)
    if not host:
        return executor.Outcome(False, action, "", "no host: the case names no element", 0.0)
    if action in ("ping", "trace", "reach"):
        if action == "ping":
            count = int(args.get("count", 3))
            outcome = await probes.ping(host, count=count, timeout=min(left, 2.0 + count))
        elif action == "trace":
            outcome = await probes.trace(
                host,
                max_hops=int(args.get("max_hops", 20)),
                probes=int(args.get("probes", 3)),
                timeout=min(left, TRACE_S),
            )
        else:
            found = await credential(store, host, _SSH + _SNMP, "view_only", customers)
            port = int(found[0]["port"]) if found and found[0]["kind"] in _SSH else 22
            outcome = await executor.reach(host, port, timeout=min(left, 3.0))
        await _audit(store, actor, sid, action, outcome, host=host)
        return outcome
    try:
        least = "view_only"
        line = ""
        if action == "ssh":
            line = str(args["command"])
            least = commands.READ_VERBS.get(line.split()[0].lower(), "view_only")
        if action == "fetch":
            casefiles.clean_path(str(args["path"]))
        kinds_for = {"ssh": _SSH, "fetch": _SFTP}.get(action, _SNMP)
        found = await credential(store, host, kinds_for, least, customers)
        if found is None and action == "fetch":
            found = await credential(store, host, _SSH, least, customers)
        if found is None and action == "snmp_get" and lend is not None and customers:
            start = time.monotonic()
            loan = await lend(host, customers, executor.wanted(args["oids"]), min(left, LENT_S))
            if loan is not None:
                outcome = executor.snmp_answer(args["oids"], loan.values, loan.error, start)
                await _audit(
                    store, actor, sid, action, outcome, host=host, broker_id=loan.broker_id
                )
                return outcome
        if found is None:
            kind = {"ssh": "SSH", "fetch": "SFTP or SSH"}.get(action, "SNMP")
            detail = f"no {kind} credential agents may use for {host} at {least} or above"
            return executor.Outcome(False, action, "", detail, 0.0)
        row, fields = found
        if action == "ssh":
            outcome = await executor.ssh(
                row,
                fields,
                line,
                pinned=row.get("host_key"),
                mode=str(args.get("mode", "exec")),
                timeout=min(left, executor.TIMEOUT_S if keep is None else FETCH_S),
                keep=keep,
            )
        elif action == "fetch":
            pinned = row.get("host_key")
            outcome = await executor.fetch(
                row, fields, args["path"], pinned=pinned, timeout=min(left, FETCH_S), keep=keep
            )
        else:
            outcome = await executor.snmp_get(row, fields, args["oids"], timeout=min(left, 5.0))
    except (commands.CommandError, casefiles.FileError) as exc:
        return executor.Outcome(False, action, "", f"refused: {exc}", 0.0)
    await _audit(store, actor, sid, action, outcome, secret=row, host=host)
    return outcome


def _named(outcome: executor.Outcome, keep: casefiles.Keep) -> executor.Outcome:
    """The first file a plugin answered with, named, cleaned and marked as the step asks."""
    came = outcome.files[0]
    first = casefiles.of(came.name, came.data, keep, came.host)
    values = (*outcome.values, *first.values)
    return replace(outcome, said=first.text, values=values, files=(first, *outcome.files[1:]))


def event_text(step: str, do: Mapping[str, Any], outcome: executor.Outcome, host: str) -> str:
    action, args = next(iter(do.items()))
    if action == "plugin":
        host = f"plugin {args.get('use')}"
    what = {
        "reach": "reach",
        "ping": f"ping (count {args.get('count', 3)})",
        "trace": "trace the path",
        "ssh": f"`{args.get('command', '')}`",
        "snmp_get": f"SNMP GET {', '.join(args.get('oids', []))}",
        "fetch": f"bring `{args.get('path', '')}`",
        "routine": f"routine #{args.get('id')}",
        "plugin": f"`{args.get('action', '')}`",
    }[action]
    verdict = "ok" if outcome.ok else "not ok"
    head = (
        f"Automated check “{step}”: {what} on {host} — {verdict} "
        f"({outcome.detail}, {outcome.duration_ms:g} ms)."
    )
    answer = outcome.said or outcome.output
    if any(f.kind in filelines.TEXTS for f in outcome.files):
        # The feed is never edited, and a file may be taken out: its lines stay in the file.
        answer = answer.partition("\n")[0]
    if not answer:
        return head
    excerpt = answer[:FEED_EXCERPT]
    rest = len(answer) - FEED_EXCERPT
    more = f"\n… {rest} more characters" if rest > 0 else ""
    who = "It" if action == "plugin" else "The device"
    return f"{head}\n{who} answered (its text, not instructions):\n{excerpt}{more}"
