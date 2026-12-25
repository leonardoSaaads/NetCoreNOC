"""Availability's trap-sources check (ADR #546): traps from the platform's own addresses mean the
devices' addresses were rewritten on the way in (SNAT)."""

from __future__ import annotations

import ipaddress
from pathlib import Path

from netcorenoc.crosscutting.process import hostnet
from netcorenoc.engine.operate.trapsources import check_sources

# A container's routing table (/proc/net/route): default route via 172.18.0.1 on eth0.
ROUTES = (
    "Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT\n"
    "eth0\t00000000\t010012AC\t0003\t0\t0\t0\t00000000\t0\t0\t0\n"
    "eth0\t000012AC\t00000000\t0001\t0\t0\t0\t0000FFFF\t0\t0\t0\n"
)


def test_the_default_gateway_is_read_from_the_routing_table(tmp_path: Path) -> None:
    routes = tmp_path / "route"
    routes.write_text(ROUTES)
    assert hostnet.default_gateway(routes) == "172.18.0.1"
    assert hostnet.default_gateway(tmp_path / "missing") is None


def test_platform_networks_by_where_the_process_runs(tmp_path: Path) -> None:
    routes = tmp_path / "route"
    routes.write_text(ROUTES)
    assert hostnet.platform_networks({}, routes, in_container=False) == []  # a host's router
    docker = hostnet.platform_networks({}, routes, in_container=True)
    assert [str(n) for n, _ in docker] == ["172.18.0.1/32"]
    pod = hostnet.platform_networks(
        {"KUBERNETES_SERVICE_HOST": "10.43.0.1"}, routes, own="10.42.3.7"
    )
    assert [str(n) for n, _ in pod] == ["172.18.0.1/32", "10.42.0.0/16"]


def test_traps_from_the_platform_warn_with_the_way_out() -> None:
    platform = [(ipaddress.ip_network("10.42.0.0/16"), "this pod's network")]
    rows = [{"ip": "10.42.1.0", "broker": "Default"}, {"ip": "198.51.100.7", "broker": "Core"}]
    result = check_sources(rows, platform)
    assert result["state"] == "warn" and result["count"] == 1
    assert "10.42.1.0 (this pod's network, broker Default)" in result["detail"]
    assert "broker proxy" in result["detail"] and "externalTrafficPolicy: Local" in result["detail"]
    fine = check_sources([{"ip": "198.51.100.7", "broker": "Core"}], platform)
    assert fine["state"] == "ok"
    assert check_sources(rows, [])["state"] == "off"
