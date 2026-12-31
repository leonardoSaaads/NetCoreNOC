"""A plugin's document: what it may say, what is refused and where, and what it can never do
(ADR #579). Pure."""

from __future__ import annotations

import base64
import json
import re

import pytest

from netcorenoc.engine.plugins import call, live, official, settings, template, trust
from netcorenoc.engine.plugins.manifest import parse
from netcorenoc.engine.plugins.model import EVENTS, FIELD_TYPES, FILE_WORDS, VALUES
from netcorenoc.engine.plugins.yamldoc import MAX_TEXT, DocumentError, read

import paths

SMALL = """
plugin: 1
id: small
name: Small
for: [routines]
fields:
  token: {label: Token, secret: true}
  site: {label: Site, type: host}
  who: {label: Who}
actions:
  send:
    label: Send
    inputs: {text: What}
    request:
      url: https://{site}/in/{who}
      headers: {Authorization: "Bearer {token}"}
      json: {text: "{text}"}
""".strip()


# -- what is read ---------------------------------------------------------------------------------


@pytest.mark.parametrize("name", [*official.shipped(), "my-plugin"])
def test_every_shipped_document_is_one(name: str) -> None:
    text = official.starter() if name == "my-plugin" else official.shipped()[name][0]
    manifest = parse(text)
    assert manifest.id == name and manifest.about
    assert all(v for v in trust.facts(manifest)["learns"])
    for action in manifest.actions.values():
        assert not action.offer or action.label, f"{action.name}: offered without a name"


def test_json_is_the_same_document_and_a_comment_no_change() -> None:
    data, _lines = read(SMALL)
    assert parse(json.dumps(data)).digest == parse(SMALL).digest
    assert parse("# ours\n" + SMALL).digest == parse(SMALL).digest
    assert parse(SMALL.replace("/in/", "/out/")).digest != parse(SMALL).digest


def test_on_yes_and_no_are_words() -> None:
    data, lines = read("on: yes\nnorway: no\ntrue_one: true\nport: 080\n")
    assert data == {"on": "yes", "norway": "no", "true_one": True, "port": "080"}
    assert lines["port"] == 4


@pytest.mark.parametrize(
    ("text", "why", "line"),
    [
        ("a: &x [1, 1]\nb: *x", "alias", 2),
        ("a: !!python/object/apply:os.system ['id']", "tag", 1),
        ("a: 1\na: 2", "twice", 2),
        ("a: " + "[" * 20 + "]" * 20, "nested deeper", 1),
        ("a: [1", "expected", 1),
        ("", "empty", None),
        ("a: \x00", "cannot be read", None),
        ("a: {b?: 1}", "in quotes", 1),
        ("a: " + "x" * MAX_TEXT, "longer than 64 KiB", None),
    ],
)
def test_what_yaml_could_do_and_a_document_may_not(text: str, why: str, line: int | None) -> None:
    with pytest.raises(DocumentError) as refused:
        read(text)
    assert why in str(refused.value)
    assert refused.value.line == line


# -- what is refused, and where -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ("plugin: 1", "plugin: 2", "this version reads format 1"),
        ("id: small", "id: Small!", "id"),
        ("for: [routines]", "for: [everywhere]", "for.0: one of"),
        ("name: Small", "name: Small\nscript: rm -rf /", "script: not known here"),
        ("{text: What}", "{text: What}\n    run: ls", "actions.send.run: not known here"),
        ("{label: Who}", "{label: Who, type: code}", "fields.who.type: one of"),
        ('"{text}"', '"{nope}"', "nothing is called {nope}"),
        ('"{text}"', '"{text|exec}"', "there is no filter 'exec'"),
        ('"{text}"', '"{text"', "a brace itself is written twice"),
        ('"{text}"', '"{__class__}"', "names no value"),
        ("https://{site}/in", "https://{who}/in", "not {who}"),
        ("https://{site}/in", "file:///etc", "an address"),
        ("https://{site}/in", "https://a@{site}/in", "that host is not one"),
        ("Authorization:", "Host:", "not a header a plugin sets"),
        ("Authorization:", "Connection:", "not a header a plugin sets"),
        ("label: Send", 'label: "{token}"', None),
    ],
)
def test_a_document_is_refused_by_name_and_line(old: str, new: str, why: str | None) -> None:
    text = SMALL.replace(old, new)
    assert text != SMALL
    if why is None:
        assert parse(text)  # a label is not filled: it is only a text
        return
    with pytest.raises(DocumentError) as refused:
        parse(text)
    assert why in str(refused.value)
    assert refused.value.line is not None


def test_a_secret_is_named_only_inside_a_request() -> None:
    for more in (
        'on:\n  case.opened:\n    - {do: send, with: {text: "{token}"}}',
        'texts:\n  leak: "{token}"',
        "words:\n  leak: {of: token, is: {a: b}}",
        "on:\n  case.opened:\n    - {if: {token: a}, do: send, with: {text: x}}",
    ):
        with pytest.raises(DocumentError, match=r"secret|nothing is called"):
            parse(f"{SMALL}\n{more}")


def test_every_filter_and_value_is_explained() -> None:
    assert template.FILTER_WORDS.keys() == template.FILTERS.keys()
    assert all(VALUES.values()) and all(EVENTS.values())


def test_the_guide_names_every_word_and_its_document_is_one() -> None:
    guide = (paths.REPO_ROOT / "docs" / "plugins.md").read_text(encoding="utf-8")
    for event, about in EVENTS.items():
        assert f"| `{event}` | {about} |" in guide, event
    unnamed = [v for v in VALUES if f"{{{v}}}" not in guide]
    words = (*template.FILTER_WORDS, *FIELD_TYPES, *FILE_WORDS)
    unnamed += [w for w in words if f"`{w}`" not in guide]
    assert not unnamed, unnamed
    documents = re.findall(r"```yaml\n(plugin: 1\n.*?)```", guide, re.DOTALL)
    assert [parse(d).id for d in documents] == ["my-panel"]


@pytest.mark.parametrize(
    ("settled", "sent"),
    [
        ({}, "Bearer s3cret"),
        ({"way": "token"}, "Token token=s3cret"),
        # What was typed for another way of signing in is not sent.
        ({"way": "bearer", "account": "noc@acme.example"}, "Bearer s3cret"),
        (
            {"way": "account", "account": "noc@acme.example"},
            "Basic " + base64.b64encode(b"noc@acme.example:s3cret").decode(),
        ),
    ],
)
def test_an_mcp_server_is_signed_in_to_its_own_way(settled: dict[str, str], sent: str) -> None:
    manifest = official.shipped()["mcp-server"][1]
    assert manifest.mcp is not None
    filled = live.compiled(manifest, settings.complete(manifest, settled) | {"token": "s3cret"})
    said = call.headers(manifest.mcp.headers, manifest.mcp.basic, filled)
    assert said == {"Authorization": sent}
    filled = live.compiled(manifest, settings.complete(manifest, settled) | {"token": ""})
    assert call.headers(manifest.mcp.headers, manifest.mcp.basic, filled) == {}


# -- how a text is filled -------------------------------------------------------------------------


def test_a_value_is_only_ever_a_value() -> None:
    """Whatever it holds: another placeholder, a brace, markup, a line break in a header."""
    values = {"a": "{b} {{c}}", "b": "secret", "h": 'x"\r\nEvil: 1 — ü'}
    assert template.fill("{a}", values) == "{b} {{c}}"
    assert template.fill("{{a}}", values) == "{a}"
    assert call.headers({"X-A": "{h}"}, None, values)["X-A"].count("\n") == 0
    assert template.fill("{a|html}", {"a": "<b>&\"'"}) == "&lt;b&gt;&amp;&quot;&#x27;"
    assert call.filled({"t": "{a}"}, {"a": '"}, {"x": 1'}) == {"t": '"}, {"x": 1'}


def test_a_value_in_an_address_stays_in_its_place() -> None:
    url = "https://x.example/a/{v}/b?q={v}"
    assert call.address(url, {"v": "../../etc?x#y"}) == (
        "https://x.example/a/..%2F..%2Fetc%3Fx%23y/b?q=..%2F..%2Fetc%3Fx%23y"
    )
    assert call.address(url, {"v": ".."}) == "https://x.example/a//b?q="
    path = "https://x.example/api/{p|path}"
    assert call.address(path, {"p": "../a/./b/../../c"}) == "https://x.example/api/a/b/c"
    assert call.address("{base}/{p|path}", {"base": "https://x.example/api/", "p": "a"}) == (
        "https://x.example/api/a"
    )


def test_a_value_keeps_its_type_when_it_is_all_there_is() -> None:
    values = {"on": True, "many": ["a", "b"], "n": "42", "none": None}
    assert template.typed("{on}", values) is True
    assert template.typed("{many}", values) == ["a", "b"]
    assert template.typed("{n|number}", values) == 42
    assert template.typed("{none}", values) == ""
    assert template.typed("{many}!", values) == "a, b!"
    assert call.filled({"a?": "{none}", "b?": "{n}", "c": "{none}"}, values) == {"b": "42", "c": ""}


@pytest.mark.parametrize(
    ("condition", "holds"),
    [
        ({}, True),
        ({"p": "Critical"}, True),
        ({"p": ["major", "critical"]}, True),
        ({"p": {"not": ["major", "critical"]}}, False),
        ({"p": {"in": "list"}}, True),
        ({"p": {"in": "gone"}}, False),
        ({"p": True, "empty": False}, True),
        ({"p": "critical", "n": 4}, False),
        ({"n": 3}, True),
        ({"gone": True}, False),
    ],
)
def test_a_condition_is_all_of_it(condition: dict[str, object], holds: bool) -> None:
    values = {"p": "critical", "list": ["critical"], "empty": "", "n": 3}
    assert template.holds(condition, values) is holds


@pytest.mark.parametrize(
    ("title", "typed"),
    [
        ("Caso Exemplo", "caso-exemplo"),
        ("Fibra cortada — São Paulo", "fibra-cortada-sao-paulo"),
        ("传输 故障", "传输-故障"),
        ("???", ""),
    ],
)
def test_a_title_as_it_is_typed(title: str, typed: str) -> None:
    assert template.slug(title) == typed


# -- what a request is, and what its answer means -------------------------------------------------


def test_a_signature_is_checked_with_the_published_vector() -> None:
    """The example of https://www.standardwebhooks.com, as its libraries test themselves. It is
    public and opens nothing; written in two parts, no scanner takes it for a leaked one."""
    signed = call.sign(
        "whsec_" + "MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw",
        "msg_p5jXN8AQM9LWM0D4loKWxJek",
        1614265330,
        b'{"test": 2432232314}',
    )
    assert signed == "v1,g0hM9SsE+OTPJTGt/tmIKtSyZlE3uFJELVlNIOLJ1OE="
    with pytest.raises(call.CallError, match="whsec_"):
        call.sign("whsec_c2hvcnQ=", "msg", 1, b"")


def test_a_secret_is_hidden_in_whatever_comes_back() -> None:
    hidden = call.redact(
        "bad key k/ey+123456 at https://h.example/hook/abcdef, k%2Fey%2B123456, hook/abcdef",
        ["k/ey+123456", "https://h.example/hook/abcdef"],
    )
    assert hidden == "bad key ••• at •••, •••, •••"


def test_what_a_yes_covers_is_the_data_and_the_hosts() -> None:
    manifest = parse(SMALL)
    here = trust.hosts(manifest, {"site": "a.example.com", "who": "x"})
    assert here == ["a.example.com"]
    there = trust.hosts(manifest, {"site": "b.example.com", "who": "x"})
    assert trust.digest(manifest, here) != trust.digest(manifest, there)
    assert trust.hosts(manifest, {}) == []


# -- a ticket desk, and signing in (ADRs #584, #585) ----------------------------------------------

DESK = f"""{SMALL}
  open:
    request: {{url: "https://{{site}}/t", json: {{title: "{{case.title}}"}}}}
    save: {{ticket: id}}
ticket:
  is: ticket
  request: {{url: "https://{{site}}/t/{{ticket}}"}}
  id: id
  status: status
  over: {{status: closed}}
""".strip()


def _parts_of_the_guide() -> list[str]:
    guide = (paths.REPO_ROOT / "docs" / "plugins.md").read_text(encoding="utf-8")
    return re.findall(r"```yaml\n((?:requests|signin|actions):[^\n]*\n.*?)```", guide, re.DOTALL)


def test_the_guides_reader_of_files_is_one() -> None:
    (part,) = (part for part in _parts_of_the_guide() if "type: file" in part)
    head = "plugin: 1\nid: my-reader\nname: R\nfor: [routines]\n"
    actions = parse(f"{head}fields:\n  url: {{label: U, type: url}}\n{part}").actions
    assert actions["read"].inputs["capture"].ends == ("pcap", "pcapng")
    assert actions["now"].brings.endswith(".pcapng")


def test_the_guides_ticket_desk_is_one() -> None:
    parts = [part for part in _parts_of_the_guide() if "type: file" not in part]
    assert len(parts) == 3
    head = """
plugin: 1
id: my-desk
name: My desk
for: [communications]
texts: {sign: "NOC: "}
fields:
  site: {label: Site, type: host}
  user: {label: User}
  password: {label: Password, secret: true}
  client: {label: Client}
  secret: {label: Secret, secret: true}
"""
    comment = """
  comment:
    inputs: {text: What}
    request: {url: "https://{site}/tickets/{kept.ticket}", json: {body: "{texts.sign}{text}"}}
"""
    desk = "\n".join(parts).replace("\non:\n", f"{comment}\non:\n", 1)
    manifest = parse(head + desk)
    assert manifest.ticket is not None and manifest.ticket.notes is not None
    assert manifest.signin is not None
    assert manifest.actions["open"].request is not None
    assert "Authorization?" in manifest.actions["open"].request.headers, "what they all share"


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ("t/{ticket}", "t/1", "asks for {tickets}, all the linked ones; without, for {ticket}"),
        ("is: ticket", "is: issue", "ticket.is: one of"),
        ("over: {status: closed}", 'over: {"a b": closed}', "a path, as in fields.status.name"),
        (
            "over: {status: closed}",
            "over: {status: closed}\n  notes: {items: n, text: t, mine: x, "
            'request: {url: "https://{site}/n/{ticket}"}}',
            "changed is missing",
        ),
        (
            "over: {status: closed}",
            'over: {status: closed}\n  link: {do: send, with: {text: "{ticket}"}}',
            "send saves no ticket",
        ),
        ("save: {ticket: id}", 'save: {ticket: "[id={nope}].id"}', "nothing is called {nope}"),
        ("  id: id\n", '  id: "[id={site}].id"\n', "no value goes in this path"),
        ("  id: id\n", '  id: "a[b].c"\n', "a path, as in result.message_id"),
        ("Bearer {token}", "Bearer {signin.token}", "nothing is called {signin.token}"),
    ],
)
def test_a_ticket_desk_is_refused_by_name_and_line(old: str, new: str, why: str) -> None:
    assert parse(DESK).ticket is not None
    text = DESK.replace(old, new)
    assert text != DESK
    with pytest.raises(DocumentError) as refused:
        parse(text)
    assert why in str(refused.value)
    assert refused.value.line is not None


def test_the_token_it_signs_in_for_is_a_secret() -> None:
    signin = '\nsignin:\n  request: {url: "https://{site}/token"}\n  token: access_token'
    signed = DESK.replace("Bearer {token}", "Bearer {signin.token}") + signin
    assert parse(signed).signin is not None
    with pytest.raises(DocumentError, match=r"called \{signin.token\}"):
        parse(f'{signed}\ntexts: {{leak: "{{signin.token}}"}}')
    with pytest.raises(DocumentError, match=r"nothing is called \{signin.token\}"):
        parse(signed.replace("https://{site}/token", "https://{site}/{signin.token}"))


@pytest.mark.parametrize(
    ("path", "found"),
    [
        ("steps[to.name=Done].id", "31"),
        ("steps[to.name=Done].to.kind", "over"),
        ("steps[to.name=done].id", None),
        ("steps[to.name=Gone].id", None),
        ("steps[to.name=].id", None),
        ("steps.0.id", "11"),
        ("to[x=1].id", None),
        ("gone[x=1].id", None),
    ],
)
def test_a_path_picks_the_one_of_a_list_that_is_what_it_asks(path: str, found: str | None) -> None:
    steps = [{"id": "11", "to": {"name": "To do"}}, {"id": "31", "to": {"name": "Done"}}]
    steps[1]["to"]["kind"] = "over"  # type: ignore[index]
    assert call.dig({"steps": steps, "to": {"x": 1}}, (path,)) == found
    assert call.dig(steps, ("[id=31].to.name",)) == "Done", "of the whole answer too"


def test_what_a_request_asks_with_is_encoded_and_left_out_when_empty() -> None:
    request = parse(
        DESK.replace(
            't/{ticket}"}',
            't/{ticket}", query: {q: "a={ticket}&b", none?: "{who}"}}'.replace("none?", '"none?"'),
        )
    ).requests()[-1]
    values = {"site": "x.example", "ticket": "1&2", "who": ""}
    assert call.target(request, values) == "https://x.example/t/1%262?q=a%3D1%262%26b"


def test_a_condition_may_compare_with_another_value() -> None:
    assert template.holds({"a": "{b}"}, {"a": "X1", "b": "x1"})
    assert not template.holds({"a": ["{b}", "y"]}, {"a": "x1", "b": "x2"})
    with pytest.raises(DocumentError, match=r"nothing is called \{nope\}"):
        parse(DESK.replace("over: {status: closed}", 'over: {status: "{nope}"}'))


@pytest.mark.parametrize(
    ("typed", "name"),
    [
        ("NOC-12", "NOC-12"),
        ("https://acme.atlassian.net/browse/NOC-12?focusedId=1#c", "NOC-12"),
        ("https://x.example/tickets/77/", "77"),
    ],
)
def test_a_ticket_is_typed_by_its_name_or_its_address(typed: str, name: str) -> None:
    assert template.fill("{t|last}", {"t": typed}) == name
