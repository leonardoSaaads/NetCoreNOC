"""Each broker's syslog, once its broker is known: an alarm, a line to keep, or neither (ADR #606).

Beside `snmp_gate.py`, and for its reason: the line was read before anybody knew whose it is. What
was let in at the socket (`ingest/wire/sysgate.py`) is checked against its broker's own setting
here, then read against the broker's own messages and the shipped ones (`syslogpack.py`). A message
found becomes a :class:`TrapEvent` like any other — the same alarm, the same correlation, the same
case — and a line nobody has a message for is kept for a while beside the element that wrote it.

This also writes the socket's side: the one document that says, for each port and range, what the
ingest process takes (:attr:`SyslogGate.edge`), and what a proxy is told of its broker.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any

from netcorenoc.crosscutting.sealing import hiding
from netcorenoc.ingest.vocabulary import own, syslogpack
from netcorenoc.ingest.wire import sysgate
from netcorenoc.ingest.wire.events import SyslogLine, TrapEvent, Varbind

if TYPE_CHECKING:  # pragma: no cover - type-only, no runtime edge (tests/repo/test_layers.py)
    from netcorenoc.engine.operate.routing import Routing
    from netcorenoc.store import Store

__all__ = ["MAX_MESSAGES", "Settings", "SyslogGate", "compiled", "meta_key", "oids", "read"]

log = logging.getLogger("netcorenoc")

#: An admin's own messages, for one broker.
MAX_MESSAGES = 200
#: The varbind a name in braces is carried in, where a standard object says exactly that.
_OBJECTS = {"port": "1.3.6.1.2.1.31.1.1.1.1", "peer": "1.3.6.1.2.1.15.3.1.7"}


def meta_key(broker_id: int) -> str:
    return f"config.syslog.broker.{broker_id}"


@dataclass(frozen=True)
class Settings:
    """What one broker takes of syslog, and its own messages as the admin wrote them."""

    on: bool = False
    level: int = 5
    per_s: float = 100.0
    messages: tuple[dict[str, Any], ...] = ()

    @classmethod
    def stored(cls, text: str | None) -> Settings:
        """The settings as saved; anything this version cannot read is the default: off."""
        try:
            held = json.loads(text) if text else {}
            return cls(
                on=bool(held.get("on", False)),
                level=int(held.get("level", 5)),
                per_s=float(held.get("per_s", 100.0)),
                messages=tuple(dict(m) for m in held.get("messages") or ()),
            )
        except ValueError, TypeError, AttributeError:
            return cls()

    def having(self, messages: Iterable[dict[str, Any]]) -> Settings:
        return replace(self, messages=tuple(messages))

    def document(self) -> str:
        return json.dumps(
            {
                "on": self.on,
                "level": self.level,
                "per_s": self.per_s,
                "messages": list(self.messages),
            }
        )

    def policy(self, broker_id: int) -> list[Any]:
        return [broker_id, self.on, self.level, self.per_s]


def oids(message_id: int) -> tuple[str, str]:
    """The fault and the recovery an admin's own message raises, by its id."""
    fault = f"{own.SYSLOG}.2.{message_id}"
    return fault, f"{fault}.0"


def compiled(messages: Iterable[Mapping[str, Any]]) -> tuple[syslogpack.Message, ...]:
    """An admin's messages, ready to read lines with; one that no longer compiles is left out."""
    out = []
    for row in messages:
        fault, clear = oids(int(row["id"]))
        try:
            out.append(syslogpack.build(fault, clear, row))
        except syslogpack.TemplateError as exc:
            log.warning("syslog: message %s is not used: %s", row.get("name"), exc)
    return tuple(out)


def read(
    messages: Iterable[syslogpack.Message], text: str
) -> tuple[syslogpack.Message, str, dict[str, str]] | None:
    """The first message ``text`` is, whether it raises or clears, and what it names."""
    line = syslogpack.plain(text)
    low = line.lower()
    if len(low) != len(line):  # a letter whose lower case is longer: positions would not match
        line = low
    for message in messages:
        found = message.read(line, low)
        if found is not None:
            return message, found[0], found[1]
    return None


def event(line: SyslogLine, message: syslogpack.Message, kind: str, named: dict[str, str]) -> Any:
    """The trap this line stands for, or None for a clear of something that has none."""
    raised = kind == "raise"
    oid = message.oid if raised else message.clear_oid
    if oid is None:
        return None
    varbinds = [
        Varbind(oid=_OBJECTS.get(name, own.SUBJECT), kind="OctetString", value=value)
        for name, value in sorted(named.items())
    ]
    severity = message.severity if raised else "cleared"
    varbinds += [
        Varbind(oid=own.SEVERITY, kind="OctetString", value=severity),
        Varbind(oid=own.MESSAGE, kind="OctetString", value=line.text),
    ]
    return TrapEvent(
        device=line.device,
        trap_oid=oid,
        instance=" ".join(named[name] for name in sorted(named)),
        ts=line.ts,
        varbinds=varbinds,
        port=line.port,
        broker=line.broker,
    )


@dataclass
class SyslogGate:
    """The brokers' settings as the engine applies them, and what each took and refused."""

    settings: dict[int, Settings] = field(default_factory=dict)
    edge: dict[str, Any] = field(default_factory=dict)
    #: What the ingest process, or a broker's proxy, counted: `sysgate.REASONS`, in order.
    counted: dict[int, list[int]] = field(default_factory=dict)
    alarms: dict[int, int] = field(default_factory=dict)  # lines that became one, by broker
    _messages: dict[int, tuple[syslogpack.Message, ...]] = field(default_factory=dict)

    async def load(self, store: Store, routing: Routing) -> None:
        """Every broker's settings as stored now. Called under the store lock, between batches."""
        ids = sorted({1, *routing.brokers})
        settings = {i: Settings.stored(await store.get_meta(meta_key(i))) for i in ids}
        if settings == self.settings and self.edge == self._edge(settings, routing):
            return
        self._messages = {
            i: (*compiled(s.messages), *syslogpack.shipped()) for i, s in settings.items() if s.on
        }
        self.settings, self.edge = settings, self._edge(settings, routing)

    @staticmethod
    def _edge(settings: Mapping[int, Settings], routing: Routing) -> dict[str, Any]:
        """The document for the socket: each port's policy, and each range's, longest first."""

        def of(broker_id: int) -> list[Any]:
            return settings.get(broker_id, Settings()).policy(broker_id)

        return {
            "default": of(1),
            "ports": {str(port): of(owner) for port, owner in sorted(routing.by_port.items())},
            "nets": [[str(net), of(owner)] for _length, net, owner in routing.ranges],
        }

    def policy(self, broker_id: int) -> list[Any]:
        return self.settings.get(broker_id, Settings()).policy(broker_id)

    def told(self, broker_id: int, counts: Iterable[int]) -> None:
        self.counted[broker_id] = list(counts)

    def counts(self, broker_id: int) -> dict[str, int]:
        counted = self.counted.get(broker_id) or [0] * len(sysgate.REASONS)
        return {
            **dict(zip(sysgate.REASONS, counted, strict=True)),
            "alarms": self.alarms.get(broker_id, 0),
        }

    def admit(self, broker_id: int, line: SyslogLine) -> TrapEvent | SyslogLine:
        """The alarm ``line`` is, or the line — to be kept, or not when its broker takes none."""
        settings = self.settings.get(broker_id, Settings())
        if not settings.on or line.severity > settings.level:
            return line.model_copy(update={"keep": False})
        text, hidden = hiding.hide(line.text)  # a device logs the commands typed at it
        if hidden:
            line = line.model_copy(update={"text": text})
        found = read(self._messages.get(broker_id, ()), text)
        raised = event(line, *found) if found else None
        if isinstance(raised, TrapEvent):
            self.alarms[broker_id] = self.alarms.get(broker_id, 0) + 1
            return raised
        return line.model_copy(update={"broker": broker_id})
