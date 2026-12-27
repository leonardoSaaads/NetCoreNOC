"""What a customer writes in its chat goes in its case, and in nobody else's (ADR #582)."""

from __future__ import annotations

import time

import pytest

import fakechat
import plugenv
from netcorenoc.engine.plugins.hearing import ASKED, MANY, NONE, Heard, understand

chat, estate = plugenv.chat, plugenv.estate
Estate = plugenv.Estate

OPEN = [
    {"situation_id": 42, "title": "Caso Exemplo"},
    {"situation_id": 43, "title": "Fibra cortada — São Paulo"},
    {"situation_id": 44, "title": "Fibra cortada — Recife"},
]


@pytest.mark.parametrize(
    ("text", "answers", "heard"),
    [
        ("/caso-exemplo The laser is off", None, Heard(42, "The laser is off")),
        ("/caso_exemplo@acme_bot The laser is off", None, Heard(42, "The laser is off")),
        ("!Caso-Exemplo two\nlines", None, Heard(42, "two\nlines")),
        ("/42 ok", None, Heard(42, "ok")),
        ("/case_42: ok", None, Heard(42, "ok")),
        ("/caso-exemplo", None, Heard(42, "")),
        ("/caso ok", None, Heard(42, "ok")),  # as far as it takes to be the only one
        ("/fibra ok", None, Heard(None, "ok", MANY)),  # two of them
        ("/fibra-cortada-sao-paulo ok", None, Heard(43, "ok")),
        ("/fi ok", None, Heard(None, "ok", NONE)),
        ("/99 ok", None, Heard(None, "ok", NONE)),
        ("/start", None, Heard(None, "", ASKED)),
        ("The laser is off", 42, Heard(42, "The laser is off")),
        ("The laser is off", 99, None),
        ("Lunch?", None, None),
        ("and/or", None, None),
    ],
)
def test_a_message_names_its_case(text: str, answers: int | None, heard: Heard | None) -> None:
    assert understand(text, answers, OPEN) == heard


async def test_what_the_group_writes_to_a_case_is_in_its_feed(estate: Estate) -> None:
    bot = await estate.add("telegram")
    sid = await estate.case(title="Caso Exemplo")
    await estate.tell()
    [root] = estate.chat.chats[fakechat.GROUP]
    named = estate.chat.writes("/caso-exemplo The laser is off", who="Bruno")
    answered = estate.chat.writes("Card replaced", answers=root)
    estate.chat.writes("Who is going for lunch?")
    assert await estate.hear(bot) == 3
    said = [p for p in await estate.feed(sid) if p["kind"] == "post"]
    assert [p["body"] for p in said] == ["The laser is off", "Card replaced"]
    assert said[0]["author"]["name"] == "Bruno · Telegram", said[0]["author"]
    assert estate.chat.ticked == [named, answered], "and the group sees it was taken in"
    assert not any("laser" in m for m in estate.chat.chats[fakechat.GROUP].values()), "no echo"
    assert await estate.hear(bot) == 0, "nothing is read twice"


async def test_it_reaches_the_customers_other_plugins(estate: Estate) -> None:
    bot = await estate.add("telegram")
    await estate.add("slack")
    await estate.case(title="Caso Exemplo")
    await estate.tell()
    estate.chat.writes("/caso-exemplo The laser is off")
    await estate.hear(bot)
    assert "The laser is off" in str(estate.chat.slack)


async def test_a_name_that_is_no_open_case_gets_the_list_and_a_name_alone_the_case(
    estate: Estate,
) -> None:
    bot = await estate.add("telegram")
    sid = await estate.case(title="Caso Exemplo")
    await estate.tell()
    before = set(estate.chat.chats[fakechat.GROUP])
    estate.chat.writes("/outro-caso ok")
    await estate.hear(bot)
    messages = estate.chat.chats[fakechat.GROUP]
    [listed] = [messages[m] for m in messages if m not in before]
    assert f"/case_{sid} — Caso Exemplo" in listed
    before = set(messages)
    estate.chat.writes("/caso-exemplo")
    await estate.hear(bot)
    [card] = [messages[m] for m in messages if m not in before]
    assert "Critical" in card and "Caso Exemplo" in card


async def test_a_command_never_reaches_another_customers_case(estate: Estate) -> None:
    """Neither by its number nor by its name, and the answer says no more than for one that never
    was."""
    mine = await estate.add("telegram", "Acme")
    theirs = await estate.case("Vivo", title="Caso Exemplo")
    own = await estate.case("Acme", title="Fibre cut", device="10.0.0.2")
    await estate.tell()
    before = set(estate.chat.chats[fakechat.GROUP])
    for text in (f"/case_{theirs} hello", f"/{theirs} hello", "/caso-exemplo hello", "/nope hello"):
        estate.chat.writes(text)
    await estate.hear(mine)
    messages = estate.chat.chats[fakechat.GROUP]
    answers = [messages[m] for m in messages if m not in before]
    assert len(answers) == 4 and len(set(answers)) == 1
    assert f"/case_{own}" in answers[0] and "Caso Exemplo" not in answers[0]
    assert not [p for p in await estate.feed(theirs) if p["kind"] == "post"]


async def test_a_name_two_cases_share_asks_for_the_number(estate: Estate) -> None:
    bot = await estate.add("telegram")
    both = [await estate.case(title="Caso Exemplo", device=d) for d in ("10.0.0.1", "10.0.0.2")]
    estate.chat.writes("/caso-exemplo hello")
    await estate.hear(bot)
    [answer] = [m for m in estate.chat.chats[fakechat.GROUP].values() if MANY in m]
    assert all(f"/case_{sid}" in answer for sid in both)
    assert not [p for sid in both for p in await estate.feed(sid) if p["kind"] == "post"]


async def test_another_group_the_bot_is_in_is_not_listened_to(estate: Estate) -> None:
    bot = await estate.add("telegram")
    sid = await estate.case(title="Caso Exemplo")
    estate.chat.writes("/caso-exemplo from a stranger", chat=-100777)
    assert await estate.hear(bot) >= 0
    assert not [p for p in await estate.feed(sid) if p["kind"] == "post"]


async def test_nothing_is_heard_when_the_conversation_is_off_or_the_case_over(
    estate: Estate,
) -> None:
    bot = await estate.add("telegram", settings={"talk": False})
    sid = await estate.case(title="Caso Exemplo")
    await estate.tell()
    assert "To write in it" not in str(estate.chat.chats)
    estate.chat.writes("/caso-exemplo one")
    assert await estate.hear(bot) == 0
    talks = await estate.change(await estate.shown(bot), settings={"talk": True})
    await estate.resolve(sid)
    await estate.hear(talks)
    assert not [p for p in await estate.feed(sid) if p["kind"] == "post"]


async def test_the_customers_answer_wakes_a_case_that_waited_for_it(estate: Estate) -> None:
    bot = await estate.add("telegram")
    sid = await estate.case(title="Caso Exemplo")
    async with estate.store.lock:
        await estate.store.noc_case_move(
            sid, "pending_customer", time.time(), "test", owner=("user:1", "Ana Souza", "person")
        )
        await estate.store.commit()
    await estate.tell()
    assert "Ana Souza" in str(estate.chat.chats)
    estate.chat.writes("/caso-exemplo Port 12")
    await estate.hear(bot)
    case = (await estate.admin.get(f"/api/noc/cases/{sid}")).json()
    assert case["status"] != "pending_customer", case["status"]


async def test_slacks_channel_writes_with_an_exclamation_mark(estate: Estate) -> None:
    app = await estate.add("slack")
    sid = await estate.case(title="Caso Exemplo")
    await estate.tell()
    estate.chat.slack["C0NOC", "4000000001.000001"] = {
        "ts": "4000000001.000001",
        "user": "U1",
        "text": "!caso-exemplo The laser is off",
    }
    await estate.hear(app)
    [post] = [p for p in await estate.feed(sid) if p["kind"] == "post"]
    assert post["body"] == "The laser is off"
