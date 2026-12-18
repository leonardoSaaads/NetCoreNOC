"""The platform's own addresses (ADR #546): a trap that comes from one is not a device's.

Behind a load balancer that rewrites source addresses (SNAT) — Docker's userland proxy, a Service
with ``externalTrafficPolicy: Cluster``, k3s's ServiceLB, k3d's load balancer — every trap arrives
from the platform itself, and every device looks like one. These are the addresses that give it
away, read once at start from this process's own view of its network:

* in a container, its default gateway (the bridge Docker or the node routes it through);
* in a Kubernetes pod, the pod network around its own address (a /16, as k3s, kubeadm and kind
  hand out; a device never lives in the pod network, or routing to it would break).

On a host of its own (no container), nothing is listed: its gateway is a router, and a router
sends traps of its own.
"""

from __future__ import annotations

import ipaddress
import os
import socket
from collections.abc import Mapping
from pathlib import Path

__all__ = ["CONTAINER_MARKS", "Network", "default_gateway", "in_container", "platform_networks"]

Network = ipaddress.IPv4Network | ipaddress.IPv6Network
_ROUTES = Path("/proc/net/route")
#: What Docker and Podman leave in every container they run (ADR #478).
CONTAINER_MARKS = ("/.dockerenv", "/run/.containerenv")


def in_container() -> bool:
    """Does this process run in a container (Docker, Podman)?"""
    return any(os.path.exists(mark) for mark in CONTAINER_MARKS)


def default_gateway(routes: Path = _ROUTES) -> str | None:
    """The IPv4 default route's gateway, from the kernel's routing table; None without one."""
    try:
        lines = routes.read_text(encoding="ascii", errors="replace").splitlines()[1:]
    except OSError:
        return None
    for line in lines:
        fields = line.split()
        if len(fields) < 4 or fields[1] != "00000000" or not int(fields[3], 16) & 0x2:
            continue  # not the default route, or no gateway on it (RTF_GATEWAY)
        try:
            return str(ipaddress.IPv4Address(int(fields[2], 16).to_bytes(4, "little")))
        except ValueError:
            return None
    return None


def _own_ipv4() -> str | None:
    try:
        address = ipaddress.ip_address(socket.gethostbyname(socket.gethostname()))
    except OSError, ValueError:
        return None
    return str(address) if address.is_private and not address.is_loopback else None


def platform_networks(
    env: Mapping[str, str] | None = None,
    routes: Path = _ROUTES,
    in_container: bool | None = None,
    own: str | None = None,
) -> list[tuple[Network, str]]:
    """Each network of the platform's own, with the words that say what it is."""
    env = os.environ if env is None else env
    kubernetes = bool(env.get("KUBERNETES_SERVICE_HOST"))
    if in_container is None:
        in_container = kubernetes or any(os.path.exists(mark) for mark in CONTAINER_MARKS)
    out: list[tuple[Network, str]] = []
    if not in_container:
        return out
    gateway = default_gateway(routes)
    if gateway is not None:
        out.append((ipaddress.ip_network(f"{gateway}/32"), "this container's gateway"))
    if kubernetes:
        pod = own if own is not None else _own_ipv4()
        if pod is not None:
            out.append((ipaddress.ip_network(f"{pod}/16", strict=False), "this pod's network"))
    return out
