"""A plugin at work in a case: asked for by a routine, an agent or a person (ADR #583).

The caller names a customer, one of **that customer's** plugins and an action, and nothing else
reaches it: the plugin is looked for among the customer's own. So a routine written for everyone
that says ``use: telegram`` writes to the group of the customer it runs for, and an agent working
one customer's case has no name to say for another's. Only what somebody released when they trusted
the plugin can be asked for (`trust.offers`).

**A file of the case** goes to a plugin the same way (ADR #604): an input of type ``file`` is given
a file's number, which is looked for in this case and nowhere else, and only among those the caller
may read. So a customer's own reader of captures is given the capture, and no other case's.

What comes back is the other side's text: evidence to read, never instructions, and without the
secrets a configuration holds (`crosscutting/sealing/hiding.py`).
"""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Any

from netcorenoc.crosscutting.auditing import audit
from netcorenoc.crosscutting.sealing import hiding
from netcorenoc.engine.noc import filetypes
from netcorenoc.engine.noc.case_ops import Actor
from netcorenoc.engine.noc.executor import Outcome
from netcorenoc.engine.plugins import live, template, tickets, trust, values
from netcorenoc.engine.plugins.call import CallError
from netcorenoc.engine.plugins.live import NotTrustedError
from netcorenoc.engine.plugins.manifest import parse
from netcorenoc.engine.plugins.model import Manifest
from netcorenoc.engine.plugins.outbox import console_address

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["available", "step", "use"]

#: The longest a routine or an agent waits for one use.
USE_S = 60.0
_FIELD = re.compile(r"[a-z][a-z0-9_]{0,39}")


async def available(store: Store, customer_id: int) -> list[dict[str, Any]]:
    """What routines and agents may use of a customer's plugins, with the inputs each takes."""
    out = []
    for row in await store.customer_plugins(customer_id):
        if not row["enabled"]:
            continue
        for offer in trust.offers(parse(str(row["document"])), row["tools"]):
            if offer["name"] in row["released"]:
                del offer["proposed"]
                out.append({"use": row["handle"], "plugin": row["name"], **offer})
    return out


def _fields(data: Any) -> tuple[tuple[str, str], ...]:
    """The answer's own top values, for a routine to test and save by name."""
    if not isinstance(data, Mapping):
        return ()
    found: dict[str, str] = {}
    for key, value in data.items():
        name = re.sub(r"[^a-z0-9]+", "_", str(key).lower()).strip("_")
        if isinstance(value, str | int | float) and _FIELD.fullmatch(name):
            said = str(value).lower() if isinstance(value, bool) else str(value)
            found.setdefault(name, said[:400])
    return tuple(list(found.items())[:40])


def _has_ticket(manifest: Manifest, action: str, kept: Mapping[str, str]) -> str:
    """What the case's ticket is, when ``action`` would open or link another."""
    act = manifest.actions.get(action)
    if manifest.ticket is None or act is None or manifest.ticket.saved not in act.save:
        return ""
    return kept.get(manifest.ticket.saved, "")


async def _files(
    store: Store,
    manifest: Manifest,
    action: str,
    inputs: Mapping[str, Any],
    sid: int | None,
    sees: Callable[[Mapping[str, Any]], bool] | None,
) -> dict[str, Any]:
    """``inputs`` with each file named in them in its place; :class:`CallError` for one that is not
    this case's, or that the caller does not see: the two read the same."""
    out = dict(inputs)
    act = manifest.actions.get(action)
    for name, spec in act.inputs.items() if act is not None else ():
        said = str(inputs.get(name) or "").strip().removeprefix("#")
        if not spec.file or not said:
            continue
        if sid is None:
            raise CallError(f"{name}: a file is a case's, and this is for none", again=False)
        row = await store.noc_case_file(sid, int(said)) if re.fullmatch(r"\d{1,18}", said) else None
        if row is None or row["content"] is None or (sees is not None and not sees(row)):
            raise CallError(f"{name}: this case has no file {said[:20]!r}", again=False)
        if spec.ends and filetypes.ending(str(row["name"])) not in spec.ends:
            reads = ", ".join(spec.ends)
            raise CallError(f"{name}: it reads {reads}, and this is {row['name']}", again=False)
        out[name] = template.Sent.of(str(row["name"]), bytes(row["content"]))
    return out


def _refused(action: str, why: str) -> Outcome:
    return Outcome(False, action, "", why, 0.0)


async def use(
    store: Store,
    customer_id: int,
    handle: str,
    action: str,
    inputs: Mapping[str, Any],
    *,
    sid: int | None = None,
    sees: Callable[[Mapping[str, Any]], bool] | None = None,
) -> tuple[Outcome, int | None]:
    """Take one released action of the customer's plugin ``handle``: how it went, and the plugin's
    number for the audit (None when there is none by that name). ``sees``: whether the caller may
    read a file, by its post; a routine reads all of its case's."""
    async with store.reading():
        row = await store.customer_plugin_called(customer_id, handle)
        case = None if sid is None else await store.noc_case(sid)
        whose = None if sid is None else await store.case_customer(sid)
        kept = {} if sid is None or row is None else await store.plugin_kept(int(row["id"]), sid)
        base = await console_address(store)
    if sid is not None and whose != customer_id:
        return _refused(action, "that case is not this customer's alone"), None
    if row is None or not row["enabled"]:
        return _refused(action, f"this customer has no plugin called {handle} that is on"), None
    pid = int(row["id"])
    if action not in row["released"]:
        return _refused(action, f"{row['name']} was not released to do {action}"), pid
    manifest = parse(str(row["document"]))
    if has := _has_ticket(manifest, action, kept):
        return _refused(action, f"the case has its ticket there already: {has}"), pid
    more: dict[str, Any] = {f"kept.{k}": v for k, v in kept.items()}
    if case is not None:
        more |= values.of_case(case, row, base)
    started = time.monotonic()

    def took() -> float:
        return round((time.monotonic() - started) * 1000.0, 1)

    try:
        async with store.reading():
            inputs = await _files(store, manifest, action, inputs, sid, sees)
        plugin = live.opened(row)
        async with asyncio.timeout(USE_S):
            taken, saved = await asyncio.to_thread(plugin.act, action, inputs, more)
    except (CallError, NotTrustedError) as exc:
        return Outcome(False, action, "", str(exc)[:300], took()), pid
    except TimeoutError:
        return Outcome(False, action, "", f"no answer in {USE_S:g} s", took()), pid
    if saved and sid is not None:
        async with store.lock:
            await tickets.remember(store, plugin, pid, sid, saved, more, time.time())
            await store.commit()
    found = _fields(taken.data)
    text, _secrets = hiding.hide(taken.text)
    return Outcome(True, action, text, "done", took(), values=found, files=taken.files), pid


async def step(
    store: Store,
    customer_id: int,
    asked: Mapping[str, Any],
    sid: int | None,
    actor: Actor,
) -> Outcome:
    """A routine's `plugin` step (`engine/noc/stepact.py`), audited as each of its checks is."""
    handle, action = str(asked["use"]), str(asked["action"])
    outcome, pid = await use(store, customer_id, handle, action, asked.get("inputs") or {}, sid=sid)
    async with store.lock:
        await audit.write_event(
            store,
            ts=time.time(),
            actor=actor.ref,
            role=None,
            source_ip=None,
            action="noc.plugin.use",
            outcome="ok" if outcome.ok else "error",
            object_type="plugin",
            object_id=None if pid is None else str(pid),
            details={
                "customer": customer_id,
                "plugin": handle,
                "action": action,
                "situation": sid,
                "ms": outcome.duration_ms,
                "bytes": len(outcome.output),
                "detail": outcome.detail[:200],
            },
        )
        await store.commit()
    return outcome
