"""Two customers, each with its broker, its people and its plugins, beside the simulated services.

What the plugin tests share: a customer's own admin and editor (limited to it, as the console makes
them), cases of either customer through the real store and loop, and the courier driven one pass at
a time (:meth:`Estate.tell`).
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest

import fakechat
import fakedesk
from netcorenoc.engine.noc import case_loop, case_ops
from netcorenoc.engine.plugins import inventory, listen, outbox, tickets
from netcorenoc.ingest.wire.events import Varbind
from netcorenoc.store import Store

import authutil
import fakenetbox
import util

#: What each shipped plugin is filled in with, against `fakechat.py`.
FILLED: dict[str, dict[str, Any]] = {
    "telegram": {"token": fakechat.BOT_TOKEN, "chat": str(fakechat.GROUP)},
    "slack": {"token": fakechat.SLACK_TOKEN, "channel": "C0NOC"},
    "pagerduty": {"key": fakechat.PAGER_KEY, "region": "events.eu.pagerduty.com"},
    "webhook": {"url": fakechat.HOOK, "secret": fakechat.HOOK_SECRET},
    "jira": {
        "site": fakedesk.JIRA,
        "email": "noc@acme.example",
        "token": fakedesk.JIRA_TOKEN,
        "project": "NOC",
    },
    "servicenow": {
        "instance": fakedesk.NOW,
        "client": fakedesk.CLIENT,
        "secret": fakedesk.CLIENT_SECRET,
    },
    "tmf621": {
        "api": fakedesk.TMF_API,
        "sign": f"https://{fakedesk.LOGIN}/oauth2/token",
        "client": fakedesk.CLIENT,
        "secret": fakedesk.CLIENT_SECRET,
    },
}
FILLED["netbox"] = {"address": f"https://{fakenetbox.HOST}", "token": fakenetbox.TOKEN}
#: The tab each is added on, where it is not Communications.
PLACE = {"mcp-server": "access", "rest-api": "access", "netbox": "access"}


@dataclass
class Estate:
    store: Store
    app: Any
    chat: fakechat.FakeChat
    admin: httpx.AsyncClient  # of the whole appliance
    customers: dict[str, int]
    brokers: dict[str, int]
    people: dict[str, httpx.AsyncClient] = field(default_factory=dict)

    @classmethod
    async def make(cls, store: Store, chat: fakechat.FakeChat) -> Estate:
        _engine, _queue, app = await authutil.make_env(store)
        admin = await authutil.client_as(app, "admin")
        customers, brokers = {}, {}
        for name in ("Acme", "Vivo"):
            made = await admin.post("/api/organizations", json={"name": name, "slug": name.lower()})
            assert made.status_code == 200, made.text
            customers[name] = int(made.json()["id"])
            body = {"name": f"{name} net", "organization_id": customers[name], "intake": "proxy"}
            made = await admin.post("/api/brokers", json=body)
            assert made.status_code == 200, made.text
            brokers[name] = int(made.json()["id"])
        return cls(store, app, chat, admin, customers, brokers)

    async def close(self) -> None:
        for client in (self.admin, *self.people.values()):
            await client.aclose()

    async def person(self, name: str, role: str, customer: str | None = None) -> httpx.AsyncClient:
        """Somebody signed in with ``role``, limited to ``customer`` when one is named."""
        body: dict[str, Any] = {"username": name, "password": authutil.PW, "role": role}
        if customer is not None:
            body |= {"brokers": [self.brokers[customer]], "customers": [self.customers[customer]]}
        made = await self.admin.post("/api/users", json=body)
        assert made.status_code == 200, made.text
        async with self.store.lock:
            user = await self.store.get_user_by_name(name)
            assert user is not None
            await self.store.set_must_change_password(int(user["id"]), False, 0.0)
            await self.store.commit()
        await authutil.enroll(self.store, name)
        client = authutil.new_client(self.app)
        signed = await authutil.sign_in(client, name)
        assert signed.status_code == 200, signed.text
        self.people[name] = client
        return client

    # -- plugins -------------------------------------------------------------------------------

    def path(self, customer: str = "Acme", plugin: int | None = None, act: str = "") -> str:
        base = f"/api/noc/customers/{self.customers[customer]}/plugins"
        return base + ("" if plugin is None else f"/{plugin}") + (f"/{act}" if act else "")

    async def draft(
        self,
        what: str,
        customer: str = "Acme",
        *,
        place: str | None = None,
        settings: dict[str, Any] | None = None,
        by: httpx.AsyncClient | None = None,
    ) -> dict[str, Any]:
        """A plugin added and filled in, trusted by nobody. ``what``: a shipped one, or a text."""
        by = by or self.admin
        one = {"document": what} if "\n" in what else {"shipped": what}
        body = {"place": place or PLACE.get(what, "communications"), **one}
        made = await by.post(self.path(customer), json=body)
        assert made.status_code == 200, made.text
        fill = FILLED.get(what, {}) | (settings or {})
        if not fill:
            return dict(made.json())
        return await self.change(made.json(), customer, by=by, settings=fill)

    async def change(
        self,
        plugin: dict[str, Any],
        customer: str = "Acme",
        *,
        by: httpx.AsyncClient | None = None,
        **patch: Any,
    ) -> dict[str, Any]:
        done = await (by or self.admin).post(
            self.path(customer, plugin["id"]), json={"version": plugin["version"], **patch}
        )
        assert done.status_code == 200, done.text
        return dict(done.json())

    async def trust(
        self,
        plugin: dict[str, Any],
        customer: str = "Acme",
        *,
        by: httpx.AsyncClient | None = None,
        released: list[str] | None = None,
    ) -> dict[str, Any]:
        by = by or self.admin
        seen = await by.post(self.path(customer, plugin["id"], "look"))
        assert seen.status_code == 200, seen.text
        said = seen.json()
        yes = {
            "digest": said["digest"],
            "tools": said["tools"],
            "released": released
            if released is not None
            else [o["name"] for o in said["offers"] if o["proposed"]],
        }
        done = await by.post(self.path(customer, plugin["id"], "trust"), json=yes)
        assert done.status_code == 200, done.text
        self.chat.calls.clear()
        return dict(done.json())

    async def add(self, what: str, customer: str = "Acme", **more: Any) -> dict[str, Any]:
        """A plugin, filled in, trusted and on."""
        released = more.pop("released", None)
        return await self.trust(
            await self.draft(what, customer, **more), customer, released=released
        )

    async def shown(self, plugin: dict[str, Any], customer: str = "Acme") -> dict[str, Any]:
        got = await self.admin.get(self.path(customer, plugin["id"]))
        assert got.status_code == 200, got.text
        return dict(got.json())

    async def history(
        self, plugin: dict[str, Any], customer: str = "Acme"
    ) -> list[tuple[str, str]]:
        """Each thing it was told and how it ended, oldest first."""
        told = (await self.shown(plugin, customer))["deliveries"]
        return [(str(d["event"]).partition(".")[2], d["status"]) for d in reversed(told)]

    # -- cases ---------------------------------------------------------------------------------

    async def case(
        self,
        customer: str = "Acme",
        severity: str = "critical",
        title: str | None = None,
        device: str = "10.0.0.1",
        owner: str | None = None,
        port: str | None = None,
    ) -> int:
        """An open case heard by ``customer``'s broker; the element is ``owner``'s, else its. With
        ``port``, the trap names its interface so."""
        now = time.time()
        index = "7" if port else ""
        named = [Varbind(oid="1.3.6.1.2.1.2.2.1.2.7", kind="str", value=port)] if port else None
        event = util.event(device=device, ts=now, instance=index, varbinds=named)
        broker = self.brokers[customer]
        async with self.store.lock:
            sid = await self.store.create_situation(now, None, broker_id=broker)
            alarm = await self.store.ingest(event, broker_id=broker)
            await self.store.add_alarm_to_situation(sid, alarm.alarm_id)
            if owner is not None:
                await self.store.conn.execute(
                    "UPDATE ne SET organization_id = ? WHERE broker_id = ? AND ip = ?",
                    (self.customers[owner], broker, device),
                )
            await self.store.conn.execute(
                "UPDATE situation SET severity = ? WHERE id = ?", (severity, sid)
            )
            await self.store.promote_situation(sid, now, "promote")
            await self.store.noc_case_open(sid, now)
            if title is not None:
                await self.store.noc_case_set_fields(sid, {"title": title}, now, "ana")
            await self.store.commit()
        await case_loop.tick(self.store)
        return sid

    async def shares(self, sid: int, customer: str) -> None:
        """Equipment of ``customer`` too is in the case."""
        async with self.store.lock:
            broker, now = self.brokers[customer], time.time()
            alarm = await self.store.ingest(util.event(device="10.9.9.9", ts=now), broker_id=broker)
            await self.store.add_alarm_to_situation(sid, alarm.alarm_id)
            await self.store.commit()

    async def take(self, sid: int, who: str = "Ana Souza") -> None:
        actor = case_ops.Actor("user:1", who, "person", None)
        async with self.store.lock:
            case = await self.store.noc_case(sid)
            assert case is not None
            await case_ops.take(self.store, case, actor, time.time())
            await self.store.commit()

    async def resolve(self, sid: int) -> None:
        async with self.store.lock:
            await case_ops.auto_resolve(self.store, sid, time.time(), "cleared", "it cleared")
            await self.store.commit()

    async def says(self, sid: int, text: str, visibility: str = "all") -> None:
        """Somebody of the NOC writes on a case's feed."""
        body = {"body": text, "visibility": visibility}
        done = await self.admin.post(f"/api/noc/cases/{sid}/feed", json=body)
        assert done.status_code == 200, done.text

    async def feed(self, sid: int) -> list[dict[str, Any]]:
        """What is on a case's feed, oldest first."""
        got = await self.admin.get(f"/api/noc/cases/{sid}/feed")
        assert got.status_code == 200, got.text
        return sorted((dict(p) for p in got.json()["posts"]), key=lambda p: int(p["id"]))

    # -- the loop, a pass at a time ------------------------------------------------------------

    async def tell(self, now: float | None = None) -> int:
        """What happened taken in, and everything due told without its pauses; how many steps."""
        at = time.time() if now is None else now
        await outbox.take_in(self.store, at)
        courier, steps = outbox.Courier(self.store), 0
        async with self.store.reading():
            due = await self.store.outbox_due(at)
        for plugin_id in due:
            while await courier.tell_next(plugin_id, at) is not None:
                steps += 1
        return steps

    async def hear(self, plugin: dict[str, Any]) -> int:
        """What was written there, read once and answered."""
        heard = await listen.hear_once(self.store, plugin["id"])
        await self.tell()
        return heard

    async def follow(self, plugin: dict[str, Any]) -> int:
        """Its linked tickets read once, and what came of it told."""
        read = await tickets.follow_once(self.store, plugin["id"])
        await self.tell()
        return read

    async def stock(self, plugin: dict[str, Any]) -> int:
        """Its inventory read once; how many cables it has here."""
        return await inventory.read_once(self.store, plugin["id"])

    async def heard(self, customer: str, *devices: str) -> dict[str, int]:
        """Elements of ``customer`` its broker heard of; what the store calls each."""
        out = {}
        async with self.store.lock:
            for device in devices:
                event = util.event(device=device, ts=time.time())
                alarm = await self.store.ingest(event, broker_id=self.brokers[customer])
                cur = await self.store.conn.execute(
                    "SELECT ne_id FROM alarm WHERE id = ?", (alarm.alarm_id,)
                )
                row = await cur.fetchone()
                assert row is not None
                out[device] = int(row[0])
            await self.store.commit()
        return out

    async def desk(self, sid: int, use: str) -> dict[str, Any]:
        """One of the customer's desks as the case shows it."""
        got = await self.admin.get(f"/api/noc/cases/{sid}")
        assert got.status_code == 200, got.text
        return next(dict(d) for d in got.json()["desks"] if d["use"] == use)

    async def ready(self) -> None:
        """Nobody waits any more: the next pass tries everyone."""
        async with self.store.lock:
            await self.store.conn.execute("UPDATE plugin SET next_at = NULL")
            await self.store.commit()


@pytest.fixture
def chat(monkeypatch: pytest.MonkeyPatch) -> Iterator[fakechat.FakeChat]:
    server = fakechat.FakeChat()
    server.patch(monkeypatch)
    yield server
    server.close()


@pytest.fixture
async def estate(store: Store, chat: fakechat.FakeChat) -> AsyncIterator[Estate]:
    made = await Estate.make(store, chat)
    yield made
    await made.close()
