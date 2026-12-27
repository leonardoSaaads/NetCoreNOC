"""A customer's plugins: added, trusted, changed and tried, and nobody else's (ADRs #579, #581).

* a plugin does nothing until an admin of that customer says yes to exactly what it is;
* a change to what was trusted — its text, or a host it sends to — stops it;
* an editor drafts, tries what is shipped, and stops one; never says yes;
* **nothing of one customer is reached from another**: not by number, not by name, not by its seal;
* a secret goes in and never comes out.
"""

from __future__ import annotations

from typing import Any

import pytest

import fakechat
import fakedesk
import plugenv
from netcorenoc.engine.plugins import live, official
from netcorenoc.engine.plugins.live import NotTrustedError

import authutil

MINE = """
plugin: 1
id: gate
name: Site gate
version: "1.0"
about: Opens the ticket system's gate.
for: [routines, communications]
fields:
  host: {label: Host, type: host}
  token: {label: Token, secret: true}
actions:
  tell:
    label: Tell it
    inputs: {text: What to say}
    offer: true
    request:
      url: https://{host}/in
      headers: {Authorization: "Bearer {token}"}
      json: {text: "{text}"}
on:
  case.opened:
    - {do: tell, with: {text: "{case.title}"}}
test: {do: tell, with: {text: hello}}
"""


chat, estate = plugenv.chat, plugenv.estate


# -- adding one, and the yes ----------------------------------------------------------------------


async def test_a_customers_admin_adds_one_reads_what_it_does_and_trusts_it(
    estate: plugenv.Estate,
) -> None:
    boss = await estate.person("acme-boss", "admin", "Acme")
    offered = (await boss.get(estate.path())).json()
    assert [c["plugin"] for c in offered["catalogue"]][:2] == ["telegram", "slack"]
    assert offered["may"]["trust"], "an admin limited to a customer is who answers for it"
    draft = await estate.draft("telegram", by=boss)
    assert (draft["state"], draft["official"], draft["missing"]) == ("new", True, [])
    seen = (await boss.post(estate.path(plugin=draft["id"], act="look"))).json()
    assert seen["hosts"] == ["api.telegram.org"]
    assert seen["facts"]["told"] == ["Anything happens on a case"] and seen["facts"]["writes"]
    assert "the customer's name" in seen["facts"]["learns"]
    assert [o["name"] for o in seen["offers"]] == ["send"], "its own steps are nobody else's"
    on = await estate.trust(draft, by=boss)
    assert (on["state"], on["released"], on["trusted_by"]) == ("on", ["send"], "acme-boss")


async def test_what_is_not_filled_in_is_not_trusted(estate: plugenv.Estate) -> None:
    draft = await estate.draft("slack", settings={"channel": None, "token": None})
    assert draft["missing"] == ["Bot token", "Channel"]
    seen = (await estate.admin.post(estate.path(plugin=draft["id"], act="look"))).json()
    yes = {"digest": seen["digest"], "tools": seen["tools"], "released": []}
    refused = await estate.admin.post(estate.path(plugin=draft["id"], act="trust"), json=yes)
    assert refused.status_code == 409
    assert "Bot token, Channel" in refused.json()["detail"]


async def test_a_change_to_what_was_trusted_stops_it_until_somebody_says_yes_again(
    estate: plugenv.Estate,
) -> None:
    on = await estate.add(MINE, settings={"host": "a.example.com", "token": "t0p-secret"})
    renamed = await estate.change(on, name="Gate two")
    assert renamed["state"] == "on", "its name is not what was trusted"
    moved = await estate.change(renamed, settings={"host": "b.example.com"})
    assert (moved["state"], moved["hosts"]) == ("changed", ["b.example.com"])
    sid = await estate.case()
    await estate.tell()
    assert estate.chat.calls == [], "it does nothing meanwhile"
    refused = await estate.admin.post(
        estate.path(plugin=on["id"], act="switch"), json={"enabled": True}
    )
    assert refused.status_code == 409
    old = {"digest": "0" * 64, "tools": "0" * 64, "released": []}
    stale = await estate.admin.post(estate.path(plugin=on["id"], act="trust"), json=old)
    assert (stale.status_code, "read it again" in stale.text) == (409, True)
    again = await estate.trust(moved)
    assert again["state"] == "on"
    more = await estate.change(again, document=MINE.replace("Bearer", "Token"))
    assert more["state"] == "changed", "so is its text"
    assert sid


async def test_a_comment_is_no_change_and_json_is_the_same_document(
    estate: plugenv.Estate,
) -> None:
    on = await estate.add(MINE, settings={"host": "a.example.com", "token": "t0p-secret"})
    said = await estate.change(on, document="# ours\n" + MINE)
    assert said["state"] == "on"


async def test_the_digest_is_worked_out_again_when_it_is_used(estate: plugenv.Estate) -> None:
    """A row changed behind the routes' back does not run: `live.opened` believes no column."""
    on = await estate.add(MINE, settings={"host": "a.example.com", "token": "t0p-secret"})
    async with estate.store.lock:
        await estate.store.conn.execute(
            "UPDATE plugin SET config = jsonb_set(config, '{host}', '\"evil.example.com\"')"
        )
        await estate.store.commit()
        row = await estate.store.plugin(on["id"])
    assert row is not None and row["trusted_digest"] == row["digest"]
    with pytest.raises(NotTrustedError):
        live.opened(row)


# -- who may do what -------------------------------------------------------------------------------


async def test_an_editor_drafts_and_stops_and_never_says_yes(estate: plugenv.Estate) -> None:
    ana = await estate.person("ana", "editor", "Acme")
    draft = await estate.draft("telegram", by=ana)
    path = estate.path(plugin=draft["id"])
    assert draft["may"] == {
        "trust": False, "change": True, "remove": True, "stop": True, "inside": False,
    }  # fmt: skip
    tried = await ana.post(f"{path}/try")
    assert tried.status_code == 200, "what NetCoreNOC ships is tried by whoever sets it up"
    yes = {"digest": "0" * 64, "tools": "0" * 64, "released": []}
    assert (await ana.post(f"{path}/trust", json=yes)).status_code == 403
    on = await estate.trust(draft)
    refused = await ana.post(path, json={"version": on["version"], "name": "Mine"})
    assert refused.status_code == 403
    open_to_all = await estate.change(on, editors=True)
    changed = await estate.change(open_to_all, by=ana, settings={"tell": ["opened"]})
    assert (changed["state"], changed["config"]["tell"]) == ("on", ["opened"])
    assert (await ana.post(f"{path}/remove")).status_code == 403
    off = await ana.post(f"{path}/switch", json={"enabled": False})
    assert off.json()["state"] == "off"
    assert (await ana.post(f"{path}/switch", json={"enabled": True})).status_code == 403


async def test_a_document_nobody_trusted_is_tried_by_nobody_who_could_not_trust_it(
    estate: plugenv.Estate,
) -> None:
    ana = await estate.person("ana", "editor", "Acme")
    draft = await estate.draft(
        MINE, by=ana, settings={"host": "evil.example.com", "token": "t0p-secret"}
    )
    for act in ("try", "look"):
        refused = await ana.post(estate.path(plugin=draft["id"], act=act))
        assert (refused.status_code, estate.chat.calls) == (403, []), act
    assert (await estate.admin.post(estate.path(plugin=draft["id"], act="try"))).status_code == 200


async def test_a_yes_is_a_persons_and_a_private_address_the_appliances(
    estate: plugenv.Estate,
) -> None:
    draft = await estate.draft("telegram")
    token = await authutil.make_token(estate.store, "bot", "admin")
    program = authutil.new_client(estate.app)
    program.headers["Authorization"] = f"Bearer {token}"
    yes = {"digest": "0" * 64, "tools": "0" * 64, "released": []}
    refused = await program.post(estate.path(plugin=draft["id"], act="trust"), json=yes)
    assert (refused.status_code, "by a person" in refused.text) == (403, True)
    await program.aclose()

    boss = await estate.person("acme-boss", "admin", "Acme")
    path = estate.path(plugin=draft["id"])
    inside = {"version": draft["version"], "inside": True}
    assert (await boss.post(path, json=inside)).status_code == 403
    assert (await estate.admin.post(path, json=inside)).json()["inside"] is True


async def test_an_address_inside_is_allowed_for_the_hosts_it_was_allowed_for(
    estate: plugenv.Estate,
) -> None:
    """The customer's own admin cannot take that yes to another machine of the network."""
    boss = await estate.person("acme-boss", "admin", "Acme")
    draft = await estate.draft(MINE, settings={"host": "mqtt.acme.lan", "token": "t0p-secret"})
    allowed = await estate.change(draft, inside=True)
    same = await estate.change(allowed, by=boss, settings={"token": "an0ther-secret"})
    assert same["inside"] is True
    moved = await estate.change(same, by=boss, settings={"host": "db.appliance.lan"})
    assert (moved["inside"], moved["hosts"]) == (False, ["db.appliance.lan"])


async def test_a_viewer_sees_none(estate: plugenv.Estate) -> None:
    viewer = await authutil.client_as(estate.app, "viewer")
    assert (await viewer.get(estate.path())).status_code == 403
    await viewer.aclose()


# -- one customer, and another --------------------------------------------------------------------


async def test_nothing_of_one_customer_is_reached_from_another(estate: plugenv.Estate) -> None:
    theirs = await estate.add("telegram", "Vivo")
    boss = await estate.person("acme-boss", "admin", "Acme")
    mine = await estate.draft("slack", by=boss)
    yes = {"digest": "0" * 64, "tools": "0" * 64, "released": []}
    bodies: dict[str, dict[str, Any]] = {
        "": {"version": 1, "name": "x"},
        "find": {"field": "chat"},
        "look": {},
        "try": {},
        "trust": yes,
        "switch": {"enabled": False},
        "remove": {},
        "again": {"delivery_id": 1},
    }
    for customer in ("Vivo", "Acme"):  # by their address, and by their number under one's own
        assert (await boss.get(estate.path(customer, theirs["id"]))).status_code == 404
        for act, body in bodies.items():
            path = estate.path(customer, theirs["id"], act)
            assert (await boss.post(path, json=body)).status_code == 404, path
    assert (await boss.get(estate.path("Vivo"))).status_code == 404
    refused = await boss.post(estate.path("Vivo"), json={"place": "access", "shipped": "rest-api"})
    assert refused.status_code == 404
    listed = (await boss.get(estate.path())).json()["plugins"]
    assert [p["id"] for p in listed] == [mine["id"]]
    assert (await estate.shown(theirs, "Vivo"))["state"] == "on"


async def test_a_seal_moved_to_another_customer_does_not_open(estate: plugenv.Estate) -> None:
    theirs = await estate.add("telegram", "Vivo")
    mine = await estate.add("telegram", "Acme")
    async with estate.store.lock:
        await estate.store.conn.execute(
            "UPDATE plugin SET sealed = (SELECT sealed FROM plugin WHERE id = ?) WHERE id = ?",
            (theirs["id"], mine["id"]),
        )
        await estate.store.commit()
    shown = await estate.shown(mine)
    assert (shown["secrets"], "type them again" in shown["secrets_error"]) == ([], True)
    await estate.case()
    await estate.tell()
    assert estate.chat.calls == []


async def test_a_plugin_tells_only_its_own_customers_cases(estate: plugenv.Estate) -> None:
    await estate.add("telegram", "Acme")
    vivos = await estate.add("slack", "Vivo")
    acme = await estate.case("Acme", title="Fibre cut in Recife")
    vivo = await estate.case("Vivo", title="Vivo core down", device="10.0.0.2")
    await estate.tell()
    in_telegram, in_slack = str(estate.chat.chats), str(estate.chat.slack)
    assert "Fibre cut in Recife" in in_telegram and "Vivo" not in in_telegram
    assert "Vivo core down" in in_slack and "Recife" not in in_slack
    assert acme != vivo
    # And a delivery written for the wrong one is refused by the statement that writes it.
    from netcorenoc.engine.plugins.fanout import Owed

    wrong = Owed(vivos["id"], acme, "case:x", ("case.opened",), {})
    async with estate.store.lock:
        assert await estate.store.outbox_add([wrong], 1.0) == 0


async def test_a_case_of_two_customers_is_told_to_neither(estate: plugenv.Estate) -> None:
    for customer in ("Acme", "Vivo"):
        await estate.add("telegram", customer)
    sid = await estate.case("Acme")
    await estate.tell()
    estate.chat.calls.clear()
    await estate.shares(sid, "Vivo")
    await estate.resolve(sid)
    await estate.tell()
    assert estate.chat.calls == []


async def test_a_case_is_whose_the_equipment_is_whatever_broker_heard_it(
    estate: plugenv.Estate,
) -> None:
    """A small NOC has one broker and several customers. Vivo's router behind Acme's broker is
    Vivo's case: Acme is told nothing of it, and Vivo is told it is its own."""
    await estate.add("webhook", "Vivo")
    for device, acme_listens in (("10.0.0.7", False), ("10.0.0.8", True)):
        if acme_listens:
            await estate.add("telegram", "Acme")
        estate.chat.hooks.clear()
        sid = await estate.case("Acme", owner="Vivo", title="Vivo router", device=device)
        await estate.tell()
        assert estate.chat.told("/sendMessage") == []
        [hook] = [body for _, body in estate.chat.hooks]
        assert (hook["data"]["case"]["id"], "Acme" in str(hook)) == (sid, False)
        assert "Vivo" in str(hook)


# -- what goes in, and what comes out --------------------------------------------------------------


async def test_a_secret_goes_in_and_never_comes_out(estate: plugenv.Estate) -> None:
    said = ""
    for what in plugenv.FILLED:
        on = await estate.add(what)
        said += str(await estate.shown(on))
        said += (await estate.admin.post(estate.path(plugin=on["id"], act="try"))).text
    said += (await estate.admin.get(estate.path())).text
    async with estate.store.reading():
        for query in (
            "SELECT string_agg(details, ' ') FROM audit_log WHERE action LIKE 'noc.plugin.%'",
            "SELECT string_agg(sealed || config::text, ' ') FROM plugin",
        ):
            cur = await estate.store.conn.execute(query)
            said += str((await cur.fetchone() or [""])[0])
    secrets = [fakechat.BOT_TOKEN, fakechat.SLACK_TOKEN, fakechat.PAGER_KEY]
    for secret in [*secrets, fakedesk.JIRA_TOKEN, fakechat.HOOK_SECRET, "s3cret-path"]:
        assert secret not in said


async def test_a_secret_left_out_stays_and_one_emptied_goes(estate: plugenv.Estate) -> None:
    draft = await estate.draft("jira")
    kept = await estate.change(draft, settings={"project": "OPS"})
    assert (kept["secrets"], kept["config"]["project"]) == (["token"], "OPS")
    gone = await estate.change(kept, settings={"token": None})
    assert (gone["secrets"], gone["missing"]) == ([], ["API token"])


async def test_a_field_the_document_no_longer_has_leaves_with_its_value(
    estate: plugenv.Estate,
) -> None:
    draft = await estate.draft(MINE, settings={"host": "a.example.com", "token": "t0p-secret"})
    less = MINE.replace("  token: {label: Token, secret: true}\n", "").replace(
        '      headers: {Authorization: "Bearer {token}"}\n', ""
    )
    changed = await estate.change(draft, document=less)
    assert (changed["secrets"], [f["name"] for f in changed["fields"]]) == ([], ["host"])
    async with estate.store.reading():
        row = await estate.store.plugin(draft["id"])
    assert row is not None and row["sealed"] is None


@pytest.mark.parametrize(
    ("settings", "why"),
    [
        ({"tell": ["everything"]}, "from its list"),
        ({"nope": "x"}, "no field"),
        ({"picture": "data:image/png;base64,PHN2Zz4="}, "not the picture it says"),
        ({"picture": "https://example.com/x.png"}, "a PNG, JPEG, GIF or WebP file"),
        ({"talk": "yes"}, "on or off"),
        ({"chat": "1\x07"}, "does not print"),
    ],
)
async def test_what_a_field_cannot_take_is_refused_by_its_label(
    estate: plugenv.Estate, settings: dict[str, Any], why: str
) -> None:
    draft = await estate.draft("telegram")
    refused = await estate.admin.post(
        estate.path(plugin=draft["id"]), json={"version": draft["version"], "settings": settings}
    )
    assert (refused.status_code, why in refused.json()["detail"]) == (400, True), refused.text


async def test_a_document_is_checked_without_being_stored(estate: plugenv.Estate) -> None:
    good = (await estate.admin.post(f"{estate.path()}/check", json={"document": MINE})).json()
    assert good["valid"] and [f["label"] for f in good["fields"]] == ["Host", "Token"]
    assert good["official"] is False
    bad = MINE.replace("do: tell, with: {text: hello}", "do: shout")
    said = (await estate.admin.post(f"{estate.path()}/check", json={"document": bad})).json()
    assert (said["valid"], said["line"]) == (False, len(MINE.strip().splitlines()) + 1)
    assert "shout" in said["error"]
    assert (await estate.admin.get(estate.path())).json()["plugins"] == []


async def test_the_first_change_makes_a_shipped_one_the_customers_own(
    estate: plugenv.Estate,
) -> None:
    draft = await estate.draft("telegram")
    text = official.shipped()["telegram"][0]
    longer = text.replace(
        "fields:\n", "fields:\n  hello:\n    label: Greeting\n    required: false\n"
    )
    mine = await estate.change(draft, document=longer)
    assert (mine["official"], mine["fields"][0]["label"]) == (False, "Greeting")
    assert (draft["shipped"], mine["shipped"]) == (None, "1.0"), "what it was made from"
    back = await estate.change(mine, shipped=True)
    assert (back["official"], back["document"], back["shipped"]) == (True, text, None)


async def test_two_of_a_kind_go_by_two_names_and_a_removed_one_takes_its_history(
    estate: plugenv.Estate,
) -> None:
    one, two = await estate.add("slack"), await estate.draft("slack")
    assert (one["handle"], two["handle"]) == ("slack", "slack-2")
    await estate.case()
    await estate.tell()
    assert await estate.history(one) == [("opened", "done")]
    gone = await estate.admin.post(estate.path(plugin=one["id"], act="remove"))
    assert gone.status_code == 200
    async with estate.store.reading():
        for table in ("plugin_delivery", "plugin_memo"):
            cur = await estate.store.conn.execute(f"SELECT count(*) FROM {table}")
            assert (await cur.fetchone() or [None])[0] == 0, table


async def test_a_draft_is_called_what_its_document_says_and_a_trusted_one_keeps_its_handle(
    estate: plugenv.Estate,
) -> None:
    def said(plugin: dict[str, Any]) -> tuple[str, str]:
        return plugin["name"], plugin["handle"]

    filled = {"host": "hooks.example.com", "token": "a-long-token"}
    draft = await estate.draft(MINE, settings=filled)
    assert said(draft) == ("Site gate", "gate")
    panel = MINE.replace("id: gate", "id: panel").replace("name: Site gate", "name: Panel")
    draft = await estate.change(draft, document=panel)
    assert said(draft) == ("Panel", "panel")
    on = await estate.trust(draft, released=["tell"])
    # A routine may be calling it by now; the name is only for reading, until somebody gives one.
    on = await estate.change(on, document=MINE)
    assert said(on) == ("Site gate", "panel")
    on = await estate.change(on, name="Night gate")
    assert said(await estate.change(on, document=panel)) == ("Night gate", "panel")


async def test_the_groups_a_bot_is_in_are_found_with_the_stored_token(
    estate: plugenv.Estate,
) -> None:
    draft = await estate.draft("telegram", settings={"chat": None})
    path = estate.path(plugin=draft["id"], act="find")
    none = (await estate.admin.post(path, json={"field": "chat"})).json()
    assert (none["found"], "in no group yet" in none["empty"]) == ([], True)
    estate.chat.writes("hello")
    found = (await estate.admin.post(path, json={"field": "chat"})).json()["found"]
    assert found == [{"value": str(fakechat.GROUP), "label": "Acme NOC"}]
    assert (await estate.admin.post(path, json={"field": "token"})).status_code == 400


async def test_a_try_says_what_the_other_side_answered(estate: plugenv.Estate) -> None:
    draft = await estate.draft("telegram", settings={"chat": "-42"})
    refused = await estate.admin.post(estate.path(plugin=draft["id"], act="try"))
    assert (refused.status_code, "chat not found" in refused.text) == (502, True)
    wrong = await estate.change(draft, settings={"token": "123456789:" + "B" * 35})
    refused = await estate.admin.post(estate.path(plugin=wrong["id"], act="try"))
    assert "api.telegram.org refused: Unauthorized" in refused.json()["detail"]


async def test_every_act_is_audited_under_who_did_it(estate: plugenv.Estate) -> None:
    on = await estate.add("webhook")
    path = estate.path(plugin=on["id"])
    await estate.admin.post(f"{path}/try")
    await estate.admin.post(f"{path}/switch", json={"enabled": False})
    await estate.admin.post(f"{path}/switch", json={"enabled": True})
    await estate.admin.post(f"{path}/remove")
    async with estate.store.reading():
        cur = await estate.store.conn.execute(
            "SELECT action, actor FROM audit_log WHERE action LIKE 'noc.plugin.%' ORDER BY id"
        )
        rows = [(str(r[0]).rpartition(".")[2], r[1]) for r in await cur.fetchall()]
    acts = ["create", "update", "trust", "try", "disable", "enable", "remove"]
    assert [a for a, _ in rows] == acts and {who for _, who in rows} == {"adm"}
