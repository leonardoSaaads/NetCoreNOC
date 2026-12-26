"""An MCP server that looks at one MQTT broker, for one customer.

Its tools become the customer's in NetCoreNOC once an admin trusts the plugin: a routine uses them
as steps, an agent as tools. Where it connects is its environment's to say, never a tool's
argument, so whoever asks cannot point it at another machine. A broker's messages are answered as
data; nothing in them is run or followed.

    MQTT_HOST, MQTT_PORT, MQTT_USER, MQTT_TLS=true      the broker
    MQTT_PASSWORD_FILE, PLUGIN_TOKEN_FILE               two files, each with one secret
"""

from __future__ import annotations

import hmac
import os
from pathlib import Path
from typing import Any

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from mqtt import Broker, Client, Message, MqttError

#: The most one question waits, and the most it brings back.
MOST_SECONDS = 30
MOST_MESSAGES = 50
MOST_TEXT = 500


def _secret(name: str) -> str:
    """``name``'s value from the file ``name_FILE`` points at, or from the environment."""
    path = os.environ.get(f"{name}_FILE")
    return Path(path).read_text().strip() if path else os.environ.get(name, "")


def broker_of_environment() -> Broker:
    return Broker(
        host=os.environ["MQTT_HOST"],
        port=int(os.environ.get("MQTT_PORT", "1883")),
        user=os.environ.get("MQTT_USER", ""),
        password=_secret("MQTT_PASSWORD"),
        tls=os.environ.get("MQTT_TLS", "").lower() in ("1", "true", "yes"),
    )


def build(broker: Broker) -> MCPServer:
    server = MCPServer("mqtt", version="1.0")
    reads = ToolAnnotations(read_only_hint=True)

    def heard(client: Client, topic: str, seconds: float) -> list[Message]:
        found = []
        for message in client.listen(topic, min(max(seconds, 1), MOST_SECONDS)):
            found.append(message)
            if len(found) == MOST_MESSAGES:
                break
        return found

    @server.tool(annotations=reads)
    def broker_check() -> dict[str, Any]:
        """Connects to the broker: whether it answers and accepts this user, and how fast."""
        try:
            with Client(broker) as client:
                return {"up": True, "connected_ms": client.connected_ms}
        except MqttError as exc:
            return {"up": False, "why": str(exc)}

    @server.tool(annotations=reads)
    def broker_status() -> dict[str, Any]:
        """Reads the broker's own counters ($SYS): connected clients, messages, uptime, version."""
        try:
            with Client(broker) as client:
                said = {m.topic.removeprefix("$SYS/"): m.text for m in heard(client, "$SYS/#", 3)}
        except MqttError as exc:
            raise ToolError(str(exc)) from exc
        return {"counters": said, "count": len(said)}

    @server.tool(annotations=reads)
    def topic_read(topic: str, seconds: int = 5) -> dict[str, Any]:
        """Listens to a topic for some seconds: what arrives, and whether anything does. + and #
        are allowed. A device that went silent sends nothing; its last word may be retained."""
        try:
            with Client(broker) as client:
                found = heard(client, topic, seconds)
        except MqttError as exc:
            raise ToolError(str(exc)) from exc
        return {
            "count": len(found),
            "live": sum(not m.retained for m in found),
            "messages": [
                {"topic": m.topic, "text": m.text[:MOST_TEXT], "retained": m.retained}
                for m in found
            ],
        }

    @server.tool(annotations=ToolAnnotations(destructive_hint=True))
    def topic_publish(topic: str, text: str, retain: bool = False) -> dict[str, Any]:
        """Publishes one message to a topic. Devices act on what they hear: use it only for a
        command the customer's instructions allow."""
        if not topic or any(sign in topic for sign in "+#"):
            raise ToolError("one topic, without + or #")
        try:
            with Client(broker) as client:
                client.publish(topic, text, retain)
        except MqttError as exc:
            raise ToolError(str(exc)) from exc
        return {"published": True}

    return server


def app(server: MCPServer, token: str) -> Any:
    """The server over HTTP, for whoever holds ``token`` and nobody else."""
    if len(token) < 20:
        raise SystemExit("PLUGIN_TOKEN: at least 20 characters, as `openssl rand -hex 32` makes")
    inner = server.streamable_http_app(
        stateless_http=True,
        json_response=True,
        # That check guards servers with no token from a browser beside them; this one has one.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    async def guarded(scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "http":
            given = dict(scope["headers"]).get(b"authorization", b"")
            if not hmac.compare_digest(given, f"Bearer {token}".encode()):
                await send({"type": "http.response.start", "status": 401, "headers": []})
                await send({"type": "http.response.body", "body": b""})
                return
        await inner(scope, receive, send)

    return guarded


if __name__ == "__main__":
    uvicorn.run(
        app(build(broker_of_environment()), _secret("PLUGIN_TOKEN")),
        host="0.0.0.0",
        port=8080,
        access_log=False,
    )
