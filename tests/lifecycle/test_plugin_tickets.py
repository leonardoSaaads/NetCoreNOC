"""A case and its ticket in the customer's own desk, each up to date with the other (ADR #584).

The three shipped desks against their simulated systems (`tests/support/fakedesk.py`): what is true
of one is asked of all. Then what a desk is not told, or asked twice, and whose it is.
"""

from __future__ import annotations

from typing import Any

import pytest

import fakedesk
import plugenv
from netcorenoc.engine.noc import case_ops
from netcorenoc.engine.plugins import outbox, signin, tickets
from netcorenoc.engine.plugins.call import CallError

chat, estate = plugenv.chat, plugenv.estate
Estate = plugenv.Estate
DESKS = ["jira", "servicenow", "tmf621"]
#: How each desk says that work began, and that it is over.
BEGAN = {"jira": "In Progress", "servicenow": "2", "tmf621": "inProgress"}
OVER = {"jira": "Done", "servicenow": "7", "tmf621": "closed"}

every_desk = pytest.mark.parametrize("desk", DESKS)


@pytest.fixture(autouse=True)
def _no_token_of_another_test() -> None:
    signin._kept.clear()


def known(estate: Estate, desk: str) -> dict[str, dict[str, Any]]:
    desks = estate.chat.desks
    return {"jira": desks.issues, "servicenow": desks.incidents, "tmf621": desks.troubles}[desk]


async def opened(estate: Estate, desk: str, **more: Any) -> tuple[dict[str, Any], int, str]:
    """The plugin, a case of its customer's, and the name of the ticket the case has there."""
    plugin = await estate.add(desk, **more)
    sid = await estate.case(title="Fibre cut")
    await estate.tell()
    [name] = known(estate, desk)
    return plugin, sid, name


async def customers_words(estate: Estate, sid: int) -> list[tuple[str, str]]:
    feed = await estate.feed(sid)
    return [(p["author"]["name"], p["body"]) for p in feed if p["author"]["kind"] == "customer"]


async def events(estate: Estate, sid: int) -> list[str]:
    return [str(p["body"]) for p in await estate.feed(sid) if p["kind"] != "post"]


async def status(estate: Estate, sid: int) -> str:
    async with estate.store.reading():
        case = await estate.store.noc_case(sid)
    assert case is not None
    return str(case["status"])


async def waits(estate: Estate, sid: int) -> None:
    """The case is somebody's, and waits on the customer."""
    await estate.take(sid)
    async with estate.store.lock:
        await estate.store.conn.execute(
            "UPDATE noc_case SET status = 'pending_customer' WHERE situation_id = ?", (sid,)
        )
        await estate.store.commit()


# -- both ways ------------------------------------------------------------------------------------


@every_desk
async def test_a_case_and_its_ticket_keep_each_other_up_to_date(estate: Estate, desk: str) -> None:
    plugin, sid, name = await opened(estate, desk)
    desks, kind = estate.chat.desks, plugin["name"]
    assert (await estate.desk(sid, desk))["ticket"]["name"] == name
    assert f"Its ticket is {name} in {kind}." in await events(estate, sid)
    await estate.follow(plugin)
    await estate.take(sid)
    await estate.tell()
    await estate.says(sid, "A crew is on its way")
    await estate.tell()
    assert desks.said(name)[-2:] == [
        "NetCoreNOC · Taken by Ana Souza",
        "NetCoreNOC · NOC engineer: A crew is on its way",
    ]
    desks.says(name, "The door code is 4412")
    desks.moves(name, BEGAN[desk])
    written = desks.said(name)
    for _look in range(3):
        await estate.follow(plugin)
    who = f"Rita · {kind}"
    assert await customers_words(estate, sid) == [(who, "The door code is 4412")], "and once"
    assert desks.said(name) == written, "nothing it read goes back to it"
    [moved] = [e for e in await events(estate, sid) if e.startswith(f"{name} in {kind}:")]
    shown = (await estate.desk(sid, desk))["ticket"]
    assert moved.endswith(f"{shown['status']}.")
    assert shown["state"] == "open"
    await estate.resolve(sid)
    await estate.tell()
    before = await events(estate, sid)
    await estate.follow(plugin)
    assert (await estate.desk(sid, desk))["ticket"]["state"] == "over", "it was finished there"
    assert await events(estate, sid) == before, "what the case did there is no news here"
    told = ("opened", "changed", "message", "resolved")
    assert await estate.history(plugin) == [(what, "done") for what in told]


@every_desk
async def test_a_case_that_waits_is_back_when_they_answer_or_close_it(
    estate: Estate, desk: str
) -> None:
    plugin, sid, name = await opened(estate, desk)
    await estate.follow(plugin)
    await waits(estate, sid)
    estate.chat.desks.says(name, "Power is back here")
    await estate.follow(plugin)
    assert await status(estate, sid) == "queue"
    await waits(estate, sid)
    estate.chat.desks.moves(name, OVER[desk])
    await estate.follow(plugin)
    assert await status(estate, sid) == "queue", "it is not resolved for that: somebody looks"
    async with estate.store.reading():
        cycles = await estate.store.noc_case_cycles(sid)
    assert {"customer_post", "customer_ticket"} <= {c["reason"] for c in cycles}


@every_desk
async def test_a_lost_answer_opens_no_second_ticket(estate: Estate, desk: str) -> None:
    plugin = await estate.add(desk)
    sid = await estate.case()
    looks_first = 1 if desk == "jira" else 2  # and the others sign in before it
    estate.chat.lose(after=looks_first)
    await estate.tell()
    assert (await estate.desk(sid, desk))["ticket"] is None
    await estate.ready()
    await estate.tell()
    [name] = known(estate, desk)
    assert (await estate.desk(sid, desk))["ticket"]["name"] == name
    assert await estate.history(plugin) == [("opened", "done")]


@every_desk
async def test_a_ticket_that_is_gone_is_said_once(estate: Estate, desk: str) -> None:
    plugin, sid, name = await opened(estate, desk)
    known(estate, desk).clear()
    for _look in range(2):
        await estate.follow(plugin)
    gone = f"{name} is no longer in {plugin['name']}, or its account does not see it."
    assert (await events(estate, sid)).count(gone) == 1
    assert (await estate.desk(sid, desk))["ticket"]["state"] == "missing"


async def test_what_the_customer_writes_there_is_told_to_its_other_plugins(estate: Estate) -> None:
    await estate.add("telegram")
    jira, _sid, name = await opened(estate, "jira")
    estate.chat.desks.says(name, "The door code is 4412")
    await estate.follow(jira)
    [group] = estate.chat.chats.values()
    assert "💬 <b>Customer</b>: The door code is 4412" in group.values()


async def test_only_what_changed_is_asked_for_its_notes(estate: Estate) -> None:
    plugin, _sid, name = await opened(estate, "servicenow")
    await estate.case(title="Another")
    await estate.tell()
    await estate.follow(plugin)
    estate.chat.calls.clear()
    assert await estate.follow(plugin) == 2
    assert len(estate.chat.calls) == 1, "both in one request, and nothing else"
    estate.chat.desks.says(name, "Hello")
    await estate.follow(plugin)
    assert [("journal" in where) for where, _ in estate.chat.calls] == [False, False, True]


async def test_what_jira_keeps_for_its_own_team_is_not_brought(estate: Estate) -> None:
    plugin, sid, name = await opened(estate, "jira")
    estate.chat.desks.says(name, "The customer is late with a payment", jsdPublic=False)
    role = {"type": "role", "value": "Administrators"}
    estate.chat.desks.says(name, "Between us", visibility=role)
    await estate.follow(plugin)
    assert await customers_words(estate, sid) == []


async def test_a_system_that_adds_a_merged_note_is_told_so(estate: Estate) -> None:
    estate.chat.desks.appends = True
    _plugin, sid, name = await opened(estate, "tmf621", settings={"add": "merge"})
    await estate.take(sid)
    await estate.tell()
    [first, second] = estate.chat.desks.said(name)
    assert (first, second) == (
        f"NetCoreNOC · Case #{sid} is open.",
        "NetCoreNOC · Taken by Ana Souza",
    )


# -- opened or linked by somebody -----------------------------------------------------------------


@every_desk
async def test_somebody_opens_it_from_the_case(estate: Estate, desk: str) -> None:
    await estate.add(desk, settings={"each": False})
    sid = await estate.case(severity="minor")
    await estate.tell()
    assert not known(estate, desk)
    shown = await estate.desk(sid, desk)
    assert (shown["ticket"], shown["opens"], bool(shown["links"])) == (None, True, True)
    path = f"/api/noc/cases/{sid}/tickets"
    asked = await estate.admin.post(path, json={"use": desk})
    assert asked.status_code == 200, asked.text
    assert asked.json()["desks"][0]["asked"] == {"status": "waiting", "detail": ""}
    assert (await estate.admin.post(path, json={"use": desk})).status_code == 409, (
        "it is on its way"
    )
    await estate.tell()
    [name] = known(estate, desk)
    shown = await estate.desk(sid, desk)
    assert (shown["ticket"]["name"], shown["opens"]) == (name, False)
    assert (await estate.admin.post(path, json={"use": desk})).status_code == 409, "it has one"


async def test_one_that_cannot_be_opened_says_why_on_the_case(estate: Estate) -> None:
    estate.chat.desks.labels = False
    await estate.add("jira", settings={"each": False})
    sid = await estate.case()
    path = f"/api/noc/cases/{sid}/tickets"
    await estate.admin.post(path, json={"use": "jira"})
    await estate.tell()
    asked = (await estate.desk(sid, "jira"))["asked"]
    assert asked["status"] == "failed"
    assert "'labels' cannot be set" in asked["detail"]
    [plugin] = (await estate.admin.get(estate.path())).json()["plugins"]
    await estate.trust(await estate.change(await estate.shown(plugin), settings={"label": False}))
    await estate.admin.post(path, json={"use": "jira"})
    await estate.tell()
    assert (await estate.desk(sid, "jira"))["ticket"] is not None


async def test_a_ticket_there_was_is_linked_by_its_address(estate: Estate) -> None:
    desks = estate.chat.desks
    old, other = desks.issue(), desks.issue()
    desks.says(old, "Written before anybody linked it")
    desks.issues[old]["comments"][0]["created"] = "2026-01-05T10:00:00.000+0000"
    plugin = await estate.add("jira", settings={"each": False})
    sid = await estate.case()
    await estate.tell()
    path = f"/api/noc/cases/{sid}/tickets"
    nobody = await estate.admin.post(path, json={"use": "jira", "ticket": "NOC-999"})
    assert (nobody.status_code, "does not exist" in nobody.text) == (400, True)
    address = f"https://{fakedesk.JIRA}/browse/{old.lower()}?focusedId=1#top"
    linked = await estate.admin.post(path, json={"use": "jira", "ticket": address})
    assert linked.status_code == 200, linked.text
    shown = linked.json()["desks"][0]["ticket"]
    assert (shown["name"], shown["url"]) == (old, f"https://{fakedesk.JIRA}/browse/{old}")
    assert "adm linked NOC-1 in Jira." in await events(estate, sid)
    desks.says(old, "Written since")
    await estate.follow(plugin)
    assert await customers_words(estate, sid) == [("Rita · Jira", "Written since")]
    # The wrong one: the right one takes its place, and only it is told and read.
    await estate.admin.post(path, json={"use": "jira", "ticket": other})
    desks.says(old, "To nobody")
    await estate.take(sid)
    await estate.tell()
    await estate.resolve(sid)
    await estate.tell()
    await estate.follow(plugin)
    assert len(await customers_words(estate, sid)) == 1
    assert (len(desks.said(old)), len(desks.said(other))) == (3, 2)
    assert desks.issues[other]["status"] == "To Do", "its own people opened it, and close it"


async def test_an_agent_opens_one_where_the_case_has_none(estate: Estate) -> None:
    await estate.add("servicenow", settings={"each": False})
    sid = await estate.case()
    path, open_it = f"/api/noc/cases/{sid}/plugins", {"use": "servicenow", "action": "open"}
    used = (await estate.admin.post(path, json=open_it)).json()
    assert used["ok"], used
    [name] = estate.chat.desks.incidents
    assert (await estate.desk(sid, "servicenow"))["ticket"]["name"] == name
    again = (await estate.admin.post(path, json=open_it)).json()
    assert (again["ok"], len(estate.chat.desks.incidents)) == (False, 1)
    assert "has its ticket there already" in again["detail"]


# -- whose it is ----------------------------------------------------------------------------------


async def test_a_ticket_is_its_own_customers_and_nobody_elses(estate: Estate) -> None:
    plugin, sid, name = await opened(estate, "jira")
    theirs = await estate.case("Vivo")
    hers = await estate.person("vera", "admin", "Vivo")
    path = f"/api/noc/cases/{theirs}/tickets"
    for ticket in ({}, {"ticket": name}):
        done = await estate.admin.post(path, json={"use": "jira", **ticket})
        assert done.status_code == 404, "Vivo's case has no desk of Acme's to name"
        done = await hers.post(f"/api/noc/cases/{sid}/tickets", json={"use": "jira", **ticket})
        assert done.status_code == 404, "and Vivo's people have no case of Acme's"
    # Vivo's equipment comes into the case: it is no longer Acme's alone.
    await estate.shares(sid, "Vivo")
    estate.chat.desks.says(name, "Only for Acme's eyes")
    estate.chat.calls.clear()
    assert await estate.follow(plugin) == 0
    assert not estate.chat.calls
    assert await customers_words(estate, sid) == []
    assert (await estate.admin.get(f"/api/noc/cases/{sid}")).json()["desks"] == []


async def test_the_case_turns_somebody_elses_while_its_ticket_is_read(
    estate: Estate, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin, sid, name = await opened(estate, "jira")
    estate.chat.desks.says(name, "Only for Acme's eyes")
    look = tickets._take

    async def late(*args: Any) -> None:
        await estate.shares(sid, "Vivo")
        await look(*args)

    monkeypatch.setattr(tickets, "_take", late)
    await estate.follow(plugin)
    assert await customers_words(estate, sid) == []


async def test_a_reader_sees_the_ticket_and_does_nothing_to_it(estate: Estate) -> None:
    _plugin, sid, name = await opened(estate, "jira")
    reads = await estate.person("vic", "viewer", "Acme")
    [shown] = (await reads.get(f"/api/noc/cases/{sid}")).json()["desks"]
    assert (shown["ticket"]["name"], shown["links"]) == (name, "")
    done = await reads.post(f"/api/noc/cases/{sid}/tickets", json={"use": "jira"})
    assert done.status_code == 403


# -- signing in, and what goes wrong --------------------------------------------------------------


async def test_a_token_is_asked_for_once_and_again_when_it_is_refused(estate: Estate) -> None:
    plugin, sid, name = await opened(estate, "servicenow")
    desks = estate.chat.desks
    await estate.follow(plugin)
    signed_in = desks.signed_in
    desks.tokens.clear()  # they revoked it
    await estate.says(sid, "Still with us?")
    await estate.tell()
    assert desks.said(name)[-1] == "NetCoreNOC · NOC engineer: Still with us?"
    assert desks.signed_in == signed_in + 1


async def test_a_refused_client_is_said_without_its_secret(estate: Estate) -> None:
    wrong = "not-the-secret-9876543210"
    plugin = await estate.add("servicenow", settings={"secret": wrong})
    await estate.case()
    await estate.tell()
    shown = await estate.shown(plugin)
    assert "Unknown client" in shown["error"]
    assert wrong not in str(shown)
    assert not estate.chat.desks.incidents


async def test_a_password_signs_in_where_there_is_no_oauth(estate: Estate) -> None:
    settings = {"login": "basic", "user": "noc", "password": "pass-0123456789"}
    await opened(estate, "servicenow", settings=settings)
    assert estate.chat.desks.signed_in == 0


async def test_a_desk_that_is_away_waits_and_loses_nothing(estate: Estate) -> None:
    plugin, sid, name = await opened(estate, "jira")
    estate.chat.desks.says(name, "The door code is 4412")
    courier = outbox.Courier(estate.store)
    estate.chat.next(503)
    await courier._follow(plugin["id"])
    assert (await estate.shown(plugin))["error"]
    await estate.follow(plugin)
    assert len(await customers_words(estate, sid)) == 1


async def test_a_case_that_is_closed_is_not_asked_about(estate: Estate) -> None:
    plugin, sid, _name = await opened(estate, "jira")
    await estate.resolve(sid)
    async with estate.store.lock:
        case = await estate.store.noc_case(sid)
        assert case is not None
        await estate.store.conn.execute(
            "UPDATE noc_case SET status = 'closed' WHERE situation_id = ?", (sid,)
        )
        await estate.store.commit()
    assert await estate.follow(plugin) == 0
    asked = await estate.admin.post(f"/api/noc/cases/{sid}/tickets", json={"use": "jira"})
    assert asked.status_code == 409


async def test_nobody_links_what_the_desk_does_not_know(estate: Estate) -> None:
    await estate.add("tmf621", settings={"each": False})
    sid = await estate.case()
    async with estate.store.reading():
        row = await estate.store.customer_plugin_called(estate.customers["Acme"], "tmf621")
    assert row is not None
    with pytest.raises(CallError):
        await tickets.link(estate.store, row, sid, "TT-9", {}, case_ops.SYSTEM)
    assert (await estate.desk(sid, "tmf621"))["ticket"] is None
