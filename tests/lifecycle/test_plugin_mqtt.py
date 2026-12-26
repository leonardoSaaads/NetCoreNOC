"""The example a customer copies (`examples/plugins/mqtt`, ADR #583): a protocol NetCoreNOC does not
speak, reached by an MCP server of the customer's own — from a routine's step down to the broker."""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

import mcplab
import plugenv
from fakebroker import PASSWORD, USER, FakeBroker

HERE = Path(__file__).resolve().parents[2] / "examples" / "plugins" / "mqtt"
TOKEN = "plugin-token-0123456789"

chat, estate = plugenv.chat, plugenv.estate


@pytest.fixture()
def broker() -> Iterator[FakeBroker]:
    made = FakeBroker()
    yield made
    made.close()


@pytest.fixture()
def address(broker: FakeBroker, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """The example's server, as its container runs it."""
    monkeypatch.syspath_prepend(str(HERE))
    for name in ("mqtt", "server"):
        sys.modules.pop(name, None)
    monkeypatch.setenv("MQTT_HOST", "127.0.0.1")
    monkeypatch.setenv("MQTT_PORT", str(broker.port))
    monkeypatch.setenv("MQTT_USER", USER)
    monkeypatch.setenv("MQTT_PASSWORD", PASSWORD)
    server = importlib.import_module("server")
    with mcplab.hosted(server.app(server.build(server.broker_of_environment()), TOKEN)) as url:
        yield url
    for name in ("mqtt", "server"):
        sys.modules.pop(name, None)


async def _added(estate: plugenv.Estate, address: str, released: list[str]) -> dict[str, Any]:
    document = (HERE / "plugin.yaml").read_text("utf-8")
    filled = {"url": address, "token": TOKEN}
    draft = await estate.draft(document, place="routines", settings=filled)
    ready = await estate.change(draft, inside=True)
    return await estate.trust(ready, released=released)


async def test_a_routine_looks_at_a_broker_no_protocol_here_speaks_to(
    estate: plugenv.Estate, broker: FakeBroker, address: str
) -> None:
    plugin = await _added(estate, address, ["broker_check", "topic_read", "broker_status"])
    offers = {o["name"]: o["changes"] for o in plugin["offers"]}
    assert offers == {
        "broker_check": False,
        "broker_status": False,
        "topic_read": False,
        "topic_publish": True,
    }
    sid = await estate.case()

    async def use(action: str, **inputs: Any) -> dict[str, Any]:
        answer = await estate.admin.post(
            f"/api/noc/cases/{sid}/plugins",
            json={"use": "mqtt", "action": action, "inputs": inputs},
        )
        assert answer.status_code == 200, answer.text
        return dict(answer.json())

    checked = await use("broker_check")
    assert checked["ok"] and checked["values"]["up"] == "true"
    read = await use("topic_read", topic="site/+/state", seconds=1)
    assert "online" in read["output"]["text"] and read["values"]["live"] == "0", read
    assert "12" in (await use("broker_status"))["output"]["text"]
    refused = await use("topic_publish", topic="site/7/cmd", text="reboot")
    assert not refused["ok"] and broker.published == [], "it was never let publish"


async def test_the_server_is_the_token_holders_alone(address: str) -> None:
    async with httpx.AsyncClient() as anyone:
        assert (await anyone.post(address, json={})).status_code == 401


def test_a_broker_that_refuses_or_is_gone_says_so_in_a_sentence(
    broker: FakeBroker, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(HERE))
    sys.modules.pop("mqtt", None)
    mqtt = importlib.import_module("mqtt")
    wrong = mqtt.Broker("127.0.0.1", broker.port, USER, "no")
    with pytest.raises(mqtt.MqttError, match="wrong user or password"), mqtt.Client(wrong):
        pass
    broker.close()
    with pytest.raises(mqtt.MqttError, match="does not answer"), mqtt.Client(wrong):
        pass
