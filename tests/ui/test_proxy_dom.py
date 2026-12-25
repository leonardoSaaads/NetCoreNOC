"""ADR #562 — the command a proxy broker's page gives is the one that works, as it is copied."""

from __future__ import annotations

from typing import Any

import domdriver
from domdriver import dom_test

TOKEN = "ncp_" + "A" * 43
PIN = "sha256//" + "B" * 43 + "="
ME = {
    "user": "adm",
    "user_id": 2,
    "role": "admin",
    "capabilities": ["stats.read", "self.read", "brokers.read", "brokers.write"],
    "scope": {"scoped": False, "ne_count": None},
}
BROKER = {
    "id": 7,
    "name": "Claro Sul",
    "slug": "claro-sul",
    "intake": "proxy",
    "enabled": True,
    "is_default": False,
    "organization_id": 1,
    "customer": "Claro",
    "networks": [],
    "status": "waiting",
}


def _add(**proxy: Any) -> dict[str, Any]:
    routes = {
        "/api/me": ME,
        "/api/brokers": {"brokers": [], "intakes": ["port", "proxy", "cidr"], "trap_port": 162},
        "/api/organizations": {
            "organizations": [{"id": 1, "name": "Claro", "is_default": True}],
            "default_organization_id": 1,
        },
        "POST /api/brokers": {"json": {**BROKER, "created": True, "token": TOKEN}},
        **proxy,
    }
    return domdriver.run_scenario(
        "proxyBroker",
        {
            "routes": routes,
            "name": "Claro Sul",
            "addresses": [
                "https://noc.example.com",
                "noc.example.com",
                "http://noc.example.com",
                "https://x.example.com;reboot",
                "http://localhost:8080",
            ],
        },
    )


@dom_test
def test_the_command_carries_the_token_and_never_a_placeholder() -> None:
    out = _add()
    commands = out["commands"]
    assert set(commands) == {"Linux", "Docker", "Windows"}
    for where, text in commands.items():
        assert TOKEN in text and "…" not in text and "..." not in text, where
    assert f"NETCORENOC_PROXY_TOKEN='{TOKEN}' sh -s --" in commands["Linux"], "not an argument"
    assert "--docker" in commands["Docker"] and "--docker" not in commands["Linux"]
    assert f"$env:NETCORENOC_PROXY_TOKEN = '{TOKEN}'" in commands["Windows"]
    assert "pinnedpubkey" not in commands["Linux"], "a certificate others trust needs no pin"
    assert "Waiting for it to call" in out["path"]


@dom_test
def test_an_appliance_that_signed_its_own_certificate_puts_its_key_in_the_command() -> None:
    out = _add(
        **{
            "/proxy/ca.pem": {"text": f"# {PIN}\n-----BEGIN CERTIFICATE-----\n"},
            "/proxy/SHA256SUMS": {"text": "a" * 64 + "  netcorenoc-proxy.pyz\n"},
        }
    )
    text = out["typed"]["https://noc.example.com"]["command"]
    assert f"curl -fsSLk --pinnedpubkey '{PIN}' https://noc.example.com/proxy/install.sh" in text
    assert text.endswith(f"--server https://noc.example.com --pin '{PIN}'")


@dom_test
def test_the_address_is_what_the_proxys_host_reaches_and_only_a_url() -> None:
    typed = _add()["typed"]
    plain = typed["noc.example.com"]["command"]
    assert "https://noc.example.com/proxy/install.sh" in plain
    assert typed["http://noc.example.com"]["command"] is None
    assert "https://" in typed["http://noc.example.com"]["said"]
    assert typed["https://x.example.com;reboot"]["command"] is None, "it becomes a line to run"
    assert "only on this same machine" in typed["http://localhost:8080"]["said"]
